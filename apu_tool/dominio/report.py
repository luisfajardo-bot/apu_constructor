"""
Generación del cuadro resumen (salida en Excel).

Contiene tres hojas:
  - RESUMEN   : una fila por ítem con contractual vs costo y margen, + totales.
  - DESGLOSE  : la composición costeada de cada APU (insumos, rendimiento, precio).
  - ALERTAS   : ítems que requieren revisión o armado manual.

El cuadro de resumen es el entregable principal pedido por el usuario.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from apu_tool.dominio.alertas import (alertas_costeo, filas_alertadas, motivo_alerta,
                                      texto_aiu_incluido)
from apu_tool.nucleo.models import AssembledApu, MatchStatus

_MONEY = '#,##0'
_PCT = '0.0%'
_REND = '#,##0.0000'

_HEADER_FILL = PatternFill("solid", fgColor="1F4E78")
_HEADER_FONT = Font(bold=True, color="FFFFFF")
_TOTAL_FILL = PatternFill("solid", fgColor="DDEBF7")
_BAD_FILL = PatternFill("solid", fgColor="FCE4E4")     # margen negativo
_WARN_FILL = PatternFill("solid", fgColor="FFF2CC")    # revisar
_ALERT_FILL = PatternFill("solid", fgColor="F8CBAD")   # naranja: alerta de costeo ($0 / cruce dudoso)
_THIN = Side(style="thin", color="BFBFBF")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

_STATUS_LABEL = {
    MatchStatus.AUTO: "Automático",
    MatchStatus.REVIEW: "Revisar",
    MatchStatus.NEW: "Manual",
    MatchStatus.CONFIRMED: "Confirmado",
    MatchStatus.REJECTED: "Rechazado",
}


def _style_header(ws, row: int, ncols: int) -> None:
    for col in range(1, ncols + 1):
        cell = ws.cell(row=row, column=col)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center",
                                   wrap_text=True)
        cell.border = _BORDER


def _autosize(ws, widths: dict[int, int]) -> None:
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w


def es_contractual_con_aiu(apus: list[AssembledApu]) -> bool:
    """Corrida IDU vieja (`idu-f1/1`): hay básico (> 0) y es distinto del contractual,
    que en esa corrida LLEVA AIU. Se decide por datos: el cuadro no recibe `origen_json`."""
    return any(a.item.precio_contractual_sin_aiu > 0
               and a.item.precio_contractual_sin_aiu != a.item.precio_contractual
               for a in apus)


def rotulo_base_contractual(apus: list[AssembledApu]) -> str | None:
    """Texto de la fila «Precio contractual» de la INFO. None si la base no se conoce
    (corrida plana: ningún ítem trae básico > 0). ÚNICA fuente de los textos. Si hay
    filas que ya traen AIU (Rutinario del INVÍAS), lo dice."""
    if not any(a.item.precio_contractual_sin_aiu > 0 for a in apus):
        return None
    base = ("Valor unitario CON AIU (corrida anterior al cambio)"
            if es_contractual_con_aiu(apus) else "Valor unitario BÁSICO (sin AIU)")
    return base + nota_aiu_incluido(apus)


def hay_columna_sin_aiu(apus: list[AssembledApu]) -> bool:
    """¿Va la columna aparte «sin AIU»? ÚNICA regla, la usan las tres hojas.

    Sí si NINGÚN ítem trae básico > 0 (corrida plana o vieja sin básico, o sin ítems:
    el cuadro de siempre) o si es una corrida IDU vieja (`es_contractual_con_aiu`).
    No en una corrida IDU nueva (`idu-f1/2`): el contractual YA es el básico y la columna
    repetiría la principal. Una línea agregada a mano (básico 0) no la hace reaparecer.
    """
    return (not any(a.item.precio_contractual_sin_aiu > 0 for a in apus)
        or es_contractual_con_aiu(apus))


def filas_con_aiu_incluido(apus: list[AssembledApu]) -> list[AssembledApu]:
    """Filas cuyo contractual YA trae AIU (`aiu_incluido_pct > 0`: el Rutinario del
    INVÍAS). ÚNICA regla del AIU mezclado. No reabre la columna aparte
    (`hay_columna_sin_aiu` sigue igual): la excepción se rotula."""
    return [a for a in apus if a.item.aiu_incluido_pct > 0]


def nota_aiu_incluido(apus: list[AssembledApu]) -> str:
    """« — incluye N fila(s) con AIU, ver ALERTAS», o vacío si no hay ninguna."""
    n = len(filas_con_aiu_incluido(apus))
    return f" — incluye {n} fila(s) con AIU, ver ALERTAS" if n else ""


def rotulo_contractual(n_con_aiu: int, sin_aiu: bool = False) -> str:
    """Rótulo del contractual en pantalla. ÚNICA fuente: la previa y la vista de la corrida
    dicen lo mismo. `sin_aiu` es el rótulo de la previa cuando ninguna fila trae AIU."""
    if n_con_aiu:
        return f"Contractual (incluye {n_con_aiu} fila(s) con AIU)"
    return "Contractual (sin AIU)" if sin_aiu else "Contractual"


def rotulo_con_aiu(pct: float) -> str:
    """« (con AIU 10 %)» para el nombre de un capítulo con filas con AIU; vacío si no."""
    return f" ({texto_aiu_incluido(pct)})" if pct > 0 else ""


def _sin_columna_aparte(ws, columnas: tuple[int, ...], anchos: list[int],
                        rotulos: tuple[str, ...], nota: str = "") -> None:
    """Corrida IDU/INVÍAS nueva: quita las columnas «sin AIU» (1-based) ya escritas y
    le agrega «(sin AIU)» —y la `nota` del AIU mezclado, si la hay— al rótulo del
    contractual que queda.

    `delete_cols` corre los valores Y los estilos de las celdas, así que los formatos
    y rellenos que se pusieron por índice siguen en su lugar. Los anchos no se corren
    solos: `anchos` (uno por columna, en orden) se edita en el lugar.
    """
    for col in sorted(columnas, reverse=True):
        ws.delete_cols(col)
        del anchos[col - 1]
    for celda in ws[1]:
        if celda.value in rotulos:
            celda.value = f"{celda.value} (sin AIU){nota}"


def _build_resumen(ws, apus: list[AssembledApu]) -> None:
    headers = ["Ítem", "Descripción", "Und", "Cantidad",
               "P. Contractual", "P. Contractual sin AIU",
               "Costo Unit.", "Margen Unit.", "Margen %",
               "Total Contractual", "Total Contractual sin AIU",
               "Total Costo", "Margen Total",
               "Estado", "Confianza", "APU base"]
    ws.append(headers)
    _style_header(ws, 1, len(headers))
    ws.freeze_panes = "A2"

    for a in apus:
        ws.append([
            a.item.item, a.item.descripcion, a.unidad, a.item.cantidad,
            a.item.precio_contractual, a.item.precio_contractual_sin_aiu,
            a.costo_unitario, a.margen_unitario, a.margen_pct,
            a.contractual_total, a.contractual_total_sin_aiu,
            a.costo_total, a.margen_total,
            _STATUS_LABEL.get(a.status, a.status), round(a.confianza, 2),
            a.apu_codigo or "",
        ])
        r = ws.max_row
        ws.cell(row=r, column=4).number_format = _REND
        for col in (5, 6, 7, 8, 10, 11, 12, 13):
            ws.cell(row=r, column=col).number_format = _MONEY
        ws.cell(row=r, column=9).number_format = _PCT
        # Resaltado por prioridad: alerta de costeo > margen negativo > revisar.
        if alertas_costeo(a):
            fill = _ALERT_FILL
        elif a.margen_total < 0:
            fill = _BAD_FILL
        elif a.status in (MatchStatus.REVIEW, MatchStatus.NEW):
            fill = _WARN_FILL
        else:
            fill = None
        if fill is not None:
            for col in range(1, len(headers) + 1):
                ws.cell(row=r, column=col).fill = fill
        for col in range(1, len(headers) + 1):
            ws.cell(row=r, column=col).border = _BORDER

    # Fila de totales.
    total_contractual = sum(a.contractual_total for a in apus)
    total_sin_aiu = sum(a.contractual_total_sin_aiu for a in apus)
    total_costo = sum(a.costo_total for a in apus)
    total_margen = total_contractual - total_costo
    ws.append([])
    ws.append(["", "TOTALES", "", "", "", "", "", "", "",
               total_contractual, total_sin_aiu, total_costo, total_margen, "", "", ""])
    r = ws.max_row
    for col in (10, 11, 12, 13):
        c = ws.cell(row=r, column=col)
        c.number_format = _MONEY
        c.font = Font(bold=True)
    for col in range(1, len(headers) + 1):
        ws.cell(row=r, column=col).fill = _TOTAL_FILL
    ws.cell(row=r, column=2).font = Font(bold=True)

    # Margen % global.
    ws.append(["", "MARGEN % GLOBAL", "", "", "", "", "", "", "",
               "", "", "", (total_margen / total_contractual) if total_contractual else 0])
    ws.cell(row=ws.max_row, column=13).number_format = _PCT
    ws.cell(row=ws.max_row, column=2).font = Font(bold=True)

    anchos = [8, 50, 6, 12, 16, 20, 14, 14, 10, 18, 20, 16, 16, 12, 10, 10]
    if not hay_columna_sin_aiu(apus):
        _sin_columna_aparte(ws, (6, 11), anchos, ("P. Contractual", "Total Contractual"),
                            nota_aiu_incluido(apus))
    _autosize(ws, dict(enumerate(anchos, start=1)))


def _build_desglose(ws, apus: list[AssembledApu]) -> None:
    headers = ["Ítem", "APU", "Actividad", "Insumo Cód", "Insumo",
               "Und", "Rendimiento", "Precio Unit.", "Fuente precio", "Costo", "Cruce"]
    ws.append(headers)
    _style_header(ws, 1, len(headers))
    ws.freeze_panes = "A2"
    for a in apus:
        if not a.componentes:
            # Sin APU y costeada a mano, `apu_nombre` es "(sin base — armar manual)":
            # contradiría a la celda de al lado. El nombre real es la actividad.
            nombre = (a.item.descripcion if a.costo_a_mano and not a.apu_codigo
                      else a.apu_nombre)
            nota = ("(costo puesto a mano)" if a.costo_a_mano
                    else "(sin composición — armar manual)")
            ws.append([a.item.item, a.apu_codigo or "", nombre,
                       "", nota, "", "", "", "", "", ""])
            continue
        for c in a.componentes:
            ws.append([a.item.item, a.apu_codigo or "", a.apu_nombre,
                       c.insumo_codigo, c.insumo_nombre, c.unidad,
                       c.rendimiento, c.precio_unitario, c.fuente_precio, c.costo,
                       c.calidad_cruce])
            r = ws.max_row
            ws.cell(row=r, column=7).number_format = _REND
            ws.cell(row=r, column=8).number_format = _MONEY
            ws.cell(row=r, column=10).number_format = _MONEY
    _autosize(ws, {1: 8, 2: 8, 3: 40, 4: 10, 5: 40, 6: 8, 7: 14, 8: 14,
                   9: 18, 10: 14, 11: 12})


def _build_alertas(ws, apus: list[AssembledApu]) -> None:
    headers = ["Ítem", "Descripción", "Estado", "Confianza",
               "APU propuesto", "Justificación / motivo"]
    ws.append(headers)
    _style_header(ws, 1, len(headers))
    ws.freeze_panes = "A2"
    flagged = filas_alertadas(apus)
    for a, ac in flagged:
        motivo = motivo_alerta(a, ac)
        ws.append([a.item.item, a.item.descripcion,
                   _STATUS_LABEL.get(a.status, a.status), round(a.confianza, 2),
                   a.apu_codigo or "", motivo])
        ws.cell(row=ws.max_row, column=4).number_format = '0.00'
    if not flagged:
        ws.append(["", "Sin alertas: todos los ítems se armaron con coincidencia clara.",
                   "", "", "", ""])
    _autosize(ws, {1: 8, 2: 45, 3: 12, 4: 10, 5: 14, 6: 60})


def _build_desviaciones(ws, parametros, ajustes) -> None:
    """Con qué distancias, peaje y ajustes se costeó este cuadro. Sin esta hoja,
    dos cuadros del mismo APU con distancias distintas son indistinguibles."""
    ws.append(["PARÁMETRO", "VALOR"])
    _style_header(ws, 1, 2)
    if parametros is not None:
        ws.append(["Botadero (km)", parametros.km_botadero])
        ws.append(["Mezclas asfálticas (km)", parametros.km_mezclas])
        ws.append(["Granulares y pétreos (km)", parametros.km_granulares])
        # Una fila de peaje por categoría: el botadero, las mezclas y los
        # granulares pasan por casetas distintas y cada una puede pagar o no.
        for cat, etiqueta in (("botadero", "Botadero"),
                              ("mezclas", "Mezclas asfálticas"),
                              ("granulares", "Granulares y pétreos")):
            aplica = parametros.peaje_aplica(cat)
            ws.append([f"¿Hay peaje? — {etiqueta}",
                       "sí" if aplica else "no" if aplica is False else "sin definir"])
            ws.append([f"Valor del peaje — {etiqueta}", parametros.peaje_valor(cat)])
            ws.cell(row=ws.max_row, column=2).number_format = _MONEY
    if ajustes:
        ws.append([])
        fila = ws.max_row + 1
        ws.append(["APU", "TURNO", "ACCIÓN", "INSUMO", "NOMBRE", "REND.", "NOTA"])
        _style_header(ws, fila, 7)
        for a in ajustes:
            ws.append([a.apu_codigo, a.shift, a.accion, a.insumo_codigo,
                       a.insumo_nombre or a.insumo_nuevo_nombre, a.rendimiento, a.nota])
            ws.cell(row=ws.max_row, column=6).number_format = _REND
    _autosize(ws, {1: 26, 2: 18, 3: 14, 4: 12, 5: 40, 6: 10, 7: 40})


def write_report(apus: list[AssembledApu], path: Path | str,
                 lista_nombre: str = "Principal",
                 parametros=None, ajustes=()) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    _build_resumen(wb.active, apus)
    wb.active.title = "RESUMEN"
    _build_desglose(wb.create_sheet("DESGLOSE"), apus)
    _build_alertas(wb.create_sheet("ALERTAS"), apus)
    # Solo si el proyecto realmente se desvía de la biblioteca.
    if (parametros is not None and not parametros.vacio) or ajustes:
        _build_desviaciones(wb.create_sheet("DESVIACIONES DEL PROYECTO"),
                            parametros, list(ajustes))
    # Solo si la corrida trae capítulos (ruta IDU). Una corrida plana produce el mismo
    # cuadro de siempre, hoja por hoja: no se le agrega una pestaña vacía.
    # El import va ADENTRO a propósito: `report_categorizado` importa los estilos de
    # este módulo, así que a nivel de módulo sería un ciclo.
    from apu_tool.dominio.report_categorizado import (
        HOJA_CAPITULOS, escribir_hoja_capitulos, hay_capitulos)
    if hay_capitulos(apus):
        escribir_hoja_capitulos(wb.create_sheet(HOJA_CAPITULOS), apus)
    # Metadatos.
    meta = wb.create_sheet("INFO")
    meta.append(["Generado", date.today().isoformat()])
    meta.append(["Ítems", len(apus)])
    # Qué tarifa costeó este cuadro. Sin esta fila, un cuadro de No Previstos y uno
    # contractual son indistinguibles en el archivo.
    meta.append(["Lista de precios", lista_nombre])
    if (base := rotulo_base_contractual(apus)):
        meta.append(["Precio contractual", base])
    meta.append(["Nota", "Los precios de costo NO fueron vistos por la IA. "
                         "La IA solo decidió la estructura de los APUs."])
    wb.save(path)
    return path
