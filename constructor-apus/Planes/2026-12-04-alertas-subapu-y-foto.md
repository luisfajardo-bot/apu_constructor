> Espejo automático — no editar aquí. Fuente: `docs/superpowers/plans/2026-12-04-alertas-subapu-y-foto.md`

# Alertas dentro de sub-APUs y en la foto congelada — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Que un insumo con problema de precio dentro de un sub-APU, un peaje sin categoría dentro de un sub-APU y el peaje sin categoría del APU propio alerten en la corrida **y** en el cuadro congelado.

**Architecture:** Se copia el patrón de la distancia (`sin_distancia_en_subapus` + campo en `AssembledApu` + guardado en la foto). El motor anota lo costeado de cada sub-APU y recorre el árbol desde los componentes que se costearon en el ítem; `alertas.py` tiene una sola regla (`motivo_componente`) para el primer nivel y para los sub-APUs.

**Tech Stack:** Python 3.14, pytest, SQLite (los tests usan `tmp_path`).

**Spec:** `docs/superpowers/specs/2026-12-04-alertas-subapu-y-foto-design.md`

**Rama:** `fix/alertas-subapu-y-foto` (ya creada). No hacer push.

**Reglas del repo que aplican:** español en nombres y mensajes; no romper lógica existente (la suite entera tiene que seguir verde); nunca meter alertas en un payload hacia la IA; no tocar `DATABASE_URL` / `TEST_DATABASE_URL`.

---

## Mapa de archivos

| Archivo | Cambio |
|---|---|
| `apu_tool/dominio/alertas.py` | `motivo_componente`, `costeo_en_subapus`, el bucle usa la regla única, texto de las alertas nuevas |
| `apu_tool/dominio/pricing.py` | `_costeados`, `_hijos`, `_subapus`, `componentes_en_subapus`, `peaje_en_subapus`; `sin_distancia_en_subapus` usa `_subapus` |
| `apu_tool/nucleo/models.py` | 2 campos en `AssembledApu` |
| `apu_tool/servicio/corridas.py` | llenar los campos en `_costear_row` y en el armado; guardarlos/leerlos en la foto |
| `apu_tool/servicio/consulta.py` | `_apu` cuenta lo de adentro de los sub-APUs |
| `tests/test_alertas_costeo.py` | casos de la regla única y del texto |
| `tests/test_pricing_alertas_subapu.py` | nuevo: motor |
| `tests/test_alertas_subapu_corrida.py` | nuevo: corrida, foto y chat de consulta |
| `CLAUDE.md` | una nota en la sección de costeo |

---

### Task 1: Una sola regla de "componente con alerta" (y NaN)

**Files:**
- Modify: `apu_tool/dominio/alertas.py`
- Test: `tests/test_alertas_costeo.py`

- [ ] **Step 1: Escribir las pruebas que fallan**

Agregar al final de `tests/test_alertas_costeo.py`:

```python
from apu_tool.dominio.alertas import motivo_componente


def test_motivo_componente_regla_unica():
    assert motivo_componente(_comp()) is None
    assert motivo_componente(_comp(costo=0.0, precio=0.0)) == "en $0"
    assert motivo_componente(_comp(calidad="ambiguo")) == "cruce ambiguo"
    assert motivo_componente(_comp(calidad="sin_precio_lista", costo=0.0, precio=0.0)) \
        == "sin precio en la lista"
    assert motivo_componente(_comp(calidad="apu")) is None      # sub-APU sano


def test_componente_nan_es_alerta_de_cero():
    # NaN no es > 0: antes `c.costo <= 0` lo dejaba pasar sin alerta.
    nan = float("nan")
    assert motivo_componente(_comp(costo=nan)) == "en $0"
    assert alertas_costeo(_ensamble([_comp(costo=nan)], 10.0)) == ["7 Cemento: en $0"]
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_alertas_costeo.py -q`
Expected: FAIL con `ImportError: cannot import name 'motivo_componente'`.

- [ ] **Step 3: Implementar**

En `apu_tool/dominio/alertas.py`, cambiar el import de modelos para traer `CostedComponent`:

```python
from apu_tool.nucleo.models import (
    AssembledApu, CostedComponent, MatchStatus, CALIDAD_SIN_PRECIO_CATALOGO,
    CALIDAD_SIN_PRECIO_LISTA,
)
```

Agregar debajo de `CALIDADES_CON_ALERTA`:

```python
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
```

Reemplazar el bucle de `alertas_costeo`:

```python
    for c in a.componentes:
        etiqueta = f"{c.insumo_codigo} {c.insumo_nombre}".strip()
        if c.calidad_cruce == CALIDAD_SIN_PRECIO_LISTA:
            motivos.append(f"{etiqueta}: sin precio en la lista")
        elif c.costo <= 0 or c.precio_unitario <= 0:        # regla dura: $0 siempre
            motivos.append(f"{etiqueta}: en $0")
        elif c.insumo_codigo in pendientes:
            motivos.append(f"{etiqueta}: distancia del proyecto no aplicada")
        elif c.calidad_cruce in _MOTIVO_CRUCE:
            motivos.append(f"{etiqueta}: {_MOTIVO_CRUCE[c.calidad_cruce]}")
```

por (mismo orden de prioridad: lista > $0 > distancia > cruce):

```python
    for c in a.componentes:
        etiqueta = f"{c.insumo_codigo} {c.insumo_nombre}".strip()
        motivo = motivo_componente(c)
        if motivo in (_SIN_PRECIO_LISTA, _EN_CERO):
            motivos.append(f"{etiqueta}: {motivo}")
        elif c.insumo_codigo in pendientes:
            motivos.append(f"{etiqueta}: distancia del proyecto no aplicada")
        elif motivo:
            motivos.append(f"{etiqueta}: {motivo}")
```

- [ ] **Step 4: Correr y ver que pasan (incluidas las viejas)**

Run: `python -m pytest tests/test_alertas_costeo.py tests/test_report_alertas_costeo.py tests/test_privacy_consulta.py -q`
Expected: todo PASS.

- [ ] **Step 5: Commit**

```bash
git add apu_tool/dominio/alertas.py tests/test_alertas_costeo.py
git commit -m "refactor(alertas): una sola regla de componente con alerta, y NaN alerta como \$0"
```

---

### Task 2: El motor anota lo costeado de cada sub-APU y recorre el árbol

**Files:**
- Modify: `apu_tool/dominio/pricing.py` (`__init__` ~l.41, `sin_distancia_en_subapus` ~l.93-116, `_costo_unitario_apu` ~l.318-326)
- Test: `tests/test_pricing_alertas_subapu.py` (nuevo)

- [ ] **Step 1: Escribir las pruebas que fallan**

Crear `tests/test_pricing_alertas_subapu.py`:

```python
"""El motor sabe qué se costeó DENTRO de los sub-APUs de un ítem (auditoría
2026-12-04, D-1): sin esto, un insumo sin precio adentro de un sub-APU no alertaba."""
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.dominio.pricing import PricingEngine
from apu_tool.dominio.transporte import ContextoProyecto
from apu_tool.nucleo.models import Apu, ApuComponent, Insumo, ParametrosProyecto

D = "DIURNO"


def _sub(apu, cod, nombre, rend=1.0):
    return ApuComponent(apu, D, cod, nombre, "UN", rend, 999.0, tipo="apu", ref_shift=D)


@pytest.fixture()
def alm(tmp_path):
    a = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    a.reset()
    a.precios.insert_insumos([
        Insumo("6140", "ACERO 60000 PSI", "KG", "MATERIAL", 3500.0, "PRECIO IDU"),
        Insumo("9", "CEMENTO GRIS", "KG", "MATERIAL", 900.0, "COSTO INTERNO"),
    ])
    a.apus.insert_apus([Apu("A", "PADRE", "M3", D), Apu("B", "HIJO", "M3", D)])
    a.apus.insert_components([
        _sub("A", "B", "HIJO", 2.0),
        ApuComponent("B", D, "6140", "ACERO 60000 PSI", "KG", 1.0, 3000.0),
        ApuComponent("B", D, "9", "CEMENTO GRIS", "KG", 1.0, 800.0),
    ])
    return a


def _calidades(pares):
    return [(sub, c.insumo_codigo, c.calidad_cruce) for sub, c in pares]


def test_lista_np_insumo_sin_tarifa_dentro_del_subapu(alm):
    lid = alm.precios.crear_lista("NP Calle 13")
    iid = alm.precios.get_candidatos("6140")[0].id
    alm.precios.set_precio_por_id(iid, 4200.0, "ACTA NP", lista_id=lid)
    motor = PricingEngine(alm, lista_id=lid)
    costed, total = motor.cost_apu("A", D)
    assert total > 0 and costed[0].calidad_cruce == "apu"    # arriba se ve sano
    assert ("B", "9", "sin_precio_lista") in _calidades(
        motor.componentes_en_subapus(("A", D), costed))


def test_sub_sub_apu_huerfano_en_principal(alm):
    alm.apus.insert_apus([Apu("C", "ABUELO", "M3", D)])
    alm.apus.insert_components([
        _sub("C", "A", "PADRE"),
        ApuComponent("B", D, "0000", "INSUMO INEXISTENTE", "UN", 1.0, 700.0)])
    motor = PricingEngine(alm)
    costed, _ = motor.cost_apu("C", D)
    assert ("B", "0000", "huerfano") in _calidades(
        motor.componentes_en_subapus(("C", D), costed))


def test_subapu_usado_dos_veces_aparece_una_vez(alm):
    alm.apus.insert_components([_sub("A", "B", "HIJO", 5.0)])   # segunda línea con B
    motor = PricingEngine(alm)
    costed, _ = motor.cost_apu("A", D)
    pares = motor.componentes_en_subapus(("A", D), costed)
    assert [c.insumo_codigo for _s, c in pares] == ["6140", "9"]


def test_ciclo_no_cuelga_y_se_ve(alm):
    alm.apus.insert_components([_sub("B", "A", "PADRE")])      # A -> B -> A
    motor = PricingEngine(alm)
    costed, _ = motor.cost_apu("A", D)
    assert ("B", "A", "ciclo") in _calidades(motor.componentes_en_subapus(("A", D), costed))


def test_siembra_desde_lo_costeado_no_desde_la_biblioteca(alm):
    # El APU "X" no existe en la biblioteca: la fila se costea con su composición
    # guardada. El recorrido igual tiene que bajar a B.
    alm.apus.insert_components([
        ApuComponent("B", D, "0000", "INSUMO INEXISTENTE", "UN", 1.0, 700.0)])
    motor = PricingEngine(alm)
    costed, _ = motor.cost_components([_sub("X", "B", "HIJO")], (("X", D),), ("X", D))
    assert ("B", "0000", "huerfano") in _calidades(
        motor.componentes_en_subapus(("X", D), costed))


def test_sin_subapus_no_hay_nada(alm):
    motor = PricingEngine(alm)
    costed, _ = motor.cost_apu("B", D)
    assert motor.componentes_en_subapus(("B", D), costed) == ()
    assert motor.peaje_en_subapus(("B", D), costed) == ()


def test_peaje_sin_categoria_dentro_de_un_subapu(tmp_path):
    a = Almacen(tmp_path / "p.db", tmp_path / "a.db", tmp_path / "c.db")
    a.reset()
    a.precios.insert_insumos([
        Insumo("7462", "TRANSPORTE DE PETREOS", "M3-KM", "TRANSPORTES", 1000.0,
               "COSTO INTERNO"),
        Insumo("INT3", "PEAJE", "GLB", "", 8000.0, "COSTO INTERNO")])
    a.apus.insert_apus([Apu("P", "PADRE", "M3", D), Apu("S", "ACARREO", "M3", D)])
    a.apus.insert_components([
        _sub("P", "S", "ACARREO"),
        ApuComponent("S", D, "7462", "TRANSPORTE DE PETREOS", "M3-KM", 20.0, 1000.0),
        ApuComponent("S", D, "INT3", "PEAJE", "GLB", 1.0, 8000.0)])
    ctx = ContextoProyecto(
        params=ParametrosProyecto(km_granulares=32, peaje_granulares_aplica=True,
                                  peaje_granulares_valor=12400),
        clasificacion={})                                 # nada clasificado
    motor = PricingEngine(a, contexto=ctx)
    costed, _ = motor.cost_apu("P", D)
    assert motor.peaje_sin_categoria("P", D) is False     # P no tiene peaje propio
    assert motor.peaje_en_subapus(("P", D), costed) == ("S",)
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_pricing_alertas_subapu.py -q`
Expected: FAIL con `AttributeError: 'PricingEngine' object has no attribute 'componentes_en_subapus'`.

- [ ] **Step 3: Implementar**

En `apu_tool/dominio/pricing.py`:

(a) En `__init__`, justo debajo de `self._apu_cost_cache: dict[tuple, float] = {}`:

```python
        # Lo costeado de cada sub-APU, con la misma vida que `_apu_cost_cache`: es lo
        # que permite alertar un insumo malo que vive ADENTRO de un sub-APU sano.
        self._costeados: dict[tuple[str, str], list[CostedComponent]] = {}
```

(b) Reemplazar el cuerpo de `sin_distancia_en_subapus` (deja el docstring) por:

```python
        raiz = (apu_codigo, shift)
        faltan = [(sub[0], cod)
                  for sub in self._subapus(self._hijos(raiz), {raiz})
                  for cod in self._sin_distancia.get(sub, ())]
        # dedup preservando el orden de aparición
        return tuple(dict.fromkeys(faltan))
```

y agregar, justo antes de `sin_distancia_en_subapus`:

```python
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
```

(c) Reemplazar el cuerpo de `_costo_unitario_apu` por:

```python
        clave = (codigo, shift)
        if clave in self._apu_cost_cache:                       # memoización por pasada
            return self._apu_cost_cache[clave]
        costeados = [self.cost_component(c, visitando, (codigo, shift))
                     for c in self.components(codigo, shift)]
        total = sum(c.costo for c in costeados)
        self._apu_cost_cache[clave] = total
        self._costeados[clave] = costeados
        return total
```

- [ ] **Step 4: Correr las nuevas y la regresión del recorrido de distancia**

Run: `python -m pytest tests/test_pricing_alertas_subapu.py tests/test_transporte_pricing.py tests/test_pricing_subapu.py tests/test_pricing_subapu_vacio.py tests/test_pricing_lista.py -q`
Expected: todo PASS (las de `test_transporte_pricing` prueban que `sin_distancia_en_subapus` da lo mismo que antes).

- [ ] **Step 5: Commit**

```bash
git add apu_tool/dominio/pricing.py tests/test_pricing_alertas_subapu.py
git commit -m "feat(pricing): el motor sabe que se costeo dentro de los sub-APUs del item"
```

---

### Task 3: El ítem trae lo de adentro y `alertas_costeo` lo dice

**Files:**
- Modify: `apu_tool/nucleo/models.py` (debajo de `peaje_sin_categoria: bool = False`, ~l.387)
- Modify: `apu_tool/dominio/alertas.py`
- Test: `tests/test_alertas_costeo.py`

- [ ] **Step 1: Escribir las pruebas que fallan**

Agregar al final de `tests/test_alertas_costeo.py`:

```python
from apu_tool.dominio.alertas import costeo_en_subapus


def test_costeo_en_subapus_clasifica_y_deduplica():
    malo = _comp(calidad="sin_precio_lista", costo=0.0, precio=0.0)
    pares = (("4859", malo), ("4859", _comp()), ("4859", malo))
    assert costeo_en_subapus(pares) == (("4859", "7 Cemento", "sin precio en la lista"),)


def test_alerta_de_insumo_dentro_de_subapu():
    a = _ensamble([_comp()], 10.0)
    a.costeo_en_subapus = (("4859", "3017 TRANSPORTE", "sin precio en la lista"),)
    assert alertas_costeo(a) == [
        "3017 TRANSPORTE: sin precio en la lista (en el sub-APU 4859)"]


def test_alerta_de_peaje_dentro_de_subapu():
    a = _ensamble([_comp()], 10.0)
    a.peaje_en_subapus = ("4859",)
    assert alertas_costeo(a) == ["peaje del proyecto no aplicado (en el sub-APU 4859)"]
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_alertas_costeo.py -q`
Expected: FAIL con `ImportError: cannot import name 'costeo_en_subapus'`.

- [ ] **Step 3: Implementar**

En `apu_tool/nucleo/models.py`, debajo de `peaje_sin_categoria: bool = False`:

```python
    # Lo que alerta DENTRO de los sub-APUs del ítem (auditoría 2026-12-04, D-1). Viaja
    # ya clasificado (texto, sin montos) para que la foto congelada lo conserve tal
    # cual se vio. Default vacío: fotos viejas, CLI/GUI y costo a mano no cambian.
    costeo_en_subapus: tuple[tuple[str, str, str], ...] = ()   # (apu_sub, etiqueta, motivo)
    peaje_en_subapus: tuple[str, ...] = ()                      # apu_sub con peaje sin categoría
```

En `apu_tool/dominio/alertas.py`, debajo de `motivo_componente`:

```python
def costeo_en_subapus(pares) -> tuple[tuple[str, str, str], ...]:
    """De `PricingEngine.componentes_en_subapus` a `(apu_sub, etiqueta, motivo)`,
    solo lo que alerta, sin repetidos y en orden."""
    filas = []
    for apu_sub, c in pares:
        motivo = motivo_componente(c)
        if motivo:
            filas.append((apu_sub, f"{c.insumo_codigo} {c.insumo_nombre}".strip(), motivo))
    return tuple(dict.fromkeys(filas))
```

En `alertas_costeo`, justo después del bucle `for apu_sub, cod in a.en_subapus:` y antes de `if a.peaje_sin_categoria:`:

```python
    # Insumos con problema de precio DENTRO de un sub-APU: el sub-APU suma > 0 y
    # arriba se ve sano, así que sin esto el ítem salía subcosteado en silencio.
    for apu_sub, etiqueta, motivo in a.costeo_en_subapus:
        motivos.append(f"{etiqueta}: {motivo} (en el sub-APU {apu_sub})")
    for apu_sub in a.peaje_en_subapus:
        motivos.append(f"peaje del proyecto no aplicado (en el sub-APU {apu_sub})")
```

- [ ] **Step 4: Correr y ver que pasan**

Run: `python -m pytest tests/test_alertas_costeo.py tests/test_report_alertas_costeo.py -q`
Expected: todo PASS.

- [ ] **Step 5: Commit**

```bash
git add apu_tool/nucleo/models.py apu_tool/dominio/alertas.py tests/test_alertas_costeo.py
git commit -m "feat(alertas): el item dice que insumo falla dentro de un sub-APU"
```

---

### Task 4: La corrida llena los campos (activa y armado)

**Files:**
- Modify: `apu_tool/servicio/corridas.py` (import ~l.25; armado ~l.309-312; `_costear_row` ~l.713-718)
- Test: `tests/test_alertas_subapu_corrida.py` (nuevo)

- [ ] **Step 1: Escribir las pruebas que fallan**

Crear `tests/test_alertas_subapu_corrida.py`:

```python
"""Las alertas de lo que vive dentro de un sub-APU llegan a la corrida, sobreviven a
la foto congelada y al cuadro (auditoría 2026-12-04, D-1 y D-2)."""
import openpyxl
import pytest

from apu_tool.datos.almacen import Almacen
from apu_tool.nucleo.models import (
    Apu, ApuComponent, Insumo, LicitacionItem, ParametrosProyecto)
from apu_tool.servicio import corridas as svc

D = "DIURNO"


def _item():
    return [LicitacionItem(item="1", descripcion="MURO", unidad="M3", cantidad=1,
                           precio_contractual=100000.0, shift=D)]


@pytest.fixture()
def alm_np(tmp_path):
    """A usa el sub-APU B; B tiene acero (con tarifa NP) y cemento (sin tarifa NP)."""
    a = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                corridas_path=tmp_path / "c.db")
    a.init_schema()
    a.precios.insert_insumos([
        Insumo("6140", "ACERO 60000 PSI", "KG", "MATERIAL", 3500.0, "PRECIO IDU"),
        Insumo("9", "CEMENTO GRIS", "KG", "MATERIAL", 900.0, "COSTO INTERNO")])
    a.apus.insert_apus([Apu("A", "MURO", "M3", D), Apu("B", "CONCRETO", "M3", D)])
    a.apus.insert_components([
        ApuComponent("A", D, "B", "CONCRETO", "M3", 1.0, 999.0, tipo="apu", ref_shift=D),
        ApuComponent("B", D, "6140", "ACERO 60000 PSI", "KG", 1.0, 3000.0),
        ApuComponent("B", D, "9", "CEMENTO GRIS", "KG", 1.0, 800.0)])
    lid = a.precios.crear_lista("NP Calle 13")
    iid = a.precios.get_candidatos("6140")[0].id
    a.precios.set_precio_por_id(iid, 4200.0, "ACTA NP", lista_id=lid)
    return a, lid


def _corrida_np(alm, lid):
    cid = svc.construir_corrida(alm, "lic.xlsx", _item(), D, False, lista_precios_id=lid)
    svc.confirmar_item(alm, cid, 0, "A", D)
    return cid


_LINEA_NP = "9 CEMENTO GRIS: sin precio en la lista (en el sub-APU B)"


def test_corrida_np_alerta_insumo_sin_tarifa_dentro_del_subapu(alm_np):
    alm, lid = alm_np
    cid = _corrida_np(alm, lid)
    alertas = svc.vista_corrida(alm, cid)["items"][0]["alertas_costeo"]
    assert _LINEA_NP in alertas, alertas
```

- [ ] **Step 2: Correr y ver que falla**

Run: `python -m pytest tests/test_alertas_subapu_corrida.py -q`
Expected: FAIL en el `assert _LINEA_NP in alertas` (la lista viene vacía o sin esa línea).

- [ ] **Step 3: Implementar**

En `apu_tool/servicio/corridas.py`, cambiar el import:

```python
from apu_tool.dominio.alertas import alertas_costeo, costeo_en_subapus
```

En `_costear_row`, reemplazar el cierre del `return AssembledApu(...)`:

```python
        sin_distancia=pricing.sin_distancia(row.apu_codigo or "", row.shift),
        en_subapus=pricing.sin_distancia_en_subapus(row.apu_codigo or "", row.shift),
        peaje_sin_categoria=pricing.peaje_sin_categoria(row.apu_codigo or "", row.shift))
```

por:

```python
        sin_distancia=pricing.sin_distancia(row.apu_codigo or "", row.shift),
        en_subapus=pricing.sin_distancia_en_subapus(row.apu_codigo or "", row.shift),
        peaje_sin_categoria=pricing.peaje_sin_categoria(row.apu_codigo or "", row.shift),
        costeo_en_subapus=costeo_en_subapus(
            pricing.componentes_en_subapus(clave_apu, costed)),
        peaje_en_subapus=pricing.peaje_en_subapus(clave_apu, costed))
```

En el armado (función que hace `ens = assembler.assemble_item(item, result)`, ~l.309), reemplazar:

```python
    ens.sin_distancia = assembler.pricing.sin_distancia(ens.apu_codigo or "", ens.shift)
    ens.en_subapus = assembler.pricing.sin_distancia_en_subapus(
        ens.apu_codigo or "", ens.shift)
```

por:

```python
    motor, clave = assembler.pricing, (ens.apu_codigo or "", ens.shift)
    ens.sin_distancia = motor.sin_distancia(*clave)
    ens.en_subapus = motor.sin_distancia_en_subapus(*clave)
    ens.peaje_sin_categoria = motor.peaje_sin_categoria(*clave)    # antes faltaba
    ens.costeo_en_subapus = costeo_en_subapus(
        motor.componentes_en_subapus(clave, ens.componentes))
    ens.peaje_en_subapus = motor.peaje_en_subapus(clave, ens.componentes)
```

- [ ] **Step 4: Correr y ver que pasa**

Run: `python -m pytest tests/test_alertas_subapu_corrida.py tests/test_transporte_corridas.py -q`
Expected: todo PASS.

- [ ] **Step 5: Commit**

```bash
git add apu_tool/servicio/corridas.py tests/test_alertas_subapu_corrida.py
git commit -m "feat(corridas): la fila alerta lo que falla dentro de sus sub-APUs"
```

---

### Task 5: La foto congelada conserva las alertas (D-2)

**Files:**
- Modify: `apu_tool/servicio/corridas.py` (`_assembled_desde_snapshot` ~l.723-737; payload de `congelar` ~l.1002)
- Test: `tests/test_alertas_subapu_corrida.py`

- [ ] **Step 1: Escribir las pruebas que fallan**

Agregar al final de `tests/test_alertas_subapu_corrida.py`:

```python
def _texto_alertas(path):
    ws = openpyxl.load_workbook(path)["ALERTAS"]
    return "\n".join(str(c.value) for row in ws.iter_rows() for c in row
                     if c.value is not None)


def test_la_foto_conserva_la_alerta_del_subapu(alm_np):
    alm, lid = alm_np
    cid = _corrida_np(alm, lid)
    out = svc.generar_cuadro(alm, cid)                  # congela antes de escribir
    assert alm.corridas.get_corrida(cid).modo == "congelada"
    assert _LINEA_NP in svc.vista_corrida(alm, cid)["items"][0]["alertas_costeo"]
    assert "sin precio en la lista (en el sub-APU B)" in _texto_alertas(out)


@pytest.fixture()
def alm_peaje(tmp_path):
    """4390 tiene acarreo SIN clasificar y peaje: el peaje no sabe su categoría."""
    a = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                corridas_path=tmp_path / "c.db")
    a.init_schema()
    a.precios.insert_insumos([
        Insumo("7462", "TRANSPORTE DE PETREOS", "M3-KM", "TRANSPORTES", 1000.0,
               "COSTO INTERNO"),
        Insumo("INT3", "PEAJE", "GLB", "", 8000.0, "COSTO INTERNO")])
    a.apus.insert_apus([Apu("4390", "RELLENO", "M3", D)])
    a.apus.insert_components([
        ApuComponent("4390", D, "7462", "TRANSPORTE DE PETREOS", "M3-KM", 26.25, 1000.0),
        ApuComponent("4390", D, "INT3", "PEAJE", "GLB", 1.0, 8000.0)])
    proyecto = a.carpetas.crear("Metro")
    a.carpetas.set_parametros(ParametrosProyecto(
        carpeta_id=proyecto, km_granulares=32, peaje_granulares_aplica=True,
        peaje_granulares_valor=12400))
    cid = svc.construir_corrida(a, "lic.xlsx", _item(), D, False, carpeta_id=proyecto)
    svc.confirmar_item(a, cid, 0, "4390", D)
    return a, cid


_PEAJE = "peaje del proyecto no aplicado"


def test_la_foto_conserva_la_alerta_de_peaje(alm_peaje):
    alm, cid = alm_peaje
    assert any(_PEAJE in x for x in svc.vista_corrida(alm, cid)["items"][0]["alertas_costeo"])
    out = svc.generar_cuadro(alm, cid)
    assert any(_PEAJE in x for x in svc.vista_corrida(alm, cid)["items"][0]["alertas_costeo"])
    assert _PEAJE in _texto_alertas(out)


def test_una_foto_vieja_sin_los_campos_abre_igual(alm_np):
    alm, lid = alm_np
    cid = _corrida_np(alm, lid)
    row = alm.corridas.get_items(cid)[0]
    ens = svc._assembled_desde_snapshot(row, {"composicion": [], "costo_unitario": 10.0})
    assert ens.peaje_sin_categoria is False
    assert ens.costeo_en_subapus == () and ens.peaje_en_subapus == ()
```

- [ ] **Step 2: Correr y ver que fallan**

Run: `python -m pytest tests/test_alertas_subapu_corrida.py -q`
Expected: `test_la_foto_conserva_la_alerta_del_subapu` y `test_la_foto_conserva_la_alerta_de_peaje` FAIL (la alerta desaparece tras congelar); `test_una_foto_vieja...` PASS (los defaults ya existen; queda como red).

- [ ] **Step 3: Implementar**

En `congelar`, en el `payload`, reemplazar:

```python
            "sin_distancia": ens.sin_distancia, "en_subapus": ens.en_subapus,
            **ctx_congelado}
```

por:

```python
            "sin_distancia": ens.sin_distancia, "en_subapus": ens.en_subapus,
            # Mismo motivo: sin esto el peaje sin categoría y lo que falla dentro de
            # un sub-APU alertaban en la corrida activa y desaparecían del cuadro.
            "peaje_sin_categoria": ens.peaje_sin_categoria,
            "costeo_en_subapus": ens.costeo_en_subapus,
            "peaje_en_subapus": ens.peaje_en_subapus,
            **ctx_congelado}
```

En `_assembled_desde_snapshot`, reemplazar el cierre:

```python
        sin_distancia=tuple(snap.get("sin_distancia", ())),
        en_subapus=tuple(tuple(par) for par in snap.get("en_subapus", ())))
```

por:

```python
        sin_distancia=tuple(snap.get("sin_distancia", ())),
        en_subapus=tuple(tuple(par) for par in snap.get("en_subapus", ())),
        # Una foto de antes de 2026-12-04 no los trae: queda como se congeló.
        peaje_sin_categoria=bool(snap.get("peaje_sin_categoria", False)),
        costeo_en_subapus=tuple(tuple(f) for f in snap.get("costeo_en_subapus", ())),
        peaje_en_subapus=tuple(snap.get("peaje_en_subapus", ())))
```

- [ ] **Step 4: Correr y ver que pasan**

Run: `python -m pytest tests/test_alertas_subapu_corrida.py tests/test_transporte_corridas.py -q`
Expected: todo PASS.

- [ ] **Step 5: Commit**

```bash
git add apu_tool/servicio/corridas.py tests/test_alertas_subapu_corrida.py
git commit -m "fix(corridas): la foto congelada conserva el peaje sin categoria y lo de los sub-APUs"
```

---

### Task 6: El chat de consulta cuenta lo de adentro

**Files:**
- Modify: `apu_tool/servicio/consulta.py` (import l.20; `_apu` ~l.116-132)
- Test: `tests/test_alertas_subapu_corrida.py`

- [ ] **Step 1: Escribir la prueba que falla**

Agregar al final de `tests/test_alertas_subapu_corrida.py`:

```python
def test_chat_de_consulta_cuenta_lo_de_adentro_del_subapu(tmp_path):
    from apu_tool.servicio.consulta import resolver
    a = Almacen(precios_path=tmp_path / "p.db", apus_path=tmp_path / "a.db",
                corridas_path=tmp_path / "c.db")
    a.init_schema()
    a.apus.insert_apus([Apu("A", "MURO", "M3", D), Apu("B", "CONCRETO", "M3", D)])
    a.apus.insert_components([
        ApuComponent("A", D, "B", "CONCRETO", "M3", 1.0, 999.0, tipo="apu", ref_shift=D),
        # huérfano en Principal: cae al histórico (700 > 0) pero alerta
        ApuComponent("B", D, "0000", "INSUMO INEXISTENTE", "UN", 1.0, 700.0)])
    assert "revisar: 1 de 2 componentes" in resolver(a, "{{costo:apu:A|DIURNO}}")
```

- [ ] **Step 2: Correr y ver que falla**

Run: `python -m pytest tests/test_alertas_subapu_corrida.py::test_chat_de_consulta_cuenta_lo_de_adentro_del_subapu -q`
Expected: FAIL (hoy sale el costo sin "revisar").

- [ ] **Step 3: Implementar**

En `apu_tool/servicio/consulta.py`, cambiar el import:

```python
from apu_tool.dominio.alertas import motivo_componente
```

En `_apu`, reemplazar:

```python
        malos = sum(1 for c in costeados
                    if c.costo <= 0 or c.calidad_cruce in CALIDADES_CON_ALERTA)
        if total <= 0:
            return "sin costo: sus componentes no tienen precio"
        nota = (f" (revisar: {malos} de {len(costeados)} componentes con alerta de "
                "costeo)") if malos else ""
```

por:

```python
        # Lo de adentro de los sub-APUs cuenta: un sub-APU que suma > 0 puede esconder
        # un insumo sin precio (auditoría 2026-12-04, D-1).
        adentro = self._pricing.componentes_en_subapus((codigo, turno.upper()), costeados)
        todos = list(costeados) + [c for _sub, c in adentro]
        malos = sum(1 for c in todos if motivo_componente(c))
        if total <= 0:
            return "sin costo: sus componentes no tienen precio"
        nota = (f" (revisar: {malos} de {len(todos)} componentes con alerta de "
                "costeo)") if malos else ""
```

`CALIDADES_CON_ALERTA` se queda en `alertas.py`: lo usa `tests/test_privacy_consulta.py`.

- [ ] **Step 4: Correr y ver que pasan**

Run: `python -m pytest tests/test_alertas_subapu_corrida.py tests/test_consulta_resolver.py tests/test_consulta_chat_motor.py tests/test_privacy_consulta.py -q`
Expected: todo PASS.

- [ ] **Step 5: Commit**

```bash
git add apu_tool/servicio/consulta.py tests/test_alertas_subapu_corrida.py
git commit -m "fix(consulta): el costo de un APU avisa lo que falla dentro de sus sub-APUs"
```

---

### Task 7: Documentación y suite completa

**Files:**
- Modify: `CLAUDE.md` (sección "Datos", justo después del bullet "**El peaje es de la caseta, no del proyecto.**")

- [ ] **Step 1: Agregar la nota a CLAUDE.md**

Insertar como bullet nuevo después del bullet "El peaje es de la caseta, no del proyecto.":

```markdown
- **Alertas dentro de sub-APUs (2026-12-04).** Un sub-APU que suma > 0 puede esconder
  un insumo sin precio, ambiguo, huérfano, un sub-sub-APU vacío o un ciclo, y un peaje
  sin categoría. El motor anota lo costeado de cada sub-APU (`_costeados`, misma vida
  que `_apu_cost_cache`) y lo recorre desde los componentes que **se costearon en el
  ítem**, no desde la biblioteca (una fila sin APU en la biblioteca se costea con su
  composición guardada). Qué alerta lo decide UNA regla, `alertas.motivo_componente`,
  para el primer nivel y para lo de adentro. Viaja en `AssembledApu.costeo_en_subapus`
  y `peaje_en_subapus` y se guarda en la foto con `peaje_sin_categoria`, que antes se
  perdía al congelar. Las fotos anteriores no se recalculan.
```

- [ ] **Step 2: Correr la suite completa**

Run: `python -m pytest tests/ -q -p no:cacheprovider`
Expected: 0 failed (línea base antes de esta rama: 1941 passed, 41 skipped; ahora ~1959 passed, 41 skipped).

- [ ] **Step 3: Commit**

```bash
git add CLAUDE.md
git commit -m "docs: alertas dentro de sub-APUs y en la foto congelada"
```
