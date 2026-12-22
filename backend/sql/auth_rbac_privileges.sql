-- REVIEW ARTIFACT ONLY: NOT EXECUTED. Separate migration/privilege approval required.
-- Run as the dedicated cluster administrator, only on the isolated dev/test target.
-- Provide psql variables: runtime, migrator, setup_schema (true/false),
-- grant_runtime (true/false). Never put passwords in this file or CLI arguments.
-- Dev mapping: cris_poc_dev / cris_poc_dev_migrator, DB cris_application_1_poc_dev.
-- Test mapping: cris_poc_test / cris_poc_test_migrator, DB cris_application_1_poc_test.
-- Separate exact-user/database HBA rules and SCRAM passwords require review first.
-- Shared-cluster development target uses cris_erp_dev_runtime / cris_erp_dev_migrator.
\set ON_ERROR_STOP on
SELECT COALESCE(inet_server_addr() = '127.0.0.1'::inet
 AND inet_server_port() = 5432
 AND current_database() = 'cris_erp_dev'
 AND current_setting('server_version_num')::int = 170011
 AND current_user = session_user
 AND current_user = (SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = current_database())
 AND :'runtime' = 'cris_erp_dev_runtime' AND :'migrator' = 'cris_erp_dev_migrator',
 false) AS erp_dev \gset
SELECT :'erp_dev'::boolean OR COALESCE((
 current_database() IN ('cris_application_1_poc_dev','cris_application_1_poc_test')
 AND inet_server_addr() = '127.0.0.1'::inet AND inet_server_port() = 55432
 AND ((current_database() = 'cris_application_1_poc_dev'
       AND :'runtime' = 'cris_poc_dev' AND :'migrator' = 'cris_poc_dev_migrator')
   OR (current_database() = 'cris_application_1_poc_test'
       AND :'runtime' = 'cris_poc_test' AND :'migrator' = 'cris_poc_test_migrator'))
), false) AS target_ok \gset
\if :target_ok
\else
  \echo 'Refusing unapproved target or role mapping.'
  \quit 3
\endif

\if :setup_schema
-- Do not use IF NOT EXISTS to conceal existing objects: inventory first.
BEGIN;
\if :erp_dev
CREATE ROLE :"runtime" NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
CREATE ROLE :"migrator" NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
REVOKE CONNECT, TEMPORARY ON DATABASE cris_erp_dev FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE cris_erp_dev TO :"runtime";
-- Roles stay NOLOGIN until reviewed HBA rules and private SCRAM credentials are in place.
-- Global default is required to remove the built-in PUBLIC function EXECUTE grant.
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator" REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
\else
CREATE ROLE :"migrator" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
\endif
SELECT format('GRANT CONNECT ON DATABASE %I TO %I', current_database(), :'migrator') \gexec
CREATE SCHEMA cris_auth AUTHORIZATION :"migrator";
REVOKE ALL ON SCHEMA cris_auth FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator" IN SCHEMA cris_auth
  REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator" IN SCHEMA cris_auth
  REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
COMMIT;
-- Set SCRAM password via a private reviewed mechanism; add only its own HBA entry.
-- Run reviewed migration as migrator only after separate execution approval.
\endif

\if :grant_runtime
-- This section is applied only AFTER the migration/constraint review passes.
BEGIN;
GRANT USAGE ON SCHEMA cris_auth TO :"runtime";
GRANT SELECT, INSERT, UPDATE ON cris_auth.users, cris_auth.roles TO :"runtime";
GRANT SELECT ON cris_auth.permissions TO :"runtime";
GRANT SELECT, INSERT, DELETE ON cris_auth.user_roles, cris_auth.role_permissions TO :"runtime";
GRANT SELECT, INSERT ON cris_auth.user_permission_grants TO :"runtime";
GRANT UPDATE (revoked_at, revoked_by) ON cris_auth.user_permission_grants TO :"runtime";
GRANT SELECT, INSERT ON cris_auth.sessions TO :"runtime";
GRANT UPDATE (csrf_token_hash, last_seen_at, revoked_at) ON cris_auth.sessions TO :"runtime";
GRANT SELECT, INSERT ON cris_auth.password_reset_tokens TO :"runtime";
GRANT UPDATE (used_at) ON cris_auth.password_reset_tokens TO :"runtime";
GRANT SELECT, INSERT, UPDATE ON cris_auth.auth_throttle_buckets TO :"runtime";
GRANT SELECT, INSERT ON cris_auth.audit_events TO :"runtime";
-- Existing CONNECT isolation/no-owner-membership restrictions must be rechecked.
SELECT format('ALTER ROLE %I IN DATABASE %I SET default_transaction_read_only = off',
              :'runtime', current_database()) \gexec
COMMIT;
\endif

-- Bootstrap is separate: a temporary exact-database login receives CONNECT,
-- schema USAGE, SELECT on users/roles/user_roles, and INSERT on
-- users/user_roles/audit_events only. No permanent runtime credential reuse.
-- CLI uses an advisory transaction lock, not role-table UPDATE authority.
-- Disable bootstrap login and remove its HBA rule after approved one-time use.
-- Maintenance DELETE privileges are NOT granted here. Retention cleanup needs
-- a separate reviewed identity, cutoff policy and explicit execution approval.
