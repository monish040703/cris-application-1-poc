-- Prepared only. Run after separate approval, after 0006, as the exact migrator.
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
    RAISE EXCEPTION 'Unexpected QC/closure rehearsal identity';
  END IF;
  IF (SELECT array_agg(version_num::text) FROM cris_auth.alembic_version)
       IS DISTINCT FROM ARRAY['0006_qc_closure'] THEN
    RAISE EXCEPTION 'Expected exactly 0006_qc_closure';
  END IF;
  IF (SELECT count(*) FROM pg_namespace WHERE nspname IN ('cris_auth','cris_erp')
      AND pg_get_userbyid(nspowner) = current_user) <> 2
     OR (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
         WHERE n.nspname = 'cris_erp' AND c.relkind = 'r'
         AND c.relname IN ('work_orders','work_order_closures','issues','assignments')
         AND pg_get_userbyid(c.relowner) = current_user) <> 4 THEN
    RAISE EXCEPTION 'Unexpected QC/closure schema or table ownership';
  END IF;
END
$guard$;

GRANT SELECT ON cris_erp.work_order_closures TO cris_poc_concurrency_runtime;
GRANT INSERT (order_id, invoice_number, dc_number, dc_date, closed_by, closed_at)
  ON cris_erp.work_order_closures TO cris_poc_concurrency_runtime;
GRANT INSERT (id, order_id, description, actor_id, at)
  ON cris_erp.issues TO cris_poc_concurrency_runtime;
GRANT UPDATE (billing_ready) ON cris_erp.work_orders TO cris_poc_concurrency_runtime;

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
      OR EXISTS (
        SELECT FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = 'cris_erp' AND c.relkind IN ('r','p')
          AND has_table_privilege(runtime, c.oid, 'DELETE,TRUNCATE')
      ) OR has_table_privilege(runtime, 'cris_erp.work_orders', 'UPDATE')
      OR has_any_column_privilege(runtime, 'cris_erp.work_order_closures', 'UPDATE')
      OR has_table_privilege(runtime, 'cris_auth.audit_events', 'UPDATE,DELETE,TRUNCATE')
      OR has_any_column_privilege(runtime, 'cris_auth.audit_events', 'UPDATE')
      OR NOT has_table_privilege(runtime, 'cris_auth.audit_events', 'SELECT')
      OR NOT has_table_privilege(runtime, 'cris_auth.audit_events', 'INSERT')
  THEN
    RAISE EXCEPTION 'Unexpected QC/closure runtime privilege baseline';
  END IF;
END
$verify$;
COMMIT;
