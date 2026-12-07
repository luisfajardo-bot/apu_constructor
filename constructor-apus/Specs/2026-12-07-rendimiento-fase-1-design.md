> Espejo automático — no editar aquí. Fuente: `docs/superpowers/specs/2026-12-07-rendimiento-fase-1-design.md`

# Rendimiento, Fase 1: ganancias seguras

**Fecha:** 2026-12-07 · **Rama:** `perf/fase-1-ganancias-seguras`

## Problema

La app de producción (Render free + Supabase) está lenta todo el tiempo, no solo en el
arranque en frío. Se diagnosticó el 2026-12-07 con dos revisiones del código y mediciones
locales sobre copias de las bases con corridas de 1939 filas:

- **Render free da 0,15 CPU.** Todo el Python corre unas 6 veces más lento que en un
  portátil. La latencia base de una petición trivial es de unos 0,29 s.
- **Cada llamada al repositorio contra Supabase cuesta unas 3 idas y vueltas** (BEGIN +
  consulta + COMMIT; ver "Fuera de alcance").
- **El borde de Render ya comprime con brotli** HTML, JS y JSON (verificado con curl el
  2026-12-07). Comprimir en el servidor solo gastaría CPU.

Las pantallas hacen trabajo de más en cada carga:

| Pantalla | Causa | Medido (local) |
|---|---|---|
| Lista de APUs | `servicio/apus.py::listar` costea cada APU de la página sin `precargar` | 265 llamadas al repo por página |
| Carpetas | `servicio/carpetas.py` hace un `contar_corridas` por carpeta | 1 + N consultas |
| Abrir corrida congelada | `precargar` sobre filas que salen de la foto; `snapshot_json` viaja dos veces (`get_items` con `SELECT *` y `get_snapshots`) | 423 ms congelada contra 312 ms activa |
| Abrir corrida (cualquiera) | `jsonable_encoder` sobre una vista de 1,7 MB | unos 180 ms por corrida de 1939 filas |
| Detalle de fila congelada | `detalle_item` lee las fotos de toda la corrida para mostrar una | — |
| Congelar / generar cuadro | 1939 `set_snapshot`, cada uno con su conexión | 18 s en SQLite |
| Importar Excel | 8 endpoints `async def` parsean con openpyxl dentro del event loop | bloquean a todo el servidor (1 worker) |
| Archivos de la app | Sin `Cache-Control`: el navegador vuelve a pedir los 838 KB | — |
| Corrida armándose | Poll de la vista entera cada 5 s, también con la pestaña oculta | — |

## Regla de la fase

**Ningún costo, total, alerta ni dato visible cambia.** Solo cambia cuántas veces se va a la
base y cuánto trabajo hace Python. Cada cambio se prueba contra el comportamiento de hoy.

## Cambios

### 1. Lista de APUs con precarga en lote

En `servicio/apus.py::listar`, antes del bucle:
`eng.precargar((a.codigo, a.shift) for a in items)`.

Es el mismo mecanismo que usan `vista_corrida`, `listar_corridas`, `congelar`,
`generar_cuadro` y `rebuscar`: llena los cachés que `cost_apu` ya consulta, y si el lote
falla, cae al camino individual sin cambiar el resultado (fail-safe de
`PricingEngine.precargar`).

### 2. Conteo de corridas por carpeta en una sola consulta

Método nuevo del repositorio de carpetas: `contar_corridas_por_carpeta() -> dict[int, int]`,
con un `SELECT carpeta_id, COUNT(*) ... GROUP BY carpeta_id`. Va en:

- el `Protocol` de `datos/repositorio.py`;
- `datos/carpetas_db.py` (SQLite);
- `datos/pg/carpetas_pg.py` (Postgres).

`servicio/carpetas.py` lo llama una vez por petición y busca cada carpeta en el dict; una
carpeta sin corridas da `0`. `contar_corridas(carpeta_id)` se queda, porque tiene otros
llamadores.

### 3. `get_items` y `get_item` sin `snapshot_json`

En los dos backends, `SELECT *` pasa a una lista explícita de columnas: todas las que lee
`_row_to_item`, sin `snapshot_json`. `CorridaItemRow` no tiene campo de foto, así que el
objeto que se devuelve es idéntico. Es el mismo patrón que `_COLS_META` ya aplica a
`plan_json`.

Una prueba fija que `_row_to_item` no lee ninguna columna que falte en la lista: si alguien
agrega un campo a `CorridaItemRow` y lo lee en `_row_to_item`, la prueba falla hasta que
también lo agregue a la lista.

### 4. No precargar lo que sale de la foto

- **`vista_corrida`:** la precarga se limita a las filas que se van a costear en vivo:
  todas si la corrida está activa, y si está congelada, solo las que no tienen foto (las
  que `_ensamblar_corrida` costea en vivo como caída).
- **`listar_corridas`:** lo mismo. Para una corrida congelada se leen las fotos **una vez**
  y se pasan a `_ensamblar_corrida` con su parámetro `snaps`, que ya existe.
- **`detalle_item`:** método nuevo `get_snapshot(corrida_id, seq) -> Optional[dict]` en los
  dos backends y en el `Protocol`. Reemplaza el `get_snapshots(corrida_id)` completo.

### 5. Congelar en una sola transacción

Método nuevo `set_snapshots(corrida_id, fotos: dict[int, dict]) -> None` en los dos
backends y en el `Protocol`: un `executemany` del mismo `UPDATE` que hace `set_snapshot`,
en una sola conexión y una sola transacción. `congelar` arma primero todas las fotos (el
mismo `payload` de hoy, sin cambiar nada) y las escribe con una sola llamada antes de
`set_modo`.

- El orden no cambia: primero las fotos, después `set_modo(..., "congelada")`.
- Si la escritura falla, ninguna foto queda escrita (hoy pueden quedar a medias) y el modo
  no cambia.
- **Issue conocido de `congelar`** (CLAUDE.md, "No hacer"): esto **no** lo arregla. Las
  filas se siguen leyendo una vez al principio, y una escritura de costo a mano que entre
  entre la lectura y la escritura sigue quedando fuera de la foto. La ventana se achica
  (de 1939 escrituras a una), pero el issue sigue documentado tal cual.
- `set_snapshot` (una fila) se queda, por los llamadores y las pruebas que ya lo usan.

### 6. Las importaciones no bloquean el servidor

Los 8 endpoints `async def` de `servicio/rutas.py` (`previsualizar_corrida`,
`crear_corrida`, `preview_lineas`, `importar_lineas`, `insumos_importar_preview`,
`insumos_importar`, `apus_importar_preview`, `apus_importar`) siguen siendo `async`, porque
`await archivo.read()` lo necesita. El trabajo síncrono que viene después (parseo con
openpyxl, validación, base de datos) se mueve a
`await run_in_threadpool(funcion, ...)` (`starlette.concurrency`).

- Mismos argumentos, mismas excepciones y mismos códigos HTTP: `run_in_threadpool` propaga
  la excepción tal cual, y los `HTTPException` que lanzan los helpers salen igual.
- Las validaciones cortas que hoy van antes de leer el archivo (carpeta existe, lista
  válida, confirmación IDU) pueden quedarse en el event loop; lo que se mueve al hilo es el
  parseo y lo que viene después.

### 7. Las vistas de corrida salen como `JSONResponse` directo

Las rutas que devuelven `svc.vista_corrida(...)` (`rutas.py` líneas 375, 816 y 1242, más
las que devuelven la vista desde `congelar`, `activar`, confirmar, renombrar y demás) no
tienen `response_model`. Se envuelven en `JSONResponse(content=v)`, que se salta
`jsonable_encoder`.

- **Riesgo:** si la vista llevara un tipo que `json.dumps` no sabe serializar (dataclass,
  `set`, `datetime`), hoy `jsonable_encoder` lo convierte y `JSONResponse` reventaría.
  **Protección:** una prueba serializa con `json.dumps(..., allow_nan=False)` la vista de
  una corrida activa, una congelada, una IDU con capítulos y origen, y una a medio armar.
- **NaN:** sin cambios. Starlette ya rechaza NaN (`allow_nan=False`) en el camino de hoy.
- Un helper (`_vista_json(v)`) concentra el envoltorio y devuelve 404 cuando la vista es
  `None`, igual que hoy.

### 8. Caché de los archivos de la app

En `servicio/app.py`:

- `/assets/*` (nombres con hash de Vite):
  `Cache-Control: public, max-age=31536000, immutable`. Se hace con una subclase de
  `StaticFiles` que agrega el encabezado a las respuestas exitosas.
- `index.html` (la ruta SPA de respaldo): `Cache-Control: no-cache`, para que después de
  un despliegue el navegador revalide y tome los hashes nuevos.
- Los demás archivos de la raíz de `dist` (favicon y similares) quedan sin cambios.

El middleware de encabezados de seguridad no toca `Cache-Control` (verificado), así que no
hay conflicto.

### 9. El poll del armado se calma

En `web/src/pages/Corrida.tsx`:

- `POLL_ARMANDO_MS` pasa de 5 000 a 15 000.
- Si `document.hidden` es verdadero cuando toca pedir, no se pide: se espera al evento
  `visibilitychange` y se pide apenas la pestaña vuelve a estar visible.
- El listener se limpia en el `return` del efecto, junto con el timer.
- Lo demás no cambia: `armado_detenido` sigue sin poll, y la carga inicial es inmediata.

## Fuera de alcance (fases siguientes)

- **Totales guardados por corrida** para que `listar_corridas` no recostee todo, y que
  `MisCorridas` no recargue la lista después de renombrar o mover (Fase 2). Una corrida
  activa sigue los precios vivos, así que un caché de totales necesita invalidación
  explícita.
- **Endpoint liviano de progreso del armado** (Fase 2).
- **Autocommit en lecturas** para pasar de 3 idas y vueltas a 1 (Fase 2). Toca cómo abren
  conexión los repos, y no puede afectar a `transaccion()`.
- **Tabla de corrida memoizada, virtualizada, y code splitting** (Fase 2).
- **El armador comparte CPU con las peticiones** (Fase 3, infraestructura). Una pausa entre
  ítems no ayuda: el cuello es el GIL dentro del mismo proceso.
- **Compresión en el servidor:** no se hace. El borde de Render ya comprime.

## Pruebas

- **Lista de APUs:** el costo de cada fila es idéntico con y sin precarga, y las llamadas a
  `get_components` / `get_candidatos` por página no crecen con el número de filas.
- **Carpetas:** el árbol devuelve los mismos `n_corridas` que antes, carpetas vacías
  incluidas, y `contar_corridas` deja de llamarse por carpeta.
- **Repositorio** (`contar_corridas_por_carpeta`, `get_snapshot`, `set_snapshots`, y
  `get_items` sin foto): pruebas de contrato en SQLite y en Postgres. Las de Postgres
  corren en el CI y, en local, con la receta del Postgres desechable; **nunca** contra
  `DATABASE_URL`.
- **Congelar:** las fotos escritas con `set_snapshots` son idénticas a las de antes, fila
  por fila. Un fallo a mitad de la escritura no deja fotos ni cambia el modo.
- **Vista congelada:** totales, ítems y alertas idénticos con la precarga limitada,
  incluida una corrida congelada con filas sin foto (caída a costeo en vivo).
- **`JSONResponse`:** las vistas de los casos del punto 7 se serializan sin error, y el
  cuerpo de la respuesta es igual al de hoy.
- **Encabezados de caché:** `/assets/x.js` sale `immutable`, `index.html` sale `no-cache`.
- **Importaciones:** las pruebas existentes de los 8 endpoints pasan sin cambios
  (errores 400/413/422 incluidos).
- **Frontend:** prueba de vitest del poll (no pide con la pestaña oculta, pide al volver,
  15 s de intervalo) y `npm run build` (`tsc -b`), no `tsc --noEmit`.
- **Suite completa** de pytest y vitest en verde.

## Medición

Un script en `scripts/medir_rendimiento.py` arma una copia de las bases locales en un
directorio temporal, con corridas sintéticas de 1939 filas (activa y congelada). Mide por
pantalla:

- llamadas al repositorio;
- tiempo de CPU.

Las pantallas son lista de APUs, carpetas, lista de corridas, abrir una corrida activa,
abrir una congelada, detalle de fila y congelar. Se corre en `master` y en la rama, y la
tabla de antes y después va en el mensaje del merge. No escribe en `data/` y no usa
`DATABASE_URL`.

## Despliegue

Rama `perf/fase-1-ganancias-seguras`. A master solo con OK explícito, porque master se
despliega solo a Render. No hay migración de esquema: los métodos nuevos usan columnas que
ya existen. Después del despliegue, probar en el navegador la lista de APUs, las carpetas,
abrir una corrida congelada y congelar una.
