"""Vista sin dinero de un APU de referencia INVÍAS: cantidades por unidad de
actividad sacadas de columnas que no son dinero."""
import pytest

from apu_tool.dominio.presupuesto_invias import vista_sin_dinero
from apu_tool.dominio.privacy import assert_no_money


def ref(*comps) -> dict:
    return {"item": "320.1.1", "descripcion": "SUBBASE", "unidad": "m3",
            "costo_directo": 1.0, "componentes_ref": list(comps)}


MAT = {"grupo": "material", "descripcion": " Agua ", "codigo_insumo": "",
       "unidad": "m3", "cantidad": 0.05, "precio": 1000.0, "valor": 50.0}
EQ = {"grupo": "equipo", "descripcion": "Motoniveladora", "codigo_insumo": "",
      "tarifa_hora": 100000.0, "rendimiento": 0.03, "valor": 3000.0,
      "es_porcentaje_mo": False}
HM = {"grupo": "equipo", "descripcion": "HERRAMIENTA MENOR (%MO)", "codigo_insumo": "",
      "tarifa_hora": 5000.0, "rendimiento": 0.05, "valor": 250.0,
      "es_porcentaje_mo": True}
MO = {"grupo": "mano_obra", "descripcion": "Obrero", "codigo_insumo": "",
      "trabajadores": 4.0, "jornal": 247460.0, "prestaciones": 2.03,
      "jornal_total": 502343.8, "rendimiento": 200.0, "valor": 2511.72}
TR = {"grupo": "transporte", "descripcion": "Transporte de agregados",
      "codigo_insumo": "", "unidad": "m3-km", "cantidad": 1.3, "distancia": 20.0,
      "tarifa": 900.0, "valor": 23400.0}


def test_cantidades_por_seccion():
    v = vista_sin_dinero(ref(MAT, EQ, HM, MO, TR))
    assert v == [
        {"grupo": "material", "nombre": "Agua", "unidad": "m3", "cantidad": 0.05},
        {"grupo": "equipo", "nombre": "Motoniveladora", "unidad": "HR",
         "cantidad": 0.03},
        {"grupo": "equipo", "nombre": "HERRAMIENTA MENOR (%MO)", "unidad": "%MO",
         "cantidad": 0.05},
        # jornal de cuadrilla: 4 obreros / 200 unidades por día = jornales de UNA persona
        {"grupo": "mano_obra", "nombre": "Obrero", "unidad": "JR", "cantidad": 0.02},
        {"grupo": "transporte", "nombre": "Transporte de agregados",
         "unidad": "m3-km", "cantidad": pytest.approx(26.0)},
    ]


def test_fila_en_cero_no_sale_y_sin_rendimiento_queda_sin_cantidad():
    cero = {**HM, "tarifa_hora": 0.0, "valor": 0.0}
    sin_rend = {**MO, "rendimiento": 0.0, "valor": 10.0}
    v = vista_sin_dinero(ref(cero, sin_rend))
    assert v == [{"grupo": "mano_obra", "nombre": "Obrero", "unidad": "JR",
                  "cantidad": None}]


def test_no_lleva_dinero():
    assert_no_money(vista_sin_dinero(ref(MAT, EQ, HM, MO, TR)))
