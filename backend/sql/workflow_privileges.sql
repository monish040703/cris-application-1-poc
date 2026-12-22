-- PREPARED ONLY, NOT EXECUTED. Separate schema/grant/migration approval required.
-- Same runtime/migrator/target checks as auth_rbac_privileges.sql; use exact mapping.
-- Set setup_schema=true only after inventory proves cris_erp absent/empty.
-- Set grant_runtime=true only after reviewed 0002_workflow rehearsal succeeds.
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
 inet_server_addr()='127.0.0.1'::inet AND inet_server_port()=55432
 AND ((current_database()='cris_application_1_poc_dev' AND :'runtime'='cris_poc_dev'
       AND :'migrator'='cris_poc_dev_migrator')
   OR (current_database()='cris_application_1_poc_test' AND :'runtime'='cris_poc_test'
       AND :'migrator'='cris_poc_test_migrator'))
), false) AS target_ok \gset
\if :target_ok
\else
 \echo 'Refusing unapproved database or role mapping.'
 \quit 3
\endif
\if :setup_schema
BEGIN;
CREATE SCHEMA cris_erp AUTHORIZATION :"migrator";
REVOKE ALL ON SCHEMA cris_erp FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator" IN SCHEMA cris_erp REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator" IN SCHEMA cris_erp REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;
COMMIT;
\endif
\if :grant_runtime
BEGIN;
GRANT USAGE ON SCHEMA cris_erp TO :"runtime";
GRANT SELECT,INSERT ON cris_erp.work_orders TO :"runtime";
\if :erp_dev
GRANT UPDATE (project,project_type,po_number,dc_number,quantity,unit,start_date,due_date,
 priority,stage,owner_id,version) ON cris_erp.work_orders TO :"runtime";
\else
GRANT UPDATE (project,project_type,po_number,dc_number,quantity,unit,start_date,due_date,
 priority,stage,owner_id,version,billing_ready,invoice_completed,dc_date,bill_number,
 billing_handled,dc_handled,billed,billing_actor,billing_at) ON cris_erp.work_orders TO :"runtime";
\endif
GRANT SELECT ON cris_erp.number_counter TO :"runtime";
GRANT UPDATE (next_number) ON cris_erp.number_counter TO :"runtime";
GRANT SELECT,INSERT ON cris_erp.assignments TO :"runtime";
GRANT UPDATE (ended_at) ON cris_erp.assignments TO :"runtime";
\if :erp_dev
GRANT SELECT,INSERT ON cris_erp.transfers,cris_erp.mutation_receipts TO :"runtime";
GRANT SELECT ON cris_erp.labour_entries,cris_erp.issues,cris_erp.drawing_files,
 cris_erp.drawing_revisions,cris_erp.revision_files TO :"runtime";
\else
GRANT SELECT,INSERT ON cris_erp.transfers,cris_erp.labour_entries,cris_erp.issues,
 cris_erp.drawing_files,cris_erp.mutation_receipts TO :"runtime";
GRANT SELECT,INSERT,UPDATE ON cris_erp.drawing_revisions TO :"runtime";
GRANT SELECT,INSERT,DELETE ON cris_erp.revision_files TO :"runtime";
\endif
GRANT SELECT,INSERT,UPDATE,DELETE ON cris_auth.user_permission_overrides TO :"runtime";
COMMIT;
\endif
-- No runtime schema ownership, DDL, sequence, audit UPDATE/DELETE, table TRUNCATE,
-- or blanket future-table grants. Runtime API must enforce immutable submitted
-- revision/file links and authorizations; shared DB grants do not identify employees.
