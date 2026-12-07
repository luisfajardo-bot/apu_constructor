> Espejo automático — no editar aquí. Fuente: `docs/superpowers/specs/2026-12-07-invias-fase-a-design.md`

# INVÍAS, Fase A: lector de la licitación, capítulos en dos niveles y APUs de referencia

Fecha: 2026-12-07. Estado: diseño aprobado en brainstorming, pendiente de revisión escrita.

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

Los dos archivos tienen la misma estructura (cambian el nombre de la hoja del formulario y los
valores):

- **Hojas:** el formulario del oferente (`Formulario 1` / `FORMULARIO No1`, **sin precios**), `PO`
  (presupuesto oficial, con valores unitarios y totales) y **54 hojas de APU**, una por ítem de
  pago, cuyo nombre es el ítem (`320.1.1`, `600.1.1`, `450.1P`…).
- **PO:** columnas `CONSECUTIVO | GRUPO AJUSTE ICOCIV | ÍTEM DE PAGO | ESPECIFICACIÓN GENERAL |
  ESPECIFICACIÓN PARTICULAR | DESCRIPCIÓN | UNID | CANTIDAD | VALOR UNITARIO | VALOR TOTAL`
  (C a L). El encabezado se **repite** al inicio de cada capítulo.
- **Capítulos (8):** Mantenimiento Rutinario, Mantenimiento Periódico, Rehabilitación,
  Señalización y Seguridad Vial, Atención de Puentes, Atención de Obras de Emergencia,
  Mantenimiento de Acceso en Vías Regionales, Transportes de Materiales. Cada uno: título →
  fila `ESPECIFICACIONES` → encabezado → (subtítulos y actividades) → línea `BÁSICO …` con su
  total. Hay un título suelto `OBRAS` por encima de Periódico que no es capítulo.
- **Subcapítulos:** títulos dentro del capítulo (`EXCAVACIONES Y PRELIMINARES`, `BASES, SUBBASES Y
  AFIRMADOS`, `PAVIMENTOS ASFALTICOS`…). Sin número.
- **Actividades:** 66 (consecutivo 1 a 66). El mismo ítem de pago aparece en varios capítulos
  (232.1.1 en Periódico y Rehabilitación; 630.1.1 en Rehabilitación y Puentes).
- **Mantenimiento Rutinario:** una sola línea global (41 meses), encabezado `VALOR UNITARIO
  (INCLUYE AIU 10%)`, **sin hoja de APU** y sin ítem de pago.
- **AIU de las obras:** 30 % (A 20 %, I 5 %, U 5 %). En las 108 hojas de APU de los dos archivos,
  `TOTAL COSTO DIRECTO × 1,30` redondeado al peso da exactamente el valor unitario de la PO
  (razón medida entre 1,2999 y 1,3002, por el redondeo al peso).
- **Cierre:** `SUBTOTAL BÁSICO DE OBRAS (A)`, provisiones (jornadas 24 h, ajustes, obras
  complementarias), `VALOR IVA (19 % SOBRE UTILIDAD)`, revisión de información, gestión social y
  `VALOR TOTAL` (138.000.000.000 en el 062; 147.200.000.000 en el 064).
- **Hoja de APU:** bloque `DATOS ESPECÍFICOS` con ítem, descripción, grupo de ajuste y unidad;
  secciones `I. EQUIPO` (descripción, tarifa/hora, rendimiento, valor), `II. MATERIALES`
  (descripción, unidad, cantidad, precio, valor), `III. TRANSPORTES` (descripción, unidad,
  cantidad, distancia, tarifa, valor), `IV. MANO DE OBRA` (descripción, trabajadores, jornal,
  prestaciones, jornal total, rendimiento, valor), `TOTAL COSTO DIRECTO`, `V. COSTOS INDIRECTOS`
  (administración, imprevistos, utilidad con su porcentaje) y `Precio Unitario Total Aproximado
  al Peso`. Las hojas de la licitación **no** traen código de insumo, solo la descripción.

## Diseño

### 1. Lector (`dominio/presupuesto_invias.py`)

Un lector nuevo registrado en `entrada.LECTORES[EntidadOrigen.INVIAS]`, que devuelve el mismo
`LecturaPresupuesto` que el IDU más la lista de APUs de referencia. Nunca levanta: los problemas
viajan en `errores` y `advertencias`. `PARSER_VERSION = "invias-po/1"`.
`requiere_confirmacion(INVIAS)` pasa a `True` y `formato_de(INVIAS)` a `"invias_po"`.

**Elección de la hoja.** Candidatas: las hojas con el encabezado de la PO (reconocido por igualdad
de encabezados normalizados, como `_ENCABEZADOS` del IDU). Gana la que tiene valores unitarios en
sus actividades; con empate, la que se llama `PO`. Si ninguna tiene valores unitarios: error
`formulario_sin_precios` («este es el formulario del oferente, sin precios; sube el archivo que
trae la hoja PO»). No se crea una corrida en $0.

**Recorrido estructural** (no por texto de los títulos, que cambia entre licitaciones):

- **Capítulo:** el último título (fila con texto en `CONSECUTIVO` y sin consecutivo numérico)
  antes de una fila de encabezado. Los títulos anteriores sin encabezado propio (`OBRAS`) se
  ignoran. Código = orden de aparición (`"1"`, `"2"`…), nombre = el título tal cual.
- **Subcapítulo:** título dentro de un capítulo, después de su encabezado. Código
  `"<capítulo>.<n>"` (`"3.2"`), nombre tal cual.
- **Actividad:** consecutivo numérico, con descripción, unidad y cantidad > 0.
- **Cierre de capítulo:** fila con texto `BÁSICO…`/`BASICO…` en la columna de valor unitario; su
  total va a la conciliación.
- **Fin de actividades:** `SUBTOTAL BÁSICO DE OBRAS`. Lo que sigue (provisiones, IVA, gestión
  social, total, AIU, notas) se lee solo para la conciliación.

**Cada actividad produce un `LicitacionItem`:**

| Campo | Valor |
|---|---|
| `item` | el consecutivo (clave única de la fila; el ítem de pago se repite) |
| `item_pago_original` | el ítem de pago normalizado con puntos (`320.1.1`) |
| `codigo_sugerido` | `""` a propósito: un código INVÍAS no es de nuestra biblioteca y podría chocar con uno nuestro y disparar un armado directo falso. El cruce por código INVÍAS es de la Fase C |
| `capitulo_codigo/nombre`, `subcapitulo_codigo/nombre` | del recorrido; `categoria` = nombre del capítulo |
| `precio_contractual` | el **costo directo** de su hoja de APU (sin AIU), tal cual se lee |
| `precio_contractual_sin_aiu` | el mismo valor |
| `aiu_incluido_pct` | `0.0` (campo nuevo, ver abajo) |
| `fila_origen` | fila de la PO |

**Contractual sin AIU.** Se lee del APU, no se calcula: se busca la hoja cuyo nombre es el ítem de
pago (y si no, la que tiene ese ítem en `DATOS ESPECÍFICOS`); las filas se ubican por sus
rótulos, no por número de fila. Verificación: `nucleo/redondeo.mul_redondeado(costo_directo,
1 + A + I + U)` debe dar el valor unitario de la PO con tolerancia de ±1 peso; si no, advertencia
`total_fila_no_concilia`. Sin hoja de APU legible para un ítem que la necesita: **error** de esa
fila (`apu_referencia_faltante`), y no se divide por 1,30 (regla de CLAUDE.md: «no le quites el
AIU dividiendo por un factor»).

**Valores que ya incluyen AIU (Rutinario).** Regla general, no por nombre: si el encabezado del
capítulo dice `INCLUYE AIU <n>%` y la actividad no tiene hoja de APU, entra con
`precio_contractual` = el valor tal como viene, `precio_contractual_sin_aiu = 0`,
`aiu_incluido_pct = n/100` y la advertencia `contractual_con_aiu`. Así queda lista para
«Igualar costo al contractual» o para el costo a mano.

**Conciliación** (en `origen_json.conciliacion`, que ya está en `_FORBIDDEN_KEYS`): por capítulo,
la línea `BÁSICO` contra la suma de `cantidad × valor unitario de la PO` (con AIU, como el
Excel), advertencia `subtotal_no_concilia` si no cierra; el contractual de la corrida (sin AIU,
más el Rutinario con su AIU, marcado); y, tal como los dice el Excel y solo para mostrar,
`SUBTOTAL BÁSICO DE OBRAS`, cada provisión, el IVA, revisión, gestión social y el valor total.
Las provisiones **no** son actividades y no entran a la corrida.

**Vocabulario de advertencias:** el lector INVÍAS emite `total_fila_no_concilia`,
`subtotal_no_concilia`, `contractual_con_aiu`, `apu_referencia_ilegible`,
`fila_relevante_ignorada` y `oferta_diligenciada` (si el formulario del oferente viene lleno).
Errores: `formulario_sin_precios`, `apu_referencia_faltante`, `sin_actividades`,
`archivo_invalido`. Cada tipo nuevo se agrega a `TIPOS_ADVERTENCIA` solo si el lector lo emite
de verdad (hay una prueba que lo exige).

### 2. Subcapítulo en la corrida, el resumen y el cuadro

**Modelo.** `LicitacionItem` gana `subcapitulo_codigo: str = ""`, `subcapitulo_nombre: str = ""`
y `aiu_incluido_pct: float = 0.0`. Todos con default: las corridas viejas y los planes en
`plan_json` se rehidratan igual. `aiu_incluido_pct` es una tasa, no dinero, pero tampoco viaja a
la IA (`licitacion_item_to_dict` copia campos explícitos y no lo incluye).

**Resumen.** `report_categorizado.resumen_por_capitulo` sigue siendo la **única** función que suma
por capítulo. Cada capítulo gana `subcapitulos: list[dict]` con las mismas métricas
(contractual, contractual sin AIU, costo, diferencia, margen, cobertura por conteo y por valor,
completo) y `con_aiu_pct` (el `aiu_incluido_pct` de sus filas, si alguna lo trae). Las métricas
de los dos niveles las calcula un helper interno compartido. En una corrida IDU o plana,
`subcapitulos` es `[]` y el resto del diccionario es idéntico al de hoy.

**Web** (solo pinta lo que manda el servidor): `ResumenCapitulos` despliega los subcapítulos de
un capítulo que los tenga; `TablaItems` muestra «Capítulo › Subcapítulo» y permite filtrar por
los dos con el filtro tipo Excel existente (los totales recalculan sobre lo filtrado, como hoy).

**Excel** (`report_categorizado`): la hoja de capítulos lista los subcapítulos sangrados debajo de
su capítulo; el desglose agrupa por capítulo y luego por subcapítulo, con subtotales. El resto de
las hojas no cambia.

**AIU mezclado.** Un capítulo con `con_aiu_pct > 0` se rotula «(con AIU 10 %)» en el resumen, la
tabla y el cuadro, y el total de la corrida lleva la nota «incluye Mantenimiento Rutinario con
AIU». Mezclarlo en silencio con contractuales sin AIU haría ver un margen falso.

### 3. APUs de la licitación como referencia

**Repositorio nuevo por dominio:** `datos/referencias_db.py` + `datos/pg/referencias_pg.py`,
Protocol en `datos/repositorio.py`, accesible como `alm.referencias`, pruebas de contrato en los
dos backends. Vive en `corridas.db` / schema `corridas` (lo que `seed --force` no borra; mismo
criterio que `composiciones_db.py`). Dos tablas:

- `referencia_fuente`: `id`, `entidad` (`INVIAS`), `tipo` (`licitacion`; la Fase B agrega
  `edicion`), `clave` (`LP-DEO-SGI-062-2026`), `objeto`, `region` (texto del archivo:
  «PRESUPUESTO OBRA CORREDOR TUNJA - PÁEZ (0074)»), `huella` (hash del contenido de las hojas de
  APU), `cargado_por`, `creado_en`. Único por `(entidad, tipo, clave, huella)`.
- `referencia_apu`: `fuente_id`, `item` (normalizado con puntos), `descripcion`, `unidad`,
  `grupo_ajuste`, `costo_directo`, `aiu_json` (`{a, i, u}`), `precio_unitario`,
  `componentes_ref_json`. Cada componente: `grupo` (`equipo|material|transporte|mano_obra`),
  `descripcion`, `unidad`, `cantidad` (o rendimiento), `distancia`, `tarifa` (o precio/jornal),
  `valor`, `codigo_insumo` (vacío en Fase A: la licitación no lo trae; lo llena la Fase B).
  Único por `(fuente_id, item)`.

**Escritura.** Solo al crear la corrida confirmada (nunca en la previsualización), en el servicio
que ya relee y revalida el archivo: primero la fuente (reusada si la huella coincide), después
la corrida, que guarda `origen_json.referencia_fuente_id` (sin FK, como `lista_precios_id`). Si
la corrida falla, la fuente queda huérfana e inofensiva: la próxima subida la reusa.
**Append-only:** nada se actualiza ni se borra; un pliego que cambió (huella distinta) es una
fuente nueva y la vieja se conserva.

**Dinero.** Todo esto lleva precios y en la Fase A no viaja a la IA. Se agregan a
`privacy._FORBIDDEN_KEYS`: `costo_directo`, `precio_unitario`, `tarifa`, `valor`,
`componentes_ref`, `componentes_ref_json`, `aiu_json` (antes de agregarlas se verifica que
ninguna choque con un campo legítimo de un payload existente hacia la IA; si `valor` choca, se
renombra el campo del componente, no se afloja el guardián).

**Panel en la fila.** `GET /api/corridas/{id}/items/{seq}/referencia` (rol `consulta`), pedido al
desplegar la fila, no con la tabla. Devuelve el APU de referencia del `item_pago_original` de la
fila en la fuente de **esa** corrida, más la comparación de cabecera: costo directo INVÍAS vs
costo unitario de la fila (de `vista_corrida`/`PricingEngine`, no recalculado en el frontend),
diferencia en pesos y en %. Sin referencia (Rutinario, corrida IDU o sin fuente): 404 y la
sección no aparece. El desglose insumo por insumo contra lo nuestro es de la Fase C.

### 4. Previsualización, pruebas y alcance

**Previsualización.** `PreviaIdu.tsx` se generaliza a una previsualización de presupuesto que pinta
lo que mande cualquier lector: capítulos y subcapítulos, actividades por capítulo, la
verificación contra el Excel (líneas BÁSICO, provisiones, valor total), advertencias y cuántos
APUs de referencia se guardarán. El IDU se ve igual que hoy y sus pruebas no cambian. Como el
IDU, el lector INVÍAS es solo de la web: CLI y GUI siguen con el genérico.

**Pruebas.**
- Lector con Excel sintéticos armados en la prueba (openpyxl): dos niveles; ítem repetido en dos
  capítulos; Rutinario con aviso; hoja de APU faltante → error; PO que no cuadra → advertencia;
  solo formulario sin precios → error; provisiones registradas y fuera de la corrida; título
  suelto `OBRAS` ignorado; filas ubicadas por rótulo aunque cambie el número de fila.
- Regresión con el 062 y el 064 reales: 66 actividades, 8 capítulos, las líneas BÁSICO y los
  valores totales medidos. Se salta si los archivos no están en la máquina (mismo riesgo
  residual que la regresión del IDU, y queda escrito).
- Repositorio de referencias: contrato en los dos backends, corrido contra el Postgres
  desechable local antes del merge.
- `resumen_por_capitulo` con subcapítulos y con `con_aiu_pct`; IDU y plano idénticos.
- Privacidad: las claves nuevas hacen fallar `assert_no_money`.
- Frontend: vitest de la previsualización, el resumen desplegable y el panel; `npm run build`.
- Navegador: subir el 062 real en local antes del push.

**Fuera de alcance (Fase A).** La base INVÍAS por edición (B). Equivalencias, listas regionales,
comparativo de precios, armado directo por código INVÍAS y armar APU desde la referencia (C).
Cualquier uso de la IA (D). Lectores de Metro u otras entidades (no hay archivos medidos). El
formulario del oferente sin precios como fuente de una corrida.

## Riesgos y decisiones

- **El costo directo como contractual** es el mismo criterio que el IDU desde `idu-f1/2`: el
  contractual se compara con el costo directo interno. El valor con AIU solo verifica.
- **Rutinario con AIU** es una excepción visible, no silenciosa: advertencia, rótulo y nota en el
  total.
- **Archivos de referencia fuera del repo:** la regresión real no corre en todas las máquinas.
- **RLS en producción:** las dos tablas nuevas en el schema `corridas` necesitan su política, un
  paso manual como `0007_notas_rls.sql`; va en el plan como migración aparte.
