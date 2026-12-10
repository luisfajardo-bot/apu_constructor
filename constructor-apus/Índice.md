# Índice

Vault autogenerada por `scripts/actualizar_vault.py` en cada commit — 71 planes, 78 specs. Las notas espejo no se editan aquí; la fuente de verdad sigue siendo `docs/` y la raíz del repo.

## Arquitectura y referencia

- [[Arquitectura/ARQUITECTURA|Arquitectura objetivo — Armador de APUs]]
- [[Proyecto/README|Armador de APUs — Obra Civil]]
- [[Proyecto/CLAUDE|CLAUDE.md]]
- [[Arquitectura/Mapa de módulos|Mapa de módulos — apu_tool/]]

## Auditorías

- [[Auditorías/auditoria-codigo-2026-07-01|Auditoría de código — Armador de APUs (2026-07-01)]]
- [[Auditorías/auditoria-codigo-2026-07-08|Auditoría de código — Armador de APUs (2026-07-08)]]
- [[Auditorías/auditoria-codigo-2026-12-04|Auditoría de código — 2026-12-04]]
- [[Auditorías/auditoria-seguridad-2026-08-28|Auditoría de seguridad — Armador de APUs]]

## Runbooks

- [[Runbooks/runbook-correo-resend-smtp|Runbook — Correo transaccional con Resend + Supabase (SMTP)]]
- [[Runbooks/runbook-login-google|Runbook — Login con Google (Supabase Auth)]]

## Otros

- [[Otros/estado-agregar-lineas-corrida|Estado — agregar líneas a una corrida activa]]
- [[Otros/estado-ia-revisora|Estado — la IA pasa de armar a revisar]]
- [[Otros/estado-login-google|Dónde quedó el login con Google]]
- [[Otros/listas-precios-np|Listas de precios y APUs de No Previstos (NP)]]
- [[Otros/pendientes-agente-composicion|Pendientes del agente de composición asistida]]
- [[Otros/smoke-test-listas-np|Smoke test — Listas de precios / APUs de No Previstos (NP)]]

## Specs (diseños)

| Fecha | Título |
| --- | --- |
| 2026-12-09 | [[Specs/2026-12-09-invias-equivalencias-design|Equivalencias INVÍAS y «Crear APU desde el APU INVÍAS» — diseño]] |
| 2026-12-07 | [[Specs/2026-12-07-rendimiento-fase-1-design|Rendimiento, Fase 1: ganancias seguras]] |
| 2026-12-07 | [[Specs/2026-12-07-invias-fase-a-design|INVÍAS, Fase A: lector de la licitación, capítulos en dos niveles y APUs de referencia]] |
| 2026-12-04 | [[Specs/2026-12-04-alertas-subapu-y-foto-design|Alertas de costeo dentro de sub-APUs y en la foto congelada]] |
| 2026-11-25 | [[Specs/2026-11-25-contractual-sin-aiu-design|El contractual es el SIN AIU (ruta IDU, de aquí en adelante)]] |
| 2026-11-25 | [[Specs/2026-11-25-chat-consulta-design|Chat de consulta: preguntas de precios y totales sin que la IA vea dinero]] |
| 2026-11-19 | [[Specs/2026-11-19-codigos-compartidos-design|Códigos compartidos en el alta de APUs — diseño]] |
| 2026-11-18 | [[Specs/2026-11-18-chat-agente-composicion-design|Chat con el agente en la mesa de composición — diseño]] |
| 2026-09-30 | [[Specs/2026-09-30-notas-insumos-apus-design|Notas en insumos y APUs (con menciones y respuestas)]] |
| 2026-09-29 | [[Specs/2026-09-29-fuente-dos-opciones-design|Fuente de precio: solo dos opciones]] |
| 2026-09-21 | [[Specs/2026-09-21-umbral-igualar-contractual-design|Igualar por umbral de total contractual]] |
| 2026-09-21 | [[Specs/2026-09-21-peaje-por-categoria-design|Peaje por categoría de acarreo]] |
| 2026-09-18 | [[Specs/2026-09-18-armar-apu-desde-corrida-design|Armar APU desde una fila de la corrida]] |
| 2026-09-16 | [[Specs/2026-09-16-rebuscar-apu-corrida-design|Volver a buscar APU en una corrida activa]] |
| 2026-09-15 | [[Specs/2026-09-15-import-insumos-proteger-internos-design|Importar insumos sin pisar los precios internos]] |
| 2026-09-15 | [[Specs/2026-09-15-forzar-conflictos-import-design|Decidir fila por fila qué conflictos del import se aplican igual]] |
| 2026-09-14 | [[Specs/2026-09-14-descripciones-corrida-design|Ver completa la descripción de una actividad en la corrida]] |
| 2026-09-11 | [[Specs/2026-09-11-ruta-idu-formulario-1-design|Ruta IDU — Formulario 1 de Presupuesto Oficial]] |
| 2026-09-10 | [[Specs/2026-09-10-agente-composicion-design|Agente de composición asistida de APUs — fase 0 + fase 1: el expediente]] |
| 2026-09-07 | [[Specs/2026-09-07-igualar-costo-contractual-design|Igualar el costo unitario al precio contractual]] |
| 2026-09-07 | [[Specs/2026-09-07-armado-reanudable-design|Armado reanudable — el armado deja la petición y pasa a ser trabajo del servidor]] |
| 2026-08-31 | [[Specs/2026-08-31-ia-revisora-post-armado-design|IA revisora post-armado (y candado de filas sin APU)]] |
| 2026-08-26 | [[Specs/2026-08-26-distancias-transporte-proyecto-design|Distancias de transporte y ajustes por proyecto]] |
| 2026-08-18 | [[Specs/2026-08-18-agregar-lineas-corrida-design|Agregar líneas a una corrida activa]] |
| 2026-08-10 | [[Specs/2026-08-10-sin-duplicados-alta-design|Alta sin códigos ni nombres repetidos (insumos y APUs)]] |
| 2026-08-10 | [[Specs/2026-08-10-login-google-design|Ingresar con la cuenta de Google]] |
| 2026-08-06 | [[Specs/2026-08-06-presencia-y-busqueda-relevante-design|Presencia en línea + búsqueda ordenada por relevancia]] |
| 2026-08-06 | [[Specs/2026-08-06-barra-navegacion-plegable-design|Barra angosta: la navegación se pliega, las lecturas se quedan]] |
| 2026-08-05 | [[Specs/2026-08-05-grupos-apu-desplegable-design|Grupo del APU como desplegable (vocabulario cerrado)]] |
| 2026-08-05 | [[Specs/2026-08-05-asignar-apu-en-lote-design|Asignar / confirmar APU en lote desde la corrida]] |
| 2026-08-04 | [[Specs/2026-08-04-piso-match-fallback-design|Diseño — piso de similaridad para el fallback determinístico]] |
| 2026-08-04 | [[Specs/2026-08-04-duplicar-apu-design|Diseño — Duplicar un APU a partir de otro (variantes: MD12 → MD13)]] |
| 2026-08-03 | [[Specs/2026-08-03-rediseno-interfaz-web-design|Diseño — rediseño visual de la interfaz web ("instrumento de medición")]] |
| 2026-08-03 | [[Specs/2026-08-03-dialogo-texto-sin-prompt-design|Diseño — un modal propio en lugar de `window.prompt()`]] |
| 2026-07-31 | [[Specs/2026-07-31-status-cli-gui-insumos-visibles-design|Diseño — `status` del CLI y de la GUI cuentan los insumos visibles]] |
| 2026-07-31 | [[Specs/2026-07-31-ensure-seeded-almacen-inyectado-design|Diseño — `ensure_seeded` sobre el almacén inyectado]] |
| 2026-07-27 | [[Specs/2026-07-27-ocultar-insumos-duplicados-apu-design|Diseño — Ocultar del catálogo de insumos los códigos que son APU]] |
| 2026-07-27 | [[Specs/2026-07-27-apus-np-design|Diseño — APUs para NP (No Previstos): listas de precios]] |
| 2026-07-24 | [[Specs/2026-07-24-vault-obsidian-design|Diseño — Vault de Obsidian auto-mantenida (constructor-apus/)]] |
| 2026-07-24 | [[Specs/2026-07-24-redondeo-multiplicaciones-design|Diseño — Redondeo a la unidad en multiplicaciones]] |
| 2026-07-24 | [[Specs/2026-07-24-mapa-arquitectura-design|Diseño — Corrección de docs de arquitectura + mapa auto-generado de módulos]] |
| 2026-07-23 | [[Specs/2026-07-23-nombre-corridas-design|Diseño — Nombre/alias para corridas]] |
| 2026-07-14 | [[Specs/2026-07-14-costo-editable-apu-design|Costo editable en el armador de APUs — diseño]] |
| 2026-07-10 | [[Specs/2026-07-10-costeo-cero-alertas-design|Costeo en $0 nunca mudo + regla "nada en 0" — diseño]] |
| 2026-07-09 | [[Specs/2026-07-09-columnas-unitarias-corrida-design|Columnas unitarias en la tabla de corrida — diseño]] |
| 2026-07-09 | [[Specs/2026-07-09-carpetas-corridas-design|Diseño — Carpetas para organizar corridas en subproyectos]] |
| 2026-07-08 | [[Specs/2026-07-08-totales-en-lista-corridas-design|Totales (contractual / costo / diferencia / margen%) en la lista de corridas — Diseño]] |
| 2026-07-06 | [[Specs/2026-07-06-subapus-ux-design|Diseño — UX de sub-APUs (editor, corrida, detalle)]] |
| 2026-07-06 | [[Specs/2026-07-06-subapus-import-design|Diseño — Detección de sub-APUs en el import de APUs]] |
| 2026-07-06 | [[Specs/2026-07-06-apus-compuestos-design|Diseño — APUs compuestos (un APU usa otros APUs como insumos)]] |
| 2026-07-05 | [[Specs/2026-07-05-filtros-orden-corrida-design|Diseño — Filtros y ordenamiento en la tabla de la corrida]] |
| 2026-07-05 | [[Specs/2026-07-05-columna-item-corrida-design|Diseño — Columna "Ítem" (código de licitación) en la tabla de la corrida]] |
| 2026-07-03 | [[Specs/2026-07-03-reasignar-apu-corrida-design|Diseño — Reasignar el APU de un ítem de corrida (buscador en la biblioteca)]] |
| 2026-07-03 | [[Specs/2026-07-03-plantillas-descarga-importadores-design|Diseño — Descarga de plantillas de importación (APUs, Insumos, Precios)]] |
| 2026-07-03 | [[Specs/2026-07-03-importador-unificado-insumos-design|Diseño — Importador unificado de insumos (upsert)]] |
| 2026-07-03 | [[Specs/2026-07-03-estados-corrida-design|Diseño — Estados de corrida (activa / congelada)]] |
| 2026-07-03 | [[Specs/2026-07-03-editar-borrar-apus-design|Diseño — Editar y borrar APUs (biblioteca)]] |
| 2026-07-02 | [[Specs/2026-07-02-fix-auditoria-important-design|Diseño — Plan B: 8 Important + Minors de la auditoría]] |
| 2026-07-02 | [[Specs/2026-07-02-fix-auditoria-critical-design|Diseño — Plan A: arreglar los 3 Critical de la auditoría]] |
| 2026-07-02 | [[Specs/2026-07-02-estados-corrida-design|Diseño — Estados de corrida (activa / congelada)]] |
| 2026-07-02 | [[Specs/2026-07-02-alta-de-apus-design|Diseño — Alta de APUs (biblioteca): crear/editar/borrar en web + importar Excel]] |
| 2026-07-01 | [[Specs/2026-07-01-produccion-multiusuario-design|Diseño — Ruta a producción multiusuario del Armador de APUs]] |
| 2026-07-01 | [[Specs/2026-07-01-endurecimiento-despliegue-design|Diseño — Plan 4: Endurecimiento + despliegue]] |
| 2026-07-01 | [[Specs/2026-07-01-auth-rbac-design|Diseño — Plan 2a: Auth + RBAC (backend)]] |
| 2026-07-01 | [[Specs/2026-07-01-auth-frontend-design|Diseño — Plan 2b: Auth + RBAC (frontend)]] |
| 2026-07-01 | [[Specs/2026-07-01-auditoria-design|Diseño — Plan 3: Auditoría transaccional de mutaciones sensibles]] |
| 2026-06-30 | [[Specs/2026-06-30-autoria-base-design|Diseño — Autoría de la base: agregar insumos y APUs (etapa 3, sub-proyecto 1)]] |
| 2026-06-25 | [[Specs/2026-06-25-progreso-armado-sse-design|Diseño — Progreso del armado (log en consola + SSE)]] |
| 2026-06-25 | [[Specs/2026-06-25-matcher-optimizacion-design|Diseño — Optimización del matcher (etapa 2, sub-proyecto A)]] |
| 2026-06-25 | [[Specs/2026-06-25-cronometro-armado-design|Diseño — Cronómetro del armado (tiempo final persistido)]] |
| 2026-06-25 | [[Specs/2026-06-25-corridas-lista-vivo-composicion-design|Diseño — Corridas: turno requerido, lista "mis corridas", vivo, composición desplegable]] |
| 2026-06-25 | [[Specs/2026-06-25-armado-incremental-vivo-design|Diseño — Armado incremental + tabla en vivo (etapa 2, sub-proyecto B)]] |
| 2026-06-24 | [[Specs/2026-06-24-frontend-web-p1-design|Diseño — Frontend web (Proyecto 1: shell + corrida + edición de insumos)]] |
| 2026-06-24 | [[Specs/2026-06-24-frontend-api-web-design|Diseño — Frontend web + API (v1: armar el cuadro)]] |
| 2026-06-23 | [[Specs/2026-06-23-identidad-insumo-codigo-nombre-design|Identidad de insumo por (código + nombre) y cruce con doble verificación difusa]] |
| 2026-06-23 | [[Specs/2026-06-23-bases-separadas-fuente-de-verdad-design|Dos bases separadas, fuente de verdad (precios.db + apus.db)]] |
| 2026-06-19 | [[Specs/2026-06-19-esquema-sql-fuente-de-verdad-design|Esquema SQL como fuente de verdad]] |
| 2026-06-19 | [[Specs/2026-06-19-cuadro-categorizado-presupuesto-design|Cuadro resumen categorizado desde el presupuesto]] |

## Planes (implementación)

| Fecha | Título |
| --- | --- |
| 2026-12-10 | [[Planes/2026-12-10-invias-equivalencias-entrega-1|Equivalencias INVÍAS — Entrega 1 (equivalencias de APU) Implementation Plan]] |
| 2026-12-07 | [[Planes/2026-12-07-rendimiento-fase-1|Rendimiento, Fase 1 (ganancias seguras): plan de implementación]] |
| 2026-12-07 | [[Planes/2026-12-07-invias-fase-a|INVÍAS Fase A Implementation Plan]] |
| 2026-12-04 | [[Planes/2026-12-04-alertas-subapu-y-foto|Alertas dentro de sub-APUs y en la foto congelada — Plan de implementación]] |
| 2026-11-25 | [[Planes/2026-11-25-contractual-sin-aiu|El contractual es el SIN AIU (ruta IDU) — plan de implementación]] |
| 2026-11-25 | [[Planes/2026-11-25-chat-consulta|Chat de consulta — plan de implementación]] |
| 2026-11-19 | [[Planes/2026-11-19-codigos-compartidos|Códigos compartidos en el alta de APUs — Implementation Plan]] |
| 2026-11-19 | [[Planes/2026-11-19-chat-agente-composicion|Chat con el agente en la mesa de composición — plan de implementación]] |
| 2026-09-30 | [[Planes/2026-09-30-notas-fase-3-respuestas|Notas — Fase 3: respuestas — Implementation Plan]] |
| 2026-09-30 | [[Planes/2026-09-30-notas-fase-2-menciones|Notas — Fase 2: menciones y campanita — Implementation Plan]] |
| 2026-09-30 | [[Planes/2026-09-30-notas-fase-1|Notas en insumos y APUs — Fase 1 — Implementation Plan]] |
| 2026-09-21 | [[Planes/2026-09-21-umbral-igualar-contractual|Umbral para igualar el costo al contractual — Implementation Plan]] |
| 2026-09-18 | [[Planes/2026-09-18-armar-apu-desde-corrida|Armar APU desde una fila de la corrida — Plan de implementación]] |
| 2026-09-16 | [[Planes/2026-09-16-rebuscar-apu-corrida|Volver a buscar APU en una corrida activa — Plan de implementación]] |
| 2026-09-15 | [[Planes/2026-09-15-import-insumos-proteger-internos|Importar insumos sin pisar los precios internos — Plan de implementación]] |
| 2026-09-15 | [[Planes/2026-09-15-forzar-conflictos-import|Forzar conflictos del import — Plan de implementación]] |
| 2026-09-11 | [[Planes/2026-09-11-ruta-idu-formulario-1|Ruta IDU — Formulario 1 · Plan de implementación]] |
| 2026-09-10 | [[Planes/2026-09-10-agente-composicion|Agente de composición asistida de APUs — plan de implementación (fase 0 + fase 1)]] |
| 2026-09-08 | [[Planes/2026-09-08-armado-reanudable|Armado reanudable — Implementation Plan]] |
| 2026-09-07 | [[Planes/2026-09-07-igualar-costo-contractual|Igualar el costo unitario al precio contractual — Plan de implementación]] |
| 2026-08-31 | [[Planes/2026-08-31-ia-revisora-post-armado|IA revisora post-armado — Plan de implementación]] |
| 2026-08-27 | [[Planes/2026-08-27-distancias-transporte-proyecto|Distancias de transporte y ajustes por proyecto — Plan de implementación]] |
| 2026-08-18 | [[Planes/2026-08-18-agregar-lineas-corrida|Agregar líneas a una corrida activa — Plan de implementación]] |
| 2026-08-10 | [[Planes/2026-08-10-login-google|Ingresar con la cuenta de Google — Implementation Plan]] |
| 2026-08-10 | [[Planes/2026-08-10-alta-sin-duplicados|Alta sin duplicados (insumos y APUs) — Implementation Plan]] |
| 2026-08-06 | [[Planes/2026-08-06-presencia-y-busqueda-relevante|Presencia en línea + búsqueda por relevancia — Plan de implementación]] |
| 2026-08-06 | [[Planes/2026-08-06-barra-navegacion-plegable|Barra con navegación plegable — Plan de implementación]] |
| 2026-08-05 | [[Planes/2026-08-05-grupos-apu-desplegable|Grupo del APU como desplegable — Plan de implementación]] |
| 2026-08-05 | [[Planes/2026-08-05-duplicar-apu|Duplicar un APU a partir de otro — Implementation Plan]] |
| 2026-08-05 | [[Planes/2026-08-05-asignar-apu-en-lote|Asignar / confirmar APU en lote — Plan de implementación]] |
| 2026-08-03 | [[Planes/2026-08-03-rediseno-interfaz-web|Rediseño visual de la interfaz web — plan de implementación]] |
| 2026-08-03 | [[Planes/2026-08-03-dialogo-texto-sin-prompt|Un modal propio en lugar de `window.prompt()` — Implementation Plan]] |
| 2026-07-31 | [[Planes/2026-07-31-ensure-seeded-almacen-inyectado|`ensure_seeded` sobre el almacén inyectado — Implementation Plan]] |
| 2026-07-27 | [[Planes/2026-07-27-ocultar-insumos-duplicados-apu|Ocultar del catálogo de insumos los códigos duplicados de APU — Implementation Plan]] |
| 2026-07-27 | [[Planes/2026-07-27-listas-precios-np|Listas de precios para APUs de NP — Implementation Plan]] |
| 2026-07-24 | [[Planes/2026-07-24-vault-obsidian|Vault de Obsidian auto-mantenida — Implementation Plan]] |
| 2026-07-24 | [[Planes/2026-07-24-redondeo-multiplicaciones|Redondeo a la unidad en multiplicaciones — Implementation Plan]] |
| 2026-07-24 | [[Planes/2026-07-24-mapa-arquitectura|Corrección de docs de arquitectura + mapa auto-generado de módulos — Implementation Plan]] |
| 2026-07-23 | [[Planes/2026-07-23-nombre-corridas|Nombre/alias para corridas — Implementation Plan]] |
| 2026-07-14 | [[Planes/2026-07-14-costo-editable-apu|Costo editable en el armador de APUs — Implementation Plan]] |
| 2026-07-10 | [[Planes/2026-07-10-costeo-cero-alertas|Costeo en $0 nunca mudo + regla "nada en 0" — Plan de implementación]] |
| 2026-07-09 | [[Planes/2026-07-09-columnas-unitarias-corrida|Columnas unitarias en la tabla de corrida — Implementation Plan]] |
| 2026-07-09 | [[Planes/2026-07-09-carpetas-corridas|Carpetas para organizar corridas — Plan de Implementación]] |
| 2026-07-08 | [[Planes/2026-07-08-totales-lista-corridas|Totales en la lista de corridas — Plan de implementación]] |
| 2026-07-06 | [[Planes/2026-07-06-subapus-ux|UX de sub-APUs (editor + badge) — Implementation Plan]] |
| 2026-07-06 | [[Planes/2026-07-06-subapus-import|Detección de sub-APUs en el import — Implementation Plan]] |
| 2026-07-06 | [[Planes/2026-07-06-apus-compuestos|APUs compuestos (Fase 1 backend) — Implementation Plan]] |
| 2026-07-05 | [[Planes/2026-07-05-filtros-orden-corrida|Filtros por columna + ordenamiento en la tabla de la corrida — Implementation Plan]] |
| 2026-07-05 | [[Planes/2026-07-05-columna-item-corrida|Columna "Ítem" (código de licitación) en la corrida — Implementation Plan]] |
| 2026-07-03 | [[Planes/2026-07-03-reasignar-apu-corrida|Reasignar el APU de un ítem de corrida — Implementation Plan]] |
| 2026-07-03 | [[Planes/2026-07-03-plantillas-descarga-importadores|Plantillas de descarga para importadores — Implementation Plan]] |
| 2026-07-03 | [[Planes/2026-07-03-importador-unificado-insumos|Importador unificado de insumos (upsert) — Implementation Plan]] |
| 2026-07-03 | [[Planes/2026-07-03-estados-corrida|Estados de corrida (activa / congelada) — Implementation Plan]] |
| 2026-07-03 | [[Planes/2026-07-03-editar-borrar-apus|Editar y borrar APUs (biblioteca) — Implementation Plan]] |
| 2026-07-02 | [[Planes/2026-07-02-fix-auditoria-important|Fix Auditoría — 8 Important + Minors — Implementation Plan]] |
| 2026-07-02 | [[Planes/2026-07-02-fix-auditoria-critical|Fix Auditoría — 3 Critical — Implementation Plan]] |
| 2026-07-01 | [[Planes/2026-07-01-endurecimiento-despliegue|Endurecimiento + Despliegue — Plan de Implementación]] |
| 2026-07-01 | [[Planes/2026-07-01-backend-postgres-migracion|Backend Postgres + Migración de Catálogo — Implementation Plan]] |
| 2026-07-01 | [[Planes/2026-07-01-auth-rbac-backend|Plan 2a — Auth + RBAC (backend) Implementation Plan]] |
| 2026-07-01 | [[Planes/2026-07-01-auth-frontend|Plan 2b — Auth + RBAC (frontend) Implementation Plan]] |
| 2026-07-01 | [[Planes/2026-07-01-auditoria|Auditoría Transaccional — Plan de Implementación]] |
| 2026-06-30 | [[Planes/2026-06-30-autoria-base|Plan — Autoría de la base (agregar insumos y APUs)]] |
| 2026-06-25 | [[Planes/2026-06-25-progreso-armado-sse|Progreso del armado (log + SSE) — Implementation Plan]] |
| 2026-06-25 | [[Planes/2026-06-25-cronometro-armado|Cronómetro del armado — Implementation Plan]] |
| 2026-06-25 | [[Planes/2026-06-25-corridas-lista-vivo-composicion|Corridas: turno requerido, lista, vivo, composición — Implementation Plan]] |
| 2026-06-24 | [[Planes/2026-06-24-web-v1-backend-api|Web v1 — Backend (API + persistencia) Implementation Plan]] |
| 2026-06-24 | [[Planes/2026-06-24-frontend-web-p1|Frontend Web Proyecto 1 — Implementation Plan]] |
| 2026-06-23 | [[Planes/2026-06-23-identidad-insumo-codigo-nombre|Identidad de insumo por (código + nombre) — Plan de Implementación]] |
| 2026-06-23 | [[Planes/2026-06-23-bases-separadas-fuente-de-verdad|Dos bases separadas, fuente de verdad — Implementation Plan]] |
| 2026-06-19 | [[Planes/2026-06-19-esquema-sql-fuente-de-verdad|Esquema SQL como fuente de verdad — Implementation Plan]] |
| 2026-06-19 | [[Planes/2026-06-19-cuadro-categorizado-presupuesto|Cuadro categorizado desde presupuesto — Implementation Plan]] |
