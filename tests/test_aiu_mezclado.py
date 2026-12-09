"""AIU mezclado (el Rutinario del INVÍAS): una sola regla por datos, visible en el
cuadro, en ALERTAS, en la vista y en el chat de consulta."""
import openpyxl

from apu_tool.dominio.alertas import alertas_costeo
from apu_tool.dominio.report import (filas_con_aiu_incluido, hay_columna_sin_aiu,
                                     rotulo_base_contractual, write_report)
from apu_tool.dominio.report_categorizado import write_report_categorizado
from apu_tool.nucleo.models import (AssembledApu, CostedComponent, LicitacionItem,
                                    MatchStatus)
from apu_tool.servicio import consulta

NOTA = " — incluye 1 fila(s) con AIU, ver ALERTAS"


def _item(item, contractual, sin_aiu, aiu=0.0, cap=("2", "MANTENIMIENTO PERIÓDICO")):
    return LicitacionItem(
        item=item, descripcion=f"ACTIVIDAD {item}", unidad="M3", cantidad=10.0,
        precio_contractual=contractual, precio_contractual_sin_aiu=sin_aiu,
        aiu_incluido_pct=aiu, shift="DIURNO", categoria=cap[1],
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


RUT_ITEM = _item("1", 247377166.0, 0.0, aiu=0.1, cap=("1", "MANTENIMIENTO RUTINARIO"))
RUTINARIO = _ens(RUT_ITEM, 247377166.0, con_apu=False)     # costo igualado a mano
OBRA = _ens(_item("2", 9078.0, 9078.0), 7000.0)


def _info(path) -> dict:
    return {f[0]: f[1] for f in openpyxl.load_workbook(path)["INFO"].iter_rows(
        values_only=True)}


def _encabezado(path, hoja) -> list:
    return [c for c in next(openpyxl.load_workbook(path)[hoja].iter_rows(
        values_only=True)) if c is not None]


def test_la_alerta_marca_el_aiu_incluido():
    assert alertas_costeo(RUTINARIO) == ["costo puesto a mano",
                                         "contractual con AIU 10 %"]


def test_la_alerta_del_aiu_no_esconde_el_cero():
    assert alertas_costeo(_ens(RUT_ITEM, 0.0, con_apu=False)) == [
        "APU en $0 (sin composición o sin costo)", "contractual con AIU 10 %"]


def test_una_sola_regla_y_la_columna_sin_aiu_no_reaparece():
    assert filas_con_aiu_incluido([RUTINARIO, OBRA]) == [RUTINARIO]
    assert hay_columna_sin_aiu([RUTINARIO, OBRA]) is False
    assert rotulo_base_contractual([OBRA]) == "Valor unitario BÁSICO (sin AIU)"
    assert rotulo_base_contractual([RUTINARIO, OBRA]) == (
        "Valor unitario BÁSICO (sin AIU)" + NOTA)


def test_el_cuadro_rotula_info_resumen_y_alertas(tmp_path):
    out = tmp_path / "c.xlsx"
    write_report([RUTINARIO, OBRA], out)
    assert _info(out)["Precio contractual"] == "Valor unitario BÁSICO (sin AIU)" + NOTA
    enc = _encabezado(out, "RESUMEN")
    assert "P. Contractual (sin AIU)" + NOTA in enc
    assert "Total Contractual (sin AIU)" + NOTA in enc
    alertas = list(openpyxl.load_workbook(out)["ALERTAS"].iter_rows(values_only=True))
    assert any(f[0] == "1" and "contractual con AIU 10 %" in str(f[-1]) for f in alertas)


def test_el_categorizado_rotula_info_capitulos_y_detalle(tmp_path):
    out = tmp_path / "k.xlsx"
    write_report_categorizado([RUTINARIO, OBRA], out)
    assert _info(out)["Precio contractual"] == "Valor unitario BÁSICO (sin AIU)" + NOTA
    assert "Contractual (sin AIU)" + NOTA in _encabezado(out, "RESUMEN POR CAPÍTULO")
    assert "P. Contractual (sin AIU)" + NOTA in _encabezado(out, "DETALLE")


def test_nota_aiu_de_la_consulta_en_corrida_y_capitulo():
    v = {"origen": {"parser_version": "invias-po/1"}, "aiu_incluido": 1}
    assert consulta._nota_aiu(v, "contractual") == " (con AIU)"
    assert consulta._nota_aiu(v, "costo") == ""
    assert consulta._nota_aiu(v, "margen", {"con_aiu_pct": 0.1}) == " (con AIU)"
    assert consulta._nota_aiu(v, "margen", {"con_aiu_pct": 0.0}) == ""
    assert consulta._nota_aiu({"origen": {"parser_version": "idu-f1/2"}},
                              "contractual") == ""
    # La corrida vieja del IDU sigue igual, también en un capítulo.
    vieja = {"origen": {"parser_version": "idu-f1/1"}}
    assert consulta._nota_aiu(vieja, "diferencia", {"con_aiu_pct": 0.0}) == " (con AIU)"
