> Espejo automático — no editar aquí. Fuente: `CLAUDE.md`

# CLAUDE.md

Guía para trabajar en este repositorio. Léela antes de modificar código.

## Qué es

**Armador de APUs** (Análisis de Precios Unitarios) de obra civil. Toma una lista de
licitación, reutiliza el histórico de la empresa para armar los APUs, y entrega un
**cuadro resumen** que compara **precio contractual** vs **precio de costo**.

## Invariante #1 — la IA nunca ve dinero (NO LA ROMPAS)

La IA solo decide la **estructura** de los APUs (qué insumos, qué rendimiento).
**Nunca** debe recibir precios, costos ni totales.

- Todo payload que salga hacia la IA pasa por `apu_tool/privacy.py::assert_no_money`,
  que recorre la estructura y **lanza `PrivacyViolation`** si encuentra un campo
  monetario. Preferimos *fallar* a *filtrar*.
- Lo que la IA recibe son los tipos `DePriced*` de `apu_tool/nucleo/models.py`, sin campos de precio.
- Solo `apu_tool/dominio/pricing.py` y `apu_tool/dominio/report.py` tocan dinero (más `apu_tool/servicio/consulta.py`, que solo reemplaza los marcadores del chat de consulta DESPUÉS de la última vuelta de la IA), y jamás se pasan a la IA.

Si agregas una llamada a la IA, construye el payload con helpers de `apu_tool/dominio/privacy.py` y
serialízalo con `privacy.safe_json(...)`. Si agregas un campo monetario nuevo,
añádelo a `_FORBIDDEN_KEYS` en `apu_tool/dominio/privacy.py`.

## Comandos

```bash
pip install -r requirements.txt

python run_cli.py demo      # semilla + ejemplo + cuadro resumen (todo)
python run_cli.py seed      # semillar las bases desde el Excel histórico
python run_cli.py seed --force  # re-semillar (borra datos mantenidos Y listas NP, sin Excel del que recuperarlas)
python run_cli.py build <licitacion.xlsx>
python run_cli.py status
python run_cli.py db price <codigo>     # precio vigente + historial de un insumo
python run_cli.py db update-price <codigo> <precio> [--fuente ...]
python run_gui.py           # interfaz tkinter

python -m pytest tests/ -q  # pruebas
```

La IA se activa solo si existe `ANTHROPIC_API_KEY`. **El armado nunca la usa**: es
determinístico y corre igual. Sin la llave lo que no hay es revisión ni composición a
pedido (el botón queda deshabilitado; el endpoint responde 503) — y no hay fallback
determinístico para la revisión a propósito: sería el matcher auditándose a sí mismo.
Modelo por defecto: `claude-sonnet-5`
(`apu_tool/config.py::AI_MODEL`, se cambia con la env `APU_AI_MODEL`). Si lo
cambias, el modelo debe soportar pensamiento adaptativo, `effort` y salida
estructurada: es lo que pide `dominio/ai_assist.py`.

## Arquitectura (flujo)

```
Excel histórico ──seed──► SQLite/Postgres (precios, apus, corridas, perfiles, auditoría)
entidad IDU ──► previsualiza (NO persiste) ──► usuario aprueba ──┐
lista licitación ─────────────────────────────────────────────────┴► encola ──► worker
   arma (reanudable) ──► confirma usuario ──► motor de precios
                                                          └─► cuadro resumen (Excel)
corrida armada ──► revisión con IA (sin dinero) ──► propone veredicto ──► confirma usuario
fila sin APU ──► composición con IA (sin dinero) ──► validación determinística
                                    └─► confianza calculada ──► aprueba usuario ──► autoria.crear_apu
mesa de composición ──► chat con el agente (busca, sin dinero) ──► propone cambios ──► aplica usuario (PUT de la mesa)
chat de consulta (siempre a mano) ──► IA busca (sin dinero) y escribe marcadores ──► servidor pone las cifras

Interfaces sobre el mismo pipeline (dominio/pipeline.py):
  interfaz/{cli,gui}.py (local) · servicio/ (FastAPI, 89 endpoints) + web/ (React) para multiusuario
```

`apu_tool/config.py` es transversal, fuera de cualquier paquete: rutas, umbrales de
matching, modelo de IA, clasificación de precios.

### `apu_tool/nucleo/` — tipos y utilidades puras (sin dependencias de otras capas)

| Módulo | Responsabilidad |
|--------|-----------------|
| `models.py`   | tipos del dominio; vistas `DePriced*` SIN dinero |
| `redondeo.py` | redondeo a la unidad (peso) en multiplicaciones monetarias |
| `relevancia.py` | orden por relevancia de una búsqueda + scorer `similarity` |
| `texto.py`    | normalización de texto compartida |

### `apu_tool/datos/` — persistencia (**toda** la persistencia pasa por aquí)

| Módulo | Responsabilidad |
|--------|-----------------|
| `repositorio.py`  | contratos de almacenamiento (`Protocol`), por dominio |
| `precios_db.py`   | SQLite de `precios.db` (catálogo + precios) |
| `apus_db.py`      | SQLite de `apus.db` (biblioteca de APUs) |
| `carpetas_db.py`  | SQLite de carpetas de corridas |
| `corridas_db.py`  | SQLite de `corridas.db` (estado de corridas en curso) |
| `composiciones_db.py` | SQLite del expediente de composición (vive en `corridas.db`, repo aparte por dominio, como `carpetas_db.py`) |
| `referencias_db.py` | SQLite de la biblioteca de APUs de referencia (INVÍAS; vive en `corridas.db`, repo aparte por dominio, LLEVA DINERO) |
| `equivalencias_db.py` | SQLite de las equivalencias INVÍAS ítem de pago → APU (vive en `corridas.db`, repo aparte por dominio, SIN dinero) |
| `auditoria_db.py` | SQLite de auditoría (`seguridad.db`) |
| `notas_db.py`     | SQLite de notas de insumos/APUs (vive en `seguridad.db`, sobrevive a `seed --force`) |
| `perfiles_db.py`  | SQLite de perfiles (identidad + rol) |
| `almacen.py`      | fachada que agrupa los repos SQLite/Postgres |
| `seed.py`         | ingesta Excel histórico → bases |
| `correcciones.py` | correcciones de código aplicadas al semillar |
| `migracion_pg.py` | migración SQLite → Postgres (Supabase); corridas NO se migran |
| `pg/`             | backend Postgres (espejo 1:1 de los `*_db.py`, para la nube) |

### `apu_tool/dominio/` — motor de negocio (`pricing.py` es el **único** que ve dinero)

| Módulo | Responsabilidad |
|--------|-----------------|
| `licitacion.py`          | lectura de la lista de entrada + generador de ejemplo |
| `presupuesto.py`         | lectura del Formulario 1 del IDU: capítulos, validación y conciliación |
| `presupuesto_invias.py`  | lectura de la licitación INVÍAS (hoja PO + hojas de APU): capítulos en dos niveles, contractual sin AIU, conciliación, referencias y `huella` |
| `equivalencias_invias.py` | propuestas determinísticas de equivalencia ítem de pago INVÍAS → APU (nombre + composición + unidad, sobre la vista sin dinero) y `triple` |
| `entrada.py`             | registro entidad → lector de presupuesto (único punto de despacho) |
| `matching.py`            | matcher determinístico (fuzzy, sin dependencias externas) |
| `cruce.py`               | cruce insumo-de-APU ↔ insumo-de-catálogo por código+nombre |
| `compose.py`             | candidatos de insumos para el agente de composición + `rendimientos_observados()` (rango del insumo en la biblioteca) |
| `composicion.py`         | contrato del agente de composición: vocabularios cerrados, dataclasses, parseo tolerante del JSON del modelo |
| `validacion_composicion.py` | validador determinístico de una propuesta de composición + confianza calculada por la plataforma |
| `privacy.py`             | frontera de precios para la IA (invariante #1) |
| `ai_assist.py`           | IA acotada (Anthropic SDK): propone una composición a pedido (no compone; el usuario aprueba) |
| `composicion_agente.py`  | orquestador del agente de composición (hermano de `revision.py`): `recuperar()`, `evaluar()`, `componer()` (eventos SSE) |
| `consulta_chat.py`       | chat de consulta: herramientas sin dinero (insumos, APUs, proyectos, capítulos), gramática de marcadores, candado de cifras inventadas y bucle de tool use |
| `composicion_chat.py`    | chat con el agente en la mesa de composición: herramientas de búsqueda (solo lectura, sin dinero) y bucle de tool use con tope; propone, no escribe |
| `revision.py`            | revisión con IA de una corrida ya armada (propone, no aplica) |
| `assemble.py`            | orquestador por ítem |
| `pricing.py`             | motor de costos (**ÚNICO** que ve dinero) |
| `alertas.py`             | alertas de costeo (por qué un ítem necesita revisión) |
| `transporte.py`          | distancias de acarreo por proyecto + ajustes de composición |
| `report.py`              | cuadro resumen en Excel |
| `report_categorizado.py` | cuadro resumen agrupado por capítulos de presupuesto |
| `integridad.py`          | chequeo de integridad del vínculo APU↔insumo |
| `pipeline.py`            | orquestación de alto nivel (la usan CLI, GUI y el servicio web) |

### `apu_tool/servicio/` — API web (FastAPI)

| Módulo | Responsabilidad |
|--------|-----------------|
| `app.py`               | arma la app FastAPI: monta `/api`, sirve `web/dist`, middlewares de seguridad |
| `rutas.py`             | el único `APIRouter`; todos los endpoints HTTP (delega a los módulos de abajo) |
| `dependencias.py`      | inyección de dependencias (el `Almacen` vive en `app.state`) |
| `esquemas.py`          | DTOs del contrato HTTP |
| `auth.py`              | autenticación (Supabase Auth) + autorización por rol |
| `limites.py`           | límite de tamaño de subida + rate limiting |
| `seguridad_headers.py` | middleware de headers de seguridad (HSTS, CSP, etc.) |
| `corridas.py`          | lógica de servicio de corridas (armado en vivo, revisión con IA) |
| `consulta.py`          | chat de consulta, el lado con dinero: reemplaza los marcadores con las cifras de `vista_corrida` y `PricingEngine` |
| `referencias.py`       | biblioteca de APUs de referencia: guarda la fuente al crear la corrida confirmada y sirve el APU de una fila (lleva dinero, nunca va a la IA) |
| `equivalencias.py`     | previa y confirmar equivalencias INVÍAS: guarda, audita y aplica a las filas de la corrida con filtros propios (`confirmar_items` no filtra) |
| `composicion.py`       | lógica de servicio del agente de composición (hermano de `corridas.py`): recuperar, generar (SSE), editar, aprobar, rechazar |
| `insumos.py`           | lógica de servicio para editar insumos |
| `insumos_ocultos.py`   | insumos ocultos: eco de un APU, sin uso real (no se borran) |
| `listas.py`            | listas de precios (tarifas): Principal + una por obra de NP |
| `autoria.py`           | alta de insumos/APUs nuevos |
| `subapus.py`           | migración: marca componentes que son sub-APU |
| `apus.py`              | lectura de la biblioteca de APUs |
| `carpetas.py`          | reglas de carpetas de corridas |
| `transporte.py`        | distancias del proyecto, impacto y clasificación de acarreos |
| `ajustes.py`           | ajustes puntuales de composición por proyecto |
| `usuarios.py`          | gestión de usuarios (solo Admin) |
| `auditoria.py`         | servicio de auditoría (registro + lectura paginada) |
| `notas.py`             | notas de insumos y APUs: dueño por identidad, permisos (autor edita, autor o Admin borra), auditoría, resumen por página para los listados |
| `supabase_admin.py`    | cliente de la Admin API de Supabase Auth |
| `plantillas.py`        | plantillas `.xlsx` para importadores |
| `presencia.py`         | quién está usando la app ahora (dict en memoria, sin DB) |

### `apu_tool/interfaz/` — puntos de entrada

| Módulo | Responsabilidad |
|--------|-----------------|
| `cli.py` | línea de comandos |
| `gui.py` | interfaz gráfica (Tkinter) |

## Convenciones

- **Persistencia aislada en `apu_tool/datos/`.** No metas SQL crudo en otros módulos. Esto
  permite migrar a Postgres/nube reemplazando una sola capa (plan: local primero,
  nube después).
- **Español** en nombres de dominio, comentarios y mensajes de usuario.
- **Sin dependencias pesadas:** el matcher usa stdlib (`difflib`); `openpyxl` para
  Excel; `anthropic` es opcional.
- **Determinismo del costo:** el costo de un APU se calcula llamando al precio
  vigente del insumo (`apu_tool/dominio/pricing.py`); el precio histórico embebido es solo respaldo.
- **Turno** DIURNO/NOCTURNO es parte de la clave de un APU y de su composición.

## Datos

- **Excel fuente:** `OBRA-Calle 13-LOTE SL5-...xlsx` (no se modifica; solo se lee).
  Pestañas clave: `APUS` (composición + turno), `listado_insumos_idu` (precios),
  `insumos_apus_especificos`, `listado_apus_idu_especiales`.
- **Bases locales:** `data/precios.db` (catálogo de precios e insumos) y
  `data/apus.db` (biblioteca de APUs y composiciones) — ambas SQLite, generadas con
  `seed`. El precio del insumo vive separado de su identidad: actualizarlo
  (`db update-price`) no toca los APUs, que toman el precio vigente al costear.
  El contrato de almacenamiento está en `datos/repositorio.py` (Protocol) para que un
  backend de nube sea un reemplazo limpio.
- **Listas de precios (tarifas).** El precio de un insumo es *por lista*: la lista
  `Principal` (id 1, `config.LISTA_PRINCIPAL_ID`, intocable — no se renombra ni se
  borra) es la del catálogo, y cada obra de No Previstos (NP) puede tener la suya
  (tabla `lista_precios`, columna `insumo_precios.lista_id NOT NULL DEFAULT 1`). Una
  corrida elige su lista **al crearse** (`corrida.lista_precios_id`, sin FK) y no la
  cambia — no existe ningún `set_lista`. Costeando contra una lista que no es
  Principal, un insumo sin tarifa **no** cae al precio histórico embebido: queda en
  $0 con alerta explícita (`calidad_cruce = sin_precio_lista`), porque usar el
  histórico sería cobrar el no previsto con la tarifa contractual sin que nadie se
  entere. Si el insumo existe pero le falta precio en el catálogo (Principal), se
  costea con el histórico pero con alerta (`sin_precio_catalogo`) — antes era un
  underbid silencioso. API: `GET/POST /api/listas-precios`, `PATCH
  /api/listas-precios/{id}` (sin DELETE, a propósito).
- **Distancias por proyecto.** Una carpeta de nivel 1 ES un proyecto y puede fijar sus
  distancias de acarreo (`botadero`, `mezclas`, `granulares`) y, **por categoría**, si hay
  peaje y cuánto vale (`proyecto_parametros`: `peaje_{categoria}_{aplica,valor}`, con los
  accesores `params.peaje_aplica(cat)` / `params.peaje_valor(cat)`), más ajustes puntuales
  de composición (`proyecto_ajuste`, que ganan sobre la regla). El rendimiento efectivo de un componente de acarreo es
  `volumen × km_del_proyecto`, con el volumen clasificado una vez por componente en
  `componente_transporte` (las filas M3-KM de la biblioteca). Se aplica en
  `PricingEngine.components()`, el único punto de paso; la biblioteca NO se toca y cada
  proyecto costea el mismo APU distinto. Sin parámetros ni ajustes, el costeo es idéntico
  al de siempre. Un componente M3-KM sin clasificar NO se reescala y sale con alerta —
  también si vive dentro de un sub-APU, caso en el que la alerta dice en qué sub-APU está.
  La identidad de un componente es **código + nombre**: 6 de los 9 códigos de transporte
  tienen homónimo en el catálogo.
- **El peaje es de la caseta, no del proyecto.** La fila `INT3 PEAJE` no tiene categoría
  propia: la hereda del acarreo M3-KM de SU APU (`transporte.categoria_del_peaje`). Medido
  sobre la biblioteca real, los 31 APUs con peaje tienen acarreos de una sola categoría
  (22 granulares, 9 mezclas), así que no hay ambigüedad. Si no se puede determinar
  (acarreo sin clasificar, o dos categorías), el peaje se costea con el **catálogo** —
  igual que antes de la feature — y el ítem alerta «peaje del proyecto no aplicado»:
  preferimos avisar a cobrar la caseta equivocada en silencio. La fila se **quita** si su
  categoría dice que no hay peaje, o si las **tres** lo dicen y no se pudo determinar la
  categoría (un APU cuyo único componente es el peaje no tiene acarreo del que heredar: la
  unanimidad es la traducción fiel del peaje único que había antes). `pricing.py` necesita
  saber de qué APU viene la fila, así que `cost_component` recibe la clave del APU
  **explícita** — `_visitando[-1]` la tiene por casualidad y apoyarse en eso es una trampa.
- **Alertas dentro de sub-APUs (2026-12-04).** Un sub-APU que suma > 0 puede esconder
  un insumo sin precio, ambiguo, huérfano, un sub-sub-APU vacío o un ciclo, y un peaje
  sin categoría. El motor anota lo costeado de cada sub-APU (`_costeados`, misma vida
  que `_apu_cost_cache`) y lo recorre desde los componentes que **se costearon en el
  ítem**, no desde la biblioteca (una fila sin APU en la biblioteca se costea con su
  composición guardada). Qué alerta lo decide UNA regla, `alertas.motivo_componente`,
  para el primer nivel y para lo de adentro. Viaja en `AssembledApu.costeo_en_subapus`
  y `peaje_en_subapus` y se guarda en la foto con `peaje_sin_categoria`, que antes se
  perdía al congelar. Las fotos anteriores no se recalculan.
- **Veredicto de la revisión.** El dictamen por fila se guarda en
  `corrida_item.revision_json` (los dos backends) y se **borra solo en cualquier confirm**
  de la fila, cambie el APU o no: `corridas.actualizar_eleccion` escribe `revision_json=NULL`,
  así que "Confirmar el APU actual" también lo borra (es conservador a propósito: se pierde
  una justificación, no se gana una mentira). Hay un **segundo** punto de paso:
  `corridas.set_costo_manual`, porque poner el costo a mano también es un confirm de la
  fila y el veredicto hablaba de una fila que ya no es esta. Además el
  veredicto guarda `apu_evaluado`, el APU que la fila tenía cuando la IA la evaluó, y
  `_vista_item` **no manda** el veredicto si ya no coincide con el `apu_codigo` de hoy: la
  revisión corre por minutos sobre filas leídas al abrir el request, así que un
  `set_revision` puede llegar después de una reasignación. Un veredicto sobre otro APU no
  dice nada del actual. Es caché, no verdad: se puede volver a revisar cuando sea.
- **Expediente de composición.** Cuando una fila queda sin APU, el usuario puede pedirle a
  la IA una propuesta de composición; el expediente vive en la tabla `composicion`
  (`corridas.db` / schema `corridas`, repo `datos/composiciones_db.py` +
  `datos/pg/composiciones_pg.py`) y es **append-only por versión**: cada generación,
  edición, aprobación o rechazo escribe una fila nueva, nunca actualiza una existente.
  La `version` la manda el **llamador** (`version_base + 1`), no un `MAX+1` calculado
  adentro — si se calculara adentro, dos clics seguidos sacarían el mismo número y el
  índice único (`UNIQUE(corrida_id, seq, version)`, la protección del doble clic) no
  protegería nada; con la versión explícita el segundo choca y el servicio devuelve 409.
  `actividad_json` guarda la vista **des-monetizada** (`privacy.licitacion_item_to_dict`,
  sin `precio_contractual`) y no el `LicitacionItem` crudo — así toda la fila es limpia y
  se puede reinyectar como evidencia más adelante sin filtrarla de nuevo; es la lección de
  `plan_json` aplicada antes de tropezar. El expediente **es caché y no verdad**: la FK
  apunta a `corrida`, no a `corrida_item`, y el `seq` se reusa (borrar la última línea y
  agregar otra le da el mismo `seq` que tenía la borrada), así que una versión vigente
  puede hablar de **otra actividad**. La protección es la misma que `revision_json` con
  `apu_evaluado`: el servicio compara la `descripcion` guardada contra la de la fila de
  hoy y descarta el expediente si no coincide — no se borra nada, y se puede volver a
  componer cuando sea. La composición **no se borra ni se invalida** cuando la fila
  cambia de APU (al revés de `revision_json`): es un expediente con trabajo humano
  adentro, no un veredicto barato. La **confianza** (`alta|media|baja|insuficiente`) la
  calcula `validacion_composicion.calcular_confianza` con señales observables —
  `incertidumbre_declarada` (la del modelo) se guarda **aparte**, en columna propia, y no
  entra en el cálculo. Aprobar pasa por `servicio/autoria.py::crear_apu` (mismas reglas
  de unicidad, gemelo día/noche y auditoría que cualquier alta) y sella la versión como
  `aprobada` con el `apu_codigo` creado — dos archivos SQLite sin transacción común, así
  que si el sellado falla después de crear el APU, la fila queda sin asignarlo (mensaje
  accionable, nunca silencio).
  **Chat con el agente (2026-11).** En la mesa hay un panel de chat (`dominio/composicion_chat.py`,
  `POST .../composicion/{seq}/chat`, rol `editor`, SSE). El agente busca en el catálogo
  (`buscar_insumos`, `buscar_apus`, tope de 4 por mensaje) y **propone** cambios
  (agregar/modificar/quitar); la persona los aplica y eso es el `PUT` de siempre con
  `instruccion`, que deja `motivo="chat: …"`, `modelo=config.AI_MODEL` y
  `prompt_version=PROMPT_VERSION_CHAT` (hoy `"chat/v5"`; los pone el servidor). El chat **no persiste nada** y su
  historial vive en el navegador; por eso el servidor revisa **todos** los mensajes con
  `privacy.texto_con_dinero`: uno del usuario con dinero responde `bloqueado` sin llamar
  a la IA, y uno "del agente" con cifras se reemplaza por `[mensaje omitido]` (bloquear
  por él envenenaría el chat). Con la mesa vacía, el primer `PUT` va con
  `version_base = 0` y crea la versión siguiente al historial crudo (el seq se reusa).
  Un código compartido por dos insumos lo resuelve el `nombre` que manda el agente
  (`cruce.elegir`); si no alcanza, el componente entra sin nombre y la mesa pide escoger
  (`CODIGO_COMPARTIDO`): ya no se descarta (`composicion_chat._motivo_compartido` ya no
  existe), y un `modificar` hereda la fila que la mesa ya tenía escogida.
  Ojo para el reporte de correcciones: una edición a mano POSTERIOR a un Aplicar del chat
  hereda `modelo` y el `prompt_version` del chat (los hereda `_sello` de la versión base), y
  solo el `motivo` (`None` vs `"chat: …"`) distingue una de otra. Riesgo residual del
  detector: un número suelto sin palabra de dinero cerca («45000 el jornal») pasa, por
  diseño, porque «8 horas» y «3000 psi» tienen que pasar; y una especificación con punto
  de miles («3.000 psi») se bloquea a propósito, y el motivo le dice a la persona cómo
  escribirla.
- **Chat de consulta (2026-11).** Un botón flotante en el Layout abre un chat que
  responde precios de insumos, costos de APUs y totales de corridas o capítulos
  (`POST /api/consulta/chat`, rol `consulta`, SSE, no persiste). La IA **no ve
  cifras**: sus herramientas devuelven nombres y `ref`, y ella escribe marcadores
  `{{campo:tipo:id}}` (`precio:insumo:<id>`, `costo:apu:<cod>|<TURNO>`,
  `contractual|costo|diferencia|margen` sobre `corrida:<id>` o
  `capitulo:<corrida>:<cod>`). `servicio/consulta.py::resolver` los reemplaza
  DESPUÉS de la última vuelta, con `vista_corrida` y `PricingEngine`, para decir el
  mismo número que la pantalla. Todo es lista Principal. Un marcador que no resuelve
  sale «[cifra no disponible]», una cifra con filas sin costear o con el armado a
  medias sale «(parcial: …)», y un insumo en $0 sale «sin precio». La respuesta trae
  `texto` (con cifras, solo se muestra) y `crudo` (con marcadores, es lo único que
  vuelve como historial). Las corridas de un proyecto no se suman. Spec:
  `docs/superpowers/specs/2026-11-25-chat-consulta-design.md`.
  Prompt `consulta/v2`: el contractual se compara tal cual con el costo directo, y
  `resolver` agrega « (con AIU)» a `contractual`, `diferencia` y `margen` (nunca a
  `costo`) de una corrida o capítulo cuyo `origen.parser_version` es `idu-f1/1`
  (`servicio/consulta.py::_nota_aiu`). La IA no ve la nota: el historial vuelve con
  el `crudo`.
  Detalles que no son obvios: `MARCADOR` es de **lista cerrada** (campos
  `precio|costo|contractual|diferencia|margen`, tipos `insumo|apu|corrida|capitulo`) y
  `sin_marcadores` deja el ID visible para el detector —si borrara el marcador entero,
  `{{x:y:vale $45.000}}` sería un hueco—; en el reemplazo, cualquier `{{…}}` que sobre
  sale «[cifra no disponible]». Los mensajes del **usuario** se revisan crudos con
  `texto_con_dinero` (un porcentaje también se bloquea); los del **agente** en el
  historial se omiten si `cifra_monetaria` o un porcentaje aparecen, sin contar los
  marcadores. El texto del agente se revisa con `privacy.cifra_monetaria` (señales
  fuertes) y no con `texto_con_dinero`, que daría falsos positivos con «el costo de la
  Calle 13». La limpieza de cifras inventadas va por línea, y antes de revisar se quitan
  los nombres que trajeron las herramientas en ese mensaje, pero solo los que disparan el
  detector («PESO 60.000 KG»). Los nombres de texto libre (proyecto, carpeta, corrida,
  capítulo) pasan por `cifra_monetaria` antes de ir a la IA y, si traen un monto, se
  reemplazan. Tope de `MAX_CORRIDAS_POR_RESPUESTA` = 5 corridas por respuesta, y una
  corrida que falla cuenta. `pesos` y `pct` replican `web/src/lib/moneda.ts`
  («$1.234», «12.3%»). En la web el hilo vive en `sessionStorage` (clave en
  `lib/claves.ts`), se valida al restaurar y se borra al cerrar sesión; al servidor solo
  viaja el `crudo`. `servicio/consulta.py` no puede nombrar el módulo de la fachada de la
  IA (`tests/test_servicio_privacidad.py`), por eso `ApuAdvisor` se re-exporta desde
  `dominio/consulta_chat.py`. Riesgo residual que se acepta: «¿cuánto cuesta el apu
  4859?» se bloquea (falso positivo del detector compartido, fijado en una prueba); un
  número suelto sin símbolo ni miles en el texto del agente pasa; y un código de capítulo
  con forma de miles (`1.100`) omitiría su línea. Falsos positivos medidos del detector
  sobre el mensaje del usuario: «cuanto cuesta la calle 13», «costo del capitulo 2 de la
  calle 13», «precio tubo 6», «costo total calle 13» y «polisombra 65%» (por el chequeo de
  porcentaje); se bloquean a propósito y el detector compartido no se afloja sin decidirlo.
  Una línea del historial del agente con un nombre del catálogo que dispara el detector se
  omite en el turno siguiente (por línea; el mensaje entero solo si todas disparan).
- **Costo puesto a mano.** `corrida_item.costo_manual` (los dos backends) es el costo
  unitario que declaró una persona para una fila: lo escribe el botón "Igualar costo al
  contractual", que copia el `precio_contractual` de las filas marcadas. Es para los
  **proyectos especiales** — actividades globales que valen lo que dice el contrato y a las
  que armarles el APU no paga. Es una **copia de una vez**, no un vínculo: si cambia el
  contractual, el costo se queda y el margen ≠ 0 se ve. `_costear_row` sale temprano cuando
  está puesta (no consulta el catálogo), `seqs_sin_apu` deja pasar esas filas y
  `alertas_costeo` las marca siempre ("costo puesto a mano"), así que salen en la hoja
  ALERTAS y el DESGLOSE muestra la actividad de la licitación en vez del
  `"(sin base — armar manual)"` del matcher. La `explicacion` del matcher sigue apareciendo
  en ALERTAS a propósito: que no hubiera nada parecido en la biblioteca es justamente por lo
  que se costeó a mano. Se **borra sola** en `actualizar_eleccion`: armar el APU de verdad y
  asignarlo devuelve la fila al costeo normal. Igualar a un contractual ≤ 0 (o NaN) se
  rechaza (regla "nada en $0"), y el candado exige `> 0` y no `is not None` para no depender
  de que su único llamador se porte bien.
  Además del botón por selección, un **umbral** lo hace en lote
  (`POST /api/corridas/{id}/igualar-umbral`): iguala las filas candidatas —en $0 (sin
  APU, o con APU pero sin precio de insumos) y con `contractual_total` que no pase el
  techo que pone el usuario— para priorizar, porque en una licitación de 1000-2000
  actividades un puñado se lleva casi todo el presupuesto y armarle el APU a la cola
  larga no mueve la evaluación. La previa la calcula el frontend
  (`web/src/lib/umbralCosto.ts`, espejo de `_candidata_umbral`) sobre los ítems que ya
  viajaron, pero `igualar_por_umbral` **recalcula** la candidatura en el servidor y
  devuelve en `salteadas` lo que cambió desde la previa — el mismo candado que
  `apu_evaluado` y que `rebuscar/aplicar`: el cliente dice cuáles quiere, no qué se
  escribe. El reverso es `POST /api/corridas/{id}/quitar-costo-manual`: borra el
  `costo_manual` y devuelve la fila a `new` **si no tiene APU** —así vuelve a entrar al
  re-match, que es lo que esa fila necesita—; **si tiene APU el status no se toca**.
  Degradarlo a `review` reexponía al re-match una fila que una persona había
  confirmado, justo lo que este mismo documento prohíbe más abajo. La contrapartida es
  conocida y se acepta: como `set_costo_manual` fuerza `confirmed` y no se guarda el
  status previo, una fila que era `auto` vuelve de igualar→quitar como `confirmed`. Es
  un ascenso, no una degradación, y es la dirección conservadora. Sin vuelta atrás, un
  techo mal puesto se arreglaría fila por fila armando APUs que justamente no querías
  armar. Endpoints: `POST
  /api/corridas/{id}/igualar-costo`, `.../igualar-umbral` y `.../quitar-costo-manual`,
  los tres rol `editor` — más estricto que sus vecinos a propósito, porque declaran
  dinero.
- **Volver a buscar APU.** El match corre una vez, al armar; los APUs creados después
  son invisibles para la corrida (costear sí sigue la biblioteca, matchear no). El botón
  **Volver a buscar APU** (`POST /api/corridas/{id}/rebuscar`, rol `consulta`) re-corre
  el matcher del armado sobre las filas que NO están `confirmed`, muestra qué cambiaría
  con costo y margen, y `.../rebuscar/aplicar` escribe solo los `seq` marcados. Usa
  `Matcher.candidates(..., escaneo_completo=False)`: la vía rápida del índice invertido
  es **exacta para asignar** —`similarity` es `0.4·secuencia + 0.6·jaccard`, así que un
  APU sin tokens en común tope en 0,40 y el mínimo para asignar es 0,55—, y baja el costo
  de 42 ms a 0,2 ms por fila, que es lo que hace que el botón sea síncrono sobre 1939
  líneas. Aplicar **recalcula la propuesta en el servidor** y saltea lo que cambió desde
  la previa (mismo candado que `apu_evaluado` en la revisión: el cliente no dicta qué APU
  se escribe). La fila queda con el status del matcher (`auto`/`review`), **no**
  `confirmed`: aprobar la asignación no es auditar la fila, y por eso escribe con
  `actualizar_eleccion` y no con `confirmar_items`, que pisaría la confianza con 1.0.
  En la previa vienen **marcadas solas** las filas en $0 (`marcar_por_defecto`, lo decide
  el backend), **menos** las que tienen un expediente de composición en curso
  (`COMPOSICION_EN_CURSO`): asignarles un APU hace desaparecer el botón "Componer" de la
  tabla y deja el borrador humano fuera de alcance, así que esas se marcan a mano y el
  diálogo lo avisa. Quién las tiene sale de `composiciones.estados_vigentes(corrida_id)`,
  en lote y no fila por fila.
- **Armar APU desde una fila.** El botón **Armar APU** del panel de una fila sale
  siempre (rol editor, corrida no congelada) y ofrece tres puntos de partida: duplicar el
  APU asignado, partir de otro que busques, o desde cero con el nombre, la unidad y el
  `codigo_sugerido` de la actividad ya puestos. Antes solo existía "Duplicar este APU y
  usarlo aquí", que exigía que la fila YA tuviera APU — o sea que faltaba justo en la
  fila que más lo necesita. Lo nuevo es `components/corrida/DialogoArmarApu.tsx`, que
  solo elige el punto de partida: el alta sigue siendo `DialogoAgregarApu` (822 líneas,
  tres consumidores), cuyos modos `crear` y `duplicar` con `inicial` ya hacían lo que
  hacía falta y solo les faltaba llamador. Al crear, el APU queda asignado a la fila y la
  fila `confirmed`, igual que duplicar.
- **Armado reanudable.** Las licitaciones reales traen 1000-2000 ítems y el armado
  tarda de 1 a 3 horas; las instancias de Render (plan free) viven 18-30 minutos, así
  que corriendo dentro de la petición HTTP **no terminaba nunca**. Ahora `POST
  /api/corridas` **encola y devuelve al instante**, y un hilo del proceso web
  (`servicio/armador.py`) consume la cola. **La cola vive en la base**: una corrida en
  `estado='armando'` ES un trabajo pendiente, así que un reinicio no pierde nada — al
  arrancar, la instancia ve el mismo trabajo que dejó la anterior. Las líneas ya
  interpretadas del Excel se guardan en `corrida.plan_json` al crear (el archivo subido
  no se persiste, y sin eso no habría forma de saber qué falta armar; por eso `plan_json`
  está en `_FORBIDDEN_KEYS`: lleva `precio_contractual` adentro). Se reanuda en
  `max_seq + 1`. El worker **reclama** la corrida con un `UPDATE ... WHERE` atómico y
  late cada `ARMADO_LATIDO_S`: durante un deploy la instancia nueva arranca mientras la
  vieja drena, y sin reclama las dos armarían la misma corrida. Un ítem que revienta
  deja una fila sin APU y el armado sigue; `MAX_FALLOS_SEGUIDOS_ARMADO` fallos seguidos
  cortan (un fallo aislado es un ítem malo, una racha es el entorno). Superado
  `ARMADO_MAX_INTENTOS`, la corrida pasa a `armado_detenido` con el motivo y un botón
  para reintentar. **Un archivo no puede tener dos armados a medias en la misma
  carpeta** (`ux_corrida_armando_archivo`, índice único parcial): es la protección del
  doble clic, y es un índice y no un `if` porque las dos peticiones de un doble clic
  llegan con milisegundos de diferencia.
- **Entidad de origen y capítulos (ruta IDU).** Al crear una corrida se elige la
  **entidad** (`nucleo/models.py::EntidadOrigen`: IDU, METRO_BOGOTA, INVIAS,
  OTRA_PUBLICA, PRIVADA, NO_IDENTIFICADA). `dominio/entrada.py` es el **único** punto de
  despacho —un diccionario `entidad → lector`, no una jerarquía de clases—; IDU e INVÍAS
  tienen lector especializado y el resto usa el importador genérico **a propósito**.
  Con IDU, `POST /api/corridas/previsualizar` lee el Formulario 1, detecta capítulos y
  actividades y devuelve el resumen **sin escribir nada**; la corrida se crea recién
  cuando el usuario aprueba, y `POST /api/corridas` exige `confirmada=true` **y relee y
  revalida el archivo** (el flag es lo que dice el cliente, no una prueba).
  La procedencia se guarda en **`corrida.origen_json`** (una sola columna, como
  `plan_json`): entidad, formato, hoja, versión del parser, quién confirmó y la
  conciliación. `NULL` en toda corrida anterior — eso es "sin clasificación por
  capítulo", no un error, y **no se inventan capítulos retroactivamente**. Lleva dinero
  adentro (la conciliación), así que está en `_FORBIDDEN_KEYS` igual que `plan_json`.
  El capítulo de cada actividad **no tiene tabla**: viaja dentro de `item_json` y
  `plan_json` (`LicitacionItem.capitulo_codigo` / `capitulo_nombre`), que es donde ya
  viajaba `categoria`.
- **El contractual del IDU es el SIN AIU (2026-11-25, lector `idu-f1/2`).** En una
  corrida nueva de la ruta IDU, `precio_contractual` es el **valor unitario BÁSICO, sin
  AIU**, comparable con el costo interno (costo directo); `precio_contractual_sin_aiu`
  lleva el mismo valor y **no hay ningún campo con AIU**. La columna «incluye AIU» sigue
  siendo obligatoria y se lee fila por fila **solo** para verificar el archivo contra el
  `VALOR TOTAL` y los `Subtotal` del Excel (que son con AIU): `total_fila_no_concilia`,
  `subtotal_no_concilia`. Después se descarta. En `origen_json.conciliacion` quedan
  `contractual` (sin AIU), `subtotales_ok` y `diferencia`. Medido sobre el archivo de
  referencia (1939 actividades): 123.871.215.068 sin AIU (lo que manda) y
  158.456.072.140 con AIU (solo verificación).
  - **Corridas viejas (`idu-f1/1`) no se migran ni se recalculan:** conservan su
    contractual CON AIU y sus ítems de pago viejos. El plan de una corrida que se estaba
    armando durante el deploy también quedó con `idu-f1/1`. Un proyecto puede mezclar
    corridas vieja y nueva, y no se suman.
  - **Columna aparte «sin AIU» en el cuadro**, una sola regla por datos
    (`report.hay_columna_sin_aiu`, sin leer `origen_json`): sale si ningún ítem tiene
    básico > 0 (corrida plana o vieja sin básico) o si algún básico > 0 difiere del
    contractual (corrida IDU vieja, `es_contractual_con_aiu`). Una línea agregada a mano
    (básico 0) no la hace volver. En una IDU nueva hay una sola columna, rotulada «(sin
    AIU)»; la hoja INFO rotula «CON AIU (corrida anterior al cambio)» en las viejas.
    La web previa dice «Contractual (sin AIU)» y «Verificación contra el Excel»; las
    advertencias de verificación citan cifras con AIU, porque son las del Excel.
  - **Formularios 2025:** los encabezados «VALOR UNITARIO SIN A.I.U.» / «CON A.I.U.» se
    reconocen junto a los de 2026 **por igualdad** (`_ENCABEZADOS`), no por subcadena:
    ese archivo trae también columnas «… OFERTADO» y «… CORREGIDO».
  - **Ítem de pago con su precisión real** (`presupuesto.item_pago_texto`): si el formato
    de la celda esconde decimales (`11.10325999999995` con formato de 4 da `11.10326`, no
    `11.1033`) se usa el valor real, y así no hay `item_duplicado` falso; si no los
    esconde, manda el formato, que recupera ceros (`2.010`). Con la regla vieja salían mal
    102 ítems del Lote 5 y 138 del Lote 3.
  - **Subtotales:** un `SUBTOTAL` cuenta como subtotal de capítulo solo si desde el
    último contado se leyó alguna actividad o una fila relevante ignorada. Las filas de
    resumen general («SUBTOTAL OBRAS (INCLUYE A.I.U)», «SUBTOTAL COSTOS ESTIMADOS DE
    OBRAS») se ignoran: la regla es estructural y no por texto, porque los textos varían
    entre lotes. Ignorarlas no es callarlas: cada `SUBTOTAL` descartado emite
    `subtotal_ignorado` con su fila y su valor (dos por archivo en L5 y L3), porque un
    Subtotal real cuyas filas cayeron sin aviso (Nº vacío, o un Nº sin forma de código
    como `ESP-0099-XYZ`) llega por el mismo camino. Tampoco se distingue por valor: en
    L5 el resumen vale 440.756.172.193 y las actividades 173.586.654.338.
  - Riesgos residuales: el archivo de referencia de
    `tests/test_presupuesto_idu_regresion.py` **no está en todas las máquinas** (ahí el
    test sale *skipped*, y esa red no corre); el cierre de subtotales se midió sobre L5 y
    L3.

  Spec: `docs/superpowers/specs/2026-11-25-contractual-sin-aiu-design.md`.
- **Licitación INVÍAS (Fase A, lector `invias-po/1`).** `dominio/presupuesto_invias.py`,
  registrado en `entrada.LECTORES`, con previsualización obligatoria como el IDU. Lee la
  hoja `PO` (la que tiene encabezado y valores; el formulario del oferente sin precios es
  el error `formulario_sin_precios`) y una hoja de APU por ítem de pago. Capítulos en dos
  niveles: `LicitacionItem.subcapitulo_codigo/nombre` (`"2.1"`), y
  `resumen_por_capitulo` gana `subcapitulos` (mismas métricas, `[]` si no hay).
  **El contractual es el costo directo de la hoja de APU redondeado al
  peso** (`mul_redondeado(cd, 1)`), no el valor de la PO dividido por un factor; el
  valor de la PO solo verifica (`total_fila_no_concilia`). Medido en 062/064: la PO es
  `floor(cd × 1,30 + 0,5)` en las 54 hojas. **Todo el contractual es sin AIU, no se
  mezcla** (decisión del usuario, 2026-12-09): el Rutinario no tiene hoja de APU, pero el
  encabezado de su capítulo declara el AIU («VALOR UNITARIO (INCLUYE AIU 10%)»), así que
  entra con `valor ÷ (1 + AIU)` redondeado al peso (`mul_redondeado`) y la advertencia
  `aiu_descontado` en la previa. No hay campo de AIU en `LicitacionItem` ni rótulos
  especiales: el cuadro, la vista y el chat de consulta lo tratan como cualquier otra fila
  (la rehidratación ignora el `aiu_incluido_pct` que dejó en planes e ítems la versión
  anterior de esta rama). La verificación contra el Excel no cambia: usa los valores del
  pliego, con AIU. Medido: 062 da 95.742.850.488 y 064 da 101.837.422.936.
  Esa fila sale con `LicitacionItem.sin_apu_pliego=True` (lo pone SOLO la rama del
  `aiu_descontado`; dato, no dinero) y la tabla de la corrida le pinta «GLOBAL».
  En una corrida con referencias la columna se rotula «Ítem de pago» y muestra
  `item_pago_original` con el consecutivo de la PO (`item`) en tenue (`#1`); el filtro
  encuentra por los dos (`TablaItems.tsx::etiquetaItem`). IDU no cambia.
  Los APUs de la licitación se guardan como
  **referencia** (`referencia_fuente` + `referencia_apu`, schema corridas, repo
  `datos/referencias_db.py` + `datos/pg/referencias_pg.py`) al crear la corrida
  confirmada, nunca en la previa, en una transacción e idempotente por
  `(entidad, tipo, clave, huella)`; el id va en `origen.referencia_fuente_id` (sin FK) y
  el panel «APU INVÍAS» de la fila lo pide a `GET
  /api/corridas/{id}/items/{seq}/referencia`. Todo eso lleva dinero
  (`costo_directo`, `componentes_ref`, `aiu_json`… en `_FORBIDDEN_KEYS`). La
  rehidratación de `item_json`/`plan_json` ignora claves desconocidas
  (`models.licitacion_item_desde_dict`). CLI y GUI siguen con el genérico. INVÍAS ya no
  pasa por el importador genérico: una lista plana subida como INVÍAS da
  `sin_actividades` (para listas planas usa otra entidad).
  **Orden de despliegue:** el commit de rehidratación tolerante (d73ecbf) va SOLO primero
  a master y se confirma en vivo; después el resto. Y no crees ninguna corrida INVÍAS
  hasta que el segundo despliegue esté completo: durante el drenaje una instancia vieja
  leería `plan_json` botando `subcapitulo_*`. Paso manual en producción: aplicar
  `supabase/migrations/0009_referencias_rls.sql`. Riesgos
  residuales: la regresión con los pliegos reales se salta sin
  `APU_INVIAS_062_XLSX`/`APU_INVIAS_064_XLSX`; `seed --force` en SQLite no borra las
  referencias (en Postgres sí, con el `DROP SCHEMA corridas`).
  Spec: `docs/superpowers/specs/2026-12-07-invias-fase-a-design.md`.
  **Equivalencias (entrega 1, 2026-12-10).** Tabla `equivalencia_apu` (schema
  corridas, repo `datos/equivalencias_db.py` + `datos/pg/equivalencias_pg.py`, SIN
  dinero) con clave `(item_pago, descripcion_norm, unidad_norm)` —`normalizar` a
  secas— y sin turno (el turno es el del ítem, con caída al gemelo).
  `Assembler.codigo_directo` es la ÚNICA regla de asignación directa (código IDU y, si
  no, equivalencia con el triple exacto) y la usan el armado y volver a buscar: en una
  corrida futura la equivalencia entra `auto`. El diálogo «Equivalencias INVÍAS» de la
  corrida (`GET/POST /api/corridas/{id}/equivalencias-invias[/apu]`, consulta/editor)
  propone con `dominio/equivalencias_invias.py` (0,45 nombre + 0,40 composición + 0,15
  unidad; en la composición un equipo casa por su **tipo**, la primera palabra, porque el
  INVÍAS describe cada equipo distinto a la biblioteca) y cada renglón se despliega con
  las dos composiciones lado a lado, sin precios (`GET .../equivalencias-invias/comparar`,
  marcado con `coincidencias`, la misma regla del puntaje): el puntaje no prueba que sean
  la misma actividad —el 320.1.1 salía con el APU de extendido manual—. Confirmar deja las filas `confirmed`, salteando `costo_manual`, `confirmed`
  con otro APU (salvo el APU de la equivalencia que se reemplaza) y, en «Confirmar
  marcadas», composición en curso. La propuesta lee las referencias por
  `presupuesto_invias.vista_sin_dinero`, que cuenta la mano de obra como
  `trabajadores ÷ rendimiento`: el jornal de la hoja es de la cuadrilla. Confirmar
  escribe la equivalencia (con su auditoría) y después asigna las filas en otra
  transacción: si la asignación falla, la equivalencia queda guardada y volver a
  confirmar repara (no lo «arregles» con un rollback silencioso). Una fila ya
  `confirmed` con el mismo APU se saltea sin contarla: no se re-confirma, para no
  borrarle la revisión. Paso manual en
  producción: `supabase/migrations/0010_equivalencias_rls.sql`. `seed --force` en
  Postgres se lleva las equivalencias (`DROP SCHEMA corridas`); en SQLite no.
  Spec: `docs/superpowers/specs/2026-12-09-invias-equivalencias-design.md`.
- **Notas de insumos y APUs.** Tabla `nota` en `seguridad.db` / schema `seguridad`, y
  no en precios/apus **a propósito**: `seed --force` reescribe esas dos bases. El dueño es
  un enlace blando por identidad (insumo `codigo|nombre_norm`, APU `codigo|TURNO`), nunca
  el `id`; diurno y nocturno tienen notas propias. Cada nota guarda una `etiqueta` legible
  del dueño fijada al crear (la pestaña Notas no cruza el catálogo). Borrado suave. Los
  listados traen `tiene_notas`/`ultima_nota` con UNA consulta por página
  (`resumen_por_claves`). Leer: consulta; escribir: editor; editar: solo el autor; borrar:
  autor o Admin; la pestaña Notas (`/api/notas/todas`, filtros por tipo, autor y texto) es
  de Admin. En producción, el RLS de la tabla es un paso manual
  (`supabase/migrations/0007_notas_rls.sql`).
  **Menciones (Fase 2):** tabla `nota_mencion` (mismo schema, mismo repo `alm.notas`).
  El cliente manda `menciones: [user_id]`; el servidor las valida contra perfiles
  activos, saca al propio autor y deduplica — **no** las deduce del texto. En la web,
  las que se mandan son las que siguen escritas (`lib/menciones.ts`, un solo matcher con
  límite de palabra: `@Ana` no casa dentro de `@Anabel`). Editar resincroniza
  (`menciones` omitido en el PATCH = no tocar). El conteo sin leer viaja en
  `GET /api/presencia` (`menciones_sin_leer`, `null` si falla): la barra ya late cada
  45 s, así que la campanita **no** agrega sondeo; la lista se pide al abrirla.
  `GET /api/usuarios/mencionables` es de editor y solo expone id, nombre y email. RLS
  manual en prod: `supabase/migrations/0008_menciones_rls.sql`.
  **Respuestas (Fase 3):** una respuesta es otra fila de `nota` con `responde_a` = la
  raíz (misma `entidad`/`clave`, si no 400); responder a una respuesta cuelga de su raíz
  (un solo nivel). Una raíz borrada con respuestas vivas se lista como marcador
  (`borrada: true`, sin texto ni acciones); sin respuestas, desaparece. Tras borrar, la
  web **recarga** el hilo en vez de filtrar local: el marcador lo decide el servidor.
  Responder no avisa solo: se menciona con `@`. Spec:
  `docs/superpowers/specs/2026-09-30-notas-insumos-apus-design.md`.
- **Salidas:** `salidas/` (cuadros) y `ejemplos/` (licitaciones de ejemplo).
- Fuentes de precio: `PRECIO IDU` se trata como **público**; el resto
  (`COSTO INTERNO`, `COMPRAS…`, etc.) como **interno/confidencial**
  (`config.PUBLIC_PRICE_SOURCES`).
- **Solo se escriben dos fuentes:** `PRECIO IDU` o `COSTO INTERNO`
  (`config.FUENTES_PRECIO`, espejo en `web/src/lib/fuentes.ts`). Editar un precio, dar
  de alta un insumo, importar y `db update-price` pasan por
  `config.normalizar_fuente_precio`, que rechaza cualquier otra. Vacía = `COSTO
  INTERNO`, **menos en la importación**: ahí es obligatorio escoger, porque una tanda
  suele ser el listado del IDU. En la tabla, digitar un precio pone la fila en `COSTO
  INTERNO` y se puede cambiar. Lo guardado antes con otras etiquetas (`COMPRAS…`) **no
  se migró**: se muestra tal cual hasta que alguien edita la fila.
- **El importador de insumos protege lo interno de lo público, no al revés.** La
  importación en lote (`POST /api/insumos/importar[/preview]`) declara su
  `fuente_import` (obligatoria, se estampa en todas las filas del archivo; la columna
  `fuente` del Excel se ignora). Si esa fuente clasifica como pública
  (`config.classify_price_source`), no pisa un insumo que ya tiene precio interno:
  esas filas quedan en el balde `protegida` del preview y no se escriben
  (`servicio/autoria.py::_protegida`). Al revés —una importación interna sobre un
  precio público— sí se aplica, a propósito (ver "No hacer").

## Pruebas

`tests/` cubre la frontera de privacidad, el matcher, la ingesta, el motor de
precios y el orquestador. Corre `pytest` antes de dar algo por terminado.

## No hacer

- No le pases dinero a la IA (invariante #1). Ojo: `assert_no_money` mira **nombres de
  clave**, no valores, así que nunca metas en un payload texto generado por el motor de
  costos (alertas, explicaciones del pricing) — ahí el monto viaja dentro del string.
- No metas la IA en el armado. Arma el programa; la IA audita después
  (`dominio/revision.py`) y siempre propone: aplicar es del usuario.
- No emitas un cuadro con filas sin APU **ni costo declarado**: el candado de
  `congelar`/`generar_cuadro` (`seqs_sin_apu`) está para eso, no lo esquives. Una fila con
  `costo_manual` positivo sí pasa, a propósito (ver "Costo puesto a mano"), y no pasa
  callada. Ojo: el candado es **de la web**, no global — `pipeline.py` (CLI/GUI) llama
  `write_report` sin pasar por `seqs_sin_apu`, y ahí el hueco se ve en la hoja `ALERTAS`
  del cuadro, no en una puerta trabada. Si lo haces global, el punto de paso es
  `pipeline.py`.
- **Issue conocido, sin arreglar:** `congelar` y las escrituras de costo a mano pueden
  cruzarse. `congelar` lee las filas una vez, costea todas y escribe las fotos en UNA
  transacción (`set_snapshots`, 2026-12-07) antes de marcar `modo='congelada'`; si una
  escritura de costo a mano entra entre esa lectura y esa escritura, la foto no la ve (la
  fila queda congelada en $0 aunque la base ya tenga su costo) y `generar_cuadro` la emite.
  La ventana se achicó (antes eran 1939 escrituras sueltas y la foto podía quedar mixta o
  a medias), pero no se cerró.
  `_exigir_editable` no lo puede ver: el modo todavía es `activa`. Es preexistente
  —`confirmar_items` tiene la misma carrera— pero el umbral es la primera escritura
  masiva de un solo clic, así que la ventana pasó de rara a plausible. Si lo arreglás,
  el punto de paso es `congelar`, no los llamadores.
- No saques una corrida de `estado='armando'` con un `set_estado` pelado: ese estado
  **es la cola** del worker de armado (`servicio/armador.py`). Sacarla de ahí la deja a
  medio armar, sin nadie que la retome y sin error que mirar. Los únicos caminos de
  salida son `finalizar_armado` (el worker, al terminar o rendirse) y `reencolar_armado`
  (el botón de reintentar). Si escribís `estado`, guardá con `estado == "finalizada"`
  como ya hacen los puntos que hoy lo tocan.
- No toques las líneas de una corrida con el plan a medias (`armando` o
  `armado_detenido`): mientras el armado no termine, el espacio de `seq` es del armador.
  `agregar_items` y `borrar_items` ya lo rechazan por `_plan_a_medias`. Agregar una
  línea ahí le roba el `seq` a un ítem del plan y ese ítem **nunca se arma**, sin dejar
  rastro; borrar las últimas hace retroceder el punto de reanudación.
- No emitas un cuadro de una corrida a medio armar: `seqs_sin_apu` **no puede verlo**
  (mira las filas que existen, y las que faltan armar no existen), así que el candado
  es `ArmadoIncompleto` y vive en `_exigir_armado_completo`. Sin él, una corrida
  detenida en 290 de 1939 emite un cuadro de 290 líneas que se ve entero.
- No calcules el resumen por capítulo en dos lados.
  `dominio/report_categorizado.py::resumen_por_capitulo` es la **ÚNICA** función que
  suma por capítulo: la consumen la API (`vista_corrida["capitulos"]`), la web (que solo
  pinta) y las dos hojas de Excel. El frontend no suma dinero.
- No crees una corrida de la ruta IDU sin `confirmada=true`, y no confíes en ese flag:
  el endpoint **relee y revalida** el archivo, porque el cliente puede mentir.
- No le inventes reglas de formato a Metro ni a las demás entidades. Están en el
  registro de `dominio/entrada.py` apuntando al importador genérico **a propósito**: no
  hay un archivo real medido que justifique otra cosa. INVÍAS sí tiene lector, porque se
  midió sobre dos pliegos reales (062 y 064).
- No le quites el AIU al valor de la PO del INVÍAS dividiendo por 1,30: el costo directo
  ya viene en la hoja de APU, y la PO solo verifica. La única excepción es la fila sin
  hoja de APU de un capítulo cuyo encabezado declara su AIU (el Rutinario): ahí dividir
  por `1 + AIU` es la única forma de llevarla a sin AIU (`aiu_descontado`). Y no metas una referencia
  (`referencia_apu`, el panel «APU INVÍAS») en un payload hacia la IA: lleva precios.
- No uses `componentes_ref` de una referencia INVÍAS fuera del lector y del panel: las
  equivalencias, el borrador y la IA consumen `presupuesto_invias.vista_sin_dinero`. Y
  no cuentes el jornal de la hoja como de una persona: es de la cuadrilla.
- No apliques una equivalencia INVÍAS sin el triple exacto (ítem de pago + descripción
  + unidad): un ítem particular («450.1P») puede ser otra actividad en otro pliego.
- No asumas que `confirmar_items` filtra: pisa filas `confirmed`, borra `costo_manual`
  y `revision_json`. Quien lo llama en lote filtra antes (`servicio/equivalencias.py`).
- No metas una nota en un payload hacia la IA. Es texto libre y lleva montos
  («cotización a $45.000»); `nota`, `notas` y `ultima_nota` están en `_FORBIDDEN_KEYS`
  para que el intento **falle**. Y no calcules el ícono de notas fila por fila: el
  resumen es por página.
  Tampoco saques el conteo de menciones de la presencia a un sondeo propio: sería el
  mismo COUNT con el doble de peticiones.
- No metas una `Advertencia` del parser en un payload hacia la IA. Su `detalle` es texto
  libre y lleva **montos adentro** («El Excel dice 67.153 y el recálculo da 67.154»);
  `assert_no_money` mira nombres de clave, no valores. Misma trampa que las alertas de
  costeo.
- No agregues un tipo a `presupuesto.TIPOS_ADVERTENCIA` que nadie emita: hay un test que
  compara el vocabulario contra los `Advertencia(...)` que el módulo construye de
  verdad. Un tipo que nadie dispara es una promesa vacía que el frontend pinta igual.
- No edites el Excel fuente ni borres `data/`, `salidas/`, `ejemplos/`.
- No dupliques lógica de orquestación: reúsala desde `pipeline.py`.
- No hagas que una lista que no sea Principal caiga al precio histórico ni al de
  Principal: el respaldo silencioso es justo lo que esta feature evita.
- No borres listas de precios: una corrida guarda su `lista_precios_id` sin FK, y
  `seed --force` ya las destruye sin poder recuperarlas del Excel (ver Comandos).
- No metas la distancia de un proyecto dentro de la biblioteca (ni editando el APU ni
  duplicándolo): para eso están `proyecto_parametros` y `proyecto_ajuste`. La distancia es
  del sitio, no del APU.
- No hagas que un peaje sin categoría determinable se borre ni se cobre con el valor de
  otra categoría. Se costea con el catálogo y alerta. La única excepción es la unanimidad
  (las tres categorías en «no hay peaje»), y existe para no perder el comportamiento del
  peaje único que había antes.
- No confíes en el código de un insumo de transporte para clasificarlo: 6 de los 9 códigos
  tienen homónimo en el catálogo. Siempre código + nombre.
- Ojo: `seed --force` borra `componente_transporte` (igual que las listas NP) y hay que
  reclasificar las filas M3-KM. Los dos backends se comportan igual a propósito: el espejo
  Postgres hace `DROP SCHEMA apus CASCADE`.
- No le ofrezcas al modelo, en el esquema JSON de la composición, un valor que el
  validador rechaza siempre. El esquema acota `tipo` a `["insumo"]` y saca `sub_apu` de
  `funcion` **a propósito**, aunque el vocabulario del contrato (`dominio/composicion.py`)
  los tenga: con la lista blanca filtrada esas dos opciones son trampas garantizadas —
  el validador las rechaza siempre. Lo que el modelo no puede expresar, no lo puede errar.
- No uses la `incertidumbre_declarada` del modelo como confianza de una composición. La
  confianza la calcula `validacion_composicion.calcular_confianza` con señales
  observables y guarda su desglose (`confianza_motivos`) aparte; hay un test que falla si
  el número que declara el modelo mueve el nivel.
- No conviertas una regla de validación de composición discutible en error bloqueante.
  **La prueba:** si esta regla se dispara, ¿qué hace el usuario para que deje de
  dispararse? Si la respuesta no está entre los campos editables de la mesa de revisión,
  es advertencia, no error. Esta fase lo hizo mal dos veces antes de escribirlo acá: el
  techo de rendimiento (imposible de bajar si la actividad es global de verdad) y
  `TIPO_INCOHERENTE` en su dirección inofensiva (`funcion` no se edita en la mesa).
- No re-derives la lista blanca de una composición al revalidar (`PUT` de una edición
  humana). Solo **crece**: partí de la persistida (`antecedentes_json.codigos_permitidos`)
  y ampliala con lo que agregó una persona. Un `recuperar` fresco puede devolver menos
  códigos que la generación original (un insumo nuevo desplaza a otro fuera del tope, o
  alguien lo oculta) y dejaría sin autorizar un componente que el modelo propuso bien.
- No hagas simétrico el candado del importador de insumos ni le agregues una casilla
  de "forzar". Una importación cuya fuente clasifique como pública (`PRECIO IDU`) no
  pisa un precio interno: esas filas van al balde `protegida` del preview y no se
  escriben (`servicio/autoria.py::_protegida`, embudo único en `_upsert_o_invalida`).
  Al revés sí se puede, y es a propósito: una tanda pública es masiva y automática
  (miles de filas del visor del IDU), una interna es curada y deliberada. Si hay que
  cambiar un interno, se edita por insumo, que ya se puede. Ojo con el término
  `not ins.sin_precio`: sin él, una importación pública contra una lista de NP recién
  creada queda bloqueada entera, porque sin tarifa en esa lista `fuente_precio` es
  `""` (LEFT JOIN) y `""` clasifica como interno.
- No le devuelvas al archivo el mando sobre la etiqueta de fuente. La fuente la
  declara la importación (`fuente_import`, `Form(...)` obligatorio en
  `POST /api/insumos/importar/preview` y `/importar`) y se estampa en TODAS las
  filas (`servicio/autoria.py::_filas_insumos`); la columna `fuente` del Excel se
  ignora. El `fuente_nueva = f["fuente"] or ins.fuente_precio` que había antes
  (`_cambio_upsert`) dejaba el precio nuevo con la etiqueta vieja: un precio del IDU
  rotulado `COSTO INTERNO`, tratado como confidencial por `config.classify_price_source`
  sin que nada lo avisara.
- No conviertas en "listo" el aviso de clasificación del diálogo de importación
  (`DialogoImportarInsumos.tsx`). Ya no hay typo posible (`PRECIO IDU 2026` se
  rechaza), pero escoger `COSTO INTERNO` por error sí pisa los costos internos: el
  diálogo **muestra** cómo se clasificó la fuente (`clasificacion_import` del preview)
  junto al botón de aplicar. Tampoco le pongas un default a ese selector.
- No hagas que volver a buscar APU toque una fila `confirmed`, ni le agregues un
  "forzar". Una persona resolvió esa fila; el re-match no la pisa. Las de `costo_manual`
  caen ahí solas (`set_costo_manual` las deja `confirmed`), y eso es el candado, no una
  casualidad: si algún día el costo a mano dejara de confirmar la fila, un re-match se
  lo llevaría puesto.
- No refresques candidatos fila por fila. `set_candidatos` es por lote a propósito: crear
  un APU puede cambiar la lista de cientos de filas, y contra Supabase eso es el N+1 que
  este repo ya pagó una vez. Lo mismo con `composiciones.estados_vigentes`.
- No hagas que la previa de volver a buscar marque sola una fila con composición en curso.
  El expediente no se borra (es append-only), pero apenas la fila tiene `apu_codigo` el
  botón "Componer" desaparece de la tabla (`TablaItems.tsx`) y el borrador queda
  inalcanzable salvo por URL. El candado es contra el gesto masivo ("marcar todas"), no
  contra la decisión: marcarla a mano y aplicar sigue funcionando, a propósito.
- No pongas texto de usuario en un atributo JSX partido en dos líneas
  (`title="...\n   ...")`. El salto y la indentación del código entran al tooltip tal
  cual. Va como expresión: `title={"..." + "..."}`. Ya pasó dos veces en esta misma
  feature.
- No dejes que el cliente dicte qué filas iguala el umbral: `igualar_por_umbral`
  **recalcula** la candidatura sobre una vista fresca y saltea lo que cambió, igual
  que el candado de `apu_evaluado` y el de `rebuscar/aplicar`. Sin eso, una pestaña
  vieja pisa un APU recién asignado con una copia del contractual y encima deja la
  fila `confirmed`, o sea fuera del alcance de volver a buscar APU. Con diez filas
  eso se ve; con mil quinientas no.
- No hagas que el umbral mire los filtros de la tabla: el techo es una decisión de
  presupuesto, no de vista, así que el diálogo trabaja sobre la corrida entera a
  propósito.
- No llames `umbral` a secas al campo del techo: es dinero y va en `_FORBIDDEN_KEYS`
  como `umbral_contractual`; `umbral` chocaría con los umbrales de matching, que
  **no** son dinero, y un falso positivo ahí volaría un payload legítimo hacia la IA.
- No dejes igualar o quitar el costo a mano con el plan a medias (`armando` o
  `armado_detenido`). Las filas que faltan armar no existen todavía, así que un
  "5,3% del contrato" ahí es el 5,3% de 290 líneas de 1939: una mentira. Mismo
  candado que `agregar_items`/`borrar_items` y que `_exigir_rebuscable`
  (`servicio/corridas.py::_exigir_editable`, que usan `igualar_costo_al_contractual`,
  `igualar_por_umbral` y `quitar_costo_manual`).
- No le mandes al agente del chat texto libre de la mesa (`justificacion`, `hipotesis`):
  una persona pudo escribir un monto ahí. `privacy.componente_mesa_to_dict` copia solo los
  campos estructurados, a propósito.
- No le quites al detector de dinero del chat (`privacy.texto_con_dinero`) los mensajes
  "del agente": el historial lo manda el cliente. Pero tampoco hagas que BLOQUEEN: se
  omiten, porque la persona no puede sacar una respuesta del agente del hilo. Y no le
  agregues "vale" (es "de acuerdo" en Colombia) ni "peso" en singular (es peso físico).
- No uses `search_insumos_por_palabras` para las búsquedas del agente: OR con LIMIT 60
  sin orden (y N+1). `buscar_insumos` usa `list_insumos`, la búsqueda del buscador de la
  mesa.
- No vuelvas a elegir la fila de un código por `get_candidatos(cod)[0]`. 652 códigos del
  catálogo son de DOS insumos (la hoja `INSUMOS_IDU-INT` pega el listado de insumos y el
  de ítems de obra del IDU, cada uno con su numeración). La fila la decide código +
  nombre con `dominio/cruce.py::elegir` —la misma regla del costeo—, y el alta
  (`autoria._componentes_de`) es el embudo: si el nombre no alcanza lanza
  `CodigoCompartido` (422 con `conflictos`) y el ingeniero escoge en la fila (diálogo de
  APU y mesa). En la composición el componente lleva `nombre` (tope propio de 1000: los
  reales llegan a 830; el prompt de Componer es `composicion/v5`) y el validador emite
  `CODIGO_COMPARTIDO`, que es error porque la persona lo destraba en la mesa escogiendo la
  fila (pasa la prueba de arriba). El nombre que manda el agente o el cliente solo ESCOGE
  la fila: lo que se guarda en el APU y se muestra es el del catálogo (el expediente sí
  conserva el `nombre` que escribió el modelo o la persona). Pendiente conocido: los
  sub-APU (`tipo="apu"`) siguen tomando `cands[0]` si su código choca con un insumo.
- No cierres el bucle del chat con `tool_choice` forzado: los modelos nuevos lo rechazan
  con 400. El tope apaga las herramientas con `{"type": "none"}` sin sacarlas de `tools`.
- No le devuelvas al modelo una cifra resuelta. El reemplazo de marcadores va
  DESPUÉS de la última vuelta (`servicio/consulta.py::_con_cifras`), y el
  historial viaja con el `crudo`. Si un cliente manda el texto con cifras, el
  servidor lo omite (`cifra_monetaria`), pero no dependas de eso.
- No sumes en el chat de consulta. Las cifras salen de `vista_corrida` y
  `PricingEngine`, y las corridas de un proyecto no se suman (suelen ser versiones
  de la misma licitación).
- No cambies `cifra_monetaria` por `texto_con_dinero` en el texto del agente de
  consulta: omitiría casi toda respuesta que nombre un proyecto con número.
- No vuelvas a guardar el valor con AIU de la ruta IDU (ni en `LicitacionItem`, ni en
  `plan_json`, ni en `origen_json`): se lee solo para verificar contra el Excel y se
  descarta. Y no «le quites el AIU» a un valor dividiendo por un factor: el AIU varía por
  actividad (entre 1,2781 y 1,2797 en el archivo de referencia), y el básico ya viene
  escrito en el formulario. Tampoco borres de `_FORBIDDEN_KEYS` las claves que quedaron
  muertas (`contractual_con_aiu`, `subtotales_excel`).
- No decidas la columna «sin AIU» del cuadro en otro lado que `report.hay_columna_sin_aiu`,
  ni cuentes un `SUBTOTAL` por su texto: la regla de subtotales es estructural.
