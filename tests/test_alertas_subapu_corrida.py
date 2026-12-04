"""Las alertas de lo que vive dentro de un sub-APU llegan a la corrida, sobreviven a
la foto congelada y al cuadro (auditoría 2026-12-04, D-1 y D-2)."""
import openpyxl
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.nucleo.models import (
    Apu, ApuComponent, Insumo, LicitacionItem, ParametrosProyecto)
from apu_tool.servicio import corridas as svc

D = "DIURNO"


def _item():
    return [LicitacionItem(item="1", descripcion="MURO", unidad="M3", cantidad=1,
                           precio_contractual=100000.0, shift=D)]


@pytest.fixture()
def alm_np(tmp_path):
    """A usa el sub-APU B; B tiene acero (con tarifa NP) y cemento (sin tarifa NP)."""
    a = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                corridas_path=tmp_path / "c.db")
    a.init_schema()
    a.precios.insert_insumos([
        Insumo("6140", "ACERO 60000 PSI", "KG", "MATERIAL", 3500.0, "PRECIO IDU"),
        Insumo("9", "CEMENTO GRIS", "KG", "MATERIAL", 900.0, "COSTO INTERNO")])
    a.apus.insert_apus([Apu("A", "MURO", "M3", D), Apu("B", "CONCRETO", "M3", D)])
    a.apus.insert_components([
        ApuComponent("A", D, "B", "CONCRETO", "M3", 1.0, 999.0, tipo="apu", ref_shift=D),
        ApuComponent("B", D, "6140", "ACERO 60000 PSI", "KG", 1.0, 3000.0),
        ApuComponent("B", D, "9", "CEMENTO GRIS", "KG", 1.0, 800.0)])
    lid = a.precios.crear_lista("NP Calle 13")
    iid = a.precios.get_candidatos("6140")[0].id
    a.precios.set_precio_por_id(iid, 4200.0, "ACTA NP", lista_id=lid)
    return a, lid


def _corrida_np(alm, lid):
    cid = svc.construir_corrida(alm, "lic.xlsx", _item(), D, False, lista_precios_id=lid)
    svc.confirmar_item(alm, cid, 0, "A", D)
    return cid


_LINEA_NP = "9 CEMENTO GRIS: sin precio en la lista (en el sub-APU B)"


def test_corrida_np_alerta_insumo_sin_tarifa_dentro_del_subapu(alm_np):
    alm, lid = alm_np
    cid = _corrida_np(alm, lid)
    alertas = svc.vista_corrida(alm, cid)["items"][0]["alertas_costeo"]
    assert _LINEA_NP in alertas, alertas

def _texto_alertas(path):
    ws = openpyxl.load_workbook(path)["ALERTAS"]
    return "\n".join(str(c.value) for row in ws.iter_rows() for c in row
                     if c.value is not None)


def test_la_foto_conserva_la_alerta_del_subapu(alm_np):
    alm, lid = alm_np
    cid = _corrida_np(alm, lid)
    out = svc.generar_cuadro(alm, cid)                  # congela antes de escribir
    assert alm.corridas.get_corrida(cid).modo == "congelada"
    assert _LINEA_NP in svc.vista_corrida(alm, cid)["items"][0]["alertas_costeo"]
    assert "sin precio en la lista (en el sub-APU B)" in _texto_alertas(out)


@pytest.fixture()
def alm_peaje(tmp_path):
    """4390 tiene acarreo SIN clasificar y peaje: el peaje no sabe su categoría."""
    a = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                corridas_path=tmp_path / "c.db")
    a.init_schema()
    a.precios.insert_insumos([
        Insumo("7462", "TRANSPORTE DE PETREOS", "M3-KM", "TRANSPORTES", 1000.0,
               "COSTO INTERNO"),
        Insumo("INT3", "PEAJE", "GLB", "", 8000.0, "COSTO INTERNO")])
    a.apus.insert_apus([Apu("4390", "RELLENO", "M3", D)])
    a.apus.insert_components([
        ApuComponent("4390", D, "7462", "TRANSPORTE DE PETREOS", "M3-KM", 26.25, 1000.0),
        ApuComponent("4390", D, "INT3", "PEAJE", "GLB", 1.0, 8000.0)])
    proyecto = a.carpetas.crear("Metro")
    a.carpetas.set_parametros(ParametrosProyecto(
        carpeta_id=proyecto, km_granulares=32, peaje_granulares_aplica=True,
        peaje_granulares_valor=12400))
    cid = svc.construir_corrida(a, "lic.xlsx", _item(), D, False, carpeta_id=proyecto)
    svc.confirmar_item(a, cid, 0, "4390", D)
    return a, cid


_PEAJE = "peaje del proyecto no aplicado"


def test_la_foto_conserva_la_alerta_de_peaje(alm_peaje):
    alm, cid = alm_peaje
    assert any(_PEAJE in x for x in svc.vista_corrida(alm, cid)["items"][0]["alertas_costeo"])
    out = svc.generar_cuadro(alm, cid)
    assert any(_PEAJE in x for x in svc.vista_corrida(alm, cid)["items"][0]["alertas_costeo"])
    assert _PEAJE in _texto_alertas(out)


def test_una_foto_vieja_sin_los_campos_abre_igual(alm_np):
    alm, lid = alm_np
    cid = _corrida_np(alm, lid)
    row = alm.corridas.get_items(cid)[0]
    ens = svc._assembled_desde_snapshot(row, {"composicion": [], "costo_unitario": 10.0})
    assert ens.peaje_sin_categoria is False
    assert ens.costeo_en_subapus == () and ens.peaje_en_subapus == ()


def test_chat_de_consulta_cuenta_lo_de_adentro_del_subapu(tmp_path):
    from apu_tool.servicio.consulta import resolver
    a = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                corridas_path=tmp_path / "c.db")
    a.init_schema()
    a.apus.insert_apus([Apu("A", "MURO", "M3", D), Apu("B", "CONCRETO", "M3", D)])
    a.apus.insert_components([
        ApuComponent("A", D, "B", "CONCRETO", "M3", 1.0, 999.0, tipo="apu", ref_shift=D),
        # huérfano en Principal: cae al histórico (700 > 0) pero alerta
        ApuComponent("B", D, "0000", "INSUMO INEXISTENTE", "UN", 1.0, 700.0)])
    assert "revisar: 1 de 2 componentes" in resolver(a, "{{costo:apu:A|DIURNO}}")


def test_dos_filas_con_el_mismo_subapu_alertan_las_dos(alm_np):
    """El motor es COMPARTIDO entre filas y memoiza el sub-APU: la segunda fila lo
    encuentra en el caché y tiene que alertar igual que la primera."""
    alm, lid = alm_np
    items = _item() + [LicitacionItem(item="2", descripcion="MURO 2", unidad="M3",
                                      cantidad=1, precio_contractual=100000.0, shift=D)]
    cid = svc.construir_corrida(alm, "lic.xlsx", items, D, False, lista_precios_id=lid)
    svc.confirmar_item(alm, cid, 0, "A", D)
    svc.confirmar_item(alm, cid, 1, "A", D)
    for it in svc.vista_corrida(alm, cid)["items"]:
        assert _LINEA_NP in it["alertas_costeo"], it["alertas_costeo"]


def test_peaje_dentro_de_un_subapu_sobrevive_a_la_foto(tmp_path):
    a = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                corridas_path=tmp_path / "c.db")
    a.init_schema()
    a.precios.insert_insumos([
        Insumo("7462", "TRANSPORTE DE PETREOS", "M3-KM", "TRANSPORTES", 1000.0,
               "COSTO INTERNO"),
        Insumo("INT3", "PEAJE", "GLB", "", 8000.0, "COSTO INTERNO")])
    a.apus.insert_apus([Apu("P", "RELLENO", "M3", D), Apu("S", "ACARREO", "M3", D)])
    a.apus.insert_components([
        ApuComponent("P", D, "S", "ACARREO", "M3", 1.0, 999.0, tipo="apu", ref_shift=D),
        ApuComponent("S", D, "7462", "TRANSPORTE DE PETREOS", "M3-KM", 20.0, 1000.0),
        ApuComponent("S", D, "INT3", "PEAJE", "GLB", 1.0, 8000.0)])
    proyecto = a.carpetas.crear("Metro")
    a.carpetas.set_parametros(ParametrosProyecto(
        carpeta_id=proyecto, km_granulares=32, peaje_granulares_aplica=True,
        peaje_granulares_valor=12400))
    cid = svc.construir_corrida(a, "lic.xlsx", _item(), D, False, carpeta_id=proyecto)
    svc.confirmar_item(a, cid, 0, "P", D)
    linea = "peaje del proyecto no aplicado (en el sub-APU S)"
    assert linea in svc.vista_corrida(a, cid)["items"][0]["alertas_costeo"]
    out = svc.generar_cuadro(a, cid)
    assert linea in svc.vista_corrida(a, cid)["items"][0]["alertas_costeo"]
    assert linea in _texto_alertas(out)