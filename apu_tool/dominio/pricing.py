"""
Motor de precios determinístico.

Es el ÚNICO módulo que toca dinero. Toma un APU (su composición de insumos con
rendimientos) y calcula el costo unitario, llamando a los precios de la base de
insumos. Idea central del usuario: los APUs siempre llaman al precio vigente del
insumo; si el insumo no está en el catálogo, se usa el precio histórico embebido
en la composición como respaldo.

Este módulo NO se le pasa nunca a la IA.
"""
from __future__ import annotations

from apu_tool import config
from apu_tool.datos.almacen import Almacen
from apu_tool.dominio import cruce, transporte
from apu_tool.nucleo.models import (
    ApuComponent, CostedComponent,
    CALIDAD_SIN_PRECIO_CATALOGO, CALIDAD_SIN_PRECIO_LISTA,
    FUENTE_SIN_PRECIO_LISTA, FUENTE_SIN_RESPALDO,
)
from apu_tool.nucleo.redondeo import mul_redondeado


class PricingEngine:
    def __init__(self, almacen: Almacen, lista_id: int | None = None,
                 contexto: "transporte.ContextoProyecto | None" = None):
        self.alm = almacen
        # Normalizada UNA vez: dentro del motor la lista es siempre un int concreto,
        # así que no hay dos nociones de "Principal" (comparar el crudo contra None
        # se contradecía con el int() que hace la capa de datos ante un lista_id="1").
        # None => Principal (comportamiento de hoy).
        self._lista_id = config.LISTA_PRINCIPAL_ID if lista_id is None else int(lista_id)
        self._cache: dict[str, list] = {}          # codigo -> list[Insumo] candidatos
        self._comp_cache: dict[tuple, list] = {}   # (codigo, shift) -> list[ApuComponent]
        # Memo (codigo, shift) -> costo_unitario, POR INSTANCIA (no global).
        # Supone grafo de sub-APUs ACÍCLICO (los datos reales no tienen ciclos):
        # con un ciclo, el valor cacheado depende del camino de la primera pasada
        # (el borde que cerró el ciclo cayó a histórico). Aceptable porque un ciclo
        # es un error de datos; la guarda de ciclos garantiza terminación igual.
        self._apu_cost_cache: dict[tuple, float] = {}
        # Lo costeado de cada sub-APU, con la misma vida que `_apu_cost_cache`: es lo
        # que permite alertar un insumo malo que vive ADENTRO de un sub-APU sano.
        self._costeados: dict[tuple[str, str], list[CostedComponent]] = {}
        # Desviaciones del proyecto (distancias, peaje, ajustes). None = biblioteca
        # tal cual: el costeo es idéntico al de antes de esta feature.
        self._ctx = None if (contexto is None or contexto.vacio) else contexto
        # (apu, shift) -> códigos de acarreo que no se pudieron reescalar; los lee
        # alertas.py para avisar en vez de costear con la distancia equivocada.
        self._sin_distancia: dict[tuple[str, str], tuple[str, ...]] = {}
        # (apu, shift) -> categoría que le toca al PEAJE de ese APU, o None si tiene
        # fila de peaje y no se pudo determinar (acarreo sin clasificar, o dos
        # categorías). La clave existe solo si el APU tiene fila de peaje, así que
        # `None` y "no está" dicen cosas distintas y hay que distinguirlas.
        self._peaje_cat: dict[tuple[str, str], str | None] = {}
        # (apu, shift) cuya composición la biblioteca SÍ tenía pero las desviaciones
        # del proyecto la dejaron vacía. `_costear_row` lo necesita para distinguir
        # "el proyecto vació esto" de "la biblioteca no tiene nada" (ver
        # `vaciado_por_el_proyecto`).
        self._vaciados: set[tuple[str, str]] = set()

    @property
    def lista_id(self) -> int:
        """Solo lectura: mutarla con los cachés calientes mezclaría precios de una
        lista con la política de respaldo de otra, dando un total plausible y
        equivocado (una convención no basta; ver hallazgo de la revisión)."""
        return self._lista_id

    def _respalda_con_historico(self) -> bool:
        """Solo la lista Principal usa el precio histórico embebido como respaldo.

        En una lista de obra (NP) ese histórico es una tarifa CONTRACTUAL: usarlo
        sería costear el no previsto con el precio equivocado en silencio. Preferimos
        el $0 con alerta explícita (regla de negocio: nada en $0 pasa desapercibido)."""
        return self._lista_id == config.LISTA_PRINCIPAL_ID

    def _candidatos(self, codigo: str) -> list:
        if not codigo:
            return []
        if codigo not in self._cache:
            # SIEMPRE con el kwarg: en el único módulo que ve dinero, "qué es
            # Principal" lo decide `_lista_id` (normalizado en __init__), no el
            # default del callee. Ver `_precargar_lote`, que ya lo hacía así.
            self._cache[codigo] = self.alm.precios.get_candidatos(
                codigo, lista_id=self._lista_id)
        return self._cache[codigo]

    def sin_distancia(self, apu_codigo: str, shift: str) -> tuple[str, ...]:
        """Acarreos sin clasificar EN ESTE APU (no en su árbol).

        Es lo que se compara contra los componentes del ítem, así que tiene que ser
        solo lo propio: un código que además viva en un sub-APU sin clasificar no
        puede robarle la alerta a la línea de arriba, que quizá sí está bien."""
        return self._sin_distancia.get((apu_codigo, shift), ())

    def _hijos(self, clave: tuple[str, str]) -> list[tuple[str, str]]:
        """Sub-APUs directos de un APU según su composición efectiva cacheada."""
        return [(c.insumo_codigo, c.ref_shift or c.shift)
                for c in self._comp_cache.get(clave, ())
                if (c.tipo or "insumo") == "apu" and c.insumo_codigo]

    def _subapus(self, hijos, vistos: set):
        """Recorre el árbol de sub-APUs desde `hijos`, cada uno UNA vez (corta ciclos
        y no repite un sub-APU usado dos veces). Rinde en orden de descubrimiento, el
        mismo que tenía `sin_distancia_en_subapus` antes de compartir este recorrido."""
        pila: list[tuple[str, str]] = []

        def nuevos(claves):
            for sub in claves:
                if sub not in vistos:
                    vistos.add(sub)
                    pila.append(sub)
                    yield sub

        yield from nuevos(hijos)
        while pila:
            yield from nuevos(self._hijos(pila.pop()))

    @staticmethod
    def _hijos_costeados(costeados) -> list[tuple[str, str]]:
        """Sub-APUs de lo que SE COSTEÓ en el ítem (no de la biblioteca): así también
        se recorre una fila costeada con su composición guardada."""
        return [(c.insumo_codigo, c.ref_shift) for c in costeados
                if c.tipo == "apu" and c.insumo_codigo]

    def componentes_en_subapus(self, raiz: tuple[str, str], costeados
                               ) -> tuple[tuple[str, CostedComponent], ...]:
        """`(apu_del_sub, componente)` de todo lo costeado DENTRO de los sub-APUs del
        ítem. Qué alerta lo decide `alertas.motivo_componente`, no el motor."""
        return tuple((sub[0], c)
                     for sub in self._subapus(self._hijos_costeados(costeados), {raiz})
                     for c in self._costeados.get(sub, ()))

    def peaje_en_subapus(self, raiz: tuple[str, str], costeados) -> tuple[str, ...]:
        """Códigos de los sub-APUs del ítem cuyo peaje se costeó con el catálogo
        porque no se supo su categoría (ver `peaje_sin_categoria`)."""
        return tuple(sub[0]
                     for sub in self._subapus(self._hijos_costeados(costeados), {raiz})
                     if self.peaje_sin_categoria(*sub))

    def sin_distancia_en_subapus(self, apu_codigo: str,
                                 shift: str) -> tuple[tuple[str, str], ...]:
        """`(apu_del_sub, codigo)` de los acarreos sin clasificar que viven DENTRO del
        árbol de sub-APUs de este APU (sin incluirlo a él).

        La distancia al botadero vive dentro del sub-APU de escombros, así que su
        pendiente tiene que alertar en el ítem que lo usa — y diciendo en qué APU
        está, que es lo accionable. Recorre `_comp_cache`, que ya tiene el árbol."""
        raiz = (apu_codigo, shift)
        faltan = [(sub[0], cod)
                  for sub in self._subapus(self._hijos(raiz), {raiz})
                  for cod in self._sin_distancia.get(sub, ())]
        # dedup preservando el orden de aparición
        return tuple(dict.fromkeys(faltan))

    def peaje_sin_categoria(self, apu_codigo: str, shift: str) -> bool:
        """True si este APU tiene fila de peaje y NO se pudo saber de qué categoría es.

        Es lo que alerta: sin categoría el peaje se costea con el catálogo (igual que
        antes de esta feature) en vez de con el valor del proyecto, y eso tiene que
        verse. La clave no está cuando el APU no tiene peaje: ahí no hay nada que
        avisar."""
        clave = (apu_codigo, shift)
        return clave in self._peaje_cat and self._peaje_cat[clave] is None

    def vaciado_por_el_proyecto(self, apu_codigo: str, shift: str) -> bool:
        """True si la biblioteca SÍ tiene composición para este APU pero las
        desviaciones del proyecto la dejaron vacía (p. ej. el único componente era
        el peaje y el proyecto no tiene peaje).

        `_costear_row` lo necesita para NO caer al respaldo de la composición
        guardada del ítem: ese respaldo existe para un APU borrado de la biblioteca,
        y usarlo acá recobraría justo lo que el proyecto excluyó, al precio del
        catálogo y sin alerta."""
        return (apu_codigo, shift) in self._vaciados

    def claves_cargadas(self) -> list[tuple[str, str]]:
        """(código, turno) de todo lo que hay en el caché de composiciones, incluido
        el cierre de sub-APUs que trajo `precargar`. Lo usa la tabla de impacto para
        recorrer el árbol sin duplicar la BFS. Incluye claves con composición vacía
        (APU borrado/inexistente o vaciado por el proyecto, p.ej. un peaje quitado
        que era el único componente): el consumidor decide con la composición cruda
        en la mano, no acá."""
        return sorted(self._comp_cache.keys())

    @property
    def contexto(self):
        """Solo lectura: las desviaciones se fijan al construir el motor. Con los
        cachés calientes, cambiarlas mezclaría composiciones de dos proyectos y daría
        un total plausible y equivocado (mismo criterio que `lista_id`)."""
        return self._ctx

    def _efectivos(self, codigo: str, shift: str, crudos: list) -> list:
        """Composición EFECTIVA del proyecto (regla de transporte + ajustes).

        Se aplica ANTES de cachear, así el costeo, el memo de sub-APUs y la
        precarga en lote ven todos la misma composición: un solo camino."""
        if self._ctx is None or not crudos:
            # Sin composición no hay nada que desviar: un ajuste no puede INVENTAR
            # un APU. Si no, un APU borrado de la biblioteca dejaría de caer al
            # respaldo de `_costear_row` y costearía solo lo agregado, en silencio.
            return crudos
        pend = transporte.pendientes(crudos, codigo, shift, self._ctx.params,
                                     self._ctx.clasificacion)
        if pend:
            self._sin_distancia[(codigo, shift)] = pend
        efectivos = transporte.aplicar(crudos, codigo, shift, self._ctx.params,
                                       self._ctx.clasificacion, self._ctx.ajustes)
        # La categoría se guarda solo si la fila de peaje SOBREVIVIÓ a la regla: es
        # lo que el motor va a costear. Un peaje que el proyecto excluyó (las tres
        # categorías en "no hay peaje") no es un peaje "sin aplicar" — es uno que no
        # existe, y decir lo contrario tapaba la alerta del $0 con un motivo falso.
        if any(transporte.es_peaje(c) for c in efectivos):
            self._peaje_cat[(codigo, shift)] = transporte.categoria_del_peaje(
                crudos, codigo, shift, self._ctx.clasificacion)
        if not efectivos:
            # Había composición (crudos no vacío) y quedó en nada: el proyecto la
            # vació (p.ej. el único componente era el peaje y no hay peaje). Distinto
            # de un APU sin composición para empezar (ver `vaciado_por_el_proyecto`).
            self._vaciados.add((codigo, shift))
        return efectivos

    def components(self, codigo: str, shift: str) -> list:
        """Composición EFECTIVA de un APU, cacheada por (codigo, shift). Si
        `precargar` la trajo en lote, no toca la base."""
        clave = (codigo, shift)
        if clave not in self._comp_cache:
            self._comp_cache[clave] = self._efectivos(
                codigo, shift, self.alm.apus.get_components(codigo, shift))
        return self._comp_cache[clave]

    def precargar(self, claves_top) -> None:
        """Precarga en LOTE la composición del árbol de APUs (claves_top + cierre de
        sub-APUs) y los precios de todos sus insumos, en pocas consultas. Es puramente
        una optimización de I/O: llena los cachés que `components`/`_candidatos` ya usan,
        así el costeo posterior no cambia de resultado, solo evita el N+1 de round-trips.

        FAIL-SAFE: si el prefetch en lote falla por lo que sea (p.ej. un backend sin
        soporte batch), se descartan las cargas parciales y el costeo sigue con las
        consultas individuales (camino probado). Nunca rompe ni cambia el costo."""
        try:
            self._precargar_lote(claves_top)
        except Exception:
            self._comp_cache.clear()
            self._cache.clear()
            self._sin_distancia.clear()
            self._peaje_cat.clear()
            self._vaciados.clear()

    def _precargar_lote(self, claves_top) -> None:
        pendientes = {(str(c), s) for c, s in claves_top if c}
        while pendientes:
            cargados = self.alm.apus.get_components_bulk(list(pendientes))
            siguientes: set = set()
            for clave in pendientes:
                comps = self._efectivos(clave[0], clave[1], cargados.get(clave, []))
                self._comp_cache[clave] = comps
                for comp in comps:
                    if (comp.tipo or "insumo") == "apu" and comp.insumo_codigo:
                        sub = (comp.insumo_codigo, comp.ref_shift or comp.shift)
                        if sub not in self._comp_cache:
                            siguientes.add(sub)
            pendientes = siguientes
        codigos_ins = {comp.insumo_codigo for comps in self._comp_cache.values()
                       for comp in comps
                       if (comp.tipo or "insumo") != "apu" and comp.insumo_codigo}
        for cod, cands in self.alm.precios.get_candidatos_bulk(
                codigos_ins, lista_id=self._lista_id).items():
            self._cache.setdefault(cod, cands)

    def cost_component(self, comp: ApuComponent, _visitando: tuple = (),
                       apu_clave: tuple[str, str] | None = None) -> CostedComponent:
        """`apu_clave` es el (código, turno) del APU al que pertenece `comp`.

        Hace falta para el PEAJE, que toma el valor de la categoría del acarreo de SU
        APU: la fila de peaje sola no dice de qué categoría es. Se pasa explícito
        aunque `_visitando[-1]` lo tenga: tenerlo ahí es una casualidad de cómo se
        arma la guarda de ciclos, y apoyarse en eso es una trampa para el próximo
        cambio. Sin `apu_clave` el peaje cae al catálogo, que es el comportamiento
        conservador.
        """
        if (comp.tipo or "insumo") == "apu":
            return self._cost_subapu(comp, _visitando)
        if self._ctx is not None and transporte.es_peaje(comp):
            cat = self._peaje_cat.get(apu_clave) if apu_clave is not None else None
            valor = self._ctx.params.peaje_valor(cat) if cat is not None else None
            if valor:                      # 0/None => sigue el camino normal del catálogo
                return CostedComponent(
                    insumo_codigo=comp.insumo_codigo, insumo_nombre=comp.insumo_nombre,
                    unidad=comp.unidad, rendimiento=comp.rendimiento,
                    precio_unitario=float(valor), fuente_precio="peaje del proyecto",
                    costo=mul_redondeado(comp.rendimiento, float(valor)),
                    calidad_cruce="exacto", tipo="insumo", ref_shift="")
        r = cruce.resolver(self._candidatos(comp.insumo_codigo), comp.insumo_nombre)
        calidad = r.calidad.value
        if r.insumo is not None and not r.insumo.sin_precio:     # EXACTO o APROXIMADO, con tarifa
            # `not sin_precio` (no `precio > 0`): una tarifa de $0 puesta a propósito
            # (material del cliente) es un DATO, no una ausencia, y debe seguir
            # delatándose por la regla dura del $0 en alertas.py, no confundirse aquí
            # con "no hay fila de precio en esta lista".
            precio, fuente = r.insumo.precio, r.insumo.fuente_precio
        elif r.insumo is not None and self._respalda_con_historico():
            # Encontrado, pero SIN fila de precio en Principal (estado inalcanzable
            # antes de esta feature: insert_insumos/crear_insumo siempre escribían
            # fila en Principal). Seguimos usando el histórico para no dejar el total
            # en $0, pero con una calidad que SÍ alerta.
            precio, fuente, calidad = (
                comp.precio_unitario_hist, "histórico", CALIDAD_SIN_PRECIO_CATALOGO)
        elif self._respalda_con_historico():                    # AMBIGUO/HUERFANO en Principal
            precio, fuente = comp.precio_unitario_hist, "histórico"
        else:                                                   # lista NP: señal, no un número
            precio, fuente, calidad = 0.0, FUENTE_SIN_PRECIO_LISTA, CALIDAD_SIN_PRECIO_LISTA
        costo = mul_redondeado(comp.rendimiento, precio)
        return CostedComponent(
            insumo_codigo=comp.insumo_codigo, insumo_nombre=comp.insumo_nombre,
            unidad=comp.unidad, rendimiento=comp.rendimiento,
            precio_unitario=precio, fuente_precio=fuente, costo=costo,
            calidad_cruce=calidad, tipo="insumo", ref_shift="")

    def _fallback_historico(self, comp: ApuComponent, sub_shift: str, calidad: str) -> CostedComponent:
        """Respaldo de un sub-APU que no se puede costear por su árbol (ciclo o sin
        composición). En Principal usa `comp.precio_unitario_hist`; en una lista NP ese
        histórico es tarifa contractual, así que queda en 0 y lo delata la alerta.
        La `calidad` estructural (ciclo / apu_vacio) se CONSERVA: el problema real no es
        que falte el precio, es que el árbol está mal.

        FUENTE en la rama NP: "sin respaldo", no "sin precio en lista" — un sub-APU
        con ciclo o sin composición no puede tener tarifa en NINGUNA lista, así que
        decir "en lista" sería falso en la columna FUENTE del Excel."""
        if self._respalda_con_historico():
            precio, fuente = comp.precio_unitario_hist, "histórico"
        else:
            precio, fuente = 0.0, FUENTE_SIN_RESPALDO
        return CostedComponent(
            insumo_codigo=comp.insumo_codigo, insumo_nombre=comp.insumo_nombre,
            unidad=comp.unidad, rendimiento=comp.rendimiento,
            precio_unitario=precio, fuente_precio=fuente,
            costo=mul_redondeado(comp.rendimiento, precio), calidad_cruce=calidad,
            tipo="apu", ref_shift=sub_shift)

    def _cost_subapu(self, comp: ApuComponent, visitando: tuple) -> CostedComponent:
        sub_shift = comp.ref_shift or comp.shift
        clave = (comp.insumo_codigo, sub_shift)
        if clave in visitando:                                  # ciclo -> respaldo histórico
            return self._fallback_historico(comp, sub_shift, "ciclo")
        if not self.components(comp.insumo_codigo, sub_shift):   # sub-APU SIN composición -> histórico
            return self._fallback_historico(comp, sub_shift, "apu_vacio")
        unit = self._costo_unitario_apu(comp.insumo_codigo, sub_shift, visitando + (clave,))
        return CostedComponent(
            insumo_codigo=comp.insumo_codigo, insumo_nombre=comp.insumo_nombre,
            unidad=comp.unidad, rendimiento=comp.rendimiento,
            precio_unitario=unit, fuente_precio="APU",
            costo=mul_redondeado(comp.rendimiento, unit), calidad_cruce="apu",
            tipo="apu", ref_shift=sub_shift)

    def _costo_unitario_apu(self, codigo: str, shift: str, visitando: tuple) -> float:
        clave = (codigo, shift)
        if clave in self._apu_cost_cache:                       # memoización por pasada
            return self._apu_cost_cache[clave]
        costeados = [self.cost_component(c, visitando, (codigo, shift))
                     for c in self.components(codigo, shift)]
        total = sum(c.costo for c in costeados)
        self._apu_cost_cache[clave] = total
        self._costeados[clave] = costeados
        return total

    def cost_components(self, comps: list[ApuComponent], _visitando: tuple = (),
                        apu_clave: tuple[str, str] | None = None
                        ) -> tuple[list[CostedComponent], float]:
        costed = [self.cost_component(c, _visitando, apu_clave) for c in comps]
        total = sum(c.costo for c in costed)
        return costed, total

    def cost_apu(self, apu_codigo: str, shift: str) -> tuple[list[CostedComponent], float]:
        comps = self.components(apu_codigo, shift)
        seed = ((apu_codigo, shift),)                           # detecta auto-referencia nivel 1
        costed = [self.cost_component(c, seed, (apu_codigo, shift)) for c in comps]
        return costed, sum(c.costo for c in costed)
