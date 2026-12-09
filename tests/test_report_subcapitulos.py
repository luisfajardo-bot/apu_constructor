"""Cuadro con subcapítulos: hoja de capítulos sangrada y DETALLE con subtotales."""
from dataclasses import replace

import openpyxl

from apu_tool.dominio.report_categorizado import HOJA_CAPITULOS, write_report_categorizado
from apu_tool.nucleo.models import (AssembledApu, CostedComponent, LicitacionItem,
                                    MatchStatus)


def _item(item, contractual, sin_aiu, cap=("2", "MANTENIMIENTO PERIÓDICO")):
    return LicitacionItem(
        item=item, descripcion=f"ACTIVIDAD {item}", unidad="M3", cantidad=10.0,
        precio_contractual=contractual, precio_contractual_sin_aiu=sin_aiu,
        shift="DIURNO", categoria=cap[1],
        capitulo_codigo=cap[0], capitulo_nombre=cap[1], item_pago_original=item)


def _ens(item, costo, con_apu=True):
    comps = ([CostedComponent(insumo_codigo="I1", insumo_nombre="CEMENTO", unidad="KG",
                              rendimiento=1.0, precio_unitario=costo,
                              fuente_precio="COSTO INTERNO", costo=costo)]
             if con_apu and costo > 0 else [])
    return AssembledApu(item=item, apu_codigo="A1" if con_apu else None,
                        apu_nombre="APU", unidad=item.unidad, shift="DIURNO",
                        componentes=comps, costo_unitario=costo,
                        status=MatchStatus.AUTO, confianza=1.0)


RUTINARIO = _ens(_item("1", 224888333.0, 224888333.0,
                       cap=("1", "MANTENIMIENTO RUTINARIO")), 224888333.0, con_apu=False)
PER = ("2", "MANTENIMIENTO PERIÓDICO")
SEN = ("3", "SEÑALIZACIÓN Y SEGURIDAD VIAL")
A = _ens(_item("2", 9078.0, 9078.0, cap=PER), 7000.0)
B = _ens(replace(_item("3", 163335.0, 163335.0, cap=PER), subcapitulo_codigo="2.1",
                 subcapitulo_nombre="BASES, SUBBASES Y AFIRMADOS"), 150000.0)
C = _ens(_item("4", 2352.0, 2352.0, cap=SEN), 2000.0)


def _escribir(tmp_path):
    out = tmp_path / "k.xlsx"
    write_report_categorizado([RUTINARIO, A, B, C], out)
    return openpyxl.load_workbook(out)


def test_la_hoja_de_capitulos_sangra_los_subcapitulos(tmp_path):
    ws = _escribir(tmp_path)[HOJA_CAPITULOS]
    filas = list(ws.iter_rows(min_row=2, values_only=True))
    # openpyxl lee la celda escrita con "" como None.
    assert [(f[0] or "", f[1]) for f in filas] == [
        ("1", "MANTENIMIENTO RUTINARIO"),
        ("2", "MANTENIMIENTO PERIÓDICO"),
        ("", "(sin subcapítulo)"),
        ("2.1", "BASES, SUBBASES Y AFIRMADOS"),
        ("3", "SEÑALIZACIÓN Y SEGURIDAD VIAL"),
        ("", "GRAN TOTAL")]
    assert ws.cell(row=4, column=2).alignment.indent == 2
    assert ws.cell(row=5, column=2).alignment.indent == 2
    assert filas[-1][2] == 4                  # el GRAN TOTAL no cuenta dos veces


def test_el_detalle_agrupa_por_subcapitulo_con_subtotales(tmp_path):
    ws = _escribir(tmp_path)["DETALLE"]
    col_a = [f[0] for f in ws.iter_rows(min_row=2, values_only=True)]
    col_b = [f[1] for f in ws.iter_rows(min_row=2, values_only=True)]
    assert "MANTENIMIENTO RUTINARIO" in col_a
    i = col_b.index("(sin subcapítulo)")
    assert col_b[i:i + 7] == [
        "(sin subcapítulo)", "ACTIVIDAD 2", "Subtotal (sin subcapítulo)",
        "BASES, SUBBASES Y AFIRMADOS", "ACTIVIDAD 3",
        "Subtotal BASES, SUBBASES Y AFIRMADOS", "Subtotal MANTENIMIENTO PERIÓDICO"]
    # Un capítulo sin subtítulos queda como siempre: actividad y su subtotal.
    j = col_b.index("ACTIVIDAD 4")
    assert col_b[j + 1] == "Subtotal SEÑALIZACIÓN Y SEGURIDAD VIAL"
