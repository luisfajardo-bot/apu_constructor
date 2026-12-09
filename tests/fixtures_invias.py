"""Licitación INVÍAS en miniatura: formulario del oferente, hoja PO y hojas de APU.

Calcada de la forma medida en LP-DEO-SGI-062-2026 y 064-2026: mismas columnas (0-based
2=CONSECUTIVO 3=GRUPO 4=ÍTEM DE PAGO 7=DESCRIPCIÓN 8=UNID. 9=CANTIDAD 10=VALOR UNITARIO
11=VALOR TOTAL), encabezado repetido por capítulo, Rutinario con «INCLUYE AIU 10%», un
título suelto «OBRAS», subcapítulos y el cierre hasta el VALOR TOTAL. Los números son de
juguete pero cuadran como los reales: el valor unitario de la PO es el costo directo de
la hoja × 1,30 redondeado al peso.

Cifras de la licitación por defecto: encabezado en la fila 19; líneas básicas
10.142.463.806 / 243.500.257 / 305.700 / 6.370.050; subtotal de obras 250.176.007;
contractual total de la corrida 10.334.913.197.
"""
import math

import openpyxl

COSTOS = {"232.1.1": 9077.992297958439, "320.1.1": 163334.6, "700.1": 2351.5}
DESCRIPCIONES = {"232.1.1": "MEZCLA DENSA EN CALIENTE MDC-19",
                 "320.1.1": "SUBBASE GRANULAR CLASE C",
                 "700.1": "LÍNEAS DE DEMARCACIÓN CON PINTURA"}
UNIDADES = {"232.1.1": "M3", "320.1.1": "M3", "700.1": "ML"}

C_CONS, C_GRUPO, C_ITEM, C_DESC, C_UND, C_CANT, C_VU, C_VT = 2, 3, 4, 7, 8, 9, 10, 11


def vu(cd: float, aiu: float = 0.30) -> int:
    """Valor unitario de la PO: costo directo × (1 + AIU), redondeado al peso."""
    return math.floor(cd * (1 + aiu) + 0.5)


def capitulos_base() -> list[dict]:
    """Cuatro capítulos. Filas: ("act", consecutivo, ítem de pago, descripción, unidad,
    cantidad, valor unitario) —None toma el valor del ítem— o ("sub", nombre)."""
    return [
        {"nombre": "MANTENIMIENTO RUTINARIO", "aiu": 10,
         "filas": [("act", 1, None, "MANTENIMIENTO RUTINARIO", "MES", 41, 247377166)],
         "cierre": "VALOR BÁSICO MANTENIMIENTO RUTINARIO",
         "posteriores": [("VALOR IVA 19 %  MANTENIMIENTO RUTINARIO", 1927068123),
                         ("TOTAL MANTENIMIENTO RUTINARIO", 12069531929)]},
        {"nombre": "MANTENIMIENTO PERIÓDICO", "aiu": None,
         "filas": [("act", 2, "232.1.1", None, None, 20292, None),
                   ("sub", "BASES, SUBBASES Y AFIRMADOS"),
                   ("act", 3, "320.1.1", None, None, 19, None)],
         "cierre": "VALOR BÁSICO MANTENIMIENTO PERIÓDICO", "posteriores": []},
        {"nombre": "SEÑALIZACIÓN Y SEGURIDAD VIAL", "aiu": None,
         "filas": [("act", 4, "700.1", None, None, 100, None)],
         "cierre": "VALOR BÁSICO SEÑALIZACIÓN Y SEGURIDAD VIAL", "posteriores": []},
        {"nombre": "REHABILITACIÓN", "aiu": None,
         "filas": [("sub", "AFIRMADOS, SUBBASES Y BASES"),
                   ("act", 5, "320.1.1", None, None, 30, None)],
         "cierre": "VALOR BÁSICO REHABILITACIÓN", "posteriores": []},
    ]


def _poner(ws, fila: int, celdas: dict) -> None:
    for col, valor in celdas.items():
        ws.cell(row=fila, column=col + 1, value=valor)


def _actividad(f):
    _t, cons, ip, desc, und, cant, valor = f
    return (cons, ip, desc or DESCRIPCIONES[ip], und or UNIDADES[ip], cant,
            valor if valor is not None else vu(COSTOS[ip]))


def _basico(cap) -> int:
    return sum(_actividad(f)[5] * _actividad(f)[4] for f in cap["filas"]
               if f[0] == "act")


def _escribir_po(ws, capitulos, *, clave, con_precios, basicos, subtotal_obras):
    if clave:
        _poner(ws, 9, {5: clave})
        _poner(ws, 10, {5: "MANTENIMIENTO Y REHABILITACIÓN DEL CORREDOR DE PRUEBA"})
    _poner(ws, 12, {2: "PRESUPUESTO OFICIAL"})
    _poner(ws, 14, {2: "PRESUPUESTO OBRA CORREDOR PRUEBA - FICTICIO (9999)"})
    r = 16
    for i, cap in enumerate(capitulos):
        if i == 1:
            _poner(ws, r, {C_CONS: "OBRAS"})       # título suelto: no es capítulo
            r += 2
        _poner(ws, r, {C_CONS: cap["nombre"]})
        _poner(ws, r + 2, {5: "ESPECIFICACIONES"})
        r += 3
        rot_vu = (f"VALOR UNITARIO (INCLUYE AIU {cap['aiu']}%)" if cap["aiu"]
                  else "VALOR UNITARIO")
        _poner(ws, r, {C_CONS: "CONSECUTIVO", C_GRUPO: "GRUPO", C_ITEM: "ÍTEM DE PAGO",
                       5: "GENERAL", 6: "PARTICULAR", C_DESC: "DESCRIPCIÓN",
                       C_UND: "UNID.", C_CANT: "CANTIDAD", C_VU: rot_vu,
                       C_VT: "VALOR TOTAL"})
        r += 1
        for f in cap["filas"]:
            if f[0] == "sub":
                _poner(ws, r, {C_CONS: f[1]})
            else:
                cons, ip, desc, und, cant, valor = _actividad(f)
                _poner(ws, r, {C_CONS: cons, C_GRUPO: "NA" if ip is None else "1",
                               C_ITEM: ip, C_DESC: desc, C_UND: und, C_CANT: cant,
                               C_VU: valor if con_precios else None,
                               C_VT: valor * cant if con_precios else None})
            r += 1
        if cap["cierre"]:
            _poner(ws, r, {C_VU: cap["cierre"],
                           C_VT: basicos[i] if con_precios else None})
            r += 1
        for rotulo, valor in cap["posteriores"]:
            _poner(ws, r, {C_VU: rotulo, C_VT: valor if con_precios else None})
            r += 1
        r += 1
    _poner(ws, r, {C_VU: "SUBTOTAL BÁSICO DE OBRAS (A)",
                   C_VT: subtotal_obras if con_precios else None})
    _poner(ws, r + 1, {C_DESC: "NO MODIFICAR", C_VU: "PROVISIÓN PARA AJUSTES (C)",
                       C_VT: 1000 if con_precios else None})
    _poner(ws, r + 2, {6: "Especificacion Particular",
                       C_VU: "GESTIÓN SOCIAL (INCLUYE IVA) (I)",
                       C_VT: 500 if con_precios else None})
    _poner(ws, r + 3, {C_VU: "VALOR TOTAL  = MR + G + H + I",
                       C_VT: 999000000 if con_precios else None})
    # Después del total viene la tabla del AIU, con números en VALOR TOTAL: no es cierre.
    _poner(ws, r + 5, {C_CONS: "NOTA", C_DESC: "ADMINISTRACIÓN", C_VU: "A=", C_VT: 0.2})


def escribir_hoja_apu(ws, item: str, descripcion: str, unidad: str,
                      costo_directo: float, aiu=(0.2, 0.05, 0.05)) -> None:
    """Una hoja de APU con la forma medida: DATOS en las filas 32-33, las cuatro
    secciones con su SUBTOTAL, filas de relleno, el TOTAL COSTO DIRECTO y los
    indirectos."""
    a, i, u = aiu
    _poner(ws, 31, {1: "DATOS ESPECÍFICOS"})
    _poner(ws, 32, {1: "ÍTEM", 2: "DESCRIPCIÓN", 9: "GRUPO DE AJUSTE", 10: "UNIDAD",
                    12: "CANTIDAD"})
    _poner(ws, 33, {1: item, 2: descripcion, 9: "GRUPO 3", 10: unidad, 12: 1})
    _poner(ws, 35, {1: "I. EQUIPO"})
    _poner(ws, 36, {1: "DESCRIPCIÓN", 8: "TIPO", 9: "TARIFA/HORA", 10: "RENDIMIENTO",
                    12: "Vr. UNITARIO"})
    _poner(ws, 37, {1: "VIBROCOMPACTADOR", 8: "PROPIO", 9: 120000, 10: 0.01, 12: 1200})
    _poner(ws, 38, {1: "HERRAMIENTA MENOR (%MO)", 8: "%", 9: 0.05, 12: 900})
    _poner(ws, 39, {9: "-"})
    _poner(ws, 40, {11: "SUBTOTAL $", 12: 2100})
    _poner(ws, 42, {1: "II. MATERIALES"})
    _poner(ws, 43, {1: "DESCRIPCIÓN", 8: "UNIDAD", 9: "CANTIDAD", 10: "PRECIO UNIT.",
                    12: "Vr. UNITARIO"})
    _poner(ws, 44, {1: "MATERIAL DE SUBBASE", 8: "M3", 9: 1.2, 10: 50000, 12: 60000})
    _poner(ws, 45, {9: 0})
    _poner(ws, 46, {11: "SUBTOTAL $", 12: 60000})
    _poner(ws, 48, {1: "III. TRANSPORTES"})
    _poner(ws, 49, {1: "DESCRIPCIÓN", 7: "UNIDAD", 8: "CANTIDAD (1)",
                    9: "DISTANCIA (2)", 10: "(1)*(2)", 11: "TARIFA",
                    12: "Vr. UNITARIO"})
    _poner(ws, 50, {1: "TRANSPORTE DE MATERIAL", 7: "M3-KM", 8: 1.2, 9: 20, 10: 24,
                    11: 1000, 12: 24000})
    _poner(ws, 51, {6: 0})
    _poner(ws, 52, {11: "SUBTOTAL $", 12: 24000})
    _poner(ws, 54, {1: "IV. MANO DE OBRA"})
    _poner(ws, 55, {1: "DESCRIPCIÓN", 6: "No. TRABAJADORES", 7: "JORNAL",
                    8: "PRESTACIONES (%)", 9: "JR. TOTAL", 10: "RENDIMIENTO",
                    12: "Vr. UNITARIO"})
    _poner(ws, 56, {1: "CUADRILLA TIPO I", 6: 3, 7: 60000, 8: 1.0, 9: 360000,
                    10: 0.05, 12: 18000})
    _poner(ws, 57, {11: "SUBTOTAL $", 12: 18000})
    _poner(ws, 59, {11: "TOTAL COSTO DIRECTO $", 12: costo_directo})
    _poner(ws, 61, {1: "V. COSTOS INDIRECTOS"})
    _poner(ws, 62, {1: "ADMINISTRACION", 9: a, 12: costo_directo * a})
    _poner(ws, 63, {1: "IMPREVISTOS", 9: i, 12: costo_directo * i})
    _poner(ws, 64, {1: "UTILIDAD", 9: u, 12: costo_directo * u})
    _poner(ws, 66, {11: "Precio Unitario Total Aproximado al Peso $",
                    12: vu(costo_directo, a + i + u)})


def escribir_licitacion(path, *, capitulos=None, costos=None, sin_hoja=(), con_po=True,
                        clave="LP-DEO-SGI-999-2026", basicos=None, subtotal_obras=None):
    """Escribe el libro y devuelve la ruta. `costos` cambia el costo directo de las
    HOJAS (no el valor unitario de la PO, que sale de `COSTOS`): así se arma una PO que
    no cuadra. `basicos` pisa la línea básica de un capítulo ({índice 0-based: valor})."""
    capitulos = capitulos if capitulos is not None else capitulos_base()
    costos = {**COSTOS, **(costos or {})}
    lineas = [_basico(c) for c in capitulos]
    for idx, valor in (basicos or {}).items():
        lineas[idx] = valor
    if subtotal_obras is None:
        subtotal_obras = sum(v for c, v in zip(capitulos, lineas) if not c["aiu"])
    wb = openpyxl.Workbook()
    wb.active.title = "Formulario 1"
    _escribir_po(wb.active, capitulos, clave=clave, con_precios=False,
                 basicos=lineas, subtotal_obras=subtotal_obras)
    if con_po:
        _escribir_po(wb.create_sheet("PO"), capitulos, clave=clave, con_precios=True,
                     basicos=lineas, subtotal_obras=subtotal_obras)
    items = dict.fromkeys(f[2] for c in capitulos for f in c["filas"]
                          if f[0] == "act" and f[2])
    for ip in items:
        if ip not in sin_hoja:
            escribir_hoja_apu(wb.create_sheet(ip), ip, DESCRIPCIONES[ip], UNIDADES[ip],
                              costos[ip])
    wb.save(path)
    return path
