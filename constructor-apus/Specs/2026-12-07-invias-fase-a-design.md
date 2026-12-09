> Espejo automático — no editar aquí. Fuente: `docs/superpowers/specs/2026-12-07-invias-fase-a-design.md`

# INVÍAS, Fase A: lector de la licitación, capítulos en dos niveles y APUs de referencia

Fecha: 2026-12-07. Estado: diseño aprobado en brainstorming; revisado contra los archivos reales
y el código (revisión en `.superpowers/spec-review-invias-fase-a.md`, 1 crítico + 10 importantes
incorporados).

## Contexto

Llegaron dos presupuestos de licitación de INVÍAS (LP-DEO-SGI-062-2026, corredor Tunja – Páez,
y LP-DEO-SGI-064-2026, corredor Manizales – Mariquita). Hoy INVÍAS cae al importador genérico
(`dominio/entrada.py`), que no entiende su formato: no hay capítulos, el contractual sale con
AIU y los APUs oficiales que trae el archivo se pierden.

Esta es la primera de cuatro entregas:

| Fase | Alcance |
|---|---|
| **A (esta)** | Lector de la licitación INVÍAS, capítulos en dos niveles, contractual sin AIU, APUs de la licitación como referencia y panel en la fila |
| B | Importador de la base INVÍAS por edición (`Territorio_APU_2026_1.xlsx`: 723 insumos, precios por ~140 provincias, factores, ~500 APUs) |
| C | Equivalencias insumo/APU INVÍAS ↔ nuestros, listas de precios regionales precargadas con INVÍAS "por cotizar", comparativo regional/Bogotá/INVÍAS, armado directo por código INVÍAS, "Armar APU desde la referencia" |
| D | IA: propuesta de cruces por nombre y referencia como evidencia en Componer y en la revisión (sin precios) |

## Lo medido en los archivos reales

Los dos archivos tienen la misma estructura; cambian el nombre de la hoja del formulario y los
valores. Todas las celdas leídas son valores escritos, no fórmulas.

- **Hojas:** el formulario del oferente (`Formulario 1` / `FORMULARIO No1`, **sin precios**; el del
  064 se titula «PRESUPUESTO OFICIAL» igual), `PO` (presupuesto oficial) y **54 hojas de APU**, una
  por ítem de pago, con el ítem como nombre (`320.1.1`, `600.1.1`, `450.1P`…). Ninguna actividad
  sin hoja, ninguna hoja sin actividad.
- **PO:** columnas C a L `CONSECUTIVO | GRUPO AJUSTE ICOCIV | ÍTEM DE PAGO | ESPECIFICACIÓN GENERAL
  | ESPECIFICACIÓN PARTICULAR | DESCRIPCIÓN | UNID | CANTIDAD | VALOR UNITARIO | VALOR TOTAL`. El
  encabezado se repite 8 veces (una por capítulo), idéntico salvo el del Rutinario: `VALOR
  UNITARIO (INCLUYE AIU 10%)`.
- **Capítulos (8):** Mantenimiento Rutinario, Mantenimiento Periódico, Rehabilitación,
  Señalización y Seguridad Vial (el 064 escribe «SEGURIDA»), Atención de Puentes, Atención de
  Obras de Emergencia, Mantenimiento de Acceso en Vías Regionales, Transportes de Materiales.
  Patrón: título → `ESPECIFICACIONES` (col. F) → encabezado → subtítulos y actividades → cierre.
  Título suelto `OBRAS` (C25) entre el Rutinario y el Periódico, que no es capítulo.
- **Cierres:** obras con `BÁSICO …` en la columna de valor unitario (p. ej. `BASICO DE OBRAS
  MANTENIMIENTO PERIODICO`); el Rutinario con `VALOR BÁSICO MANTENIMIENTO RUTINARIO` (K21), seguido
  de `VALOR IVA 19 % …` (K22) y `TOTAL MANTENIMIENTO RUTINARIO` (K23). Las 8 líneas básicas son la
  suma exacta de `cantidad × valor unitario` de su capítulo, en los dos archivos.
- **Subcapítulos:** títulos dentro de los capítulos de obras (`EXCAVACIONES Y PRELIMINARES`,
  `PAVIMENTOS ASFALTICOS`…), sin número. Rutinario, Señalización y Puentes no tienen.
- **Actividades:** 66 (consecutivo 1 a 66), cantidades y valores enteros. Ítems repetidos entre
  capítulos (232.1.1, 320.1.1, 330.1.1, 420.x, 421.1, 450.2P, 460.1P, 465.2, 630.1.1, 630.1.4.2),
  siempre con el mismo valor unitario.
- **Rutinario:** una línea global (41 meses), sin ítem de pago (E20 vacío, D20 `NA`) y sin hoja.
- **AIU de las obras:** A 20 %, I 5 %, U 5 % en las 108 hojas (J105:J107). `floor(costo_directo ×
  1,30 + 0,5)` = valor unitario de la PO = `Precio Unitario Total` de la hoja, en las 108
  (diferencia 0). El costo directo **no es entero** en 52 de 54 hojas (232.1.1 =
  9077.992297958439).
- **Después de las obras:** `SUBTOTAL BÁSICO DE OBRAS (A)` (= suma de las líneas básicas de los
  capítulos 2–8: 112.479.180.965 / 123.294.941.101), provisiones (jornadas 24 h, ajustes, obras
  complementarias), `SUBTOTAL DE OBRA`, `VALOR IVA (19 % SOBRE UTILIDAD)`, `VALOR OBRAS (INCLUYE
  IVA)`, revisión de información, gestión social y `VALOR TOTAL = MR + G + H + I`
  (138.000.000.000 / 147.200.000.000), donde MR es el TOTAL del Rutinario con IVA. Los rótulos
  están en H, J o K, y K147/K154/K156 dicen `NO MODIFICAR`.
- **Identificación:** clave del proceso en PO!F9, objeto en F10, región en C14 («PRESUPUESTO OBRA
  CORREDOR TUNJA - PÁEZ (0074)»).
- **Hoja de APU** (rótulos en las mismas celdas en las 108; B33 = nombre de la hoja): `DATOS
  ESPECÍFICOS` (ítem, descripción, grupo de ajuste, unidad); `I. EQUIPO` (descripción, tarifa/hora,
  rendimiento, valor = tarifa × rendimiento; incluye `HERRAMIENTA MENOR (%MO)`, cuya «tarifa» es
  el subtotal de mano de obra); `II. MATERIALES` (descripción, unidad, cantidad, precio, valor);
  `III. TRANSPORTES` (descripción, unidad, cantidad, distancia, cantidad × distancia, tarifa,
  valor); `IV. MANO DE OBRA` (descripción, trabajadores, jornal, prestaciones, jornal total,
  rendimiento, valor = jornal total ÷ rendimiento); `TOTAL COSTO DIRECTO`; `V. COSTOS
  INDIRECTOS`; `Precio Unitario Total Aproximado al Peso`. Filas de relleno con `-` o `0`. Las
  hojas de la licitación **no** traen código de insumo.
- **Tiempo de lectura** (`l062.xlsx`, 56 hojas): 1,7 s con `read_only=True` + `iter_rows`; 12,1 s
  en modo normal.

## Diseño

### 0. Commit previo: rehidratación tolerante

`corridas_db.py:536`, `pg/corridas_pg.py:445` y `servicio/corridas.py:419` hacen
`LicitacionItem(**json.loads(...))`, y la escritura es `asdict(item)`: el código nuevo escribe
los campos nuevos en **todo** `item_json` que toque. Una instancia vieja leyendo eso da
`TypeError` (durante el solape del deploy, un plan cae a `armado_detenido`; ya pasó con los
campos de capítulo), y un rollback deja ilegibles las corridas tocadas. Antes de la feature va un
commit aparte que filtra el dict a `dataclasses.fields(LicitacionItem)` en los tres puntos, y se
despliega primero. Riesgo residual aceptado: un rollback a una versión anterior a ese commit.

### 1. Lector (`dominio/presupuesto_invias.py`)

Registrado en `entrada.LECTORES[EntidadOrigen.INVIAS]`. `requiere_confirmacion(INVIAS) = True`,
`formato_de(INVIAS) = "invias_po"`. Nunca levanta: los problemas viajan en `errores` (strings con
prefijo de tipo, como hoy) y `advertencias`.

**`LecturaPresupuesto`** (frozen) gana campos con default: `referencias: list = []` (los APUs de
referencia parseados, con dinero; nunca viajan en la previa) y `fuente_referencia: dict = {}`
(clave, objeto, región). Los subcapítulos viajan en cada ítem (abajo) y la previa los agrupa. El
lector INVÍAS pasa `parser_version="invias-po/1"` explícito (el default del dataclass es el del
IDU).

**Lectura:** `openpyxl.load_workbook(read_only=True, data_only=True)` y **una sola pasada
`iter_rows` por hoja**, armando en memoria el índice de rótulos; nada de `ws.cell(r, c)` aleatorio
(lentísimo en read_only).

**Elección de la hoja.** Candidatas: hojas con el encabezado de la PO. La columna de valor
unitario se reconoce por `VALOR UNITARIO` exacto **o** `VALOR UNITARIO (INCLUYE AIU <n>%)`
(normalizados; de ahí sale `n`); las demás columnas por igualdad normalizada. Gana la candidata
con valores unitarios en sus actividades; con empate, la que se llama `PO`. Ninguna con valores:
error `formulario_sin_precios: este es el formulario del oferente, sin precios; sube el archivo
que trae la hoja PO`. No se crea una corrida en $0.

**Identificación:** `clave` = primera celda, antes del primer encabezado, que casa
`^[A-Z]{2,}(-[A-Z0-9]+)+-\d{4}$`; `objeto` = la celda siguiente con texto en la misma columna;
`region` = el primer título que empieza con `PRESUPUESTO OBRA`. Sin clave: `clave = ""` (la huella
sigue distinguiendo la fuente).

**Recorrido estructural** (no por el texto de los títulos):

- **Título:** fila con texto en `CONSECUTIVO`, sin consecutivo numérico.
- **Capítulo:** el último título antes de una fila de encabezado. Los títulos anteriores sin
  encabezado propio (`OBRAS`) se ignoran. Código = orden de aparición (`"1"`…`"8"`), nombre tal
  cual.
- **Subcapítulo:** título dentro de un capítulo abierto, después de su encabezado. Código
  `"<capítulo>.<n>"`, nombre tal cual. Un título que aparece **después** del cierre de un capítulo
  no es subcapítulo. Capítulo sin subtítulos: sus filas tienen subcapítulo vacío. Actividad antes
  del primer subtítulo en un capítulo que sí los tiene: subcapítulo vacío (la web la agrupa como
  «(sin subcapítulo)»).
- **Actividad:** consecutivo numérico, con descripción, unidad y cantidad > 0.
- **Cierre de capítulo:** fila sin consecutivo cuyo rótulo en la columna de valor unitario
  *contiene* `BASICO` (normalizado) y no contiene `SUBTOTAL`. Las filas con rótulo y valor entre
  el cierre y el siguiente título (IVA y TOTAL del Rutinario) se guardan en la conciliación de ese
  capítulo.
- **Fin de actividades:** `SUBTOTAL BÁSICO DE OBRAS`. Desde ahí, cada fila con valor en `VALOR
  TOTAL` se guarda como `{rotulo, valor}`, en orden y sin interpretar, con el rótulo del primer
  texto de la fila, buscando desde la columna DESCRIPCIÓN hacia la derecha y saltando `NO MODIFICAR`.

**Cada actividad produce un `LicitacionItem`:**

| Campo | Valor |
|---|---|
| `item` | el consecutivo (clave única de la fila; el ítem de pago se repite) |
| `item_pago_original` | el ítem de pago: `str().strip()`; si la celda es numérica, `presupuesto.item_pago_texto` |
| `codigo_sugerido` | `""` a propósito: `assemble.py:74` arma directo si el código existe en la biblioteca, y un código INVÍAS podría chocar con uno nuestro. El cruce por código INVÍAS es de la Fase C |
| `capitulo_codigo/nombre`, `subcapitulo_codigo/nombre` | del recorrido; `categoria` = nombre del capítulo |
| `precio_contractual` | el costo directo de su hoja de APU **redondeado al peso** (medio hacia arriba): lo que se ve es lo que se multiplica |
| `precio_contractual_sin_aiu` | el mismo valor |
| `aiu_incluido_pct` | `0.0` (*2026-12-09: el campo se quitó; ver la nota de «Valores que ya incluyen AIU»*) |
| `fila_origen` | fila de la PO |

**Contractual sin AIU.** Se lee de la hoja, no se calcula: la hoja cuyo nombre es el ítem de pago
y, si no, la que lo tiene en `DATOS ESPECÍFICOS`. El AIU se lee de la propia hoja (los
porcentajes junto a `ADMINISTRACION`, `IMPREVISTOS`, `UTILIDAD`), no de la tabla de la PO.
Verificación sobre el costo directo **crudo**: `mul_redondeado(costo_directo, 1 + A + I + U)`
debe dar el valor unitario de la PO con holgura de ±1 peso (medido: 0); si no, advertencia
`total_fila_no_concilia`. Una actividad con ítem de pago sin costo directo legible (no hay hoja, o
no hay `TOTAL COSTO DIRECTO` numérico > 0) es el error `apu_referencia_faltante`, que **bloquea
toda la corrida** (cualquier `errores` la bloquea: `rutas.py:269`) y lista los ítems. No se
divide por 1,30 (CLAUDE.md: «no le quites el AIU dividiendo por un factor»).

**Valores que ya incluyen AIU (Rutinario).** Regla general, no por nombre:

- Encabezado `INCLUYE AIU <n>%` y la actividad no tiene ítem de pago ni hoja: entra con
  `precio_contractual` = el valor tal como viene, `precio_contractual_sin_aiu = 0`,
  `aiu_incluido_pct = n/100` y advertencia `contractual_con_aiu`. Queda lista para «Igualar costo
  al contractual» o para el costo a mano.
- Encabezado `INCLUYE AIU` y la actividad **sí** tiene hoja: regla normal (costo directo de la
  hoja).
- Sin `INCLUYE AIU` y sin hoja: `apu_referencia_faltante`.

> **Nota 2026-12-09 — decisión del usuario: no se mezcla.** La fila sin hoja de un capítulo
> `INCLUYE AIU <n>%` entra **sin AIU**: `precio_contractual = mul_redondeado(valor ÷ (1 + n/100), 1)`,
> `precio_contractual_sin_aiu` el mismo valor, sin campo de AIU, y la advertencia pasa a ser
> `aiu_descontado` (sale `contractual_con_aiu`). La verificación contra el Excel no cambia.

**Conciliación** (en `origen_json.conciliacion`, ya en `_FORBIDDEN_KEYS`): por capítulo, la línea
básica contra la suma de `cantidad × valor unitario de la PO` (con AIU, como el Excel), con
advertencia `subtotal_no_concilia` si no cierra, más las filas posteriores al cierre (IVA y TOTAL
del Rutinario); la suma de las líneas básicas de obras contra `SUBTOTAL BÁSICO DE OBRAS`; el
contractual de la corrida; y la lista `{rotulo, valor}` del cierre tal como la dice el Excel, solo
para mostrar. Las provisiones **no** son actividades y no entran a la corrida.

**Vocabulario.** El lector INVÍAS emite las advertencias `total_fila_no_concilia`,
`subtotal_no_concilia`, `contractual_con_aiu` y `fila_relevante_ignorada`, y los errores
`formulario_sin_precios`, `apu_referencia_faltante`, `sin_actividades` y `archivo_invalido`.
**No** emite `encabezado_repetido` (en INVÍAS el encabezado repetido es la estructura) ni
`oferta_diligenciada` (sin caso medido). `contractual_con_aiu` se agrega a `TIPOS_ADVERTENCIA`, y la
prueba del vocabulario (`tests/test_presupuesto_idu.py:486-494`, que hoy escanea solo
`presupuesto.py`) pasa a escanear la unión de `presupuesto.py` y `presupuesto_invias.py`.

> **Nota 2026-12-09 — decisión del usuario: no se mezcla.** En el vocabulario `aiu_descontado` reemplaza a
> `contractual_con_aiu`.

### 2. Subcapítulo en la corrida, el resumen y el cuadro

**Modelo.** `LicitacionItem` gana `subcapitulo_codigo: str = ""`, `subcapitulo_nombre: str = ""` y
`aiu_incluido_pct: float = 0.0`, con default (las corridas viejas y los planes se rehidratan
igual). Ninguno viaja a la IA: `licitacion_item_to_dict` copia campos explícitos y no los incluye
(la prueba de claves exactas `tests/test_composicion_privacidad.py:32-36` queda intacta).

> **Nota 2026-12-09 — decisión del usuario: no se mezcla.** `aiu_incluido_pct` se quitó de `LicitacionItem`;
> los planes e ítems que lo guardaron se siguen leyendo (la rehidratación ignora claves desconocidas).

Puntos de copia explícita que se actualizan: `servicio/corridas.py::_vista_item` (~781),
`web/src/lib/tipos.ts` (ítem ~273 y `CapituloCorrida` ~871), `web/src/lib/corridaTabla.ts`
(filtro y orden, ~129 y ~157) y `TablaItems.tsx` (~144, ~545).

**Resumen.** `report_categorizado.resumen_por_capitulo` sigue siendo la **única** función que suma
por capítulo. Cada capítulo gana `subcapitulos: list[dict]` con las mismas métricas (contractual,
contractual sin AIU, costo, diferencia, margen, cobertura por conteo y por valor, completo) y
`con_aiu_pct` (el máximo `aiu_incluido_pct` de sus filas; 0 si ninguna). Un helper interno
compartido calcula las métricas de los dos niveles. En una corrida IDU o plana, `subcapitulos` es
`[]`, `con_aiu_pct` es 0 y el resto del diccionario es idéntico al de hoy.

> **Nota 2026-12-09 — decisión del usuario: no se mezcla.** `con_aiu_pct` se quitó; `subcapitulos` se queda.

**Web** (solo pinta lo que manda el servidor): `ResumenCapitulos` despliega los subcapítulos;
`TablaItems` muestra «Capítulo › Subcapítulo» y filtra por los dos con el filtro tipo Excel
existente (los totales recalculan sobre lo filtrado, como hoy).

**Excel** (`report_categorizado`): la hoja de capítulos lista los subcapítulos sangrados bajo su
capítulo; el desglose agrupa por capítulo y luego por subcapítulo, con subtotales.

**AIU mezclado: una sola regla por datos.** `report.filas_con_aiu_incluido(apus)` (filas con
`aiu_incluido_pct > 0`), junto a `hay_columna_sin_aiu`, que **no se toca** (sigue dando una sola
columna: la excepción se rotula, no reabre la columna aparte). La consumen:

1. La hoja INFO y el encabezado de la columna contractual de RESUMEN/DESGLOSE, que dejan de decir
   «(sin AIU)» a secas y agregan «— incluye N fila(s) con AIU, ver ALERTAS».
2. `alertas_costeo`, que marca esas filas («contractual con AIU 10 %»), así salen en ALERTAS.
3. `vista_corrida`, que la expone (`aiu_incluido` por capítulo vía `con_aiu_pct` y un total de
   corrida); el rótulo del total de la tabla y de la previa sale del servidor, no fijo
   (`PreviaIdu.tsx:47` hoy dice «Contractual (sin AIU)» fijo).
4. `servicio/consulta.py::_nota_aiu`, que agrega « (con AIU)» a `contractual|diferencia|margen` de
   la corrida y del capítulo cuando `con_aiu_pct > 0`, además del caso `idu-f1/1` de hoy.

Un capítulo con `con_aiu_pct > 0` se rotula «(con AIU 10 %)» en el resumen, la tabla y el cuadro.

> **Nota 2026-12-09 — decisión del usuario: no se mezcla.** Toda esta subsección quedó sin efecto: como el
> Rutinario entra sin AIU, no hay filas con AIU que rotular. Se quitaron `filas_con_aiu_incluido`,
> `rotulo_contractual`, `rotulo_con_aiu`, la alerta «contractual con AIU», `aiu_incluido` y
> `rotulo_contractual` de la vista y la previa, y `_nota_aiu` volvió a la regla de master (solo `idu-f1/1`).

### 3. APUs de la licitación como referencia

La biblioteca compartida de referencias se decidió en el brainstorming (las referencias se
acumulan licitación tras licitación y las usan las fases B y C). Repositorio por dominio:

- **Esquema:** dos tablas en `db/corridas.sql` y `db/pg/corridas.sql`, creadas por
  `CorridasDB.init_schema()` como `composicion` (no hay `init_schema` por repo).
- **Código:** `datos/referencias_db.py` + `datos/pg/referencias_pg.py`, Protocol en
  `datos/repositorio.py`, cableado en `datos/almacen.py` como `alm.referencias`.
- **Pruebas:** el par `test_referencias_db.py` + `test_referencias_paridad.py`, como
  `composiciones`.
- **Producción:** RLS manual `supabase/migrations/0009_referencias_rls.sql`. `migracion_pg.py` no
  se toca (no migra el schema corridas).

Tablas:

- `referencia_fuente`: `id`, `entidad` (`INVIAS`), `tipo` (`licitacion`; la Fase B agrega
  `edicion`), `clave`, `objeto`, `region`, `huella`, `cargado_por`, `creado_en`. Único por
  `(entidad, tipo, clave, huella)`.
- `referencia_apu`: `fuente_id`, `item`, `descripcion`, `unidad`, `grupo_ajuste`, `costo_directo`
  (crudo), `aiu_json` (`{a, i, u}`), `precio_unitario`, `componentes_ref_json`. Único por
  `(fuente_id, item)`.

**Componente** (JSON, campos propios de cada grupo con el nombre de su columna): comunes `grupo`
(`equipo|material|transporte|mano_obra`), `descripcion`, `valor`, `codigo_insumo` (vacío en
Fase A; lo llena la Fase B). Equipo: `tarifa_hora`, `rendimiento`. Material: `unidad`, `cantidad`,
`precio`. Transporte: `unidad`, `cantidad`, `distancia`, `tarifa`. Mano de obra: `trabajadores`,
`jornal`, `prestaciones`, `jornal_total`, `rendimiento`. `HERRAMIENTA MENOR (%MO)` se guarda en
equipo con `es_porcentaje_mo: true`. Las filas de relleno (sin descripción, `-` o `0`) se saltan.

**Escritura: una operación atómica e idempotente.** `referencias.guardar_fuente(fuente, apus) ->
id` inserta, **en una transacción**, la fuente y todos sus APUs; ante choque del índice único
devuelve el id existente y no levanta. La huella es el sha256 del JSON canónico de las referencias
ya parseadas (no de los bytes del archivo: el formulario del oferente puede cambiar y los APUs
no). El servicio la llama solo al crear la corrida confirmada (nunca en la previsualización),
después de releer y revalidar el archivo y antes de `crear_corrida_encolada`, y pasa el id dentro
de `origen` (que hoy se arma con `origen_de` antes del INSERT, `corridas.py:204`) como
`origen.referencia_fuente_id`, sin FK, como `lista_precios_id`. Una corrida que falla después deja
una fuente completa y reusable. **Append-only:** un pliego con APUs distintos es una fuente nueva;
la vieja se conserva.

**Dinero.** Todo esto lleva precios y en la Fase A no viaja a la IA. `valor` y `precio_unitario`
ya están en `privacy._FORBIDDEN_KEYS`; se agregan `costo_directo`, `tarifa`, `tarifa_hora`,
`precio`, `jornal`, `jornal_total`, `componentes_ref`, `componentes_ref_json` y `aiu_json`. Las
cinco primeras de la revisión se verificaron sin choque con ningún payload actual hacia la IA;
las nuevas (`tarifa_hora`, `precio`, `jornal`, `jornal_total`) se verifican igual en el plan antes
de agregarlas. Efecto lateral aceptado: `composicion.py:279` filtra claves de `hipotesis` por
subcadena contra el mismo conjunto.

**Panel en la fila.** `GET /api/corridas/{id}/items/{seq}/referencia` (rol `consulta`) devuelve el
APU de referencia del `item_pago_original` de la fila en la fuente de **esa** corrida (valores
regionales de esa licitación). El frontend solo lo pide al desplegar una fila cuando
`origen.referencia_fuente_id` existe y la fila tiene `item_pago_original`; así una corrida IDU o
plana no hace peticiones fallidas. La sección «APU INVÍAS» muestra las cuatro secciones con sus
campos, el costo directo, el AIU y el precio. No hay comparación de cabecera: el contractual de la
fila **es** el costo directo INVÍAS y la fila ya muestra contractual, costo y margen. El desglose
insumo por insumo contra lo nuestro es de la Fase C.

### 4. Previsualización, pruebas y alcance

**Previsualización.** `PreviaIdu.tsx` se generaliza a una previsualización de presupuesto que pinta
lo que mande cualquier lector. `previsualizar` (`corridas.py:139`) agrega a su respuesta
`capitulos[].subcapitulos[] {codigo, nombre, actividades, contractual}`, `capitulos[].con_aiu_pct`
y `referencias: <n>` (solo el conteo; las referencias no viajan; *2026-12-09: sin `con_aiu_pct`,
no se mezcla*). La verificación contra el Excel
muestra las líneas básicas, la suma contra el subtotal de obras y la lista del cierre hasta el
valor total. Cuál entidad exige previsualización deja de estar fijo en el frontend
(`CorridasInicio.tsx:33`, hoy `entidad === "IDU"`): sale de una lista única en `web/src/lib/` que
espeja `entrada.requiere_confirmacion`. El IDU se ve igual que hoy y sus pruebas no cambian. Como
el IDU, el lector INVÍAS es solo de la web: CLI y GUI siguen con el genérico.

**Pruebas.**
- Lector con Excel sintéticos armados en la prueba (openpyxl): dos niveles; ítem repetido en dos
  capítulos; Rutinario con `INCLUYE AIU` (con y sin hoja); hoja faltante → error que bloquea; PO
  que no cuadra → advertencia; solo formulario sin precios → error; cierre del Rutinario con IVA y
  TOTAL; `SUBTOTAL BÁSICO` no cierra capítulo; título suelto `OBRAS` ignorado y no subcapítulo;
  capítulo sin subtítulos; actividad antes del primer subtítulo; costo directo con decimales
  redondeado al peso; clave ausente.
- Regresión con el 062 y el 064 reales: 66 actividades, 8 capítulos, las 8 líneas básicas, el
  subtotal de obras, el valor total y **el contractual total de la corrida** que resulta del
  redondeo. Se salta si los archivos no están (mismo riesgo residual que la regresión del IDU).
- Rehidratación tolerante: un `item_json` con un campo desconocido se lee sin error en los tres
  puntos.
- Repositorio: contrato en los dos backends (corrido contra el Postgres desechable local antes del
  merge), incluida la idempotencia de `guardar_fuente` y que una falla a mitad no deja fuente.
- `resumen_por_capitulo` con subcapítulos y `con_aiu_pct`; IDU y plano idénticos.
- AIU mezclado: rótulos de INFO/RESUMEN, la fila en ALERTAS, la nota de `_nota_aiu`.
  *(2026-12-09, decisión del usuario: no se mezcla. En su lugar: el Rutinario sintético entra con
  valor ÷ 1,10 al peso y `aiu_descontado`.)*
- Privacidad: las claves nuevas hacen fallar `assert_no_money`.
- Vocabulario: la prueba escanea los dos módulos.
- Frontend: vitest de la previsualización (IDU e INVÍAS), el resumen desplegable, la tabla con
  subcapítulo y el panel; `npm run build`.
- Navegador: subir el 062 real en local antes del push.

**Fuera de alcance (Fase A).** La base INVÍAS por edición (B). Equivalencias, listas regionales,
comparativo de precios, armado directo por código INVÍAS y armar APU desde la referencia (C).
Cualquier uso de la IA (D). Subcapítulos en el chat de consulta (lista capítulos, no
subcapítulos). Lectores de Metro u otras entidades. El formulario del oferente como fuente de una
corrida.

## Riesgos y decisiones

- **Costo directo como contractual**, redondeado al peso: mismo criterio que el IDU desde
  `idu-f1/2`. El valor con AIU solo verifica. La referencia guarda el crudo.
- **Rutinario con AIU:** excepción visible en todas las superficies, con una sola regla por datos.
  *(2026-12-09, decisión del usuario: no se mezcla. El Rutinario entra con valor ÷ (1 + AIU) al
  peso y la advertencia `aiu_descontado`; no hay excepción que rotular.)*
- **Orden de deploy:** el commit de rehidratación tolerante va primero.
- **Archivos reales fuera del repo:** la regresión real no corre en todas las máquinas.
- **RLS en producción:** `0009_referencias_rls.sql` es un paso manual.
