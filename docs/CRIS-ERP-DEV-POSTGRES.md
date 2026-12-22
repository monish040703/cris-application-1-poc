# CRIS ERP development PostgreSQL execution plan

Preparation approved. Role creation, HBA edits, credentials, test database creation, grants and migrations still require separate approval. Database inventory found PostgreSQL 17.11 on 127.0.0.1:5432, empty cris_erp_dev owned by monishlingamt, only the public schema, and no Alembic revision.

## Identities and private configuration

- cris_erp_dev_runtime has CONNECT, application-schema USAGE and explicit table/column grants. It owns no schema or table and receives no database CREATE, TEMPORARY, role management, DDL or audit UPDATE, DELETE or TRUNCATE. SELECT and INSERT on audit_events support the authorized server operations. Verify effective grants and role memberships, including PUBLIC-derived privileges. Workflow grants for this target defer file and retired workflow writes.
- cris_erp_dev_migrator has CONNECT and owns cris_auth and cris_erp. It needs no ownership of the database, no database CREATE or TEMPORARY, and no access to unrelated schemas. Both roles are initially NOLOGIN, NOINHERIT, NOSUPERUSER, NOCREATEDB, NOCREATEROLE, NOREPLICATION and NOBYPASSRLS. Keep the database owner unchanged.
- Proposed target-local PUBLIC restrictions revoke database CONNECT and TEMPORARY and remove PUBLIC privileges on the public schema. Review grants to any existing approved users before executing. PostgreSQL roles are cluster-wide and other databases can still have default PUBLIC CONNECT. Before enabling the new roles, arrange reviewed HBA rules in first-match order, restricted to those exact role names. Allow exact database/user pairs on IPv4 loopback with scram-sha-256 and reject those identities elsewhere, including IPv6 loopback, sockets and other databases, before existing broader allows. Do not edit unrelated rules or use the superuser as an application identity.
  Prepared rule order for a separately approved HBA edit:
  ```text
  local all          cris_erp_dev_runtime,cris_erp_dev_migrator                  reject
  host  cris_erp_dev cris_erp_dev_runtime,cris_erp_dev_migrator 127.0.0.1/32      scram-sha-256
  host  all          cris_erp_dev_runtime,cris_erp_dev_migrator all              reject
  ```
- Deliver credentials privately. Keep runtime DB configuration in an ignored local env file or service secret store and migration credentials in a separate process environment. Use the password-free URL forms in backend/.env.example and an absolute private libpq PGPASSFILE with mode 0600. Use distinct passfiles for the services. Never pass passwords on the CLI, place them in VITE variables, share them in logs or enable shell tracing. Verify HBA parsing and secure authentication before switching the roles to LOGIN.

## Preflight and execution sequence for later approval

1. Recheck endpoint, version, effective and session users, current database, database owner, schema and migration history. Inventory both role names and effective memberships. Stop on drift or unexpected objects. Keep PostgreSQL administrator access available throughout. The queries below are read-only and require an explicitly connected target.
   ```sql
   BEGIN READ ONLY;
   SELECT current_database(), session_user, current_user, inet_server_addr(),
          inet_server_port(), current_setting('server_version_num'), pg_is_in_recovery();
   SELECT nspname, pg_get_userbyid(nspowner), nspacl
   FROM pg_namespace WHERE nspname IN ('public', 'cris_auth', 'cris_erp');
   SELECT to_regclass('cris_auth.alembic_version');
   ROLLBACK;
   ```
   If the version table exists, read its version_num in the same read-only inventory. Review the role attributes and applicable HBA rules without inspecting password verifiers.
2. After separate approval, rehearse using the dedicated isolated 127.0.0.1:55432/cris_application_1_poc_test target and its distinct cris_poc_test and cris_poc_test_migrator identities. Confirm it is disposable and empty before use. If it is missing or has data, stop for explicit approval to provision a clean test target. Keep development or company data out of the fixture and do not use development credentials for tests.
3. Back up the verified dev database before provisioning or migrating. Capture a custom-format database-only dump with `pg_dump -Fc` using explicit host, port, user and database under a private directory. Inventory relevant schema/database ACLs, role attributes/memberships and reviewed HBA settings separately. A database dump does not capture cluster identities, passwords or HBA. List the backup using `pg_restore --list`, record its SHA-256, and rehearse restoration to the approved disposable target under separate permission. Review restore ownership and ACL mapping before restoring.
4. Render offline SQL with `alembic upgrade head --sql` in backend using a password-free allowed migration URL. Review 0001_auth_rbac → 0002_workflow → 0003_revised_intake for table creation, permission seeds, assignment constraints and historical row preservation. Review generated SQL as an artifact only. Never apply that file with an unguarded psql command.
5. On the exact development target and as its administrator, first run auth_rbac_privileges.sql, then workflow_privileges.sql with `setup_schema=true`, `grant_runtime=false` and the two exact role variables. Configure reviewed HBA and credentials privately before enabling required logins. Verify both schemas are owned by the migrator. After execution approval, run `alembic upgrade head` as that migrator. The application must remain stopped until revision and grants are verified.
6. Verify cris_auth.alembic_version contains only 0003_revised_intake and review affected constraints and seeds. Run the two scripts as administrator with `setup_schema=false` and `grant_runtime=true`. Check effective access as runtime before starting FastAPI.
   ```sql
   BEGIN READ ONLY;
   SELECT version_num FROM cris_auth.alembic_version;
   SELECT has_database_privilege('cris_erp_dev_runtime', current_database(), 'CREATE') AS db_create,
          has_database_privilege('cris_erp_dev_runtime', current_database(), 'TEMP') AS db_temp,
          has_schema_privilege('cris_erp_dev_runtime', 'cris_erp', 'CREATE') AS schema_create,
          has_table_privilege('cris_erp_dev_runtime', 'cris_auth.audit_events', 'INSERT') AS audit_insert,
          has_table_privilege('cris_erp_dev_runtime', 'cris_auth.audit_events', 'UPDATE') AS audit_update,
          has_table_privilege('cris_erp_dev_runtime', 'cris_auth.audit_events', 'DELETE') AS audit_delete,
          has_table_privilege('cris_erp_dev_runtime', 'cris_auth.audit_events', 'TRUNCATE') AS audit_truncate;
   ROLLBACK;
   ```
   Expect only audit_insert to be true. Check column privileges on audit_events, both schemas, and role membership. Verify actual connection policy without opening any prohibited database connection. Bootstrap the first Admin only after separate approval.

## Backup commands for the later approved execution

With the target identity verified and a private passfile configured, use an absolute private path outside version control. The example writes files only and does not restore anything.

```sh
umask 077
pg_dump -w -h 127.0.0.1 -p 5432 -U monishlingamt -d cris_erp_dev \
  -Fc -f "$CRIS_ERP_BACKUP_DIR/cris_erp_dev-before.dump"
pg_restore --list "$CRIS_ERP_BACKUP_DIR/cris_erp_dev-before.dump" \
  > "$CRIS_ERP_BACKUP_DIR/cris_erp_dev-before.list"
shasum -a 256 "$CRIS_ERP_BACKUP_DIR/cris_erp_dev-before.dump"
```

For the separately approved restore rehearsal use `pg_restore --exit-on-error --single-transaction` with the explicit isolated test host, port, user, and database. Verify the destination is empty first. Use `--no-owner --no-privileges` if the isolated roles differ and reapply reviewed test ownership and grants separately.

## Recovery and acceptance

If online migration fails, verify transaction rollback and current revision before retrying. Role and schema provisioning is a separate transaction. Inventory those objects independently. After a committed change, stop application writes, preserve evidence and choose an approved forward fix or a rehearsed restore into an isolated recovery target. Reconcile roles and ACLs separately and never use automatic downgrade, stamp, drop or destructive cleanup as recovery.

In the disposable environment, test Accountant create/edit/forward, Designer inbox visibility, unauthorized and inactive recipients, stale versions, duplicate requests and concurrent forwarding. Confirm the assignment, transfer notes, receipt and audit persist after restart, and file/approval operations remain blocked. Apply any resulting changes only after review.
