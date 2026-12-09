-- Defensa en profundidad: RLS SIN policies en la biblioteca de referencias, igual que
-- el resto (0003_rls.sql). Bloquea anon/authenticated; la service_role (FastAPI) hace
-- bypass y aplica el RBAC en la API. Requiere que las tablas existan (db/pg/corridas.sql
-- se aplica en el boot), por eso va aparte, como 0007_notas_rls.sql.
-- PASO MANUAL en producción: aplicarlo en el SQL editor de Supabase tras el deploy.
ALTER TABLE corridas.referencia_fuente ENABLE ROW LEVEL SECURITY;
ALTER TABLE corridas.referencia_apu ENABLE ROW LEVEL SECURITY;
