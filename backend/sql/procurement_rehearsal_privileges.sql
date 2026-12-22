-- Prepared only. Run after separate approval, after 0004, as the exact migrator.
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
    RAISE EXCEPTION 'Unexpected Procurement rehearsal identity';
  END IF;
  IF (SELECT array_agg(version_num::text) FROM cris_auth.alembic_version)
       IS DISTINCT FROM ARRAY['0004_production_procurement'] THEN
    RAISE EXCEPTION 'Expected exactly 0004_production_procurement';
  END IF;
END
$guard$;

GRANT UPDATE (production_owner_id, procurement_completed_by, procurement_completed_at)
  ON cris_erp.work_orders TO cris_poc_concurrency_runtime;
GRANT INSERT (id, order_id, number, note, author_id, saved_at, submitted_at,
              decision, review_note, reviewed_by, reviewed_at)
  ON cris_erp.drawing_revisions TO cris_poc_concurrency_runtime;
GRANT UPDATE (decision, review_note, reviewed_by, reviewed_at)
  ON cris_erp.drawing_revisions TO cris_poc_concurrency_runtime;
GRANT INSERT (revision_id, file_id)
  ON cris_erp.revision_files TO cris_poc_concurrency_runtime;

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
    RAISE EXCEPTION 'Unexpected Procurement runtime privilege baseline';
  END IF;
END
$verify$;
COMMIT;
