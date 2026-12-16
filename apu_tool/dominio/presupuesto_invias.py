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
- El Rutinario no tiene hoja de APU: su encabezado dice «INCLUYE AIU 10%» y entra sin
  AIU, con `valor ÷ (1 + AIU)` al peso y la advertencia `aiu_descontado`.

El recorrido es estructural (encabezados, consecutivos, rótulos BÁSICO), no por el texto
de los títulos.
"""
from __future__ import annotations

import hashlib
import json
import re
import zipfile
from pathlib import Path
from typing import Optional

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from apu_tool import config
from apu_tool.dominio.presupuesto import (
    MAX_FILAS_ENCABEZADO, Advertencia, Capitulo, LecturaPresupuesto, _cantidad_valida,
    _code, _fmt, _to_float, _val, item_pago_texto, norm_encabezado)
from apu_tool.nucleo.models import LicitacionItem
from apu_tool.nucleo.redondeo import mul_redondeado

PARSER_VERSION = "invias-po/1"

# Encabezado de la PO, por igualdad de texto normalizado (`norm_encabezado`).
_COLUMNAS_PO = {
    "consecutivo": "consecutivo", "item de pago": "item_pago",
    "descripcion": "descripcion", "unid": "unidad", "unidad": "unidad", "und": "unidad",
    "cantidad": "cantidad", "valor unitario": "valor_unitario",
    "valor total": "valor_total",
}
_OBLIGATORIAS_PO = ("consecutivo", "item_pago", "descripcion", "unidad", "cantidad",
                    "valor_unitario")
# «VALOR UNITARIO (INCLUYE AIU 10%)» normalizado: el número es el AIU que ya trae.
_VU_CON_AIU = re.compile(r"^valor unitario incluye aiu (\d+) ?%$")
_CLAVE = re.compile(r"^[A-Z]{2,}(-[A-Z0-9]+)+-\d{4}$")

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


def _encabezado(valores: list) -> Optional[tuple[dict[str, int], Optional[int]]]:
    """(columnas, AIU incluido en %) si la fila es el encabezado de la PO; None si no."""
    cols: dict[str, int] = {}
    aiu: Optional[int] = None
    for i, v in enumerate(valores):
        t = norm_encabezado(v) if isinstance(v, str) else ""
        if t in _COLUMNAS_PO:
            cols.setdefault(_COLUMNAS_PO[t], i)
        elif (m := _VU_CON_AIU.match(t)):
            cols.setdefault("valor_unitario", i)
            aiu = int(m.group(1))
    if all(c in cols for c in _OBLIGATORIAS_PO):
        return cols, aiu
    return None


def _primer_encabezado(filas: list[list[tuple]]) -> tuple[int, Optional[dict]]:
    for i, fila in enumerate(filas[:MAX_FILAS_ENCABEZADO]):
        enc = _encabezado([c[0] for c in fila])
        if enc:
            return i, enc[0]
    return -1, None


def _tiene_precios(filas: list[list[tuple]], idx: int, cols: dict) -> bool:
    return any(_es_numero(_val(f, cols["consecutivo"]))
               and _to_float(_val(f, cols["valor_unitario"])) > 0
               for f in filas[idx + 1:])


def vista_sin_dinero(ref: dict) -> list[dict]:
    """La composición de un APU de referencia SIN dinero: `{grupo, nombre, unidad,
    cantidad}` por unidad de actividad. Es lo único de la referencia que consumen las
    equivalencias, el borrador y la IA: nunca `componentes_ref`.

    Sale de columnas que no son dinero (medido en 062 y 064): material `cantidad`;
    equipo `rendimiento` (horas); mano de obra `trabajadores ÷ rendimiento` —`jornal`
    y `jornal_total` son de la cuadrilla entera, así que esto da jornales de UNA
    persona—; transporte `cantidad × distancia`; herramienta menor su porcentaje, con
    unidad `%MO`. Una fila con `valor` 0 no sale; sin trabajadores o rendimiento la
    cantidad queda en None (el consumidor avisa)."""
    out: list[dict] = []
    for c in ref.get("componentes_ref") or []:
        if not c.get("valor"):
            continue
        grupo = c.get("grupo")
        if grupo == "material":
            cantidad, unidad = c.get("cantidad"), c.get("unidad") or ""
        elif grupo == "equipo":
            cantidad = c.get("rendimiento")
            unidad = "%MO" if c.get("es_porcentaje_mo") else "HR"
        elif grupo == "mano_obra":
            t, r = c.get("trabajadores") or 0.0, c.get("rendimiento") or 0.0
            cantidad, unidad = (t / r if t and r else None), "JR"
        elif grupo == "transporte":
            cantidad = (c.get("cantidad") or 0.0) * (c.get("distancia") or 0.0)
            unidad = c.get("unidad") or ""
        else:
            continue
        out.append({"grupo": grupo, "nombre": (c.get("descripcion") or "").strip(),
                    "unidad": unidad, "cantidad": cantidad or None})
    return out


def _identificacion(filas: list[list[tuple]], hasta: int) -> dict:
    """clave = la primera celda que casa con el patrón de proceso; objeto = el texto
    siguiente en esa columna; region = el primer título `PRESUPUESTO OBRA …`."""
    clave, objeto, region, col_clave = "", "", "", None
    for fila in filas[:hasta]:
        for i, (v, _f) in enumerate(fila):
            t = _texto(v)
            if not t:
                continue
            if col_clave is not None and not objeto and i == col_clave:
                objeto = t
            if not clave and _CLAVE.match(t):
                clave, col_clave = t, i
            if not region and norm_encabezado(t).startswith("presupuesto obra"):
                region = t
    return {"clave": clave, "objeto": objeto, "region": region}


def huella(referencias: list[dict]) -> str:
    """sha256 del JSON canónico de las referencias YA parseadas (no de los bytes del
    archivo: el formulario del oferente puede cambiar y los APUs no)."""
    canon = json.dumps(sorted(referencias, key=lambda r: r["item"]),
                       sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


class _RecorridoPO:
    """Recorre la hoja PO fila por fila. Estructural: encabezado = capítulo nuevo,
    consecutivo numérico = actividad, rótulo BÁSICO = cierre de capítulo, rótulo
    SUBTOTAL BÁSICO = fin de actividades.

    Un título (texto en CONSECUTIVO) dentro de un capítulo abierto es subcapítulo; uno
    que llega después del cierre, o antes del primer encabezado, queda pendiente como
    nombre del próximo capítulo. Por eso `OBRAS` no es nada: lo pisa el título que
    viene antes del siguiente encabezado."""

    def __init__(self, cols: dict, refs: dict[str, dict], default_shift: str):
        self.cols = cols
        self.refs = refs
        self.shift = default_shift
        self.items: list[LicitacionItem] = []
        self.capitulos: list[Capitulo] = []
        self.avisos: list[Advertencia] = []
        self.faltantes: list[str] = []
        self.ignoradas = 0
        self.pendiente, self.fila_pendiente = "", 0
        self.cap: Optional[dict] = None
        self.caps: list[dict] = []
        self.sub: tuple[str, str] = ("", "")
        self.cerrado = False
        self.fin = False
        self.terminado = False
        self.subtotal_obras: Optional[float] = None
        self.cierre: list[dict] = []

    def _rotulo(self, fila) -> str:
        """El rótulo de una fila de cierre: el primer texto desde DESCRIPCIÓN que no
        sea `NO MODIFICAR`. Desde DESCRIPCIÓN y no desde la primera celda: en el real,
        la fila de gestión social trae «Especificacion Particular» antes del rótulo."""
        for v, _f in fila[self.cols["descripcion"]:]:
            t = _texto(v)
            if t and norm_encabezado(t) != "no modificar":
                return t
        return ""

    def procesar(self, fila: list, n: int) -> None:
        if self.fin:
            total = _val(fila, self.cols.get("valor_total"))
            if _es_numero(total):
                rot = self._rotulo(fila)
                self.cierre.append({"rotulo": rot, "valor": float(total)})
                # Después del VALOR TOTAL viene la tabla del AIU (A=0,2…): no es cierre.
                self.terminado = norm_encabezado(rot).startswith("valor total")
            return
        valores = [c[0] for c in fila]
        enc = _encabezado(valores)
        if enc:
            self._abrir_capitulo(enc[1], n)
            return
        cons = _val(fila, self.cols["consecutivo"])
        rot_vu = norm_encabezado(_texto(_val(fila, self.cols["valor_unitario"])))
        if _es_numero(cons) and self.cap is not None:
            self._actividad(fila, cons, n)
        elif "basico" in rot_vu and "subtotal" in rot_vu:
            self.fin = True
            total = _val(fila, self.cols.get("valor_total"))
            self.subtotal_obras = float(total) if _es_numero(total) else None
            self.cierre.append({"rotulo": _texto(_val(fila, self.cols["valor_unitario"])),
                                "valor": self.subtotal_obras or 0.0})
        elif "basico" in rot_vu and self.cap is not None:
            total = _val(fila, self.cols.get("valor_total"))
            self.cap["basico"] = float(total) if _es_numero(total) else None
            self.cerrado = True
        elif _texto(cons):
            if self.cap is not None and not self.cerrado:
                self.cap["n_sub"] += 1
                self.sub = (f"{self.cap['codigo']}.{self.cap['n_sub']}", _texto(cons))
            else:
                self.pendiente, self.fila_pendiente = _texto(cons), n
        elif self.cap is not None and any(v not in (None, "") for v in valores):
            total = _val(fila, self.cols.get("valor_total"))
            if self.cerrado and _es_numero(total) and self._rotulo(fila):
                # IVA y TOTAL del Rutinario: se guardan, no se interpretan.
                self.cap["posteriores"].append(
                    {"rotulo": self._rotulo(fila), "valor": float(total)})
            else:
                self.ignoradas += 1

    def _abrir_capitulo(self, aiu: Optional[int], n: int) -> None:
        orden = len(self.capitulos) + 1
        nombre = self.pendiente or f"CAPÍTULO {orden}"
        self.capitulos.append(Capitulo(str(orden), nombre, orden,
                                       self.fila_pendiente or n))
        self.cap = {"codigo": str(orden), "nombre": nombre, "aiu": aiu, "n_sub": 0,
                    "basico": None, "suma_po": 0, "posteriores": []}
        self.caps.append(self.cap)
        self.pendiente, self.fila_pendiente = "", 0
        self.sub = ("", "")
        self.cerrado = False

    def _actividad(self, fila, cons, n: int) -> None:
        c = self.cols
        desc = _texto(_val(fila, c["descripcion"]))
        und = _texto(_val(fila, c["unidad"]))
        cantidad = _val(fila, c["cantidad"])
        consecutivo = _code(cons)
        if not desc or not und or not _cantidad_valida(cantidad):
            self.avisos.append(Advertencia(
                "fila_relevante_ignorada", n,
                f"Consecutivo {consecutivo}: falta la descripción, la unidad o una "
                f"cantidad mayor que cero; la fila no entró."))
            return
        crudo = _val(fila, c["item_pago"])
        item_pago = (item_pago_texto(crudo, _fmt(fila, c["item_pago"]))
                     if _es_numero(crudo) else _texto(crudo))
        vu = _to_float(_val(fila, c["valor_unitario"]))
        sin_apu_pliego = False
        self.cap["suma_po"] += mul_redondeado(vu, float(cantidad))
        ref = self.refs.get(item_pago) if item_pago else None
        if ref is not None and ref["costo_directo"] > 0:
            # Lo que se ve es lo que se multiplica: el costo directo redondeado al peso.
            precio = mul_redondeado(ref["costo_directo"], 1)
            sin_aiu = precio
            # Verificación sobre el CRUDO, con el AIU de la propia hoja (no se divide
            # por 1,30: el contractual sin AIU ya está escrito en la hoja).
            factor = 1 + ref["aiu"]["a"] + ref["aiu"]["i"] + ref["aiu"]["u"]
            con_aiu = mul_redondeado(ref["costo_directo"], factor)
            if abs(con_aiu - vu) > 1:
                self.avisos.append(Advertencia(
                    "total_fila_no_concilia", n,
                    f"Ítem {item_pago}: el costo directo de su hoja con el AIU de la "
                    f"hoja da {con_aiu:,} y la PO dice {vu:,.0f}."))
        elif not item_pago and self.cap["aiu"] is not None:
            # Sin hoja no hay costo directo escrito: dividir por el AIU que declara el
            # encabezado del capítulo es la única forma de llevarla a sin AIU.
            factor = 1 + self.cap["aiu"] / 100
            precio = mul_redondeado(vu / factor, 1)
            sin_aiu = precio
            sin_apu_pliego = True
            divisor = f"{factor:.2f}".replace(".", ",")
            self.avisos.append(Advertencia(
                "aiu_descontado", n,
                f"Consecutivo {consecutivo} ({desc}): no tiene hoja de APU y su valor "
                f"en el pliego incluye AIU {self.cap['aiu']} %. Entra sin AIU (valor ÷ "
                f"{divisor}); revísalo, no sale de un APU."))
        else:
            self.faltantes.append(item_pago or f"consecutivo {consecutivo}")
            precio, sin_aiu = 0.0, 0.0
        sub_cod, sub_nom = self.sub
        self.items.append(LicitacionItem(
            item=consecutivo, descripcion=desc, unidad=und, cantidad=float(cantidad),
            precio_contractual=precio, shift=self.shift,
            categoria=self.cap["nombre"], codigo_sugerido="",
            capitulo_codigo=self.cap["codigo"], capitulo_nombre=self.cap["nombre"],
            subcapitulo_codigo=sub_cod, subcapitulo_nombre=sub_nom,
            item_pago_original=item_pago, fila_origen=n,
            precio_contractual_sin_aiu=sin_aiu, sin_apu_pliego=sin_apu_pliego))

    def errores(self) -> list[str]:
        if not self.items:
            return ["sin_actividades: la hoja PO no tiene actividades legibles."]
        if self.faltantes:
            return ["apu_referencia_faltante: estas actividades no tienen una hoja de "
                    "APU con TOTAL COSTO DIRECTO legible, y sin él no hay contractual: "
                    + ", ".join(self.faltantes) + "."]
        return []

    def conciliacion(self) -> dict:
        """Verificación contra el Excel (con AIU, como la PO) y el contractual de la
        corrida. Va a `origen_json.conciliacion`, que está en `_FORBIDDEN_KEYS`.
        «Obras» = los capítulos cuyo encabezado NO dice INCLUYE AIU (regla por datos)."""
        ok = True
        for cap in self.caps:
            if cap["basico"] is not None and round(cap["basico"]) != cap["suma_po"]:
                ok = False
                self.avisos.append(Advertencia(
                    "subtotal_no_concilia", 0,
                    f"Capítulo {cap['codigo']} ({cap['nombre']}): la línea básica dice "
                    f"{cap['basico']:,.0f} y las actividades de la PO suman "
                    f"{cap['suma_po']:,} (con AIU, como el Excel)."))
        obras = sum(cap["basico"] or 0 for cap in self.caps if cap["aiu"] is None)
        diferencia = 0.0
        if self.subtotal_obras is not None:
            diferencia = self.subtotal_obras - obras
            if round(diferencia) != 0:
                ok = False
                self.avisos.append(Advertencia(
                    "subtotal_no_concilia", 0,
                    f"Las líneas básicas de obras suman {obras:,.0f} y el SUBTOTAL "
                    f"BÁSICO DE OBRAS dice {self.subtotal_obras:,.0f}."))
        return {
            "contractual": sum(mul_redondeado(i.precio_contractual, i.cantidad)
                               for i in self.items),
            "subtotales_ok": ok,
            "diferencia": diferencia,
            "capitulos": [{"codigo": c["codigo"], "nombre": c["nombre"],
                           "basico": c["basico"], "suma_po": c["suma_po"],
                           "posteriores": c["posteriores"]} for c in self.caps],
            "subtotal_obras": self.subtotal_obras,
            "cierre": self.cierre,
        }


def leer_licitacion_invias(path: Path | str, default_shift: str = config.SHIFT_DIURNO,
                           **_kw) -> LecturaPresupuesto:
    """Lee la licitación INVÍAS. Determinístico, sin IA, nunca levanta.

    Elección de la hoja: candidatas = hojas con el encabezado de la PO en sus primeras
    `MAX_FILAS_ENCABEZADO` filas; gana la que tiene valores unitarios y, con empate, la
    que se llama `PO`. Ninguna con valores: es el formulario del oferente, y no se crea
    una corrida en $0."""
    try:
        libro = _leer_libro(Path(path))
    except (zipfile.BadZipFile, InvalidFileException, OSError, KeyError) as exc:
        return LecturaPresupuesto(parser_version=PARSER_VERSION, errores=[
            "archivo_invalido: el archivo no es un Excel válido o está dañado "
            f"({exc})."])

    candidatas: dict[str, tuple[int, dict]] = {}
    refs: dict[str, dict] = {}
    for nombre, filas in libro.items():
        idx, cols = _primer_encabezado(filas)
        if cols is not None:
            candidatas[nombre] = (idx, cols)
        elif (ref := leer_hoja_apu(filas)) is not None:
            refs[nombre.strip()] = ref
    # Primero por nombre de hoja; si no, por el ítem de su bloque DATOS.
    for ref in list(refs.values()):
        if ref["item"]:
            refs.setdefault(ref["item"], ref)

    if not candidatas:
        return LecturaPresupuesto(parser_version=PARSER_VERSION, errores=[
            "sin_actividades: ninguna hoja trae el encabezado de la PO (CONSECUTIVO, "
            "ÍTEM DE PAGO, DESCRIPCIÓN, UNID., CANTIDAD, VALOR UNITARIO). Hojas: "
            + ", ".join(libro) + "."])
    con_precios = [h for h, (i, c) in candidatas.items()
                   if _tiene_precios(libro[h], i, c)]
    if not con_precios:
        return LecturaPresupuesto(parser_version=PARSER_VERSION, errores=[
            "formulario_sin_precios: este es el formulario del oferente, sin precios; "
            "sube el archivo que trae la hoja PO."])
    hoja = next((h for h in con_precios if norm_encabezado(h) == "po"), con_precios[0])
    idx, cols = candidatas[hoja]
    filas = libro[hoja]

    ctx = _RecorridoPO(cols, refs, default_shift)
    for n, fila in enumerate(filas, start=1):
        ctx.procesar(fila, n)
        if ctx.terminado:
            break
    conciliacion = ctx.conciliacion()
    return LecturaPresupuesto(
        items=ctx.items, capitulos=ctx.capitulos, hoja=hoja, fila_encabezado=idx + 1,
        filas_ignoradas=ctx.ignoradas, errores=ctx.errores(), advertencias=ctx.avisos,
        conciliacion=conciliacion, parser_version=PARSER_VERSION,
        referencias=[{**ref, "item": k} for k, ref in refs.items()],
        fuente_referencia=_identificacion(filas, idx))
