-- Prepared only. Run one phase at a time after separate approvals.
\set ON_ERROR_STOP on
SELECT :'run_id' ~ '^[0-9a-f]{32}$' AS valid_run \gset
\if :valid_run
\else
  \quit 3
\endif
SELECT 'cris-intake-concurrency:' || :'run_id' AS marker \gset
SELECT COALESCE(inet_server_addr()='127.0.0.1'::inet AND inet_server_port()=55432
 AND current_setting('server_version_num')='170011' AND NOT pg_is_in_recovery()
 AND session_user='cris_poc_admin' AND current_user=session_user
 AND current_setting('data_directory')=:'cluster_directory',false) AS cluster_ok \gset
\if :cluster_ok
\else
  \echo 'Refusing unexpected cluster identity.'
  \quit 3
\endif
\if :create_target
SELECT current_database()='postgres'
 AND NOT EXISTS (SELECT FROM pg_database WHERE datname='cris_application_1_poc_concurrency')
 AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname IN
   ('cris_poc_concurrency_migrator','cris_poc_concurrency_runtime')) AS pristine \gset
\if :pristine
CREATE ROLE cris_poc_concurrency_migrator NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE cris_poc_concurrency_runtime NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE DATABASE cris_application_1_poc_concurrency OWNER cris_poc_admin TEMPLATE template0;
REVOKE CONNECT, TEMPORARY ON DATABASE cris_application_1_poc_concurrency FROM PUBLIC;
COMMENT ON DATABASE cris_application_1_poc_concurrency IS :'marker';
SELECT oid, datname, pg_get_userbyid(datdba) AS owner, shobj_description(oid,'pg_database') AS marker
FROM pg_database WHERE datname='cris_application_1_poc_concurrency';
\else
  \echo 'Refusing pre-existing database or role. Review catalog and stop.'
  \quit 3
\endif
\else
SELECT current_database()='cris_application_1_poc_concurrency'
 AND EXISTS (SELECT FROM pg_database WHERE datname=current_database() AND oid=:'database_oid'::oid
 AND pg_get_userbyid(datdba)='cris_poc_admin' AND shobj_description(oid,'pg_database')=:'marker')
 AND (SELECT count(*)=2 FROM pg_roles WHERE rolname IN
   ('cris_poc_concurrency_migrator','cris_poc_concurrency_runtime')
    AND NOT (rolinherit OR rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
 AND NOT EXISTS (SELECT FROM pg_auth_members m JOIN pg_roles r ON r.oid IN (m.member,m.roleid)
     WHERE r.rolname IN ('cris_poc_concurrency_migrator','cris_poc_concurrency_runtime'))
 AS target_ok \gset
\if :target_ok
\else
  \echo 'Refusing unexpected database, owner, marker or role privileges.'
  \quit 3
\endif
\if :grant_runtime
SELECT (SELECT array_agg(version_num)=ARRAY['0003_revised_intake']::varchar[]
  FROM cris_auth.alembic_version) IS TRUE
 AND (SELECT count(*)=2 FROM pg_namespace WHERE nspname IN ('cris_auth','cris_erp')
      AND pg_get_userbyid(nspowner)='cris_poc_concurrency_migrator') AS revision_ok \gset
\if :revision_ok
BEGIN;
GRANT CONNECT ON DATABASE cris_application_1_poc_concurrency TO cris_poc_concurrency_runtime;
GRANT USAGE ON SCHEMA cris_auth, cris_erp TO cris_poc_concurrency_runtime;
GRANT SELECT ON cris_auth.roles, cris_auth.permissions, cris_auth.role_permissions,
  cris_auth.user_permission_grants, cris_auth.user_permission_overrides, cris_auth.password_reset_tokens
  TO cris_poc_concurrency_runtime;
GRANT UPDATE (version) ON cris_auth.roles TO cris_poc_concurrency_runtime;
GRANT UPDATE (used_at) ON cris_auth.password_reset_tokens TO cris_poc_concurrency_runtime;
GRANT SELECT, INSERT ON cris_auth.users, cris_auth.user_roles, cris_auth.sessions,
  cris_auth.auth_throttle_buckets, cris_auth.audit_events TO cris_poc_concurrency_runtime;
GRANT UPDATE (password_hash,must_change_password,auth_version,version,updated_at)
  ON cris_auth.users TO cris_poc_concurrency_runtime;
GRANT UPDATE (csrf_token_hash,last_seen_at,revoked_at) ON cris_auth.sessions
  TO cris_poc_concurrency_runtime;
GRANT UPDATE (window_start,failure_count,blocked_until,updated_at) ON cris_auth.auth_throttle_buckets
  TO cris_poc_concurrency_runtime;
GRANT SELECT ON cris_erp.number_counter, cris_erp.drawing_files, cris_erp.drawing_revisions,
  cris_erp.revision_files, cris_erp.labour_entries, cris_erp.issues TO cris_poc_concurrency_runtime;
GRANT UPDATE (next_number) ON cris_erp.number_counter TO cris_poc_concurrency_runtime;
GRANT SELECT, INSERT ON cris_erp.work_orders, cris_erp.assignments, cris_erp.transfers,
  cris_erp.mutation_receipts TO cris_poc_concurrency_runtime;
GRANT UPDATE (stage,owner_id,version) ON cris_erp.work_orders TO cris_poc_concurrency_runtime;
GRANT UPDATE (ended_at) ON cris_erp.assignments TO cris_poc_concurrency_runtime;
ALTER ROLE cris_poc_concurrency_runtime IN DATABASE cris_application_1_poc_concurrency
  SET default_transaction_read_only=off;
COMMIT;
\else
  \quit 3
\endif
\else
BEGIN;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE cris_application_1_poc_concurrency TO cris_poc_concurrency_migrator;
CREATE SCHEMA cris_auth AUTHORIZATION cris_poc_concurrency_migrator;
CREATE SCHEMA cris_erp AUTHORIZATION cris_poc_concurrency_migrator;
REVOKE ALL ON SCHEMA cris_auth, cris_erp FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE cris_poc_concurrency_migrator
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
COMMIT;
\endif
\endif
