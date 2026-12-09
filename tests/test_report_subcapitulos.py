"""Cuadro con subcapítulos: hoja de capítulos sangrada y DETALLE con subtotales."""
from dataclasses import replace

import openpyxl

from apu_tool.dominio.report import rotulo_con_aiu
from apu_tool.dominio.report_categorizado import HOJA_CAPITULOS, write_report_categorizado
from tests.test_aiu_mezclado import RUTINARIO, _ens, _item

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
        ("1", "MANTENIMIENTO RUTINARIO (con AIU 10 %)"),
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
    assert "MANTENIMIENTO RUTINARIO (con AIU 10 %)" in col_a
    i = col_b.index("(sin subcapítulo)")
    assert col_b[i:i + 7] == [
        "(sin subcapítulo)", "ACTIVIDAD 2", "Subtotal (sin subcapítulo)",
        "BASES, SUBBASES Y AFIRMADOS", "ACTIVIDAD 3",
        "Subtotal BASES, SUBBASES Y AFIRMADOS", "Subtotal MANTENIMIENTO PERIÓDICO"]
    # Un capítulo sin subtítulos queda como siempre: actividad y su subtotal.
    j = col_b.index("ACTIVIDAD 4")
    assert col_b[j + 1] == "Subtotal SEÑALIZACIÓN Y SEGURIDAD VIAL"


def test_rotulo_con_aiu_fraccionario_sin_ruido_de_float():
    assert rotulo_con_aiu(0.075) == " (con AIU 7.5 %)"
    assert rotulo_con_aiu(0.0) == ""
