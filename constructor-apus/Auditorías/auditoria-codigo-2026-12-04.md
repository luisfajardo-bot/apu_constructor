> Espejo automático — no editar aquí. Fuente: `docs/auditoria-codigo-2026-12-04.md`

# Auditoría de código — 2026-12-04

Cuarta auditoría. Alcance: lo que entró a `master` desde la auditoría de seguridad del
2026-08-28 (407 commits, 146 archivos, ~21 mil líneas en `apu_tool/` y `web/src/`) más
el estado de los hallazgos de esa auditoría. Solo diagnóstico: no se cambió código.

Método: cinco revisiones en paralelo, cada una con un frente distinto (seguridad,
invariante #1, dinero y fallos silenciosos, paridad SQLite/Postgres, frontend). Los
hallazgos marcados **[V]** los verificó el revisor principal leyendo el código o
ejecutando el detector; el resto viene de lectura del revisor del frente, con el grado
de confianza que dio.

## Línea base

- `pytest`: **1941 pasan**, 41 saltados (los de Postgres: sin `TEST_DATABASE_URL` la
  paridad con producción no se prueba en esta máquina).
- `web`: build OK (bundle de 838 kB, aviso de tamaño), vitest **559/559**, oxlint sin
  errores (13 avisos de estilo, ninguno de lógica salvo uno de optional chaining en un
  test).
- Ningún hallazgo de abajo lo atrapa la suite: todos son huecos sin prueba.

## Estado de git

- `master` está **al día** con `origin/master` (0 adelante, 0 atrás). No hay commits sin
  subir en master.
- La única rama local con commits fuera de master es `backup/ia-antes-de-rebase` (35
  commits). Los 35 ya están en master (19 idénticos, 16 con el mismo asunto tras el
  rebase): se puede borrar.
- Hay un stash viejo (`WIP ia-revisora`, de la rama `feat/ia-revisora-post-armado`), ya
  mergeada.
- Sin commitear: `.claude/settings.json` (permisos amplios, incluido `Edit`/`Write`/`git
  commit:*` sin preguntar) y `constructor-apus/.obsidian/appearance.json`. Diez archivos
  sin seguimiento (smokes, ejemplos, `scripts/servidor_local.py`); ninguno tiene una
  llave real (`smoke_chat_composicion.py` trae un marcador `sk-ant-...`).

## Resumen

| Severidad | Cuántos | Lo más grave |
|---|---|---|
| Crítico | 1 | Credenciales de producción siguen sin rotar (C-1 de agosto) |
| Alto | 5 | Rol `consulta` borra/altera corridas; IA sin límite de gasto; sub-APU con insumo sin precio no alerta; el congelado pierde la alerta de peaje |
| Medio | 13 | Descripciones con montos llegan a la IA; `composicion` sin RLS; previa de rebuscar sin distancias; zip-bomb en previsualizar IDU |
| Bajo | ~15 | Ver tabla al final |

**Lectura principal:** de los hallazgos de la auditoría de seguridad de agosto, **ninguno
se arregló** (solo uno quedó parcial). Desde entonces se construyeron 12 features encima,
y varias heredaron los mismos huecos (rol `consulta` escribe en rebuscar; listas sin
tope en los endpoints nuevos; tablas nuevas sin RLS). El riesgo de dinero dominante
sigue siendo el mismo de julio: **un costo incompleto que no alerta** (subcosteo
silencioso), ahora por dos caminos nuevos (sub-APU y foto congelada).

---

## CRÍTICO

### C-1 · Credenciales de producción sin rotar (abierto desde 2026-08-28) [V]
`.env.bak` (2 de julio) y `secretos-prod.dsn.txt` (27 de julio) siguen en la raíz del
proyecto. No están en git (`.gitignore:27,32`), pero `.dockerignore` no excluye
`secretos-prod.dsn.txt`, y no hay evidencia de que la clave se haya rotado.
**Arreglo:** rotar la contraseña en Supabase, borrar los dos archivos, agregar el `.dsn`
al `.dockerignore`.

## ALTO

### A-1 · El rol `consulta` crea, altera y borra corridas (abierto) [V]
`rutas.py:231` (DELETE corrida), `:532/548` (confirmar), `:743` (borrar líneas), `:762`
(congelar), `:784` (activar), `:698-726` (importar/agregar), `:318` (crear corrida),
`:1191` (carpeta). **Nuevo desde agosto:** `rebuscar/aplicar` (`:590`) también quedó en
`consulta` y escribe APU y costo. **Arreglo:** pasar todas a `editor`.

### A-2 · `GET /corridas/{cid}/cuadro` congela y finaliza (abierto) [V]
`rutas.py:832`. Un GET con rol `consulta` cambia el estado de la corrida (un prefetch del
navegador o un enlace lo dispara). **Arreglo:** POST con rol `editor`.

### A-6 · La IA no tiene límite de gasto por usuario (nuevo) [V]
`consulta/chat`, componer, chat de la mesa y revisión (`rutas.py:381-492`) no tienen
límite propio; el único global es por IP y se evade con `X-Forwarded-For` (A-5).
`consulta/chat` pide el rol más bajo. Un usuario recién invitado puede quemar la cuota
de `ANTHROPIC_API_KEY`. **Arreglo:** `@limites.limiter.limit("10/minute")` con llave por
`user_id` en los cuatro.

### D-1 · Un problema de precio dentro de un sub-APU no alerta (nuevo) [V]
`pricing.py:317-325` (`_costo_unitario_apu`) suma los costos y **descarta** la calidad
del cruce; el sub-APU sale con `calidad_cruce="apu"`. `alertas.py:38-47` solo mira el
primer nivel. Escenario: corrida en lista NP con un sub-APU que tiene un insumo sin
tarifa: ese insumo va en $0 con `sin_precio_lista`, pero el sub-APU suma > 0, así que
el ítem **no alerta** y el total sale incompleto. Igual con `ambiguo`, `huerfano` y
`sin_precio_catalogo` en Principal. El chat de consulta (`consulta.py:126-132`) hereda
el hueco. Rompe "nada en $0" y la regla de listas NP.
**Arreglo:** que `_costo_unitario_apu` devuelva también la peor calidad del árbol, y
que `alertas_costeo` emita "en el sub-APU X: sin precio en la lista".

### D-2 · El congelado pierde la alerta de peaje (nuevo) [V]
`corridas.py:992-1003`: la foto guarda `sin_distancia` y `en_subapus`, pero **no**
`peaje_sin_categoria`, y `_assembled_desde_snapshot` (`:731`) no lo restaura. La
alerta "peaje del proyecto no aplicado" se ve en la corrida activa y **desaparece del
cuadro** (que lee de la foto). Es el mismo bug que el comentario de la línea 999
describe y arregló para las distancias. **Arreglo:** guardarlo y leerlo igual que
`sin_distancia`.

## MEDIO

| # | Hallazgo | Dónde | Arreglo |
|---|---|---|---|
| M-7 [V] | **Descripción de la actividad con montos llega a la IA.** `licitacion_item_to_dict` copia `descripcion`, `item` y `capitulo_nombre` tal cual a Componer, chat de la mesa y Revisión (incluido el índice cacheado con todas las filas). "Suministro tubería según cotización 45.000.000" en una línea agregada a mano o en el Excel pasa `safe_json`. El detector que ya existe (`cifra_monetaria`) sí la atraparía, pero no se aplica ahí. | `privacy.py:84-101` | Reemplazar los tres campos si `cifra_monetaria` dispara, como ya hace `corrida_consulta_to_dict`. El matcher sigue con la cruda. |
| M-8 [V] | **`composicion` sin RLS en producción.** Todas las tablas nuevas tienen su migración (0005-0008) menos esta. | `db/pg/corridas.sql:140`, `supabase/migrations/` | `0009_composicion_rls.sql` y aplicarlo a mano. |
| M-9 [V] | **Previa de "Volver a buscar APU" sin distancias del proyecto.** Es el único de los 4 `Assembler` sin `contexto=`: costo y margen de la previa salen con la biblioteca cruda y luego saltan en la vista. | `corridas.py:1155` | `contexto=_contexto(alm, meta)`. |
| M-10 | **`aplicar_rebusqueda` no baja `finalizada` a `en_revision`**, a diferencia de igualar/quitar. Queda `finalizada` con un `cuadro_path` viejo. | `corridas.py:1290-1335` | `set_estado(..., "en_revision")` si hubo aplicadas. |
| M-11 | **Peaje negativo se costea sin alerta.** Solo se valida `valor > 0` si `aplica is True`; `pricing.py` usa `if valor:` y -5000 es verdadero. | `servicio/transporte.py:83-88`, `pricing.py:248-255` | Validar `valor > 0` siempre que venga. |
| M-12 | **`subtotales_ok=True` cuando no se verificó nada** (archivo sin ningún SUBTOTAL contado). También se salta la verificación por fila si `VALOR TOTAL` viene vacío. | `presupuesto.py:606, 547` | Advertencia `sin_subtotales` o `None`. |
| M-13 | **Detector del chat deja pasar dinero del usuario:** «el contractual es 98765» [V], «gana 120000 diarios», «ochenta mil», «3 palos». No están entre los riesgos aceptados en CLAUDE.md. | `privacy.py:172-176` | Ampliar `_RAIZ_DINERO`, medir falsos positivos antes. |
| M-14 | **Zip-bomb en previsualizar IDU** (rol `consulta`): mismo patrón que M-1 de agosto, en un endpoint nuevo. | `presupuesto.py:698-701`, `rutas.py:293` | Tope de filas/bytes descomprimidos. |
| M-15 | **Listas sin tope en endpoints nuevos:** `seqs` de igualar/umbral/quitar/rebuscar, `menciones` de notas. | `esquemas.py:28-95` | `max_length` en cada lista. |
| M-16 | **Lotes con N commits sin transacción:** `confirmar_items` y `rebuscar/aplicar` llaman `actualizar_eleccion` en un `for`; contra Supabase son N viajes y un fallo deja el lote a medias. | `corridas.py:1110, 1320` | Método por lote dentro de `alm.transaccion`. |
| M-17 | **El frontend suma dinero en la previa del umbral** y muestra un total que no viene del servidor. | `web/src/lib/umbralCosto.ts:34`, `DialogoUmbralCosto.tsx:117` | Rotular "aprox." o pedirlo al servidor; si es a propósito, dejarlo en CLAUDE.md. |
| M-18 | **Doble envío en los dos chats:** el candado `ocupado` sale del state; dos Enter en el mismo tick abren dos streams y pagan la IA dos veces. | `ChatConsulta.tsx:101`, `PanelAgente.tsx:101` | Candado con `useRef`. |
| M-19 | **Menciones con el mismo nombre colapsan** en una sola sin aviso. | `web/src/lib/menciones.ts:30` | Desambiguar al insertar. |

## Abiertos de la auditoría de seguridad 2026-08-28

Todos siguen igual salvo el defecto de la invariante, que quedó parcial.

| ID | Estado |
|---|---|
| A-3 bootstrap admin sin identidad verificada (`auth.py:215`) | abierto |
| A-4 RLS manual, nada lo verifica (y ahora falta el de `composicion`, M-8) | abierto |
| A-5 rate limit evadible (`Dockerfile:34` `--forwarded-allow-ips="*"`) | abierto |
| M-1 zip-bomb en subidas (`licitacion.py:80`, `autoria.py:540`) | abierto |
| M-2 `TEST_DATABASE_URL` sin guard (esos tests hacen `DROP SCHEMA`) | abierto |
| M-3 contenedor como root | abierto |
| M-4 JWKS sin timeout (`auth.py:44`) | abierto |
| M-5 `/docs` encendido por defecto (`config.py:279`) | abierto |
| M-6 lotes sin cota | abierto (y creció, M-15) |
| Bajos: `/auditoria` sin cota, CSP `unsafe-inline`, 401 filtra PyJWT, catch-all SPA en `/api/*`, `sub` no requerido, `search_apus` muerto, CI sin `permissions` | abiertos |
| `.dockerignore` | parcial |
| Invariante #1 es denylist por clave | parcial (docstring honesto, más claves; riesgo igual) |

## BAJO

| Hallazgo | Dónde |
|---|---|
| `reasignar_mencionado` choca con `UNIQUE(nota_id, user_id)` si los dos usuarios están en la misma nota [V]; en PG aborta la transacción con la auditoría | `notas_db.py:~125`, `pg/notas_pg.py:~100` |
| Orden de texto distinto SQLite (binario) vs PG (collation): "4859" vs "4859 N", tildes | `ORDER BY` de carpetas, apus, perfiles, precios |
| Nombre de lista duplicado en concurrencia → 500 crudo en vez de mensaje | `precios_db.py:278`, `pg/precios_pg.py:222` |
| `search_insumos` hace N+1 en PG | `pg/precios_pg.py:~405` |
| `_to_float` lee "1.234" como 1,234 si la celda del básico es texto (contractual 1000× menor sin aviso) | `presupuesto.py:617-630` |
| `except Exception: pass` en el listado de corridas y fail-safe de `precargar` sin log | `corridas.py:1602`, `pricing.py:205-210` |
| NaN no dispara la alerta de $0 (`c.costo <= 0`) | `alertas.py:42` |
| Claves monetarias faltantes en `_FORBIDDEN_KEYS`: `contractual_total`, `margen_total`, `margen_unitario`, `alertas_costeo`, `totales`, `snapshot_json`, `item_json` (latente: hoy nada las manda) | `privacy.py` |
| Historial del chat de consulta: un cliente puede colar un monto en un turno "agente" o dentro de un marcador (`{{costo:apu:450000 el bulto}}`) | `consulta_chat.py:262-271` |
| Nombres de corrida/carpeta/proyecto filtrados solo con `cifra_monetaria` | `privacy.py:350-369` |
| Voseo en la UI: «(vos)» en la presencia [V] | `Layout.tsx:80` |
| Diálogo de umbral se cierra con Esc mientras aplica | `DialogoUmbralCosto.tsx:72` |
| `DialogoArmarApu` esconde el error real | `DialogoArmarApu.tsx:39` |
| Logout puede reescribir el hilo del chat en `sessionStorage` (ventana mínima) | `ChatConsulta.tsx:66-72` |
| Sin test de contrato del choque de menciones ni del orden por collation; `test_composicion_contrato.py` no corre contra PG | `tests/` |

## Lo que está bien

- **Invariante #1, lo estructural:** los prompts de sistema son constantes; todo
  resultado de herramienta pasa por `safe_json` copiado campo por campo; `resolver`
  corre solo después de la última vuelta y el historial vuelve con el `crudo`; los
  expedientes no se reinyectan; el armado no llama a la IA. Sobre la base local: 0
  montos en 8157 insumos, 1183 APUs y 5215 componentes.
- **Notas:** sin IDOR (editar solo autor, borrar autor o Admin, leídas por `user_id`).
- **Roles** de las features nuevas coinciden con CLAUDE.md (salvo rebuscar/aplicar).
- **Paridad SQLite/PG** método a método en composiciones, notas, armador (reclamo con
  fencing), candidatos, costo manual, transporte. Sin inyección SQL. Migraciones
  idempotentes en los dos backends.
- **Frontend:** sin `dangerouslySetInnerHTML`; los streams se abortan al desmontar; un
  solo sondeo de fondo; `esCandidata` (TS) idéntica a `_candidata_umbral` (Py).

## Orden sugerido

1. **C-1** — rotar la clave y borrar los dos archivos (no es código).
2. **D-1 y D-2** — subcosteo silencioso: es el riesgo de negocio de este repo.
3. **A-1, A-2, A-6** — roles a `editor` y límite de gasto de la IA.
4. **M-7** — descripciones con montos hacia la IA (una línea en `privacy.py`).
5. **M-8** — RLS de `composicion`.
6. El resto de los Medio, por frente.
