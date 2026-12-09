"""Lector de la licitación del INVÍAS: la hoja PO (presupuesto oficial con precios) y
las hojas de APU del mismo libro.

Determinístico, sin IA, y NUNCA levanta: los problemas viajan en `errores` (strings con
prefijo de tipo) y `advertencias`, igual que el lector del IDU (`presupuesto.py`), con
el que comparte el tipo de retorno y los helpers de celda.

Medido sobre LP-DEO-SGI-062-2026 y LP-DEO-SGI-064-2026 (66 actividades, 8 capítulos y
54 hojas de APU cada uno):
- El precio está en la hoja `PO`. La hoja del formulario es la del oferente: la misma
  estructura, sin precios.
- El encabezado se REPITE en cada capítulo: es la estructura, no un error.
- El valor unitario de la PO trae AIU (30 %). El contractual es el TOTAL COSTO DIRECTO
  de la hoja de APU del ítem, redondeado al peso; el valor con AIU solo verifica.
- El Rutinario no tiene hoja de APU: su encabezado dice «INCLUYE AIU 10%» y entra con
  ese valor, marcado en `aiu_incluido_pct`.

El recorrido es estructural (encabezados, consecutivos, rótulos BÁSICO), no por el texto
de los títulos.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

import openpyxl

from apu_tool.dominio.presupuesto import _fmt, _val, item_pago_texto, norm_encabezado

# Hojas de APU: secciones y sus columnas (encabezado normalizado -> campo).
_SECCIONES = {"i equipo": "equipo", "ii materiales": "material",
              "iii transportes": "transporte", "iv mano de obra": "mano_obra",
              "v costos indirectos": None}
_CAMPOS_SECCION = {
    "equipo": {"tarifa/hora": "tarifa_hora", "rendimiento": "rendimiento",
               "vr unitario": "valor"},
    "material": {"unidad": "unidad", "cantidad": "cantidad", "precio unit": "precio",
                 "vr unitario": "valor"},
    "transporte": {"unidad": "unidad", "cantidad 1": "cantidad",
                   "distancia 2": "distancia", "tarifa": "tarifa",
                   "vr unitario": "valor"},
    "mano_obra": {"no trabajadores": "trabajadores", "jornal": "jornal",
                  "prestaciones %": "prestaciones", "jr total": "jornal_total",
                  "rendimiento": "rendimiento", "vr unitario": "valor"},
}
_INDIRECTOS = {"administracion": "a", "imprevistos": "i", "utilidad": "u"}


def _es_numero(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _texto(v) -> str:
    return v.strip() if isinstance(v, str) else ""


def _numero_despues(valores: list, desde: int) -> float:
    """El primer número a la derecha de `desde` (el valor de un rótulo). 0 si no hay."""
    return next((float(v) for v in valores[desde + 1:] if _es_numero(v)), 0.0)


def _leer_libro(path: Path) -> dict[str, list[list[tuple]]]:
    """Todas las hojas en memoria, como filas de (valor, formato). UNA pasada
    `iter_rows` por hoja: en read_only, `ws.cell(r, c)` relee la hoja cada vez."""
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return {ws.title: [[(c.value, getattr(c, "number_format", "") or "")
                            for c in fila] for fila in ws.iter_rows()]
                for ws in wb.worksheets}
    finally:
        wb.close()


def leer_hoja_apu(filas: list[list[tuple]]) -> Optional[dict]:
    """Una hoja de APU INVÍAS -> dict con dinero (nunca viaja a la IA). None si la hoja
    no tiene `TOTAL COSTO DIRECTO`: no es una hoja de APU.

    `costo_directo` es el CRUDO de la hoja (con decimales); el redondeo al peso lo hace
    quien lo usa como contractual. Las filas de relleno (sin descripción, `-` o `0`)
    se saltan."""
    datos: dict = {}
    componentes: list[dict] = []
    aiu = {"a": 0.0, "i": 0.0, "u": 0.0}
    costo_directo: Optional[float] = None
    precio_unitario = 0.0
    seccion: Optional[str] = None
    cols: dict[str, int] = {}
    enc_datos: Optional[dict[str, int]] = None
    for fila in filas:
        valores = [c[0] for c in fila]
        normas = [norm_encabezado(v) if isinstance(v, str) else "" for v in valores]
        if enc_datos is not None and not datos:
            crudo = _val(fila, enc_datos.get("item"))
            datos = {
                "item": (item_pago_texto(crudo, _fmt(fila, enc_datos.get("item")))
                         if _es_numero(crudo) else _texto(crudo)),
                "descripcion": _texto(_val(fila, enc_datos.get("descripcion"))),
                "unidad": _texto(_val(fila, enc_datos.get("unidad"))),
                "grupo_ajuste": _texto(_val(fila, enc_datos.get("grupo de ajuste"))),
            }
            continue
        if enc_datos is None and "item" in normas and "descripcion" in normas:
            enc_datos = {t: i for i, t in enumerate(normas) if t}
            continue
        for i, t in enumerate(normas):
            if t.startswith("total costo directo"):
                costo_directo = _numero_despues(valores, i)
            elif t.startswith("precio unitario total"):
                precio_unitario = _numero_despues(valores, i)
            elif t in _INDIRECTOS:
                aiu[_INDIRECTOS[t]] = _numero_despues(valores, i)
        primero = next((t for t in normas if t), "")
        if primero in _SECCIONES:
            seccion, cols = _SECCIONES[primero], {}
            continue
        if seccion is None:
            continue
        if any(t.startswith("subtotal") for t in normas):
            seccion = None
            continue
        if not cols:
            if "descripcion" in normas:
                cols = {t: i for i, t in enumerate(normas) if t}
            continue
        desc = _val(fila, cols.get("descripcion"))
        if not isinstance(desc, str) or desc.strip() in ("", "-", "0"):
            continue                                   # fila de relleno
        comp = {"grupo": seccion, "descripcion": desc.strip(), "codigo_insumo": ""}
        for titulo, campo in _CAMPOS_SECCION[seccion].items():
            v = _val(fila, cols.get(titulo))
            comp[campo] = (_texto(v) if campo == "unidad"
                           else float(v) if _es_numero(v) else 0.0)
        if seccion == "equipo":
            comp["es_porcentaje_mo"] = "herramienta menor" in norm_encabezado(desc)
        componentes.append(comp)
    if costo_directo is None:
        return None
    return {**{"item": "", "descripcion": "", "unidad": "", "grupo_ajuste": ""},
            **datos, "costo_directo": costo_directo, "aiu": aiu,
            "precio_unitario": precio_unitario, "componentes_ref": componentes}
