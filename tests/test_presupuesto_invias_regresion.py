"""Regresión del lector INVÍAS contra los dos pliegos reales.

Los archivos NO se versionan: cada caso se salta si su variable de entorno no apunta
al archivo (mismo riesgo residual que la regresión del IDU). Cifras medidas el
2026-12-07 (tabla en docs/superpowers/plans/2026-12-07-invias-fase-a.md). El contractual
se volvió a medir el 2026-12-09, cuando el Rutinario pasó a entrar sin AIU (valor ÷ 1,10):
baja exactamente (rutinario − round(rutinario ÷ 1,10)) × 41.
"""
import os
from pathlib import Path

import pytest

from apu_tool.dominio.presupuesto_invias import leer_licitacion_invias

ESPERADO = {
    "062": {
        "basicos": [10142463806, 13499637915, 78414437279, 6749566679, 2249705056,
                    4499177480, 6049242756, 1017413800],
        "subtotal_obras": 112479180965, "valor_total": 138000000000,
        "contractual": 95742850488, "rutinario": 247377166,
        "rutinario_sin_aiu": 224888333,
        "clave": "LP-DEO-SGI-062-2026",
        "region": "PRESUPUESTO OBRA CORREDOR TUNJA - PÁEZ (0074)",
    },
    "064": {
        "basicos": [7695078727, 14794665489, 86590986569, 7398368248, 2466435269,
                    4931799235, 6080711113, 1031975178],
        "subtotal_obras": 123294941101, "valor_total": 147200000000,
        "contractual": 101837422936, "rutinario": 187684847,
        "rutinario_sin_aiu": 170622588,
        "clave": "LP-DEO-SGI-064-2026",
        "region": "PRESUPUESTO OBRA CORREDOR MANIZALES - MARIQUITA (0075)",
    },
}


@pytest.fixture(scope="module", params=sorted(ESPERADO))
def caso(request):
    ruta = os.environ.get(f"APU_INVIAS_{request.param}_XLSX", "")
    if not ruta or not Path(ruta).exists():
        pytest.skip(f"define APU_INVIAS_{request.param}_XLSX con la ruta del pliego real")
    return leer_licitacion_invias(ruta), ESPERADO[request.param]


def test_sin_errores_y_con_la_hoja_po(caso):
    lec, _ = caso
    assert lec.errores == []
    assert (lec.hoja, lec.fila_encabezado) == ("PO", 19)


def test_66_actividades_en_8_capitulos(caso):
    lec, _ = caso
    assert len(lec.items) == 66
    assert len(lec.capitulos) == 8


def test_las_8_lineas_basicas_cuadran(caso):
    lec, esp = caso
    con = lec.conciliacion
    assert [c["basico"] for c in con["capitulos"]] == esp["basicos"]
    assert [c["suma_po"] for c in con["capitulos"]] == esp["basicos"]
    assert con["subtotales_ok"] is True


def test_subtotal_de_obras_y_valor_total(caso):
    lec, esp = caso
    con = lec.conciliacion
    assert con["subtotal_obras"] == esp["subtotal_obras"]
    assert len(con["cierre"]) == 10
    assert con["cierre"][-1]["rotulo"].startswith("VALOR TOTAL")
    assert con["cierre"][-1]["valor"] == esp["valor_total"]


def test_el_contractual_total_de_la_corrida(caso):
    lec, esp = caso
    assert lec.conciliacion["contractual"] == esp["contractual"]


def test_solo_el_rutinario_entra_con_su_aiu_descontado(caso):
    lec, esp = caso
    assert [(a.tipo, a.fila) for a in lec.advertencias] == [("aiu_descontado", 20)]
    sin_hoja = [i for i in lec.items if not i.item_pago_original]
    assert [(i.precio_contractual, i.cantidad) for i in sin_hoja] == [
        (esp["rutinario_sin_aiu"], 41)]
    assert esp["rutinario_sin_aiu"] == round(esp["rutinario"] / 1.10)


def test_fuente_y_referencias(caso):
    lec, esp = caso
    assert lec.fuente_referencia["clave"] == esp["clave"]
    assert lec.fuente_referencia["region"] == esp["region"]
    assert len({r["item"] for r in lec.referencias}) == 54


def test_subcapitulos_del_capitulo_2(caso):
    lec, _ = caso
    subs = list(dict.fromkeys(i.subcapitulo_nombre for i in lec.items
                              if i.capitulo_codigo == "2" and i.subcapitulo_nombre))
    assert subs == ["EXCAVACIONES Y PRELIMINARES", "BASES, SUBBASES Y AFIRMADOS",
                    "PAVIMENTOS ASFALTICOS", "PAVIMENTOS HIDRAULICOS"]
