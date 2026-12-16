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
from difflib import SequenceMatcher
from functools import lru_cache
from dataclasses import dataclass
from typing import Optional

from apu_tool.nucleo.models import LicitacionItem
from apu_tool.nucleo.relevancia import _tokens as _tokens_rel, normalize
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


# Primeras palabras que no dicen qué equipo es: con ellas el tipo no decide.
_TIPOS_GENERICOS = frozenset({"EQUIPO", "MAQUINA", "HERRAMIENTA", "MATERIAL"})
_JACCARD_COMPONENTE = 0.5


@lru_cache(maxsize=None)   # los nombres de componente se repiten mucho en la biblioteca
def _tipo(nombre: str) -> Optional[str]:
    """El tipo de un equipo: su primera palabra con significado. El INVÍAS escribe
    «Motoniveladora potencia 215 HP, ancho de cuchilla…» y la biblioteca «MOTONIVELADORA
    - MASA DE 16 A 18 TONELADAS…»: por descripción completa no casan nunca."""
    for t in normalize(nombre or "").split():
        if len(t) > 1 and t not in PALABRAS_VACIAS:
            return None if t in _TIPOS_GENERICOS else t
    return None


def _rasgo(c: dict) -> Optional[tuple[frozenset, Optional[str]]]:
    """(tokens, tipo) de un material o equipo INVÍAS; None para lo que no cuenta: la
    herramienta menor, la mano de obra y el transporte, que son genéricos y no
    distinguen un APU de otro. Solo un equipo tiene tipo."""
    if c["grupo"] not in ("material", "equipo") or c["unidad"] == "%MO":
        return None
    t = tokens(c["nombre"])
    if not t:
        return None
    return t, (_tipo(c["nombre"]) if c["grupo"] == "equipo" else None)


def _casa(rasgo: tuple, tok: frozenset, tipo: Optional[str]) -> bool:
    """LA regla: un componente INVÍAS casa con uno nuestro por nombre (jaccard) o, si es
    equipo, por tipo. `coincidencias` la usa tal cual; `_hits` la aplica por índice."""
    t, tp = rasgo
    return jaccard(t, tok) >= _JACCARD_COMPONENTE or (tp is not None and tp == tipo)


def _composicion_ref(componentes: list[dict]) -> list[tuple[frozenset, Optional[str]]]:
    return [r for r in map(_rasgo, componentes) if r]


def coincidencias(componentes: list[dict], nombres_apu: list[str]) -> tuple[set, set]:
    """Qué renglones casan entre la vista sin dinero de una referencia y los nombres de
    los componentes de un APU nuestro: (índices en `componentes`, índices en
    `nombres_apu`). Misma regla que el puntaje."""
    nuestros = [(tokens(n), _tipo(n)) for n in nombres_apu]
    de_ref, de_apu = set(), set()
    for i, c in enumerate(componentes):
        r = _rasgo(c)
        if r is None:
            continue
        for j, (tok, tipo) in enumerate(nuestros):
            if _casa(r, tok, tipo):
                de_ref.add(i)
                de_apu.add(j)
    return de_ref, de_apu


def _por_que(nombre: float, hits: int, total: int, unidad_igual: bool) -> str:
    partes = [f"nombre {nombre:.2f}".replace(".", ",")]
    if total:
        partes.append(f"insumos {hits} de {total}")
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
        self._sm: dict[int, SequenceMatcher] = {}      # difflib por APU, perezoso
        self._por_token: dict[str, set[int]] = defaultdict(set)
        for i, (tn, tcs) in enumerate(zip(self._tok_nombre, self._tok_comp)):
            for t in tn.union(*tcs):
                self._por_token[t].add(i)
        # token -> (APU, tokens del componente) de cada componente que lo trae: un
        # jaccard >= 0.5 exige algún token en común, así que basta mirar estos.
        self._comp_por_token: dict[str, list[tuple[int, frozenset]]] = defaultdict(list)
        for i, tcs in enumerate(self._tok_comp):
            for tc in tcs:
                for t in tc:
                    self._comp_por_token[t].append((i, tc))
        # tipo de equipo -> APUs con algún componente de ese tipo.
        self._por_tipo: dict[str, set[int]] = defaultdict(set)
        for i, a in enumerate(apus):
            for n in a.componentes:
                tp = _tipo(n)
                if tp:
                    self._por_tipo[tp].add(i)

    def _hits(self, rc: list[tuple], shift: str) -> dict[int, int]:
        """APU -> cuántos materiales y equipos INVÍAS casan (`_casa`) con algún
        componente suyo."""
        hits: dict[int, int] = defaultdict(int)
        for c, tipo in rc:
            vistos: set[int] = set()
            for t in c:
                for i, x in self._comp_por_token.get(t, ()):
                    if (i not in vistos and self.apus[i].shift == shift
                            and jaccard(c, x) >= _JACCARD_COMPONENTE):
                        vistos.add(i)
            if tipo:
                vistos |= {i for i in self._por_tipo.get(tipo, ())
                           if self.apus[i].shift == shift}
            for i in vistos:
                hits[i] += 1
        return hits

    def _similitud(self, nd: str, i: int, jr: float) -> float:
        """`relevancia.similarity(descripcion, nombre del APU i)` con el trabajo de difflib
        sobre el nombre del APU (seq2) reutilizado entre renglones. Mismo valor: el orden
        de los argumentos del SequenceMatcher es el de `similarity`."""
        nb = self._norm[i]
        if not nd or not nb:
            return 0.0
        if nd == nb:
            return 1.0
        sm = self._sm.get(i)
        if sm is None:
            sm = self._sm[i] = SequenceMatcher(None)
            sm.set_seq2(nb)
        sm.set_seq1(nd)
        return 0.4 * sm.ratio() + 0.6 * jr

    def candidatos(self, descripcion: str, unidad: str, componentes: list[dict],
                   shift: str, top: int = 3) -> list[dict]:
        rt = tokens(descripcion)
        rc = _composicion_ref(componentes)
        ru = unidad_norm(unidad)
        nd, td = normalize(descripcion), _tokens_rel(descripcion)
        pre: set[int] = set()
        for t in rt.union(*(c for c, _tipo_c in rc)):
            pre |= self._por_token.get(t, set())
        # Primero lo barato, con una cota superior del puntaje; `similarity` (difflib, lo
        # caro) solo mientras la cota todavía pueda entrar al top. La cota de
        # `similarity` es exacta en sus tokens y usa `real_quick_ratio` (≥ ratio) en la
        # secuencia, así que el resultado es el del escaneo completo.
        hits_de = self._hits(rc, shift)
        baratos = []
        for i in pre:
            a = self.apus[i]
            if a.shift != shift:
                continue
            jac = jaccard(rt, self._tok_nombre[i])
            hits = hits_de.get(i, 0)
            comp = hits / len(rc) if rc else 0.0
            und = 1.0 if unidad_norm(a.unidad) == ru else 0.0
            nb, tb = self._norm[i], self._tok_rel[i]
            jr = 1.0
            if nd == nb:
                sim_max = 1.0
            else:
                tot = len(nd) + len(nb)
                rqr = 2 * min(len(nd), len(nb)) / tot if tot else 0.0
                jr = len(td & tb) / len(td | tb) if td and tb else 0.0
                sim_max = 0.4 * rqr + 0.6 * jr
            cota = 0.45 * (0.5 * sim_max + 0.5 * jac) + 0.40 * comp + 0.15 * und
            baratos.append((cota, i, jac, hits, comp, und, jr))
        baratos.sort(key=lambda b: -b[0])
        mejores: list[tuple] = []

        def evaluar(i, jac, hits, comp, und, jr):
            a = self.apus[i]
            nombre = 0.5 * self._similitud(nd, i, jr) + 0.5 * jac
            puntaje = 0.45 * nombre + 0.40 * comp + 0.15 * und
            mejores.append((puntaje, a.codigo, nombre, hits, und, a))
            mejores.sort(key=lambda m: (-m[0], m[1]))
            del mejores[top:]

        # Con el top ya lleno, una segunda cota más ajustada (`quick_ratio` >= ratio y
        # más barata) ordena a los que quedan: se evalúan primero los de cota mayor, el
        # top sube rápido y el resto cae por cota sin llegar a difflib. Un empate de
        # cota NO se salta (`<`), así que el orden de empates sigue siendo el de siempre.
        sm = SequenceMatcher(None)
        sm.set_seq2(nd)
        pendientes = []
        for cota, i, jac, hits, comp, und, jr in baratos:
            if len(mejores) < top:
                evaluar(i, jac, hits, comp, und, jr)
                continue
            if cota < mejores[-1][0]:
                break
            if nd == self._norm[i]:
                cota2 = cota
            else:
                sm.set_seq1(self._norm[i])
                cota2 = (0.45 * (0.5 * (0.4 * sm.quick_ratio() + 0.6 * jr) + 0.5 * jac)
                         + 0.40 * comp + 0.15 * und)
            if cota2 >= mejores[-1][0]:
                pendientes.append((cota2, i, jac, hits, comp, und, jr))
        pendientes.sort(key=lambda p: -p[0])
        for cota2, i, jac, hits, comp, und, jr in pendientes:
            if cota2 < mejores[-1][0]:
                break
            evaluar(i, jac, hits, comp, und, jr)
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
