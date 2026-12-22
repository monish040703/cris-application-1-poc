-- Prepared only. Run after separate approval, after 0005, as the exact migrator.
\set ON_ERROR_STOP on
BEGIN;
DO $guard$
BEGIN
  IF current_database() <> 'cris_application_1_poc_concurrency'
     OR current_user <> 'cris_poc_concurrency_migrator' OR session_user <> current_user
     OR inet_server_addr() IS DISTINCT FROM '127.0.0.1'::inet
     OR inet_server_port() IS DISTINCT FROM 55432
     OR current_setting('server_version_num') <> '170011' OR pg_is_in_recovery()
     OR NOT EXISTS (
       SELECT FROM pg_database WHERE datname = current_database() AND oid = 16788
         AND pg_get_userbyid(datdba) = 'cris_poc_admin'
         AND shobj_description(oid,'pg_database')
             = 'cris-intake-concurrency:18bd529e7d91a141866f116f4a4a65f3'
     ) THEN
    RAISE EXCEPTION 'Unexpected Fitter rehearsal identity';
  END IF;
  IF (SELECT array_agg(version_num::text) FROM cris_auth.alembic_version)
       IS DISTINCT FROM ARRAY['0005_fitter_tracking'] THEN
    RAISE EXCEPTION 'Expected exactly 0005_fitter_tracking';
  END IF;
  IF (SELECT count(*) FROM pg_namespace WHERE nspname IN ('cris_auth','cris_erp')
      AND pg_get_userbyid(nspowner) = current_user) <> 2
     OR (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = 'cris_erp' AND c.relkind = 'r'
         AND c.relname IN ('fitter_allocations','fitter_sessions','labour_entries')
         AND pg_get_userbyid(c.relowner) = current_user) <> 3 THEN
    RAISE EXCEPTION 'Unexpected Fitter schema or table ownership';
  END IF;
END
$guard$;

GRANT SELECT ON cris_erp.fitter_allocations, cris_erp.fitter_sessions
  TO cris_poc_concurrency_runtime;
GRANT INSERT (order_id, fitter_id, allocated_by, allocated_at, helpers, status,
              hold_requested_at, hold_decided_at, completed_at)
  ON cris_erp.fitter_allocations TO cris_poc_concurrency_runtime;
GRANT UPDATE (status, hold_requested_at, hold_decided_at, completed_at)
  ON cris_erp.fitter_allocations TO cris_poc_concurrency_runtime;
GRANT INSERT (id, order_id, fitter_id, started_at, ended_at)
  ON cris_erp.fitter_sessions TO cris_poc_concurrency_runtime;
GRANT UPDATE (ended_at) ON cris_erp.fitter_sessions TO cris_poc_concurrency_runtime;
GRANT INSERT (id, order_id, person, normalized_person, date, hours, actor_id, at)
  ON cris_erp.labour_entries TO cris_poc_concurrency_runtime;

DO $verify$
DECLARE
  runtime constant text := 'cris_poc_concurrency_runtime';
BEGIN
  IF NOT EXISTS (
      SELECT FROM pg_roles WHERE rolname = runtime AND rolcanlogin AND NOT
        (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
    ) OR EXISTS (
      SELECT FROM pg_auth_members WHERE member = (SELECT oid FROM pg_roles WHERE rolname = runtime)
    ) OR EXISTS (
      SELECT FROM pg_database WHERE datallowconn AND datname <> current_database()
        AND has_database_privilege(runtime, oid, 'CONNECT')
    ) OR has_database_privilege(runtime, current_database(), 'CREATE,TEMP')
      OR EXISTS (
        SELECT FROM pg_namespace WHERE has_schema_privilege(runtime, oid, 'CREATE')
      )
      OR has_table_privilege(runtime, 'cris_auth.audit_events', 'UPDATE,DELETE,TRUNCATE')
      OR has_any_column_privilege(runtime, 'cris_auth.audit_events', 'UPDATE')
      OR NOT has_table_privilege(runtime, 'cris_auth.audit_events', 'SELECT')
      OR NOT has_table_privilege(runtime, 'cris_auth.audit_events', 'INSERT')
  THEN
    RAISE EXCEPTION 'Unexpected Fitter runtime privilege baseline';
  END IF;
END
$verify$;
COMMIT;
