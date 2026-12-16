-- Esquema Postgres de corridas (Supabase). Equivalente a db/corridas.sql.
CREATE SCHEMA IF NOT EXISTS corridas;

CREATE TABLE IF NOT EXISTS corridas.carpeta (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nombre        TEXT NOT NULL,
    parent_id     BIGINT REFERENCES corridas.carpeta(id) ON DELETE RESTRICT,
    creada_en     TEXT NOT NULL,
    creado_por    TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_carpeta_hermanas
    ON corridas.carpeta(COALESCE(parent_id, 0), nombre);

CREATE TABLE IF NOT EXISTS corridas.proyecto_parametros (
    carpeta_id      BIGINT PRIMARY KEY REFERENCES corridas.carpeta(id) ON DELETE CASCADE,
    km_botadero     DOUBLE PRECISION,
    km_mezclas      DOUBLE PRECISION,
    km_granulares   DOUBLE PRECISION,
    -- Peaje POR CATEGORIA de acarreo (ver db/corridas.sql).
    peaje_botadero_aplica     SMALLINT,
    peaje_botadero_valor      DOUBLE PRECISION,
    peaje_mezclas_aplica      SMALLINT,
    peaje_mezclas_valor       DOUBLE PRECISION,
    peaje_granulares_aplica   SMALLINT,
    peaje_granulares_valor    DOUBLE PRECISION,
    actualizado_en  TEXT NOT NULL,
    actualizado_por TEXT
);

CREATE TABLE IF NOT EXISTS corridas.proyecto_ajuste (
    id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    carpeta_id          BIGINT NOT NULL REFERENCES corridas.carpeta(id) ON DELETE CASCADE,
    apu_codigo          TEXT NOT NULL,
    shift               TEXT NOT NULL,
    accion              TEXT NOT NULL,
    insumo_codigo       TEXT NOT NULL,
    insumo_nombre       TEXT NOT NULL DEFAULT '',
    unidad              TEXT NOT NULL DEFAULT '',
    rendimiento         DOUBLE PRECISION,
    insumo_nuevo_codigo TEXT,
    insumo_nuevo_nombre TEXT,
    tipo                TEXT NOT NULL DEFAULT 'insumo',
    ref_shift           TEXT NOT NULL DEFAULT '',
    nota                TEXT NOT NULL DEFAULT '',
    creado_en           TEXT NOT NULL,
    creado_por          TEXT,
    UNIQUE (carpeta_id, apu_codigo, shift, accion, insumo_codigo)
);
CREATE INDEX IF NOT EXISTS ix_proyecto_ajuste ON corridas.proyecto_ajuste(carpeta_id);

CREATE TABLE IF NOT EXISTS corridas.corrida (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    creada_en     TEXT NOT NULL,
    archivo       TEXT NOT NULL,
    turno_def     TEXT NOT NULL,
    use_ai        SMALLINT,
    estado        TEXT NOT NULL,
    cuadro_path   TEXT,
    duracion_ms   INTEGER,
    creado_por    TEXT,
    modo          TEXT NOT NULL DEFAULT 'activa',
    carpeta_id    BIGINT REFERENCES corridas.carpeta(id) ON DELETE RESTRICT,
    nombre        TEXT,
    -- Tarifa de la corrida. NULL = Principal. Sin FK: lista_precios vive en el
    -- catálogo de precios, mismo trato que corrida_item.apu_codigo. La integridad
    -- se cuida no borrando listas (la API no expone DELETE).
    lista_precios_id BIGINT,
    -- Las líneas ya interpretadas del Excel, en orden. Única fuente de qué falta
    -- armar: el archivo subido no se guarda. OJO: lleva `precio_contractual`, o sea
    -- DINERO; nunca puede viajar en un payload hacia la IA (invariante #1).
    plan_json     TEXT,
    -- De dónde salió el presupuesto: entidad, formato, hoja, versión del parser, quién
    -- confirmó la estructura y la conciliación contra el Excel. NULL en toda corrida
    -- anterior a la ruta IDU. Lleva DINERO adentro (la conciliación): nunca viaja hacia
    -- la IA; está en privacy._FORBIDDEN_KEYS.
    origen_json   TEXT,
    intentos      INTEGER NOT NULL DEFAULT 0,
    ultimo_error  TEXT,
    armando_por   TEXT,
    armando_desde TEXT
);

CREATE TABLE IF NOT EXISTS corridas.corrida_item (
    id            BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    corrida_id    BIGINT NOT NULL REFERENCES corridas.corrida(id) ON DELETE CASCADE,
    seq           INTEGER NOT NULL,
    item_json     TEXT NOT NULL,
    status        TEXT NOT NULL,
    apu_codigo    TEXT,
    apu_nombre    TEXT,
    unidad        TEXT,
    shift         TEXT,
    origen        TEXT,
    confianza     DOUBLE PRECISION,
    explicacion   TEXT,
    componentes_json TEXT,
    candidatos_json  TEXT,
    snapshot_json    TEXT,
    -- Veredicto de la IA revisora sobre el APU de esta fila. NULL = nunca revisada.
    revision_json    TEXT,
    -- Costo unitario declarado por una persona (proyectos especiales: la actividad vale
    -- lo que dice el contrato y armarle el APU no paga). NULL = costeo normal desde la
    -- composición. Se borra en actualizar_eleccion: si la fila cambia de APU, manda el APU.
    costo_manual     DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS ix_corrida_item ON corridas.corrida_item(corrida_id, seq);

-- Migración idempotente para bases existentes.
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS modo TEXT NOT NULL DEFAULT 'activa';
-- Peaje por categoria de acarreo. Las dos columnas del peaje unico se BORRAN: se
-- verifico que la tabla estaba vacia en los dos backends antes de decidirlo, y
-- dejarlas muertas seria una trampa para quien las lea despues.
ALTER TABLE corridas.proyecto_parametros
    ADD COLUMN IF NOT EXISTS peaje_botadero_aplica   SMALLINT,
    ADD COLUMN IF NOT EXISTS peaje_botadero_valor    DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS peaje_mezclas_aplica    SMALLINT,
    ADD COLUMN IF NOT EXISTS peaje_mezclas_valor     DOUBLE PRECISION,
    ADD COLUMN IF NOT EXISTS peaje_granulares_aplica SMALLINT,
    ADD COLUMN IF NOT EXISTS peaje_granulares_valor  DOUBLE PRECISION;
ALTER TABLE corridas.proyecto_parametros DROP COLUMN IF EXISTS peaje_aplica;
ALTER TABLE corridas.proyecto_parametros DROP COLUMN IF EXISTS peaje_valor;
ALTER TABLE corridas.corrida_item ADD COLUMN IF NOT EXISTS snapshot_json TEXT;
ALTER TABLE corridas.corrida_item ADD COLUMN IF NOT EXISTS revision_json TEXT;
ALTER TABLE corridas.corrida_item ADD COLUMN IF NOT EXISTS costo_manual DOUBLE PRECISION;
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS carpeta_id BIGINT
    REFERENCES corridas.carpeta(id) ON DELETE RESTRICT;
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS nombre TEXT;
UPDATE corridas.corrida SET nombre = archivo WHERE nombre IS NULL OR nombre = '';
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS lista_precios_id BIGINT;
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS plan_json TEXT;
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS origen_json TEXT;
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS intentos INTEGER NOT NULL DEFAULT 0;
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS ultimo_error TEXT;
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS armando_por TEXT;
ALTER TABLE corridas.corrida ADD COLUMN IF NOT EXISTS armando_desde TEXT;

-- Expediente de composición asistida. Equivalente a la tabla `composicion` de
-- db/corridas.sql: una fila POR VERSIÓN (append-only); la vigente es la de mayor
-- `version`. SIN dinero: actividad_json guarda la vista des-monetizada del ítem.
CREATE TABLE IF NOT EXISTS corridas.composicion (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    corrida_id      BIGINT NOT NULL REFERENCES corridas.corrida(id) ON DELETE CASCADE,
    seq             INTEGER NOT NULL,
    version         INTEGER NOT NULL,
    estado          TEXT NOT NULL,
    actividad_json  TEXT NOT NULL,
    ficha_json      TEXT,
    propuesta_json  TEXT,
    validacion_json TEXT,
    confianza       TEXT,
    confianza_json  TEXT,
    antecedentes_json TEXT,
    modelo          TEXT,
    prompt_version  TEXT,
    apu_codigo      TEXT,
    apu_turno       TEXT,
    autor           TEXT,
    creada_en       TEXT NOT NULL,
    motivo          TEXT
);
-- La protección del doble clic, y por eso es un índice y no un `if`.
CREATE UNIQUE INDEX IF NOT EXISTS ux_composicion_version
    ON corridas.composicion(corrida_id, seq, version);
-- Sin índice secundario sobre (corrida_id, seq): `ux_composicion_version` ya lo cubre
-- por prefijo izquierdo, y las dos únicas consultas del repo filtran por esas dos
-- columnas y ordenan por `version`, que es exactamente su forma.

-- Biblioteca de APUs de referencia. Equivalente a las tablas de db/corridas.sql: una
-- fuente por pliego, sus APUs en la misma transacción, append-only. LLEVA DINERO.
CREATE TABLE IF NOT EXISTS corridas.referencia_fuente (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    entidad     TEXT NOT NULL,
    tipo        TEXT NOT NULL,
    clave       TEXT NOT NULL,
    objeto      TEXT NOT NULL DEFAULT '',
    region      TEXT NOT NULL DEFAULT '',
    huella      TEXT NOT NULL,
    cargado_por TEXT NOT NULL DEFAULT '',
    creado_en   TEXT NOT NULL,
    UNIQUE (entidad, tipo, clave, huella)
);
CREATE TABLE IF NOT EXISTS corridas.referencia_apu (
    id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    fuente_id            BIGINT NOT NULL
                         REFERENCES corridas.referencia_fuente(id) ON DELETE CASCADE,
    item                 TEXT NOT NULL,
    descripcion          TEXT NOT NULL DEFAULT '',
    unidad               TEXT NOT NULL DEFAULT '',
    grupo_ajuste         TEXT NOT NULL DEFAULT '',
    costo_directo        DOUBLE PRECISION NOT NULL,
    aiu_json             TEXT,
    precio_unitario      DOUBLE PRECISION,
    componentes_ref_json TEXT NOT NULL,
    UNIQUE (fuente_id, item)
);

-- Equivalencias INVÍAS. Equivalente a la tabla de db/corridas.sql. SIN dinero.
CREATE TABLE IF NOT EXISTS corridas.equivalencia_apu (
    id               BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    item_pago        TEXT NOT NULL,
    descripcion_norm TEXT NOT NULL,
    unidad_norm      TEXT NOT NULL,
    descripcion      TEXT NOT NULL DEFAULT '',
    unidad           TEXT NOT NULL DEFAULT '',
    apu_codigo       TEXT,
    sin_equivalente  BOOLEAN NOT NULL DEFAULT FALSE,
    confirmado_por   TEXT NOT NULL DEFAULT '',
    confirmado_en    TEXT NOT NULL,
    UNIQUE (item_pago, descripcion_norm, unidad_norm),
    CHECK ((sin_equivalente AND apu_codigo IS NULL)
           OR (NOT sin_equivalente AND apu_codigo IS NOT NULL))
);

-- Bootstrap "Sin clasificar" + backfill de corridas sin carpeta (idempotente).
INSERT INTO corridas.carpeta (nombre, creada_en)
    SELECT 'Sin clasificar', to_char(now(), 'YYYY-MM-DD"T"HH24:MI:SS')
    WHERE NOT EXISTS (SELECT 1 FROM corridas.carpeta
                      WHERE nombre = 'Sin clasificar' AND parent_id IS NULL);
UPDATE corridas.corrida SET carpeta_id =
    (SELECT id FROM corridas.carpeta WHERE nombre='Sin clasificar' AND parent_id IS NULL)
    WHERE carpeta_id IS NULL;
