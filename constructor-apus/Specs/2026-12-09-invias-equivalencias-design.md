> Espejo automático — no editar aquí. Fuente: `docs/superpowers/specs/2026-12-09-invias-equivalencias-design.md`

# Equivalencias INVÍAS y «Crear APU desde el APU INVÍAS» — diseño

Fecha: 2026-12-09. Rama: `feat/invias-equivalencias` (sale de master 31d0890, Fase A ya en
producción). Spec anterior: `2026-12-07-invias-fase-a-design.md`. Revisado por Fable el
mismo día (`.superpowers/sdd/invias-equivalencias-spec-review.md`, 1 crítico + 12
importantes + 9 menores, todos incorporados aquí).

## Problema

Una corrida INVÍAS arma **cero** APUs: los nombres del pliego son cortos
(«SUBBASE GRANULAR CLASE A») y los de nuestra biblioteca IDU son largos, así que el
matcher da 0,36–0,52 y el mínimo para asignar es 0,55. El ítem de pago INVÍAS
(`320.1.1`) es un código, pero de INVÍAS: no existe en nuestra biblioteca, así que la vía
directa que usa el IDU (`codigo_sugerido`) no sirve.

### Lo que se midió (062 y 064, 54 APUs de referencia, biblioteca local de 1183 APUs)

- **APUs.** Comparando nombre + materiales/equipos + unidad, unos 12–18 de los 54 tienen
  un equivalente real en la biblioteca y casi siempre sale de primero (SBG A `4556`, BG A
  `4487`, fresado `7751`, tubería 900 mm = 36" `3978`, tacha bidireccional `5241`,
  imprimante negro `5225`, liga, imprimación, MDC-19 ≈ MD20). Los ~36 restantes (señales
  INVÍAS, defensas, captafaros, gaviones, transporte m³-km, derrumbes…) no tienen
  equivalente: la biblioteca es urbana. Hay empates finos (SBG A vs SBG B, CRL-0 vs
  CRL-40) y unidades distintas (demarcación INVÍAS por metro, la nuestra por m²).
- **Filas.** 54 ítems de pago distintos; 11 aparecen en dos filas (misma descripción y
  unidad); 1 fila sin ítem de pago (el Rutinario). La descripción y unidad de la PO
  coinciden con las de la hoja en los 54.
- **Insumos.** Los 54 APUs usan 134 insumos únicos (71 materiales, 49 equipos,
  9 transportes, 5 de mano de obra); ninguno aparece con dos unidades. Por nombre solo 6
  cruzan claro; muchos tienen par con otro nombre («Compactador manual vibratorio (rana)»
  = «BENITIN»).
- **Unidades del catálogo.** Equipo en `HR` o `DIA`, mano de obra en `JR` o `HR`: hace
  falta un factor de conversión.
- **Columnas de la hoja INVÍAS** (verificadas fila por fila en los dos pliegos):
  material `valor = cantidad × precio`; equipo `valor = tarifa_hora × rendimiento` (el
  rendimiento ya es horas por unidad); transporte `valor = cantidad × distancia × tarifa`;
  mano de obra `valor = jornal_total ÷ rendimiento`, donde **`jornal` y `jornal_total` son
  de la cuadrilla entera**: el jornal de una persona es `jornal_total ÷ trabajadores`,
  constante por oficio (Obrero 61.865 en las 51 filas, Oficial 105.171 en las 37). 53 de
  las 95 filas tienen más de un trabajador. La herramienta menor (`HERRAMIENTA MENOR
  (%MO)`, en 51 de los 54 APUs) lleva la base de mano de obra en `tarifa_hora` y el
  porcentaje en `rendimiento`.

## Decisiones del usuario (2026-12-09)

1. Las dos piezas se diseñan juntas: equivalencias de APU y crear APU desde el INVÍAS.
2. Se trabaja **dentro de la corrida INVÍAS** (botón + diálogo), no en una página aparte.
3. **Equivalencia de insumo una sola vez**, guardada y reusada por todos los APUs y
   licitaciones. Un insumo que no existe se da de alta con precio que pone la persona
   (`COSTO INTERNO`). El precio INVÍAS **nunca** se usa como costo.
4. Propuesta determinística **más** un botón «Proponer con IA» (nombres y unidades, sin
   dinero). Propone; confirma la persona.
5. Código del APU creado: `INV-` + ítem de pago (`INV-320.1.1`; segunda versión
   `INV-320.1.1-2`).

## Puntos por defecto (confirmados por el usuario el 2026-12-10)

La revisión encontró choques que decidía el usuario. Los cuatro valores quedaron
confirmados tal cual:

- **D-a. El borrador lleva el precio de NUESTRO catálogo** (lista Principal), igual que
  cualquier `ApuDetalle`, para que el diálogo de alta calcule costo y total en vivo. La
  regla queda «nunca dinero del pliego»; el borrador no va a la IA. (Alternativa: borrador
  sin dinero y el frontend pide los precios en un lote.)
- **D-b. El transporte de un APU creado avisa siempre en el borrador**: «se costea con la
  distancia del pliego hasta que lo clasifiques en Transporte» (la alerta del costeo solo
  sale si el proyecto tiene distancias y el insumo es `M3-KM`; los `kg-km` nunca se
  reescalan).
- **D-c. La segunda versión `INV-…-2` exige cambiar el nombre**: la regla de nombre único
  de `crear_apu` la rechaza con el mismo nombre INVÍAS, y el diálogo ya lo avisa en vivo.
  No se abre excepción en la regla de unicidad.
- **D-d. La ejecución va en tres entregas** que se prueban solas (ver «Entregas»), sin
  reabrir la decisión 1.

## Datos

Dos tablas nuevas, compartidas por todas las licitaciones INVÍAS, en un repo propio
(`datos/equivalencias_db.py` + `datos/pg/equivalencias_pg.py`, `alm.equivalencias`; no en
el de referencias, que lleva dinero y este no), en `corridas.db` / schema `corridas`, creadas con `CREATE TABLE IF NOT EXISTS` desde
`db/corridas.sql` y su espejo Postgres). **No llevan dinero.**

**`equivalencia_apu`**

| columna | |
|---|---|
| `id` | |
| `item_pago` | `"320.1.1"`, tal cual lo da `item_pago_original` |
| `descripcion_norm`, `unidad_norm` | del `LicitacionItem` de la fila (`nucleo/texto.normalizar`) |
| `descripcion`, `unidad` | originales, para mostrar |
| `apu_codigo` | `NULL` si es «sin equivalente». **Sin turno**: el turno es siempre el del ítem |
| `sin_equivalente` | bool |
| `confirmado_por`, `confirmado_en` | |

`UNIQUE(item_pago, descripcion_norm, unidad_norm)`; confirmar de nuevo el mismo triple
lo **reemplaza** (upsert). La clave lleva descripción y unidad porque un ítem
particular (`450.1P`) puede significar otra cosa en otro pliego: los dos significados
conviven. El triple sale del `LicitacionItem` de la fila (lo único que tiene el armado);
el servidor lo deriva de las filas de la corrida con ese ítem de pago, y si en una misma
corrida un ítem de pago aparece con dos descripciones hay un renglón por triple. Una
equivalencia se **aplica** solo si el triple coincide exacto; si existe el ítem de pago con
otra descripción o unidad, el diálogo lo muestra como «cambió desde que se guardó» con la
anterior como pista, y no se aplica sola.

**`equivalencia_insumo`**

| columna | |
|---|---|
| `id` | |
| `grupo` | `material` · `equipo` · `mano_obra` · `transporte` (el de la hoja) |
| `nombre_norm`, `unidad_norm` | del insumo INVÍAS |
| `nombre`, `unidad` | originales |
| `insumo_codigo`, `insumo_nombre` | nuestro insumo: la identidad código + nombre del costeo (`cruce.elegir`) |
| `factor` | `> 0`, o `NULL` para la herramienta menor; cantidad nuestra = cantidad INVÍAS × factor |
| `confirmado_por`, `confirmado_en` | |

`UNIQUE(grupo, nombre_norm, unidad_norm)`, upsert. El insumo INVÍAS no trae código: su
identidad es grupo + nombre + unidad. La hoja no trae unidad en equipo ni mano de obra;
se guardan con la unidad en que sale la cantidad convertida: `HR` para equipo, `JR` para
mano de obra, y `%MO` (sin factor) para la herramienta menor.

Cada confirmación se escribe con `alm.transaccion("corridas")` y se registra en auditoría
(`servicio/auditoria.py`). Las referencias necesitan un método nuevo
`apus_de_fuente(fuente_id)` en los dos backends.

Riesgo conocido, igual que las listas NP: `seed --force` en Postgres hace
`DROP SCHEMA corridas` y se lleva las equivalencias; en SQLite no.

## Vista sin dinero de un APU de referencia

Una función nueva junto al lector, en `dominio/presupuesto_invias.py`, convierte un APU de
referencia en su **vista sin dinero**: lista de `{grupo, nombre, unidad, cantidad}` por
unidad de actividad. Sale de columnas que no son dinero — no se divide por ningún precio
(`valor ÷ precio` no es exacto: en 8 filas del 062 el valor viene redondeado):

| sección | cantidad INVÍAS por unidad | unidad |
|---|---|---|
| material | `cantidad` | la de la fila |
| equipo | `rendimiento` (horas) | `HR` |
| mano de obra | `trabajadores ÷ rendimiento` (jornales de **una** persona) | `JR` |
| transporte | `cantidad × distancia` | `m3-km` / `kg-km` de la fila |
| herramienta menor | `rendimiento` (el porcentaje) | `%MO` |

Si `trabajadores` o `rendimiento` es 0, la fila sale sin cantidad y con aviso. Una fila con
`valor` 0 (un caso real: herramienta menor de 650.4.2) no sale. **Todo lo demás consume
solo esta vista** — el módulo de propuestas, la IA y el borrador —, nunca
`componentes_ref`. Así el cálculo no toca campos monetarios y el invariante #1 queda en
un solo lugar.

## Propuestas (determinísticas)

Un módulo de dominio nuevo, `dominio/equivalencias_invias.py`, sin dinero en su salida.

**Costo.** La biblioteca (índice + `get_components_bulk`) y el catálogo visible se leen
**una vez** por petición, en lote; nada de una consulta por renglón. Antes de
`similarity` se prefiltra por tokens en común con un índice invertido (como la vía rápida
del matcher). Presupuesto que el plan debe medir: el GET completo (54 APUs + 134 insumos)
bajo 2 s en local; el escaneo completo sin prefiltro tarda 8,5 s.

**APU.** Para cada APU de referencia, contra los APUs de la biblioteca en el turno del
ítem:

```
puntaje = 0,45 × nombre + 0,40 × composición + 0,15 × unidad
nombre      = 0,5 × similarity(desc, nombre) + 0,5 × jaccard(tokens)
composición = fracción de materiales/equipos INVÍAS (sin herramienta menor) que tienen
              un componente del APU con jaccard de tokens ≥ 0,5
unidad      = 1 si las unidades normalizadas coinciden
```

Tokens: `nucleo/relevancia.normalize`, separado por espacios, sin tokens de 1 carácter y
sin las palabras vacías `DE LA EL EN Y PARA CON DEL POR A LOS LAS TIPO INCLUYE UN UNA O
E X M M3 M2 KG UND` (en mayúsculas: `normalize` devuelve mayúsculas). Unidades
equivalentes, comparadas tras `normalizar(u).replace(" ", "")`: `M` = `ML` = `MT`;
`U` = `UN` = `UND`; `M3` = `MT3`; `M2` = `MT2`. Sin `m³`/`m²`: `normalizar` borra el
superíndice y `m³` quedaría como `M`. Son las del script corregido que produjo las
mediciones (`scratchpad/scripts/equiv_v2.py`), y la regresión depende de ellas.

Devuelve los 3 mejores con su desglose («nombre 0,50 · materiales 2 de 4 · unidad
igual»). No hay umbral de asignación: todo es propuesta. Una equivalencia guardada que
aplica (triple exacto) va primero, marcada «guardada».

**Insumo.** Para cada insumo único INVÍAS de la licitación: si hay
`equivalencia_insumo` vigente, esa; si no, los 5 más parecidos del catálogo visible
(`precios.todos_no_ocultos()` rankeado en memoria con `similarity` + jaccard sobre los
prefiltrados; `list_insumos` no sirve, hace AND de todas las palabras y solo 14 de 134
devuelven algo). La unidad de nuestros insumos, que `todos_no_ocultos` no trae, sale de
un método en lote nuevo en los dos backends. El factor se propone: 1 si las unidades
coinciden; `HR → DIA` = 1/8; `JR → HR` = 8; si no hay regla, vacío (la persona lo
escribe). La herramienta menor propone `6092 HERRAMIENTA MENOR` sin factor.

## Propuesta con IA

`ApuAdvisor` gana un método por tipo (APUs / insumos), con salida estructurada como
`componer`. El servicio importa `ApuAdvisor` e `IANoDisponible` desde
`dominio/equivalencias_invias.py` (re-exportados, como `consulta_chat.py`), porque
`test_servicio_no_importa_ai_assist` prohíbe nombrar `ai_assist` en `servicio/`.

- Solo los renglones **sin equivalencia guardada**.
- Lotes de 25 renglones por llamada, en secuencia; tope de 150 renglones por petición.
- SSE con progreso por lote, como la composición.
- La respuesta **no se persiste**: vive en el diálogo. Recargar y volver a pedir se paga
  de nuevo (aceptado: es centavos y evita una tabla).

El payload sale de helpers nuevos en `dominio/privacy.py` y pasa por `safe_json`:

- APU: descripción y unidad INVÍAS, nombres de sus materiales/equipos (de la vista sin
  dinero), y para cada candidato (los 10 mejores determinísticos) código, nombre, unidad y
  nombres de sus componentes.
- Insumo: grupo, nombre y unidad INVÍAS, y los 10 mejores del catálogo (código, nombre,
  unidad).

**Nunca** van `precio`, `tarifa`, `jornal`, `valor`, `costo_directo`, `prestaciones` ni
`componentes_ref` (todas en `_FORBIDDEN_KEYS`; se agrega `prestaciones`, la única que
faltaba). La IA solo puede escoger entre los candidatos que se le dieron, o «ninguno»,
con una frase de por qué; lo que devuelva fuera de la lista se descarta. Sin
`ANTHROPIC_API_KEY` el botón queda deshabilitado y el endpoint responde 503, como la
composición.

## Crear APU desde el INVÍAS (borrador)

Con todos los insumos del APU cruzados, el servidor arma el **borrador**: código `INV-<ítem>`
(o `-2`, `-3` si ya existe; un APU nocturno lleva ` N` al final, `INV-320.1.1 N`, como
`autoria._codigo_con_turno`), nombre y unidad INVÍAS, turno del ítem, y por cada fila de la
vista sin dinero el insumo equivalente con rendimiento = cantidad INVÍAS × factor y el
`precio_unitario` de nuestro catálogo (D-a). Si falta algún insumo por cruzar, responde
409 con `insumos_faltantes`.

- **Herramienta menor** (51 de 54 APUs): entra con `6092` y **sin rendimiento**. La persona
  lo escribe antes de guardar (`crear_apu` rechaza rendimiento ≤ 0); con D-a el campo
  Costo del diálogo calcula el rendimiento desde el costo que escriba.
- **Transporte**: entra con `cantidad × distancia` del pliego y con el aviso de D-b. No se
  clasifica solo.

**Cambios a `DialogoAgregarApu`** (871 líneas, tres consumidores; se cambia por adición,
sin tocar a los otros dos):
1. Un rendimiento `null` se muestra vacío (hoy `String(null)` escribe `"null"`).
2. Un panel opcional al lado con el APU INVÍAS de referencia (el panel que ya existe).
3. Un aviso por fila opcional (el de transporte, D-b).
4. Después de `onCreado`, el diálogo de equivalencias llama al POST de equivalencia con
   el APU creado; eso queda en el llamador, no en `DialogoAgregarApu`.

Al guardar va por `autoria.crear_apu` (unicidad, `CodigoCompartido`, auditoría de
siempre); D-c aplica a la segunda versión.

## Pantalla

En la corrida, solo si `origen.referencia_fuente_id` existe: botón **«Equivalencias
INVÍAS»** que abre un diálogo grande con dos pestañas. Tabla densa, sin cards. La fila sin
ítem de pago (el Rutinario) no aparece ni puede tener equivalencia: sigue con el flujo de
costo a mano.

**Pestaña APUs.** Un renglón por triple (en la práctica, por ítem de pago: 54 en el 062),
en el orden del pliego con títulos de capítulo. Columnas: ítem de pago · descripción y
unidad INVÍAS · propuesta (código, nombre, unidad) · por qué · estado (*guardada*,
*propuesta*, *sin equivalente*, *cambió desde que se guardó*, *el APU ya no existe*).
Acciones: **Confirmar**, **Cambiar** (buscador de APUs existente), **Sin equivalente**,
**Crear APU desde el INVÍAS**. Unidad distinta = ámbar con aviso; se puede confirmar
igual. Arriba: **Proponer con IA** y **Confirmar marcadas**. Ningún renglón viene marcado
por defecto.

**Pestaña Insumos.** Los insumos únicos de los APUs de la licitación (134 en el 062).
Columnas: grupo · insumo y unidad INVÍAS · propuesta · unidad nuestra · factor
(editable) · estado (*guardada*, *propuesta*, *el insumo ya no existe* cuando el nuestro
se ocultó o no se encuentra por código + nombre — se trata como por cruzar). Acciones:
**Confirmar**, **Cambiar** (buscador de insumos), **Crear insumo** (alta de siempre,
precio a mano, `COSTO INTERNO`). **Proponer con IA** arriba.

Crear APU desde un renglón con insumos faltantes dice cuáles faltan y lleva a la pestaña
Insumos.

Confirmar devuelve solo el renglón afectado, las filas aplicadas y `salteadas`; no
recalcula las 54 propuestas.

## Aplicar a las filas

Confirmar una equivalencia de APU (o crear el APU) asigna el APU a las filas de **esta**
corrida con ese triple. Lo hace una función nueva del servicio que:

1. Llama `_exigir_editable` (congelada o plan a medias → error de siempre; el diálogo abre
   en solo lectura).
2. Lee las filas una vez y resuelve el turno: el del ítem si el APU existe en él; si no,
   el gemelo que exista (la misma caída de `_build`). Sin ninguno, error claro.
3. Filtra, porque **`confirmar_items` no filtra nada** (pisa `confirmed`, borra
   `costo_manual` y `revision_json`, no mira el plan):
   - saltea filas con `costo_manual`;
   - saltea filas `confirmed` con un APU distinto **salvo** que ese APU sea el de la
     equivalencia que se está reemplazando (así corregir una equivalencia equivocada
     también corrige sus filas);
   - en **Confirmar marcadas** (gesto masivo) saltea filas con composición en curso
     (`composiciones.estados_vigentes`, el mismo candado que volver a buscar,
     `COMPOSICION_EN_CURSO`); confirmar el renglón a mano sí las asigna.
4. Llama `confirmar_items(asignaciones=…)` con lo que quedó (un solo recosteo) y devuelve
   `salteadas` con su motivo.

Las filas quedan `confirmed` (una persona confirmó el par mirando esta corrida). En una
corrida futura la misma equivalencia entra `auto` por el armado: es a propósito — ahí
nadie miró la fila todavía, y `auto` la deja al alcance de volver a buscar y de la
revisión. «Sin equivalente» no toca filas. El servidor recalcula todo; el cliente solo
dice ítem de pago y APU.

## Armado y «Volver a buscar APU»

Una sola regla, en una sola función del `Assembler` (`codigo_directo(item)`), que usan
`assemble_item` **y** `rebuscar` (hoy cada uno repite la regla del `codigo_sugerido`):

1. Si `codigo_sugerido` existe en la biblioteca → ese (IDU, sin cambios).
2. Si no, si `item_pago_original` tiene `equivalencia_apu` con el triple exacto, no es
   «sin equivalente» y el APU existe → ese, `auto`, confianza 1,0, motivo «Equivalencia
   INVÍAS 320.1.1 → 4556». El turno es el del ítem, con la caída al gemelo de `_build`.
3. Si no, el matcher de siempre.

Las equivalencias se cargan **al primer uso** (perezoso, como `matcher`), en un diccionario
por triple: el `Assembler` también se construye en `confirmar_items` y en CLI/GUI. La
regla 2 corre para cualquier ítem con `item_pago_original` (también IDU); el triple exacto
la hace inofensiva fuera de INVÍAS. Una fila con equivalencia que cambió pasa por el
matcher; el diálogo la marca.

## Endpoints

| método | ruta | rol |
|---|---|---|
| GET | `/api/corridas/{id}/equivalencias-invias` | consulta — propuestas de APUs e insumos |
| POST | `/api/corridas/{id}/equivalencias-invias/apu` | editor — `{equivalencias: [{item_pago, descripcion, unidad, apu_codigo, sin_equivalente}], masivo: bool}` (una tanda, un solo recosteo); guarda y aplica; devuelve `{guardadas, aplicadas, salteadas, corrida}` |
| POST | `/api/corridas/{id}/equivalencias-invias/insumo` | editor — `{grupo, nombre, unidad, insumo_codigo, insumo_nombre, factor}` |
| POST | `/api/corridas/{id}/equivalencias-invias/proponer-ia` | editor — `{tipo: "apus"|"insumos"}`, SSE; 503 sin llave |
| GET | `/api/corridas/{id}/equivalencias-invias/borrador?item_pago=…` | editor — borrador del APU, o 409 con `insumos_faltantes` |

Todo responde 404 si la corrida no tiene `referencia_fuente_id`. El ítem de pago va en
query (`450.2P`, `630.1.4.2`), no en la ruta.

## Errores

- Alta del APU falla (código o nombre repetido, `CodigoCompartido`…): el mensaje de
  siempre del diálogo; no se guarda la equivalencia.
- El alta funciona y falla guardar la equivalencia (dos bases sin transacción común): el
  APU queda creado y el mensaje lo dice; se confirma a mano desde el renglón. Nunca en
  silencio.
- IA sin llave, sin saldo o con error: el botón avisa (`IANoDisponible`, mismos
  mensajes que la composición); las propuestas determinísticas siguen.
- Factor ≤ 0 o vacío (fuera de la herramienta menor): 400; el diálogo no deja confirmar.
- APU de la equivalencia que no existe en ningún turno: 400 con el motivo.

## Pruebas

- **Regresión con los pliegos reales** (`APU_INVIAS_062_XLSX` / `_064_`, se saltan si no
  están):
  - conversión: con la vista sin dinero, Σ(cantidad × precio de la fila de la hoja) — con
    precio de mano de obra `jornal_total ÷ trabajadores` y la herramienta menor sumando su
    `valor` tal cual — da el costo directo de la hoja con diferencia ≤ $0,01 en los 54
    APUs de los dos pliegos (medido). Detecta el error de la mano de obra por cuadrilla;
  - propuestas: los pares claros (`4556`, `4487`, `7751`, `3978`, `5241`, `5225`) salen de
    primeros para su ítem.
- Equivalencias: confirmar y volver a armar la misma licitación → entra directo y `auto`;
  triple distinto → no se aplica; fila `confirmed` con otro APU o con `costo_manual` →
  `salteadas`; reemplazar una equivalencia corrige sus filas; composición en curso →
  salteada solo en masivo.
- `codigo_directo`: la misma respuesta en `assemble_item` y en `rebuscar`; turno con caída
  al gemelo.
- Contrato de los repos (SQLite y Postgres), upsert por clave única.
- Privacidad: los payloads de IA pasan `assert_no_money`; la vista sin dinero y los
  payloads no llevan `precio`/`valor`/`tarifa`/`jornal`/`prestaciones`/`componentes_ref`.
- Rendimiento: el GET de propuestas del 062 bajo 2 s en local.
- Web: diálogo (pestañas, estados, ámbar por unidad, solo lectura en congelada), y en
  `DialogoAgregarApu` el rendimiento `null` vacío, el panel y el aviso por fila, sin
  cambiar a los otros consumidores.

## Entregas (D-d)

1. **Equivalencias de APU:** `equivalencia_apu` + pestaña APUs + aplicar + `codigo_directo`
   en armado y volver a buscar. Ya resuelve el «arma cero APUs» para los 12–18 ítems con
   equivalente.
2. **Insumos y crear APU:** vista sin dinero + `equivalencia_insumo` + pestaña Insumos +
   borrador + cambios a `DialogoAgregarApu`.
3. **Proponer con IA**, para APUs e insumos.

Cada entrega con su suite verde y su prueba en navegador antes de pasar a la siguiente.
La vista sin dinero (`presupuesto_invias.vista_sin_dinero`) pasa a la entrega 1: las
propuestas de APU necesitan los nombres de materiales y equipos. Plan de la entrega 1:
`docs/superpowers/plans/2026-12-10-invias-equivalencias-entrega-1.md`.

## Despliegue

- Tablas en los dos esquemas con `CREATE TABLE IF NOT EXISTS` al arrancar.
- Paso manual en producción: `supabase/migrations/0010_equivalencias_rls.sql` (RLS de
  las dos tablas), como la `0009`.
- Actualizar `CLAUDE.md`: tabla de módulos (`equivalencias_invias.py`), la sección
  INVÍAS, «No hacer» (no mandar `componentes_ref` a la IA, no aplicar una equivalencia
  sin triple exacto, `confirmar_items` no filtra) y el conteo de endpoints.

## Fuera de alcance

Página global de equivalencias, Fase B (importar la base `Territorio`), listas de
precios regionales, clasificar solo el transporte de un APU creado (el volumen del pliego
se pierde: el borrador guarda `cantidad × distancia`), gemelo nocturno automático de los
APUs `INV-` (el alta lo permite como siempre).
