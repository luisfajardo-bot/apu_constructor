> Espejo automático — no editar aquí. Fuente: `docs/superpowers/specs/2026-12-09-invias-equivalencias-design.md`

# Equivalencias INVÍAS y «Crear APU desde el APU INVÍAS» — diseño

Fecha: 2026-12-09. Rama: `feat/invias-equivalencias` (sale de master 31d0890, Fase A ya en
producción). Spec anterior: `2026-12-07-invias-fase-a-design.md`.

## Problema

Una corrida INVÍAS arma **cero** APUs: los nombres del pliego son cortos
(«SUBBASE GRANULAR CLASE A») y los de nuestra biblioteca IDU son largos, así que el
matcher da 0,36–0,52 y el mínimo para asignar es 0,55. El ítem de pago INVÍAS
(`320.1.1`) es un código, pero de INVÍAS: no existe en nuestra biblioteca, así que la vía
directa que usa el IDU (`codigo_sugerido`) no sirve.

### Lo que se midió (062, 54 APUs de referencia, biblioteca local de 1183 APUs)

- **APUs.** Comparando nombre + materiales/equipos + unidad, unos 12–18 de los 54 tienen
  un equivalente real en la biblioteca y casi siempre sale de primero (SBG A `4556`, BG A
  `4487`, fresado `7751`, tubería 900 mm = 36" `3978`, tacha bidireccional `5241`,
  imprimante negro `5225`, liga, imprimación, MDC-19 ≈ MD20). Los ~36 restantes (señales
  INVÍAS, defensas, captafaros, gaviones, transporte m³-km, derrumbes…) no tienen
  equivalente: la biblioteca es urbana. Hay empates finos (SBG A vs SBG B, CRL-0 vs
  CRL-40) y unidades distintas (demarcación INVÍAS por metro, la nuestra por m²).
- **Insumos.** Los 54 APUs usan 134 insumos únicos (71 materiales, 49 equipos,
  9 transportes, 5 de mano de obra). Por nombre solo 6 cruzan claro; muchos tienen par
  con otro nombre («Compactador manual vibratorio (rana)» = «BENITIN»).
- **Unidades del catálogo.** Equipo en `HR` o `DIA`, mano de obra en `JR` o `HR`. El
  insumo INVÍAS trae horas o jornales: hace falta un factor de conversión.
- **Fórmulas de la hoja INVÍAS** (verificadas fila por fila): material
  `valor = cantidad × precio`; equipo `valor = tarifa_hora × rendimiento` (el rendimiento
  ya es horas por unidad); transporte `valor = cantidad × distancia × tarifa`; mano de
  obra `valor = jornal_total ÷ rendimiento`, pero 42 de 95 filas además multiplican por
  la columna de trabajadores — la columna no es confiable.

## Decisiones (del usuario, 2026-12-09)

1. Las dos piezas se diseñan juntas: equivalencias de APU y crear APU desde el INVÍAS.
2. Se trabaja **dentro de la corrida INVÍAS** (botón + diálogo), no en una página aparte.
3. **Equivalencia de insumo una sola vez**, guardada y reusada por todos los APUs y
   licitaciones. Un insumo que no existe se da de alta con precio que pone la persona
   (`COSTO INTERNO`). El precio INVÍAS **nunca** se usa como costo.
4. Propuesta determinística **más** un botón «Proponer con IA» (nombres y unidades, sin
   dinero). Propone; confirma la persona.
5. Código del APU creado: `INV-` + ítem de pago (`INV-320.1.1`; segunda versión
   `INV-320.1.1-2`).

## Datos

Dos tablas nuevas, compartidas por todas las licitaciones INVÍAS, en el mismo repo de
dominio que las referencias (`datos/referencias_db.py` + `datos/pg/referencias_pg.py`,
`corridas.db` / schema `corridas`). **No llevan dinero.**

**`equivalencia_apu`**

| columna | |
|---|---|
| `id` | |
| `item_pago` | `"320.1.1"`, tal cual lo da `item_pago_original` |
| `descripcion_norm`, `unidad_norm` | de la actividad INVÍAS al confirmar (`nucleo/texto.normalizar`) |
| `descripcion`, `unidad` | originales, para mostrar |
| `apu_codigo`, `shift` | `NULL` si es «sin equivalente» |
| `sin_equivalente` | bool |
| `confirmado_por`, `confirmado_en` | |

`UNIQUE(item_pago, descripcion_norm, unidad_norm)`; confirmar de nuevo el mismo triple
lo **reemplaza** (upsert). La clave lleva descripción y unidad porque un ítem
particular (`450.1P`) puede significar otra cosa en otro pliego: los dos significados
conviven. Una equivalencia se **aplica** solo si el triple coincide exacto; si existe el
ítem de pago con otra descripción o unidad, el diálogo lo muestra como «cambió desde que
se guardó» con la anterior como pista, y no se aplica sola.

**`equivalencia_insumo`**

| columna | |
|---|---|
| `id` | |
| `grupo` | `material` · `equipo` · `mano_obra` · `transporte` (el de la hoja) |
| `nombre_norm`, `unidad_norm` | del insumo INVÍAS |
| `nombre`, `unidad` | originales |
| `insumo_codigo`, `insumo_nombre` | nuestro insumo: la identidad código + nombre del costeo (`cruce.elegir`) |
| `factor` | `> 0`; cantidad nuestra = cantidad INVÍAS × factor |
| `confirmado_por`, `confirmado_en` | |

`UNIQUE(grupo, nombre_norm, unidad_norm)`, upsert. El insumo INVÍAS no trae código: su
identidad es grupo + nombre + unidad. Para mano de obra la unidad INVÍAS guardada es
`JR` y para equipo `HR` (la hoja no trae unidad en esas secciones; son las unidades en
que sale la cantidad convertida, abajo).

Cada confirmación se registra en auditoría (`servicio/auditoria.py`), como cualquier
alta. Las referencias necesitan un método nuevo `apus_de_fuente(fuente_id)` (todas las
filas `referencia_apu` de una fuente) en los dos backends.

Riesgo conocido, igual que las listas NP: `seed --force` en Postgres hace
`DROP SCHEMA corridas` y se lleva las equivalencias; en SQLite no.

## Propuestas (determinísticas)

Un módulo de dominio nuevo, `dominio/equivalencias_invias.py`, sin dinero en su salida.

**APU.** Para cada APU de referencia, contra los APUs de la biblioteca en el turno del
ítem:

```
puntaje = 0,45 × nombre + 0,40 × composición + 0,15 × unidad
nombre      = 0,5 × similarity(desc, nombre) + 0,5 × jaccard(tokens)
composición = fracción de materiales/equipos INVÍAS (sin herramienta menor) que tienen
              un componente del APU con jaccard de tokens ≥ 0,5
unidad      = 1 si las unidades normalizadas coinciden (`m`=`ML`, `u`=`UN`, `m3`=`M3`…)
```

Devuelve los 3 mejores con su desglose («nombre 0,50 · materiales 2 de 4 · unidad
igual»). No hay umbral de asignación: todo es propuesta. Una equivalencia guardada que
aplica (triple exacto) va primero, marcada «guardada».

**Insumo.** Para cada insumo único INVÍAS de la licitación: si hay
`equivalencia_insumo`, esa; si no, los 5 más parecidos del catálogo visible
(`list_insumos`, la búsqueda de la mesa), con `similarity` + jaccard. El factor se
propone: 1 si las unidades coinciden; `HR → DIA` = 1/8; `JR → HR` = 8; si no hay regla,
vacío (la persona lo escribe).

## Propuesta con IA

`ApuAdvisor` gana un método por tipo (APUs / insumos), con salida estructurada como
`componer`. El payload sale de helpers nuevos en `dominio/privacy.py` y pasa por
`safe_json`:

- APU: descripción y unidad INVÍAS, nombres de sus materiales/equipos, y para cada
  candidato (los 10 mejores determinísticos) código, nombre, unidad y nombres de sus
  componentes.
- Insumo: grupo, nombre y unidad INVÍAS, y los 10 mejores del catálogo (código, nombre,
  unidad).

**Nunca** van `precio`, `tarifa`, `jornal`, `valor`, `costo_directo` ni el dict de
referencia (todas esas claves ya están en `_FORBIDDEN_KEYS`; se agrega `prestaciones`,
el único campo monetario de la hoja que falta). La IA solo puede escoger
entre los candidatos que se le dieron, o «ninguno», con una frase de por qué; lo que
devuelva fuera de la lista se descarta. Sin `ANTHROPIC_API_KEY` el botón queda
deshabilitado y el endpoint responde 503, como la composición.

## Conversión de rendimientos (crear APU desde el INVÍAS)

Por componente de la hoja, la cantidad INVÍAS por unidad de actividad sale del cociente
`valor ÷ precio` de la propia fila — exacto por construcción, y esquiva la columna de
trabajadores que no es confiable:

| sección | cantidad INVÍAS | unidad |
|---|---|---|
| material | `valor ÷ precio` (= cantidad) | la de la fila |
| equipo | `valor ÷ tarifa_hora` (= rendimiento) | `HR` |
| mano de obra | `valor ÷ jornal_total` | `JR` |
| transporte | `valor ÷ tarifa` (= cantidad × distancia) | `m3-km` / `kg-km` |

Rendimiento nuestro = cantidad INVÍAS × `factor` de la equivalencia de insumo. Si
`precio` es 0 o falta, el componente entra sin rendimiento y con aviso. El cociente usa
los valores de la hoja **solo para derivar cantidades**: la salida no lleva dinero y no va
a la IA.

- **Herramienta menor (%MO):** entra con su equivalencia pero sin rendimiento; la persona
  lo pone en el diálogo de alta (que ya deja escribir el costo y calcula el rendimiento).
- **Transporte:** entra con el rendimiento del pliego y **sin clasificar**; la alerta
  existente («M3-KM sin clasificar») pide clasificarlo en la pantalla de transporte, y
  desde ahí se costea con la distancia del proyecto. No se clasifica solo.

Verificación: con los precios INVÍAS de la hoja, Σ(cantidad × precio) de lo convertido
(factor 1) tiene que dar el costo directo de la hoja. Es la prueba de regresión.

## Pantalla

En la corrida, solo si `origen.referencia_fuente_id` existe: botón **«Equivalencias
INVÍAS»** que abre un diálogo grande con dos pestañas. Tabla densa, sin cards.

**Pestaña APUs.** Un renglón por ítem de pago de la licitación (54 en el 062), en el
orden del pliego con títulos de capítulo. Columnas: ítem de pago · descripción y unidad
INVÍAS · propuesta (código, nombre, unidad) · por qué · estado (*guardada*, *propuesta*,
*sin equivalente*, *cambió desde que se guardó*). Acciones: **Confirmar**, **Cambiar**
(buscador de APUs existente), **Sin equivalente**, **Crear APU desde el INVÍAS**. Unidad
distinta = ámbar con aviso; se puede confirmar igual. Arriba: **Proponer con IA** y
**Confirmar marcadas**.

**Pestaña Insumos.** Los insumos únicos de los APUs de la licitación (134 en el 062).
Columnas: grupo · insumo y unidad INVÍAS · propuesta · unidad nuestra · factor
(editable) · estado. Acciones: **Confirmar**, **Cambiar** (buscador de insumos), **Crear
insumo** (alta de siempre, precio a mano, `COSTO INTERNO`). **Proponer con IA** arriba.

**Crear APU desde el INVÍAS.** Si al APU le falta algún insumo por cruzar, no avanza:
dice cuáles y lleva a la pestaña Insumos. Con todo cruzado, pide al servidor un
**borrador** y abre `DialogoAgregarApu` en modo `crear` con `inicial`: código
`INV-<ítem>` (o `-2`, `-3` si ya existe), nombre y unidad INVÍAS, turno del ítem, y los
componentes convertidos. Al lado, el APU INVÍAS de referencia (el panel que ya existe).
Al guardar (`autoria.crear_apu`, mismas reglas de siempre) se confirma la equivalencia
de ese ítem con el APU nuevo y se aplica a sus filas.

## Aplicar a las filas

Confirmar una equivalencia de APU (o crear el APU) asigna el APU a las filas de **esta**
corrida con ese ítem de pago y ese triple, con `confirmar_items(asignaciones=…)` (un solo
recosteo). Quedan `confirmed`: una persona confirmó el par para ese ítem.

- No se tocan filas ya `confirmed` con otro APU ni filas con `costo_manual`. Vuelven en
  `salteadas` con el motivo, y el diálogo lo dice.
- El servidor recalcula qué filas aplica; el cliente solo dice ítem y APU.
- Corrida congelada o con el plan a medias: el diálogo abre en solo lectura y las
  escrituras responden como hoy (`_exigir_editable`).
- «Sin equivalente» no toca filas.

## Armado y «Volver a buscar APU»

Una sola regla, en una sola función del `Assembler` (`codigo_directo(item)`), que usan
`assemble_item` **y** `rebuscar` (hoy cada uno repite la regla del `codigo_sugerido`):

1. Si `codigo_sugerido` existe en la biblioteca → ese (IDU, sin cambios).
2. Si no, si `item_pago_original` tiene `equivalencia_apu` con el triple exacto, no es
   «sin equivalente» y el APU existe → ese, `auto`, confianza 1,0, motivo «Equivalencia
   INVÍAS 320.1.1 → 4556».
3. Si no, el matcher de siempre.

El `Assembler` carga las equivalencias una vez (un diccionario por triple), no fila por
fila. Una fila con equivalencia que cambió pasa por el matcher; el diálogo la marca.

## Endpoints

| método | ruta | rol |
|---|---|---|
| GET | `/api/corridas/{id}/equivalencias-invias` | consulta — propuestas de APUs e insumos |
| POST | `/api/corridas/{id}/equivalencias-invias/apu` | editor — `{item_pago, apu_codigo, shift}` o `{item_pago, sin_equivalente: true}`; guarda y aplica; devuelve `salteadas` y la vista |
| POST | `/api/corridas/{id}/equivalencias-invias/insumo` | editor — `{grupo, nombre, unidad, insumo_codigo, insumo_nombre, factor}` |
| POST | `/api/corridas/{id}/equivalencias-invias/proponer-ia` | editor — `{tipo: "apus"|"insumos"}`; 503 sin llave |
| GET | `/api/corridas/{id}/equivalencias-invias/borrador/{item_pago}` | editor — borrador del APU, o 409 con `insumos_faltantes` |

Todo responde 404 si la corrida no tiene `referencia_fuente_id`. El borrador no lleva
dinero (componentes con código, nombre, unidad y rendimiento).

## Errores

- Alta del APU falla (código repetido, `CodigoCompartido`…): el mensaje de siempre del
  diálogo; no se guarda la equivalencia.
- El alta funciona y falla guardar la equivalencia (dos bases sin transacción común): el
  APU queda creado y el mensaje lo dice; se confirma a mano desde el renglón. Nunca en
  silencio.
- IA sin llave, sin saldo o con error: el botón avisa (`IANoDisponible`, mismos
  mensajes que la composición); las propuestas determinísticas siguen.
- Factor ≤ 0 o vacío: 400; el diálogo no deja confirmar.

## Pruebas

- Regresión con los pliegos reales (`APU_INVIAS_062_XLSX` / `_064_`, se saltan si no
  están): conversión — Σ(cantidad × precio) = costo directo de la hoja en los 54 APUs;
  propuestas — los pares claros medidos (`4556`, `4487`, `7751`, `3978`, `5241`,
  `5225`) salen de primeros para su ítem.
- Equivalencias: confirmar y volver a armar la misma licitación → entra directo; triple
  distinto → no se aplica; fila `confirmed` o con `costo_manual` → `salteadas`.
- `codigo_directo`: la misma respuesta en `assemble_item` y en `rebuscar`.
- Contrato de los repos (SQLite y Postgres), upsert por clave única.
- Privacidad: los payloads de IA pasan `assert_no_money`; prueba que falla si el
  borrador o el payload llevan `precio`/`valor`/`tarifa`/`jornal`.
- Web: diálogo (pestañas, estados, ámbar por unidad, solo lectura en congelada) y el
  prellenado de `DialogoAgregarApu`.

## Fuera de alcance

Página global de equivalencias, Fase B (importar la base `Territorio`), listas de
precios regionales, clasificar solo el transporte de un APU creado, gemelo nocturno
automático de los APUs `INV-` (el alta lo permite como siempre).
