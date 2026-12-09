"""La ruta INVÍAS en la API: confirmar, guardar la fuente de referencia y el panel de
la fila."""
import json
import sqlite3

import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.presupuesto_invias import leer_licitacion_invias
from apu_tool.nucleo.models import Apu, EntidadOrigen
from apu_tool.servicio import corridas as svc
from apu_tool.servicio import referencias as referencias_svc
from apu_tool.servicio.app import create_app
from tests.conftest import cliente
from tests.fixtures_idu import escribir_formulario
from tests.fixtures_invias import escribir_licitacion

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def app_y_alm(tmp_path, monkeypatch):
    monkeypatch.setenv("APU_RATELIMIT_ENABLED", "false")
    alm = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                  corridas_path=tmp_path / "c.db")
    alm.init_schema()
    # Biblioteca mínima para que `_asegurar_biblioteca` no rebote.
    alm.apus.insert_apus([Apu(codigo="3007", nombre="REPLANTEO GENERAL",
                              unidad="M2", shift="DIURNO")])
    app = create_app()
    app.state.almacen = alm
    return app, alm


def _carpeta(alm) -> int:
    from apu_tool.servicio import carpetas as carpetas_svc
    return carpetas_svc.carpeta_sin_clasificar_id(alm)


def _subida(tmp_path):
    p = escribir_licitacion(tmp_path / "l.xlsx")
    return {"archivo": ("l.xlsx", p.read_bytes(), XLSX)}


def _crear(app, alm, tmp_path, confirmada=True):
    datos = {"entidad": "INVIAS", "carpeta_id": _carpeta(alm), "turno": "DIURNO"}
    if confirmada:
        datos["confirmada"] = "true"
    return cliente(app, "consulta").post("/api/corridas", data=datos,
                                         files=_subida(tmp_path))


def _fuentes(tmp_path) -> int:
    with sqlite3.connect(tmp_path / "c.db") as c:
        return c.execute("SELECT COUNT(*) FROM referencia_fuente").fetchone()[0]


def _corrida_armada(alm, tmp_path) -> int:
    """Una corrida INVÍAS ya armada (síncrona), con su fuente de referencia."""
    lec = leer_licitacion_invias(escribir_licitacion(tmp_path / "l.xlsx"))
    origen = svc.origen_de(EntidadOrigen.INVIAS, lec, "l.xlsx", "yo@test.co")
    origen["referencia_fuente_id"] = referencias_svc.guardar_de_lectura(
        alm, lec, EntidadOrigen.INVIAS, "yo@test.co")
    return svc.construir_corrida(alm, "l.xlsx", lec.items, "DIURNO", False,
                                 origen=origen)


def test_crear_invias_sin_confirmar_es_400_y_no_guarda_nada(app_y_alm, tmp_path):
    app, alm = app_y_alm
    r = _crear(app, alm, tmp_path, confirmada=False)
    assert r.status_code == 400
    assert alm.corridas.listar_corridas() == []
    assert _fuentes(tmp_path) == 0


def test_crear_invias_confirmada_guarda_la_fuente_y_la_sella_en_el_origen(app_y_alm,
                                                                          tmp_path):
    app, alm = app_y_alm
    r = _crear(app, alm, tmp_path)
    assert r.status_code == 200
    origen = json.loads(alm.corridas.get_origen(r.json()["id"]))
    assert origen["formato"] == "invias_po"
    ref = alm.referencias.apu(origen["referencia_fuente_id"], "232.1.1")
    assert ref["costo_directo"] == 9077.992297958439
    assert ref["aiu"] == {"a": 0.2, "i": 0.05, "u": 0.05}


def test_previsualizar_no_guarda_ninguna_fuente(app_y_alm, tmp_path):
    app, _alm = app_y_alm
    r = cliente(app, "consulta").post("/api/corridas/previsualizar",
                                      data={"entidad": "INVIAS"},
                                      files=_subida(tmp_path))
    assert r.status_code == 200
    assert r.json()["referencias"] == 3
    assert "componentes_ref" not in r.text
    assert _fuentes(tmp_path) == 0


def test_el_mismo_pliego_dos_veces_reusa_la_fuente(app_y_alm, tmp_path):
    _app, alm = app_y_alm
    lec = leer_licitacion_invias(escribir_licitacion(tmp_path / "l.xlsx"))
    a = referencias_svc.guardar_de_lectura(alm, lec, EntidadOrigen.INVIAS, "yo@test.co")
    b = referencias_svc.guardar_de_lectura(alm, lec, EntidadOrigen.INVIAS, "otra@test.co")
    assert a == b
    assert _fuentes(tmp_path) == 1


def test_el_panel_devuelve_el_apu_de_referencia_de_la_fila(app_y_alm, tmp_path):
    app, alm = app_y_alm
    cid = _corrida_armada(alm, tmp_path)
    r = cliente(app, "consulta").get(f"/api/corridas/{cid}/items/1/referencia")
    assert r.status_code == 200
    ref = r.json()
    assert ref["item"] == "232.1.1"
    assert ref["precio_unitario"] == 11801
    assert [c["grupo"] for c in ref["componentes_ref"]] == [
        "equipo", "equipo", "material", "transporte", "mano_obra"]


def test_el_rutinario_no_tiene_apu_de_referencia(app_y_alm, tmp_path):
    app, alm = app_y_alm
    cid = _corrida_armada(alm, tmp_path)
    r = cliente(app, "consulta").get(f"/api/corridas/{cid}/items/0/referencia")
    assert r.status_code == 404


def test_una_corrida_idu_no_tiene_referencias(app_y_alm, tmp_path):
    app, alm = app_y_alm
    p = escribir_formulario(tmp_path / "f1.xlsx")
    lec = svc.leer_para_corrida(EntidadOrigen.IDU, p.read_bytes(), "f1.xlsx")
    cid = svc.construir_corrida(
        alm, "f1.xlsx", lec.items, "DIURNO", False,
        origen=svc.origen_de(EntidadOrigen.IDU, lec, "f1.xlsx", "yo@test.co"))
    r = cliente(app, "consulta").get(f"/api/corridas/{cid}/items/0/referencia")
    assert r.status_code == 404
