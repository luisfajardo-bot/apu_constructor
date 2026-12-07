"""Rendimiento, fase 1: lo congelado no se precarga, el detalle lee SU foto y congelar
escribe en una sola transacción. Todo sin cambiar un solo número."""
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.pricing import PricingEngine
from apu_tool.nucleo.models import (
    Apu, ApuComponent, CorridaItemRow, CorridaMeta, Insumo, LicitacionItem)
from apu_tool.servicio import corridas as svc


def _alm(tmp_path):
    alm = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                  corridas_path=tmp_path / "c.db")
    alm.init_schema()
    alm.precios.insert_insumos([
        Insumo("100", "Concreto 3000 PSI", "M3", "CONCRETOS", 350000.0, "COSTO INTERNO"),
        Insumo("200", "Acero 60000", "KG", "ACEROS", 4000.0, "COSTO INTERNO")])
    alm.apus.insert_apus([Apu("A1", "Concreto clase D", "M3", "DIURNO", "ESTR"),
                          Apu("A2", "Acero de refuerzo", "KG", "DIURNO", "ESTR")])
    alm.apus.insert_components([
        ApuComponent("A1", "DIURNO", "100", "Concreto 3000 PSI", "M3", 1.05, 350000.0),
        ApuComponent("A2", "DIURNO", "200", "Acero 60000", "KG", 1.1, 4000.0)])
    return alm


def _fila(seq, apu):
    return CorridaItemRow(
        seq=seq, item=LicitacionItem(item=str(seq), descripcion=f"ACT {seq}", unidad="M3",
                                     cantidad=10.0, precio_contractual=500000.0,
                                     shift="DIURNO"),
        status="auto", apu_codigo=apu, apu_nombre=apu, unidad="M3", shift="DIURNO",
        origen="historico", confianza=0.9, explicacion="", componentes=[], candidatos=[])


def _corrida(alm, archivo="x.xlsx", n=6):
    """Filas pares con A2, impares con A1."""
    carpeta = alm.carpetas.crear(f"Obra {archivo}")
    cid = alm.corridas.crear_corrida(CorridaMeta(
        id=None, creada_en="2026-12-07T10:00:00", archivo=archivo, turno_def="DIURNO",
        use_ai=False, estado="en_revision", carpeta_id=carpeta, nombre=archivo))
    alm.corridas.guardar_items(cid, [_fila(s, "A1" if s % 2 else "A2") for s in range(n)])
    return cid


def _sin_foto(alm, cid, seq):
    with alm.corridas.connect() as conn:
        conn.execute("UPDATE corrida_item SET snapshot_json=NULL "
                     "WHERE corrida_id=? AND seq=?", (cid, seq))


def _espiar_precarga(monkeypatch):
    vistas = []
    original = PricingEngine.precargar

    def espia(self, claves):
        claves = list(claves)
        vistas.append(claves)
        return original(self, claves)

    monkeypatch.setattr(PricingEngine, "precargar", espia)
    return vistas


# ---- vista_corrida ---------------------------------------------------------------------

def test_vista_activa_precarga_todas_las_filas(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    vistas = _espiar_precarga(monkeypatch)
    svc.vista_corrida(alm, cid)
    assert len(vistas) == 1 and len(vistas[0]) == 6


def test_vista_congelada_no_precarga_filas_con_foto(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    vistas = _espiar_precarga(monkeypatch)
    svc.vista_corrida(alm, cid)
    assert vistas == [[]]


def test_vista_congelada_precarga_solo_la_fila_sin_foto(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    _sin_foto(alm, cid, 3)                       # la 3 es impar: A1
    vistas = _espiar_precarga(monkeypatch)
    svc.vista_corrida(alm, cid)
    assert vistas == [[("A1", "DIURNO")]]


def test_vista_congelada_identica_con_y_sin_precarga(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    _sin_foto(alm, cid, 3)                       # una fila cae a costeo en vivo
    con = svc.vista_corrida(alm, cid)
    monkeypatch.setattr(PricingEngine, "precargar", lambda self, claves: None)
    assert svc.vista_corrida(alm, cid) == con


# ---- listar_corridas -------------------------------------------------------------------

def test_lista_no_precarga_corridas_congeladas(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    _corrida(alm, "activa.xlsx")
    congelada = _corrida(alm, "congelada.xlsx")
    svc.congelar(alm, congelada)
    vistas = _espiar_precarga(monkeypatch)
    svc.listar_corridas(alm)
    assert sorted(len(v) for v in vistas) == [0, 6]


def test_lista_identica_con_y_sin_precarga(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    _corrida(alm, "activa.xlsx")
    congelada = _corrida(alm, "congelada.xlsx")
    svc.congelar(alm, congelada)
    _sin_foto(alm, congelada, 3)
    con = svc.listar_corridas(alm)
    monkeypatch.setattr(PricingEngine, "precargar", lambda self, claves: None)
    assert svc.listar_corridas(alm) == con


# ---- detalle_item ----------------------------------------------------------------------

def test_detalle_congelado_lee_solo_su_foto(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    antes = svc.detalle_item(alm, cid, 2)

    def no_todas(*_a, **_k):
        raise AssertionError("leyó las fotos de toda la corrida para mostrar una fila")

    monkeypatch.setattr(alm.corridas, "get_snapshots", no_todas)
    assert svc.detalle_item(alm, cid, 2) == antes


def test_detalle_congelado_sin_foto_costea_en_vivo(tmp_path):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    svc.congelar(alm, cid)
    con_foto = svc.detalle_item(alm, cid, 3)
    _sin_foto(alm, cid, 3)
    assert svc.detalle_item(alm, cid, 3)["costo_unitario"] == con_foto["costo_unitario"]


# ---- congelar --------------------------------------------------------------------------

def test_congelar_escribe_las_fotos_en_una_sola_llamada(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)
    escritas = []
    original = alm.corridas.set_snapshots

    def fila_por_fila(*_a, **_k):
        raise AssertionError("escribió las fotos fila por fila")

    def espia(corrida_id, fotos):
        escritas.append(sorted(fotos))
        return original(corrida_id, fotos)

    monkeypatch.setattr(alm.corridas, "set_snapshot", fila_por_fila)
    monkeypatch.setattr(alm.corridas, "set_snapshots", espia)
    svc.congelar(alm, cid)
    assert escritas == [list(range(6))]
    assert alm.corridas.get_corrida(cid).modo == "congelada"


def test_congelar_deja_las_mismas_fotos_que_fila_por_fila(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    a = _corrida(alm, "a.xlsx")
    svc.congelar(alm, a)
    nuevas = alm.corridas.get_snapshots(a)

    b = _corrida(alm, "b.xlsx")
    monkeypatch.setattr(
        alm.corridas, "set_snapshots",
        lambda cid, fotos: [alm.corridas.set_snapshot(cid, s, p) for s, p in fotos.items()])
    svc.congelar(alm, b)
    assert alm.corridas.get_snapshots(b) == nuevas


def test_congelar_que_falla_al_escribir_no_cambia_el_modo(tmp_path, monkeypatch):
    alm = _alm(tmp_path)
    cid = _corrida(alm)

    def cae(*_a, **_k):
        raise RuntimeError("se cayó la base")

    monkeypatch.setattr(alm.corridas, "set_snapshots", cae)
    with pytest.raises(RuntimeError):
        svc.congelar(alm, cid)
    assert alm.corridas.get_corrida(cid).modo == "activa"
    assert alm.corridas.get_snapshots(cid) == {}
