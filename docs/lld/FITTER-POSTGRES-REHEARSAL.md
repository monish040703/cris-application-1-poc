# Isolated Fitter PostgreSQL rehearsal

## Target and controls

The only intended database is the previously verified PostgreSQL 17.11 primary at `127.0.0.1:55432/cris_application_1_poc_concurrency`, OID `16788`, owner `cris_poc_admin`, marker `cris-intake-concurrency:18bd529e7d91a141866f116f4a4a65f3`. Use the existing migrator and runtime identities `cris_poc_concurrency_migrator` and `cris_poc_concurrency_runtime`. The starting revision is expected to be `0004_production_procurement` based on the previous live run. Preparation made no connection. Recheck both session and effective identities, primary status, schema and table ownership, exact starting revision and active sessions. Quiesce traffic. Use the read-only identity, catalog, ACL and historical row snapshot procedure in [the previous rehearsal](PROCUREMENT-POSTGRES-REHEARSAL.md) and include assignments, transfers and receipts. Check for conflicts with the three new permission IDs and codes and the Fitter role ID and key.

The upgrade requires the exact `0005_fitter_tracking` CLI destination and its own opt-in. Wrong targets, marker or revision, mismatched ownership, and simultaneous 0004 and 0005 opt-ins are rejected. The existing advisory lock is shared by both upgrade paths. The revision table lock, preflight, DDL and final revision check run inside one transaction. Revision 0005 refuses unguarded online execution, including an online upgrade to head. Earlier migration files and the existing initial-migration checks stay intact.

## Schema and workflow review

Revision 0005 extends the version 2 stage checks to cover Fitter after Procurement completion. It preserves original Production ownership, existing Work Order rows and legacy stage rules. The two tables hold one allocation per order and multiple server-timed sessions per allocation. Helpers are nonnegative. The composite session foreign key ties each session to the matching Fitter allocation. Start/end chronology is checked and a partial unique index forbids a second open session for a Fitter. Allocation and session indexes cover Fitter and order lookup. Existing labour, assignment, transfer, receipt and audit tables are reused. Hold timestamps are on the allocation, and authenticated request and decision actors are recorded on the categorized audit events.

A transaction advisory lock keyed by Fitter serializes competing Start/Resume requests. Work Order locks protect versions and Hold/completion state. Switching locks the previous order, rechecks whether its session is still open, and flushes its end before inserting the next session. One same-order Start can succeed. Two eligible different-order Starts can both succeed in sequence, with one open session after the second commits. Live integration must verify both cases.

The preview has MD controls for allocation and timer operations. The connected RBAC limits those mutations to the original Production controller and assigned Fitter, respectively. Production or MD/Admin can decide Hold if authorized. The preview remains unchanged. Connecting the frontend and reconciling that UI/backend difference are outside this rehearsal. Real CAD storage stays closed. The opt-in test verifies only a single synthetic drawing per test order through a scoped monkeypatch.

## Later execution and recovery

Obtain approval for each database-writing phase. Use an operator-owned mode-0700 directory outside Git as `CRIS_PRIVATE`, separate private mode-0600 passfiles for each role, and PostgreSQL 17 tools. Keep the backup and all verification output private, with shell tracing off. Set `PGPASSFILE` to the approved migrator passfile. Clear libpq service and options overrides.

```sh
cd backend
umask 077
unset PGPASSWORD PGSERVICE PGSERVICEFILE PGOPTIONS CRIS_CONCURRENCY_UPGRADE_0004
export PGHOSTADDR=127.0.0.1
export CRIS_CONCURRENCY_RUN_ID=18bd529e7d91a141866f116f4a4a65f3
export MIGRATION_DATABASE_URL=postgresql+psycopg://cris_poc_concurrency_migrator@127.0.0.1:55432/cris_application_1_poc_concurrency
alembic upgrade 0004_production_procurement:0005_fitter_tracking --sql > "$CRIS_PRIVATE/0005-review.sql"
pg_dump -w -h 127.0.0.1 -p 55432 -U cris_poc_concurrency_migrator \
  -d cris_application_1_poc_concurrency --format=custom --create --file="$CRIS_PRIVATE/pre-0005.dump"
pg_restore --list "$CRIS_PRIVATE/pre-0005.dump" > "$CRIS_PRIVATE/pre-0005.toc"
pg_restore --create --file=/dev/null "$CRIS_PRIVATE/pre-0005.dump"
shasum -a 256 "$CRIS_PRIVATE/pre-0005.dump" > "$CRIS_PRIVATE/pre-0005.sha256"
shasum -a 256 -c "$CRIS_PRIVATE/pre-0005.sha256"
# Only after reviewing the archive, row counts, catalog and fingerprints
CRIS_CONCURRENCY_UPGRADE_0005=1 alembic upgrade 0005_fitter_tracking
```

Verify the manifest and decoded archive contain both schemas, all existing business and audit records and exactly revision 0004. Record database role attributes, settings, memberships and ownership separately without secrets. Abort before writing on any mismatch. After the upgrade, compare fingerprints, confirm the exact 0005 revision and expected constraints, indexes, tables and RBAC metadata, and verify existing ACLs. On failure stop, save diagnostics and verify transaction outcome read-only. No manual stamp or destructive downgrade. A restore requires separate approval and rehearsal on another authorized target. The archive checks above verify readability, not a live restore.

## Grants and live tests

After migration verification and separate approval, run the prepared SQL as the migrator. It checks identity and revision and grants SELECT on the two new tables, column-level INSERT for allocations, sessions and labour, and column-level UPDATE for allocation state/timestamps and session end. Existing guards preserve append-only audit and prohibit schema creation and unrelated database access. No sequences are used. Compare effective table and column ACLs before and after and verify the positive and negative privileges before running fixtures.

```sh
psql -X -w -h 127.0.0.1 -p 55432 -U cris_poc_concurrency_migrator \
  -d cris_application_1_poc_concurrency -f sql/fitter_rehearsal_privileges.sql
export CRIS_CONCURRENCY_MIGRATOR_PASSFILE="$CRIS_PRIVATE/migrator.pgpass"
export CRIS_CONCURRENCY_RUNTIME_PASSFILE="$CRIS_PRIVATE/runtime.pgpass"
CRIS_RUN_FITTER_POSTGRES=1 python -m pytest -q --tb=short tests/test_fitter_postgres.py
```

The test runs real authenticated ASGI requests and SQLAlchemy transactions. It creates fictional actors and four Work Orders with a unique run prefix through Accountant intake, MD approval and Procurement. It verifies assignment scope, zero elapsed time at allocation, two independent timed orders controlled at 20 and 15 minutes, same-order and different-order races on distinct backends, replay, Hold decisions and explicit Resume, labour, stale versions, post-flush rollback, completion, categorized audit, and a fresh-process read of the completed order. Existing employees, Work Orders, transfers, assignments, receipts and audit rows are fingerprinted and compared even on test failure. Committed run fixtures remain for review. Existing live suites retain their own revision pins and must be run only against their independently approved targets.
