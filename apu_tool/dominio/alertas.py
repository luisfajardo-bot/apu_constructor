# apu_tool/dominio/alertas.py
"""
Alertas de costeo: motivos por los que un ítem necesita revisión de costo.

Regla de negocio: nada puede costar $0 (un $0 SIEMPRE es alerta). Además se
señalan cruces dudosos y sub-APUs sin composición. Vive del lado con dinero;
NUNCA entra al payload de la IA (Invariante #1).
"""
from __future__ import annotations

from apu_tool.nucleo.models import (
    AssembledApu, CostedComponent, MatchStatus, CALIDAD_SIN_PRECIO_CATALOGO,
    CALIDAD_SIN_PRECIO_LISTA,
)

_MOTIVO_CRUCE = {
    "ambiguo": "cruce ambiguo",
    "huerfano": "sin insumo en catálogo",
    "apu_vacio": "sub-APU sin composición",
    "ciclo": "ciclo de sub-APUs",
    CALIDAD_SIN_PRECIO_CATALOGO: "sin precio en el catálogo",
}

# Las calidades de cruce que hacen alertar a un componente. Pública para el chat de
# consulta (`servicio/consulta.py`), que marca un APU incompleto sin repetir la lista.
CALIDADES_CON_ALERTA = frozenset(_MOTIVO_CRUCE) | {CALIDAD_SIN_PRECIO_LISTA}


_SIN_PRECIO_LISTA = "sin precio en la lista"
_EN_CERO = "en $0"


def motivo_componente(c: CostedComponent) -> str | None:
    """Por qué un componente costeado alerta, o None. Es la regla ÚNICA: la usan el
    primer nivel del ítem y lo que vive dentro de sus sub-APUs, así no pueden
    divergir. No incluye la distancia pendiente: esa depende del ítem."""
    if c.calidad_cruce == CALIDAD_SIN_PRECIO_LISTA:
        return _SIN_PRECIO_LISTA
    if not (c.costo > 0 and c.precio_unitario > 0):    # regla dura: $0 siempre (y NaN)
        return _EN_CERO
    return _MOTIVO_CRUCE.get(c.calidad_cruce)


def costeo_en_subapus(pares) -> tuple[tuple[str, str, str], ...]:
    """De `PricingEngine.componentes_en_subapus` a `(apu_sub, etiqueta, motivo)`,
    solo lo que alerta, sin repetidos y en orden."""
    filas = []
    for apu_sub, c in pares:
        motivo = motivo_componente(c)
        if motivo:
            filas.append((apu_sub, f"{c.insumo_codigo} {c.insumo_nombre}".strip(), motivo))
    return tuple(dict.fromkeys(filas))


def texto_aiu_incluido(pct: float) -> str:
    """«con AIU 10 %»: la redacción ÚNICA de un contractual que ya trae AIU. La usan la
    alerta y el cuadro (`report.rotulo_con_aiu`); vive acá porque `report` importa este
    módulo, no al revés."""
    return f"con AIU {pct * 100:g} %"


def alertas_costeo(a: AssembledApu) -> list[str]:
    """Motivos de revisión de costo del ítem. Lista vacía = sin alerta.

    Los pendientes de distancia viajan CON el ítem (`a.sin_distancia`: acarreos de
    ESTE APU; `a.en_subapus`: `(apu_del_sub, codigo)` de los que viven dentro de sus
    sub-APUs). Van aparte porque el mismo código puede estar bien clasificado arriba
    y sin clasificar abajo, y en ese caso la línea de arriba no debe robarse la
    alerta."""
    motivos: list[str] = []
    pendientes = set(a.sin_distancia)
    for c in a.componentes:
        etiqueta = f"{c.insumo_codigo} {c.insumo_nombre}".strip()
        motivo = motivo_componente(c)
        if motivo in (_SIN_PRECIO_LISTA, _EN_CERO):
            motivos.append(f"{etiqueta}: {motivo}")
        elif c.insumo_codigo in pendientes:
            motivos.append(f"{etiqueta}: distancia del proyecto no aplicada")
        elif motivo:
            motivos.append(f"{etiqueta}: {motivo}")
    # Los pendientes de los sub-APUs no están entre los componentes del ítem (el
    # botadero es el caso típico), así que el bucle de arriba no los ve. Se reportan
    # con el APU donde viven: sin eso, el ítem se costearía con la distancia de la
    # biblioteca y nadie se enteraría.
    for apu_sub, cod in a.en_subapus:
        motivos.append(f"{cod}: distancia del proyecto no aplicada "
                       f"(en el sub-APU {apu_sub})")
    # Insumos con problema de precio DENTRO de un sub-APU: el sub-APU suma > 0 y
    # arriba se ve sano, así que sin esto el ítem salía subcosteado en silencio.
    for apu_sub, etiqueta, motivo in a.costeo_en_subapus:
        motivos.append(f"{etiqueta}: {motivo} (en el sub-APU {apu_sub})")
    for apu_sub in a.peaje_en_subapus:
        motivos.append(f"peaje del proyecto no aplicado (en el sub-APU {apu_sub})")
    # El peaje se costeó con el catálogo porque no se supo de qué categoría es. No
    # es un $0 ni un cruce malo: es el valor del proyecto que NO se aplicó, y sin
    # esto el ítem sale con el peaje viejo sin que nada lo diga.
    if a.peaje_sin_categoria:
        motivos.append("peaje del proyecto no aplicado "
                       "(falta clasificar el acarreo del APU)")
    # Costo declarado por una persona, no calculado por el motor (proyectos
    # especiales). Se marca SIEMPRE, activa y congelada.
    if a.costo_a_mano:
        motivos.append("costo puesto a mano")
    if not motivos and not (a.costo_unitario > 0):         # ítem sin composición / sin costo / NaN
        motivos.append("APU en $0 (sin composición o sin costo)")
    # El contractual de esta fila YA trae AIU (Rutinario del INVÍAS). Va DESPUÉS del
    # chequeo de $0 a propósito: si fuera antes, `motivos` dejaría de estar vacío y la
    # alerta del $0 no saldría nunca para esta fila.
    if a.item.aiu_incluido_pct > 0:
        motivos.append(f"contractual {texto_aiu_incluido(a.item.aiu_incluido_pct)}")
    return motivos


def filas_alertadas(apus: list[AssembledApu]) -> list[tuple[AssembledApu, list[str]]]:
    """Ítems a incluir en la hoja ALERTAS: en revisión/manual, o con alerta de costeo."""
    filas = [(a, alertas_costeo(a)) for a in apus]
    return [(a, ac) for a, ac in filas
            if a.status in (MatchStatus.REVIEW, MatchStatus.NEW) or ac]


def motivo_alerta(a: AssembledApu, ac: list[str]) -> str:
    """Combina la explicación del match con el motivo de costeo (si hay)."""
    motivo = a.explicacion
    if ac:
        motivo = (motivo + " | " if motivo else "") + "Costeo: " + "; ".join(ac)
    return motivo
