-- Defensa en profundidad: RLS SIN policies en las equivalencias INVÍAS, igual que el
-- resto (0003_rls.sql, 0009_referencias_rls.sql). Bloquea anon/authenticated; la
-- service_role (FastAPI) hace bypass y aplica el RBAC en la API. Requiere que la tabla
-- exista (db/pg/corridas.sql se aplica en el boot), por eso va aparte.
-- PASO MANUAL en producción: aplicarlo en el SQL editor de Supabase tras el deploy.
ALTER TABLE corridas.equivalencia_apu ENABLE ROW LEVEL SECURITY;
