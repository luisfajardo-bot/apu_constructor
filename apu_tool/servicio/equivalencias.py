"""Equivalencias INVÍAS (ítem de pago -> APU nuestro): la previa del diálogo de la
corrida y confirmar (guardar la equivalencia + aplicarla a las filas de esta corrida).

SIN dinero en lo que guarda y en la previa: las referencias (que sí llevan dinero) se
leen acá solo para pasarlas por `vista_sin_dinero` antes de proponer. El cliente dice
ítem de pago y APU; qué filas se tocan lo decide el servidor, con una lectura fresca.
"""
from __future__ import annotations

import datetime as dt
from typing import Optional

from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.equivalencias_invias import (
    coincidencias, indice_de_biblioteca, triple,
)
from apu_tool.dominio.presupuesto_invias import vista_sin_dinero
from apu_tool.nucleo.models import MatchStatus
from apu_tool.nucleo.texto import normalizar
from apu_tool.servicio import corridas
from apu_tool.servicio.auditoria import registrar_auditoria


class SinReferencias(Exception):
    """La corrida no guardó APUs de referencia (no es INVÍAS, o es anterior)."""


def _fuente(meta) -> int:
    fid = (meta.origen or {}).get("referencia_fuente_id")
    if not fid:
        raise SinReferencias(meta.id)
    return int(fid)


def _editable(meta) -> bool:
    return meta.modo != "congelada" and not corridas._plan_a_medias(meta)


def _grupos(filas) -> dict[tuple, list]:
    """Filas por triple, en el orden de la corrida. La fila sin ítem de pago (el
    Rutinario) no entra: no puede tener equivalencia."""
    grupos: dict[tuple, list] = {}
    for f in filas:
        clave = triple(f.item)
        if clave:
            grupos.setdefault(clave, []).append(f)
    return grupos


def _vista_guardada(e: dict, nombres: dict) -> dict:
    return {"apu_codigo": e["apu_codigo"],
            "apu_nombre": nombres.get(e["apu_codigo"]) if e["apu_codigo"] else None,
            "sin_equivalente": e["sin_equivalente"], "descripcion": e["descripcion"],
            "unidad": e["unidad"], "confirmado_por": e["confirmado_por"],
            "confirmado_en": e["confirmado_en"]}


def _estado(clave: tuple, por_triple: dict, por_item: dict, nombres: dict):
    """(estado, guardada, anterior) de un renglón."""
    e = por_triple.get(clave)
    if e is not None:
        g = _vista_guardada(e, nombres)
        if e["sin_equivalente"]:
            return "sin_equivalente", g, None
        if e["apu_codigo"] not in nombres:
            return "apu_borrado", g, None
        return "guardada", g, None
    otras = por_item.get(clave[0]) or []
    if otras:
        return "cambio", None, _vista_guardada(otras[-1], nombres)
    return "propuesta", None, None


def previa(alm: Almacen, corrida_id: int) -> Optional[dict]:
    meta = alm.corridas.get_corrida(corrida_id)
    if meta is None:
        return None
    fid = _fuente(meta)
    refs = {r["item"]: r for r in alm.referencias.apus_de_fuente(fid)}
    guardadas = alm.equivalencias.listar_apu()
    por_triple = {(e["item_pago"], e["descripcion_norm"], e["unidad_norm"]): e
                  for e in guardadas}
    por_item: dict[str, list] = {}
    for e in guardadas:
        por_item.setdefault(e["item_pago"], []).append(e)
    indice, nombres = indice_de_biblioteca(alm)
    renglones = []
    for clave, filas in _grupos(alm.corridas.get_items(corrida_id)).items():
        it = filas[0].item
        ref = refs.get(clave[0])
        componentes = vista_sin_dinero(ref) if ref else []
        estado, guardada, anterior = _estado(clave, por_triple, por_item, nombres)
        renglones.append({
            "item_pago": clave[0], "descripcion": it.descripcion, "unidad": it.unidad,
            "capitulo_codigo": it.capitulo_codigo, "capitulo_nombre": it.capitulo_nombre,
            "subcapitulo_codigo": it.subcapitulo_codigo,
            "subcapitulo_nombre": it.subcapitulo_nombre,
            "seqs": [f.seq for f in filas], "estado": estado, "guardada": guardada,
            "anterior": anterior,
            "candidatos": indice.candidatos(it.descripcion, it.unidad, componentes,
                                            it.shift)})
    return {"corrida_id": corrida_id, "editable": _editable(meta),
            "renglones": renglones}


def comparar(alm: Almacen, corrida_id: int, item_pago: str, apu_codigo: str,
             turno: str) -> Optional[dict]:
    """Las dos composiciones lado a lado para el despliegue de un renglón: la del APU
    INVÍAS (vista sin dinero) y la del APU nuestro, con lo que casa marcado por la misma
    regla del puntaje. Sin precios. Un ítem o un APU que no existen dan lista vacía."""
    meta = alm.corridas.get_corrida(corrida_id)
    if meta is None:
        return None
    ref = next((r for r in alm.referencias.apus_de_fuente(_fuente(meta))
                if r["item"] == item_pago), None)
    invias = vista_sin_dinero(ref) if ref else []
    otro = "NOCTURNO" if turno == "DIURNO" else "DIURNO"
    sh = next((s for s in (turno, otro) if alm.apus.get_apu(apu_codigo, s)), None)
    comps = (alm.apus.get_components_bulk([(apu_codigo, sh)]).get((apu_codigo, sh), [])
             if sh else [])
    de_ref, de_apu = coincidencias(invias, [c.insumo_nombre for c in comps])
    return {"item_pago": item_pago, "apu_codigo": apu_codigo, "turno": sh,
            "invias": [{**c, "coincide": i in de_ref} for i, c in enumerate(invias)],
            "apu": [{"codigo": c.insumo_codigo, "nombre": c.insumo_nombre,
                     "unidad": c.unidad, "rendimiento": c.rendimiento,
                     "coincide": j in de_apu} for j, c in enumerate(comps)]}


def _turno(codigo: str, pedido: str, pares: set) -> Optional[str]:
    """El turno con que se asigna: el del ítem si el APU existe en él; si no, el
    gemelo (la misma caída de `Assembler._build`)."""
    if (codigo, pedido) in pares:
        return pedido
    return next((s for c, s in sorted(pares) if c == codigo), None)


def _destino(f, codigo: str, reemplazado: Optional[str], en_curso: set):
    """Qué pasa con una fila al aplicar `codigo`: None = se asigna; "igual" = ya está
    así; o el motivo para saltearla. `confirmar_items` no filtra nada, así que los
    filtros viven acá."""
    confirmada = f.status == MatchStatus.CONFIRMED.value
    if f.costo_manual is not None:
        return "costo_manual"
    if confirmada and f.apu_codigo == codigo:
        return "igual"          # re-confirmarla solo le borraría la revisión
    if confirmada and f.apu_codigo and f.apu_codigo != reemplazado:
        return "confirmada_con_otro_apu"
    if f.seq in en_curso:
        return "composicion_en_curso"
    return None


def confirmar(alm: Almacen, corrida_id: int, equivalencias: list[dict], masivo: bool,
              actor=None) -> Optional[dict]:
    meta = corridas._exigir_editable(alm, corrida_id, "confirmar equivalencias en")
    if meta is None:
        return None
    _fuente(meta)
    grupos = _grupos(alm.corridas.get_items(corrida_id))
    indice_apus = alm.apus.apu_index()
    pares = {(c, s) for c, _n, s in indice_apus}
    nombres = {c: n for c, n, _s in indice_apus}
    previas = {(e["item_pago"], e["descripcion_norm"], e["unidad_norm"]): e
               for e in alm.equivalencias.listar_apu()}
    en_curso = ({seq for seq, estado in alm.composiciones.estados_vigentes(corrida_id)
                 .items() if estado in corridas.COMPOSICION_EN_CURSO}
                if masivo else set())
    # Validar TODO antes de escribir nada: un APU inexistente no deja la tanda a medias.
    trabajo = []
    vistas = set()
    for eq in equivalencias:
        clave = (str(eq["item_pago"]), normalizar(eq["descripcion"]),
                 normalizar(eq["unidad"]))
        if clave in vistas:
            raise ValueError(f"El ítem de pago {clave[0]} viene repetido en la tanda.")
        vistas.add(clave)
        if clave not in grupos:
            raise ValueError(f"El ítem de pago {clave[0]} con esa descripción y unidad "
                             "no está en esta corrida.")
        codigo = None if eq.get("sin_equivalente") else (eq.get("apu_codigo") or None)
        if not eq.get("sin_equivalente") and not codigo:
            raise ValueError(f"Falta el APU del ítem de pago {clave[0]}.")
        if codigo and codigo not in nombres:
            raise ValueError(f"No existe el APU {codigo}.")
        trabajo.append((clave, eq, codigo))

    ahora = dt.datetime.now().isoformat(timespec="seconds")
    autor = (getattr(actor, "email", None) or "") if actor else ""
    guardadas = []
    with alm.transaccion("corridas") as conn:
        for clave, eq, codigo in trabajo:
            anterior = previas.get(clave)
            g = alm.equivalencias.guardar_apu({
                "item_pago": clave[0], "descripcion_norm": clave[1],
                "unidad_norm": clave[2], "descripcion": eq["descripcion"],
                "unidad": eq["unidad"], "apu_codigo": codigo,
                "sin_equivalente": codigo is None, "confirmado_por": autor,
                "confirmado_en": ahora}, conn=conn)
            registrar_auditoria(alm, conn, actor, "equivalencia_invias.confirmar",
                                "equivalencia_apu", str(g["id"]), antes=anterior,
                                despues=g, contexto={"corrida_id": corrida_id,
                                                     "masivo": masivo})
            guardadas.append((clave, g))

    asignaciones: dict[int, tuple[str, Optional[str]]] = {}
    salteadas = []
    for clave, g in guardadas:
        codigo = g["apu_codigo"]
        if codigo is None:
            continue
        reemplazado = (previas.get(clave) or {}).get("apu_codigo")
        for f in grupos[clave]:
            destino = _destino(f, codigo, reemplazado, en_curso)
            if destino is None:
                asignaciones[f.seq] = (codigo, _turno(codigo, f.item.shift, pares))
            elif destino != "igual":
                salteadas.append({"seq": f.seq, "motivo": destino})
    vista = (corridas.confirmar_items(alm, corrida_id, sorted(asignaciones),
                                      asignaciones=asignaciones)
             if asignaciones else None)
    if vista is None:   # sin asignaciones, o filas borradas entre la lectura y la asignación
        vista = corridas.vista_corrida(alm, corrida_id)
    return {
        "guardadas": [{"item_pago": c[0], "descripcion": g["descripcion"],
                       "unidad": g["unidad"],
                       "estado": "sin_equivalente" if g["sin_equivalente"] else "guardada",
                       "guardada": _vista_guardada(g, nombres)}
                      for c, g in guardadas],
        "aplicadas": sorted(asignaciones),
        "salteadas": sorted(salteadas, key=lambda s: s["seq"]),
        "corrida": vista}
