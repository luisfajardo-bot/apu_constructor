"""Hoja de APU del INVÍAS: datos, las cuatro secciones, costo directo crudo y AIU."""
import openpyxl

from apu_tool.dominio.presupuesto_invias import leer_hoja_apu
from tests.fixtures_invias import COSTOS, escribir_hoja_apu


def _filas(tmp_path, **kw):
    wb = openpyxl.Workbook()
    escribir_hoja_apu(wb.active, "232.1.1", "MEZCLA DENSA EN CALIENTE MDC-19", "M3",
                      COSTOS["232.1.1"], **kw)
    p = tmp_path / "apu.xlsx"
    wb.save(p)
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    try:
        return [[(c.value, getattr(c, "number_format", "") or "") for c in f]
                for f in wb.active.iter_rows()]
    finally:
        wb.close()


def test_lee_los_datos_el_costo_directo_crudo_y_el_aiu(tmp_path):
    ref = leer_hoja_apu(_filas(tmp_path))
    assert ref["item"] == "232.1.1"
    assert ref["descripcion"] == "MEZCLA DENSA EN CALIENTE MDC-19"
    assert ref["unidad"] == "M3"
    assert ref["grupo_ajuste"] == "GRUPO 3"
    assert ref["costo_directo"] == 9077.992297958439      # crudo: el redondeo es de quien lo usa
    assert ref["aiu"] == {"a": 0.2, "i": 0.05, "u": 0.05}
    assert ref["precio_unitario"] == 11801


def test_el_aiu_sale_de_la_hoja_no_de_una_constante(tmp_path):
    assert leer_hoja_apu(_filas(tmp_path, aiu=(0.25, 0.05, 0.05)))["aiu"] == {
        "a": 0.25, "i": 0.05, "u": 0.05}


def test_lee_las_cuatro_secciones_y_salta_el_relleno(tmp_path):
    comps = leer_hoja_apu(_filas(tmp_path))["componentes_ref"]
    assert [c["grupo"] for c in comps] == ["equipo", "equipo", "material",
                                           "transporte", "mano_obra"]
    assert comps[0] == {"grupo": "equipo", "descripcion": "VIBROCOMPACTADOR",
                        "codigo_insumo": "", "tarifa_hora": 120000.0,
                        "rendimiento": 0.01, "valor": 1200.0, "es_porcentaje_mo": False}
    assert comps[1]["descripcion"] == "HERRAMIENTA MENOR (%MO)"
    assert comps[1]["es_porcentaje_mo"] is True
    assert comps[2] == {"grupo": "material", "descripcion": "MATERIAL DE SUBBASE",
                        "codigo_insumo": "", "unidad": "M3", "cantidad": 1.2,
                        "precio": 50000.0, "valor": 60000.0}
    assert comps[3] == {"grupo": "transporte", "descripcion": "TRANSPORTE DE MATERIAL",
                        "codigo_insumo": "", "unidad": "M3-KM", "cantidad": 1.2,
                        "distancia": 20.0, "tarifa": 1000.0, "valor": 24000.0}
    assert comps[4] == {"grupo": "mano_obra", "descripcion": "CUADRILLA TIPO I",
                        "codigo_insumo": "", "trabajadores": 3.0, "jornal": 60000.0,
                        "prestaciones": 1.0, "jornal_total": 360000.0,
                        "rendimiento": 0.05, "valor": 18000.0}


def test_una_hoja_sin_total_costo_directo_no_es_un_apu():
    assert leer_hoja_apu([[(None, ""), ("PRESUPUESTO OFICIAL", "")]]) is None
