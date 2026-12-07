"""Las vistas de corrida salen como JSONResponse directo, sin jsonable_encoder (spec,
punto 7). La conversión de hoy no cambia nada en estas vistas, y saltársela ahorra
~1 s de CPU por corrida grande en Render."""
import json

import fastapi.routing as fastapi_routing
from fastapi.encoders import jsonable_encoder

from apu_tool.datos.almacen import Almacen
from apu_tool.nucleo.models import (
    Apu, ApuComponent, CorridaItemRow, CorridaMeta, Insumo, LicitacionItem)
from apu_tool.servicio import corridas as svc
from apu_tool.servicio.app import create_app
from tests.conftest import cliente


def _alm(tmp_path):
    alm = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                  corridas_path=tmp_path / "c.db")
    alm.init_schema()
    alm.precios.insert_insumos([Insumo("100", "Concreto 3000 PSI", "M3", "CONCRETOS",
                                       350000.0, "COSTO INTERNO")])
    alm.apus.insert_apus([Apu("A1", "Concreto clase D", "M3", "DIURNO", "ESTR")])
    alm.apus.insert_components([ApuComponent("A1", "DIURNO", "100", "Concreto 3000 PSI",
                                             "M3", 1.05, 350000.0)])
    return alm


def _item(seq, capitulo=""):
    return LicitacionItem(item=str(seq), descripcion=f"ACT {seq}", unidad="M3",
                          cantidad=10.0, precio_contractual=500000.0, shift="DIURNO",
                          capitulo_codigo=capitulo,
                          capitulo_nombre="PRELIMINARES" if capitulo else "")


def _fila(seq, capitulo=""):
    return CorridaItemRow(seq=seq, item=_item(seq, capitulo), status="auto",
                          apu_codigo="A1", apu_nombre="Concreto clase D", unidad="M3",
                          shift="DIURNO", origen="historico", confianza=0.9,
                          explicacion="", componentes=[], candidatos=[])


def _corrida(alm, archivo, estado="en_revision", capitulo=""):
    carpeta = alm.carpetas.crear(f"Obra {archivo}")
    cid = alm.corridas.crear_corrida(CorridaMeta(
        id=None, creada_en="2026-12-07T10:00:00", archivo=archivo, turno_def="DIURNO",
        use_ai=False, estado=estado, carpeta_id=carpeta, nombre=archivo))
    alm.corridas.guardar_items(cid, [_fila(s, capitulo) for s in range(3)])
    return cid


def _casos(alm):
    activa = _corrida(alm, "activa.xlsx")
    congelada = _corrida(alm, "congelada.xlsx")
    svc.congelar(alm, congelada)
    idu = _corrida(alm, "idu.xlsx", capitulo="1")
    alm.corridas.set_origen(idu, json.dumps({
        "entidad": "IDU", "parser_version": "idu-f1/2",
        "conciliacion": {"contractual": 4500000.0, "subtotales_ok": True}}))
    a_medias = _corrida(alm, "medias.xlsx", estado="armando")
    alm.corridas.set_plan(a_medias, json.dumps(
        [{"item": str(s), "descripcion": f"ACT {s}"} for s in range(10)]))
    return {"activa": activa, "congelada": congelada, "idu": idu, "a_medias": a_medias}


def _vigilar_encoder(monkeypatch):
    original = fastapi_routing.jsonable_encoder

    def vigilado(obj, *a, **kw):
        if isinstance(obj, dict) and "totales" in obj:
            raise AssertionError("la vista pasó por jsonable_encoder")
        return original(obj, *a, **kw)

    monkeypatch.setattr(fastapi_routing, "jsonable_encoder", vigilado)


def test_la_conversion_de_hoy_no_cambia_ninguna_vista(tmp_path):
    alm = _alm(tmp_path)
    for nombre, cid in _casos(alm).items():
        v = svc.vista_corrida(alm, cid)
        hoy = json.dumps(jsonable_encoder(v), allow_nan=False, sort_keys=True)
        directo = json.dumps(v, allow_nan=False, sort_keys=True)
        assert hoy == directo, nombre


def test_get_corrida_no_pasa_por_jsonable_encoder(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _casos(alm)["activa"]
    cli = cliente(create_app(almacen=alm), rol="admin")
    esperado = json.loads(json.dumps(svc.vista_corrida(alm, cid)))
    _vigilar_encoder(monkeypatch)
    r = cli.get(f"/api/corridas/{cid}")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/json")
    assert r.json() == esperado


def test_congelar_y_activar_tampoco_pasan_por_jsonable_encoder(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _casos(alm)["activa"]
    cli = cliente(create_app(almacen=alm), rol="admin")
    _vigilar_encoder(monkeypatch)
    assert cli.post(f"/api/corridas/{cid}/congelar").json()["modo"] == "congelada"
    assert cli.post(f"/api/corridas/{cid}/activar").json()["modo"] == "activa"
