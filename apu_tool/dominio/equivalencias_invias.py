"""Equivalencias INVÍAS: ítem de pago -> APU nuestro. Propuestas determinísticas.

SIN dinero: trabaja sobre la vista sin dinero de las referencias
(`presupuesto_invias.vista_sin_dinero`) y sobre nombres y unidades de la biblioteca.
La fórmula y las listas son las que se midieron sobre el 062 (spec
2026-12-09-invias-equivalencias-design.md); la regresión con los pliegos reales
depende de ellas, así que no se tocan sin volver a medir.

Propone; no asigna. Asignar es de la persona (servicio/equivalencias.py).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from apu_tool.nucleo.models import LicitacionItem
from apu_tool.nucleo.relevancia import _tokens as _tokens_rel, normalize, similarity
from apu_tool.nucleo.texto import normalizar

PALABRAS_VACIAS = frozenset(p.upper() for p in (
    "de", "la", "el", "en", "y", "para", "con", "del", "por", "a", "los", "las",
    "tipo", "incluye", "un", "una", "o", "e", "x", "m", "m3", "m2", "kg", "und"))

# Unidad normalizada (sin espacios) -> forma canónica. Solo para COMPARAR unidades;
# la clave guardada usa `normalizar` a secas, que no cambia si esta tabla crece.
_UNIDADES = {"ML": "M", "MT": "M", "MT3": "M3", "MT2": "M2", "UN": "U", "UND": "U"}


def tokens(texto: str) -> frozenset[str]:
    return frozenset(t for t in normalize(texto or "").split()
                     if len(t) > 1 and t not in PALABRAS_VACIAS)


def unidad_norm(unidad: str) -> str:
    u = normalizar(unidad or "").replace(" ", "")
    return _UNIDADES.get(u, u)


def jaccard(a: frozenset, b: frozenset) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def triple(item: LicitacionItem) -> Optional[tuple[str, str, str]]:
    """La clave de una equivalencia para la fila: ítem de pago + descripción y unidad
    normalizadas. None sin ítem de pago (el Rutinario)."""
    if not item.item_pago_original:
        return None
    return (item.item_pago_original, normalizar(item.descripcion),
            normalizar(item.unidad))


@dataclass(frozen=True)
class ApuBiblioteca:
    codigo: str
    shift: str
    nombre: str
    unidad: str
    componentes: tuple[str, ...]          # nombres de los insumos del APU


def _composicion_ref(componentes: list[dict]) -> list[frozenset]:
    """Tokens de los materiales y equipos INVÍAS, sin la herramienta menor: la mano de
    obra y el transporte son genéricos y no distinguen un APU de otro."""
    return [t for t in (tokens(c["nombre"]) for c in componentes
                        if c["grupo"] in ("material", "equipo")
                        and c["unidad"] != "%MO") if t]


def _por_que(nombre: float, hits: int, total: int, unidad_igual: bool) -> str:
    partes = [f"nombre {nombre:.2f}".replace(".", ",")]
    if total:
        partes.append(f"materiales {hits} de {total}")
    partes.append("unidad igual" if unidad_igual else "unidad distinta")
    return " · ".join(partes)


class IndiceBiblioteca:
    """La biblioteca leída una vez, con un índice invertido de tokens (de nombres y de
    componentes) para no comparar contra los ~2000 APUs en cada renglón."""

    def __init__(self, apus: list[ApuBiblioteca]):
        self.apus = apus
        self._tok_nombre = [tokens(a.nombre) for a in apus]
        self._tok_comp = [[tokens(n) for n in a.componentes] for a in apus]
        # Para la cota de `similarity`: nombre normalizado y sus tokens de relevancia.
        self._norm = [normalize(a.nombre) for a in apus]
        self._tok_rel = [_tokens_rel(a.nombre) for a in apus]
        self._por_token: dict[str, set[int]] = defaultdict(set)
        for i, (tn, tcs) in enumerate(zip(self._tok_nombre, self._tok_comp)):
            for t in tn.union(*tcs):
                self._por_token[t].add(i)

    def candidatos(self, descripcion: str, unidad: str, componentes: list[dict],
                   shift: str, top: int = 3) -> list[dict]:
        rt = tokens(descripcion)
        rc = _composicion_ref(componentes)
        ru = unidad_norm(unidad)
        nd, td = normalize(descripcion), _tokens_rel(descripcion)
        pre: set[int] = set()
        for t in rt.union(*rc):
            pre |= self._por_token.get(t, set())
        # Primero lo barato, con una cota superior del puntaje; `similarity` (difflib, lo
        # caro) solo mientras la cota todavía pueda entrar al top. La cota de
        # `similarity` es exacta en sus tokens y usa `real_quick_ratio` (≥ ratio) en la
        # secuencia, así que el resultado es el del escaneo completo.
        baratos = []
        for i in pre:
            a = self.apus[i]
            if a.shift != shift:
                continue
            jac = jaccard(rt, self._tok_nombre[i])
            hits = sum(1 for c in rc if any(jaccard(c, x) >= 0.5
                                            for x in self._tok_comp[i]))
            comp = hits / len(rc) if rc else 0.0
            und = 1.0 if unidad_norm(a.unidad) == ru else 0.0
            nb, tb = self._norm[i], self._tok_rel[i]
            if nd == nb:
                sim_max = 1.0
            else:
                tot = len(nd) + len(nb)
                rqr = 2 * min(len(nd), len(nb)) / tot if tot else 0.0
                jr = len(td & tb) / len(td | tb) if td and tb else 0.0
                sim_max = 0.4 * rqr + 0.6 * jr
            cota = 0.45 * (0.5 * sim_max + 0.5 * jac) + 0.40 * comp + 0.15 * und
            baratos.append((cota, i, jac, hits, comp, und))
        baratos.sort(key=lambda b: -b[0])
        mejores: list[tuple] = []
        for cota, i, jac, hits, comp, und in baratos:
            if len(mejores) >= top and cota < mejores[-1][0]:
                break
            a = self.apus[i]
            nombre = 0.5 * similarity(descripcion, a.nombre) + 0.5 * jac
            puntaje = 0.45 * nombre + 0.40 * comp + 0.15 * und
            mejores.append((puntaje, a.codigo, nombre, hits, und, a))
            mejores.sort(key=lambda m: (-m[0], m[1]))
            del mejores[top:]
        return [{"apu_codigo": a.codigo, "apu_nombre": a.nombre, "unidad": a.unidad,
                 "turno": a.shift, "puntaje": round(p, 4),
                 "por_que": _por_que(n, h, len(rc), u == 1.0),
                 "unidad_igual": u == 1.0}
                for p, _cod, n, h, u, a in mejores]


def indice_de_biblioteca(alm) -> tuple[IndiceBiblioteca, dict[str, str]]:
    """La biblioteca entera en dos llamadas (APUs + componentes en lote): el índice y
    `{codigo: nombre}`. Lo usan el servicio y la regresión."""
    apus = alm.apus.all_apus()
    comps = alm.apus.get_components_bulk([(a.codigo, a.shift) for a in apus])
    indice = IndiceBiblioteca([
        ApuBiblioteca(a.codigo, a.shift, a.nombre, a.unidad,
                      tuple(c.insumo_nombre for c in comps.get((a.codigo, a.shift), [])))
        for a in apus])
    return indice, {a.codigo: a.nombre for a in apus}
