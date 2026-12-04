> Espejo automático — no editar aquí. Fuente: `docs/superpowers/specs/2026-12-04-alertas-subapu-y-foto-design.md`

# Alertas de costeo dentro de sub-APUs y en la foto congelada

Fecha: 2026-12-04 · Rama: `fix/alertas-subapu-y-foto` · Origen: auditoría
`docs/auditoria-codigo-2026-12-04.md`, hallazgos D-1 y D-2 (y el Bajo de NaN en
`alertas.py:42`). Completa `2026-07-10-costeo-cero-alertas-design.md`,
`2026-08-26-distancias-transporte-proyecto-design.md` y
`2026-09-21-peaje-por-categoria-design.md`, que dejaron estos huecos.

## Problema

Tres caminos por los que un ítem sale con un costo incompleto **sin alerta** (subcosteo
silencioso, la regla "nada en $0"):

1. **D-1. Insumo con problema dentro de un sub-APU.** `PricingEngine._costo_unitario_apu`
   suma los costos de la composición del sub-APU y descarta la calidad del cruce de cada
   componente; el componente sub-APU sale con `calidad_cruce="apu"`. `alertas_costeo`
   solo mira el primer nivel. Si adentro hay un insumo sin tarifa en una lista NP
   (`sin_precio_lista`, costeado en $0), uno ambiguo, huérfano, `sin_precio_catalogo`,
   un sub-sub-APU vacío o un ciclo, el sub-APU igual suma > 0 y el ítem no alerta.
2. **Peaje sin categoría dentro de un sub-APU.** `cost_component` costea el peaje de un
   sub-APU con la categoría de SU APU (`apu_clave` = el sub-APU). Si no se pudo
   determinar, cae al catálogo; pero `peaje_sin_categoria` solo se consulta para el APU
   de arriba.
3. **D-2. La foto congelada pierde la alerta de peaje.** `congelar` guarda
   `sin_distancia` y `en_subapus` en el snapshot pero no `peaje_sin_categoria`, y
   `_assembled_desde_snapshot` no lo lee. La alerta se ve en la corrida activa y
   desaparece del cuadro, que se arma desde la foto.

Además el armado (`corridas.py` ~311) completa `sin_distancia`/`en_subapus` en el ítem
pero no `peaje_sin_categoria`.

## Decisión

Se sigue el patrón que ya existe para la distancia (`sin_distancia` +
`sin_distancia_en_subapus` + campo en `AssembledApu` + guardado en la foto). La alerta se
lee **una línea por insumo**, nombrando el sub-APU donde vive:

```
3017 TRANSPORTE VOLQUETA: sin precio en la lista (en el sub-APU 4859)
2210 CEMENTO GRIS: en $0 (en el sub-APU 4859)
peaje del proyecto no aplicado (en el sub-APU 4859)
```

Descartados: subir "la peor calidad" al componente sub-APU (pierde qué insumo falla y
cambia `calidad_cruce="apu"`, del que depende otro código) y que `alertas_costeo` recorra
el árbol (no tiene el motor; ver el comentario de `AssembledApu` en `models.py`).

## Diseño

### 1. Una sola regla de "componente con alerta" (`dominio/alertas.py`)

Nueva función pública `motivo_componente(c: CostedComponent) -> str | None` con la regla
que hoy vive inline en el bucle de `alertas_costeo`, menos la rama de distancia (que
depende de los pendientes del ítem y se sigue resolviendo en el bucle):

- `calidad_cruce == sin_precio_lista` → `"sin precio en la lista"`
- `not (c.costo > 0 and c.precio_unitario > 0)` → `"en $0"` (atrapa también NaN; hoy
  `c.costo <= 0` no lo atrapa)
- `calidad_cruce in _MOTIVO_CRUCE` → su texto
- si no, `None`

El bucle de primer nivel pasa a usarla, conservando el orden de prioridad actual:
`sin_precio_lista` > `$0` > distancia pendiente > cruce. Con componentes finitos el
resultado es idéntico al de hoy.

### 2. Motor (`dominio/pricing.py`)

- `_costo_unitario_apu` guarda, además del total, la lista de `CostedComponent` del
  sub-APU en `self._costeados[(codigo, turno)]`. Se llena en el mismo punto y con la
  misma vida que `_apu_cost_cache` (memoizado por pasada), así que no se recostea nada.
- Iterador privado `_subapus(semillas)`: recorre el árbol de sub-APUs en `_comp_cache`
  a partir de claves `(codigo, turno)` dadas, visitando cada sub-APU una sola vez (corta
  ciclos). `sin_distancia_en_subapus` pasa a usarlo, sembrado con los sub-APUs de la
  composición de biblioteca del APU, como hoy: **mismo resultado**.
- Dos métodos nuevos, sembrados con los componentes **que se costearon en el ítem**
  (`tipo == "apu"` → `(insumo_codigo, ref_shift)`), no con la biblioteca. Así también
  funcionan cuando la fila se costeó con su composición guardada porque el APU ya no está
  en la biblioteca:
  - `componentes_en_subapus(costeados) -> tuple[(apu_sub, CostedComponent), ...]`
  - `peaje_en_subapus(costeados) -> tuple[str, ...]` (códigos de sub-APU cuyo
    `peaje_sin_categoria` es True)

### 3. Ítem (`nucleo/models.py`)

Dos campos nuevos en `AssembledApu`, con default vacío (las fotos viejas, la ruta
CLI/GUI y el costo a mano no cambian):

- `costeo_en_subapus: tuple[tuple[str, str, str], ...] = ()` — `(apu_sub, etiqueta,
  motivo)`, ya clasificado con `motivo_componente`.
- `peaje_en_subapus: tuple[str, ...] = ()`

Se guardan clasificados (texto) y no como `CostedComponent` para que la foto los
conserve tal cual se vieron al congelar.

Helper en `alertas.py`: `costeo_en_subapus(pares) -> tuple[tuple[str,str,str], ...]`
que aplica `motivo_componente` a la salida del motor y deja solo los que alertan
(deduplicado, preservando el orden).

### 4. Dónde se llenan (`servicio/corridas.py`)

Donde hoy se llena `en_subapus`:

- `_costear_row`: `peaje_sin_categoria` (ya estaba), `costeo_en_subapus`,
  `peaje_en_subapus`.
- Armado (~311): los mismos, más `peaje_sin_categoria`, que faltaba.

### 5. La foto (D-2)

`congelar` agrega al payload `peaje_sin_categoria`, `costeo_en_subapus` y
`peaje_en_subapus`; `_assembled_desde_snapshot` los lee con `.get(…, default)`.

**Las corridas ya congeladas no se tocan:** su foto no trae los campos y recalcularla
rompería "congelada = inmutable". Es el mismo trato que tuvo `en_subapus`. Una corrida
activa toma el arreglo apenas se vuelve a abrir.

### 6. Texto de la alerta (`alertas_costeo`)

Después de las líneas de distancia en sub-APUs:

- por cada `(sub, etiqueta, motivo)`: `f"{etiqueta}: {motivo} (en el sub-APU {sub})"`
- por cada `sub` de `peaje_en_subapus`: `f"peaje del proyecto no aplicado (en el sub-APU
  {sub})"`

Un insumo con una distancia pendiente dentro de un sub-APU sigue saliendo solo por
`en_subapus` (su calidad no es de cruce; no hay doble línea).

Sin cambios en web, Excel ni totales: todos leen `alertas_costeo`.

### 7. Chat de consulta (`servicio/consulta.py::_apu`)

El conteo de componentes con alerta suma los de los sub-APUs (`componentes_en_subapus` +
`motivo_componente`), así "revisar: N componentes con alerta" no calla lo de adentro.

## Invariante #1

Los campos nuevos llevan códigos, nombres y textos de motivo, sin montos. Igual que
`alertas_costeo`, no entran a ningún payload hacia la IA.

## Pruebas (TDD, se escriben antes del código)

- Lista NP: sub-APU con un insumo sin tarifa → el ítem alerta
  `"…: sin precio en la lista (en el sub-APU X)"`, aunque el sub-APU sume > 0.
- Principal: sub-APU con un insumo ambiguo → alerta con "cruce ambiguo".
- Sub-sub-APU con un insumo en $0 → alerta nombrando el sub-sub-APU.
- Un sub-APU usado dos veces en el árbol → una sola línea por insumo.
- Ciclo de sub-APUs → no se cuelga; alerta "ciclo de sub-APUs".
- Peaje sin categoría dentro de un sub-APU → alerta con el sub-APU.
- Fila costeada con su composición guardada (APU borrado de la biblioteca) que tiene
  sub-APUs → igual alerta.
- `congelar` + cuadro: conserva la alerta de peaje (D-2) y las de sub-APU.
- Foto vieja sin los campos nuevos → abre y alerta como antes.
- NaN en un componente → alerta "en $0".
- Regresión: una corrida sin sub-APUs con problemas da exactamente las mismas alertas
  que hoy; `sin_distancia_en_subapus` da el mismo resultado tras el refactor.
- Chat de consulta: el conteo incluye los de adentro.

## Fuera de alcance

- Ruta CLI/GUI (`pipeline.py`): no calcula ninguna alerta de sub-APU (tampoco la de
  distancia). Si se quiere, va aparte.
- Recalcular fotos ya congeladas.
- El resto de hallazgos de la auditoría.
