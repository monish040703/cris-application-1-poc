# Production and Procurement PostgreSQL rehearsal

## Target and current baseline

Use the existing project-owned PostgreSQL 17.11 database at `127.0.0.1:55432/cris_application_1_poc_concurrency`, OID `16788`, owner `cris_poc_admin`, marker `cris-intake-concurrency:18bd529e7d91a141866f116f4a4a65f3`. A read-only probe verified the endpoint, version, primary status, OID, owner and marker, and that both effective and session users were `cris_poc_concurrency_migrator`. The two application schemas belong to that role. The version table contains one row, `0003_revised_intake`. The database contains three employees, one Work Order and 15 audit events; there were no collisions with the proposed role IDs or keys. Revalidate all of this before execution, including full row snapshots. Keep existing records. Leave `cris_application_1_poc_test` and its five accounts and three Work Orders outside this rehearsal. No new database is needed.

## Migration and guard review

Revision `0004_production_procurement` depends only on `0003_revised_intake`. It adds nullable `production_owner_id` and `procurement_completed_by` UUID foreign keys to `cris_auth.users` with RESTRICT, and nullable `procurement_completed_at` with time zone. It replaces the stage and workflow-version checks and adds a procurement-state check covering owner, completion pairing and stage. Version 2 adds MD, Production and Procurement to Accounts and Designer. Version 1 retains existing stage values. Prior rows receive NULL in all three new columns. There are no new indexes, sequences, business rows or database roles. Application RBAC adds the Production and Procurement roles with Work Order viewing, workflow forwarding and drawing viewing. Check all three permission codes already exist and that both role keys and UUIDs remain unused. Compare catalog and business-row snapshots before and after, allowing only the expected columns, two foreign keys, replaced and added checks, six role-permission links, two role rows and revision change.

The existing empty-schema guard remains in place. For the populated target, the separate online branch requires the exact marker and invocation `CRIS_CONCURRENCY_UPGRADE_0004=1 alembic upgrade 0004_production_procurement`. It verifies URL and live connection identity, OID and schema owners, takes a transaction-scoped advisory lock and an exclusive lock on the revision table, then checks exactly 0003 before DDL and exactly 0004 before commit. Lock and statement timeouts are bounded. It rejects other revisions, targets and operations under this opt-in. Quiesce application traffic before execution. Obtain separate approval before setting the execution flag.

## Backup, execution and recovery

The commands below are prepared for later approval. Set `CRIS_PRIVATE` to an operator-owned directory outside the repo, mode 0700, and set `PGPASSFILE` to the appropriate existing mode-0600 passfile. Keep shell tracing off. Use PostgreSQL 17 tools, explicit host/port/user/database, and no service or options overrides. Compare active process and data directory with the project cluster definition. Capture a catalog and ACL inventory, relation ownership, complete pre-existing business and audit row fingerprints and role/permission counts using a read-only, repeatable-read snapshot. Keep snapshots and the archive private.

```sh
umask 077
export PGHOSTADDR=127.0.0.1
export MIGRATION_DATABASE_URL=postgresql+psycopg://cris_poc_concurrency_migrator@127.0.0.1:55432/cris_application_1_poc_concurrency
export CRIS_CONCURRENCY_RUN_ID=18bd529e7d91a141866f116f4a4a65f3
cd backend
alembic upgrade 0003_revised_intake:0004_production_procurement --sql > "$CRIS_PRIVATE/0004-review.sql"
pg_dump -w -h 127.0.0.1 -p 55432 -U cris_poc_concurrency_migrator \
  -d cris_application_1_poc_concurrency --format=custom --create \
  --file="$CRIS_PRIVATE/pre-0004.dump"
pg_restore --list "$CRIS_PRIVATE/pre-0004.dump" > "$CRIS_PRIVATE/pre-0004.toc"
pg_restore --create --file=/dev/null "$CRIS_PRIVATE/pre-0004.dump"
shasum -a 256 "$CRIS_PRIVATE/pre-0004.dump" > "$CRIS_PRIVATE/pre-0004.sha256"
shasum -a 256 -c "$CRIS_PRIVATE/pre-0004.sha256"
# Requires separate execution approval
CRIS_CONCURRENCY_UPGRADE_0004=1 alembic upgrade 0004_production_procurement
```

Inspect the archive manifest for both schemas, table data, revision, ownership, ACLs and database metadata. Capture any cluster-level role attributes, memberships and database-scoped settings separately without password hashes. The archive checks validate readability, not an actual restore. On execution failure stop, retain diagnostics and verify revision, catalogs and row fingerprints. PostgreSQL transactional DDL should roll back pre-commit failure. For post-commit recovery preserve a fresh copy, obtain separate approval, and rehearse restoring to an explicitly approved different database before any replacement. The downgrade deliberately raises, so do not stamp or manually reverse it. If the database must be recreated, its OID can change and all identity allowlists must be reviewed before reuse.

## Runtime grants for review

After catalog verification at 0004 and separate approval, set the existing migrator passfile and execute the guarded script from `backend`.

```sh
psql -X -w -h 127.0.0.1 -p 55432 -U cris_poc_concurrency_migrator \
  -d cris_application_1_poc_concurrency -f sql/procurement_rehearsal_privileges.sql
```

It checks the target and exact revision inside its transaction. The grants cover Work Order owner and completion fields, drawing revision insert and review fields, and revision-file linking. Fixture file metadata is inserted only on the verified migrator connection. Existing SELECT, assignment INSERT and ended-at UPDATE, Work Order stage/owner/version UPDATE, transfer and receipt INSERT, and audit SELECT/INSERT cover remaining mutations. The script verifies effective runtime restrictions before commit. Review existing and resulting table and column ACLs and verify the runtime login and denial probes separately. No sequence, audit mutation, DDL or unrelated database privileges are added.

## Live test design

The opt-in `backend/tests/test_procurement_postgres.py` pins the disposable database, marker, OID, identities and 0004 revision. The full workflow is one committed run, so the same order can be checked by two independent FastAPI clients and a fresh process. The runtime creates run-specific fictional employees and role links using its existing INSERT permissions. The test authenticates each actor through FastAPI and does not reuse existing account credentials. It compares pre-existing employee, Work Order and audit fingerprints even after a test failure. Keep committed fixtures for evidence until separately authorized cleanup.

1. Authenticate Accountant, Designer, assigned MD, Production and Procurement employees. Create and forward an order to the active Designer through the existing endpoints. Check unauthenticated, wrong-role and unrelated-employee access, including detail, history and queues.
2. Verify missing revisions, unverified files, a foreign Work Order file ID and a held revision block advancement. Exercise Designer submission and assigned MD review using test-owned metadata and a verifier monkeypatched only in the opt-in pytest process for the exact fixture file ID, digest and size. Restore the default verifier and prove it denies advancement. Do not add a config flag or network endpoint for the test verifier.
3. Submit, hold, approve and forward to the assigned Production employee. Forward to an eligible Procurement employee. Reject wrong-role and inactive recipients and disallowed destinations. Verify Procurement queue and details visibility and Production tracking. Complete procurement and assert the original Production assignee receives the same order, with correct completion actor/time.
4. Assert exact replay does not duplicate an assignment, transfer, receipt or audit. Require 409 for changed-input replay or a fresh stale-version request. Race two requests with distinct IDs and the same version on separate PostgreSQL backends. Require one 200 and one 409 plus one state change, transfer, receipt and categorized audit. Inject a PostgreSQL exception after flush and verify the complete rollback from an independent connection.
5. Start a fresh FastAPI process with the same verified target and real authentication. Read the committed Work Order, assignments, transfer and history, and independently compare persisted rows. The fresh read process needs no test verifier. Use the existing opt-in concurrency suite to regress the intake race on 0004. Leave the three existing rollback tests pointed at their original target. Run them only after a separate upgrade approval for that target or add separately reviewed support for securely running the same cases on the disposable database.

Commands from backend after approval for live writes. The fictional Admin file is used only by the existing intake concurrency suite.

```sh
export CRIS_CONCURRENCY_RUNTIME_PASSFILE="$CRIS_PRIVATE/runtime.pgpass"
export CRIS_CONCURRENCY_MIGRATOR_PASSFILE="$CRIS_PRIVATE/migrator.pgpass"
export CRIS_CONCURRENCY_ADMIN_FILE="$CRIS_PRIVATE/fictional-admin.json"
CRIS_RUN_PROCUREMENT_POSTGRES=1 python -m pytest -q --tb=short tests/test_procurement_postgres.py
CRIS_RUN_INTAKE_CONCURRENCY=1 python -m pytest -q --tb=short tests/test_intake_concurrency.py
python -m pytest -q -m 'not integration'
ruff check .
ruff format --check .
git diff --check
```

Report storage-dependent workflow tests as fixture-backed. Actual CAD verification and NAS remain untested. Keep committed run fixtures and audit data intact until explicit cleanup approval.
