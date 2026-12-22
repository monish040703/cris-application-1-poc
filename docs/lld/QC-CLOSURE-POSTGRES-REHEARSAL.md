# Isolated QC and closure PostgreSQL rehearsal

## Target and preflight

The intended target is PostgreSQL 17.11 primary at `127.0.0.1:55432/cris_application_1_poc_concurrency`, OID `16788`, owner `cris_poc_admin`, marker `cris-intake-concurrency:18bd529e7d91a141866f116f4a4a65f3`. Use `cris_poc_concurrency_migrator` and `cris_poc_concurrency_runtime`. The last verified revision was `0005_fitter_tracking`. This preparation made no database connections.

Before execution, quiesce traffic and reverify the endpoint, marker, ownership, exact identities, server version, sole revision and absence of competing connections. Inventory schemas, indexes, constraints, ACLs and role attributes without credentials. Capture ordered fingerprints and counts for existing rows, including intake PO/DC, assignments, issues, transfers, allocations, sessions, receipts and audit. Confirm no closure table yet and compare existing Work Order states with the new checks. Abort on unexpected identity, data, ownership or permissions. Reuse the read-only snapshot and archive procedure from the [Fitter rehearsal](FITTER-POSTGRES-REHEARSAL.md).

The exact online command requires opt-in `CRIS_CONCURRENCY_UPGRADE_0006=1`, the exact URL without options or password, the approved marker and a literal destination of `0006_qc_closure`. The existing migration advisory lock and exclusive version-table lock protect the exact 0005 precondition and final 0006 check in the same transaction. It refuses conflicting opt-ins and unguarded online upgrade to head. Existing migration guards still apply to their respective paths.

## Offline SQL review

0006 changes three Work Order checks to permit revised QC, completed Production → Accounts, and CLOSED while retaining existing version-1 stage values. It preserves owner and procurement invariants. No existing Work Order, PO/DC identifier, assignment or other business row is rewritten. The new closure table has a primary key on `order_id`, restrictive Work Order and closing-user foreign keys, an invoice-or-DC check and a check that a DC date accompanies a DC number. The primary key supplies the lookup index. The PostgreSQL timestamp with time zone is populated from server-side UTC. No authorization metadata, PostgreSQL roles or grants are embedded in the migration.

## Prepared commands for later approval

Obtain separate approval for migration, grants and live tests. Use the existing project venv, PostgreSQL 17 tools, an operator-owned mode-0700 `CRIS_PRIVATE` directory outside Git and a mode-0600 migrator passfile in `PGPASSFILE`. Keep shell tracing off. The commands below assume the identity preflight passed.

```sh
cd backend
umask 077
unset PGPASSWORD PGSERVICE PGSERVICEFILE PGOPTIONS
unset CRIS_CONCURRENCY_UPGRADE_0004 CRIS_CONCURRENCY_UPGRADE_0005 CRIS_CONCURRENCY_UPGRADE_0006
export PGHOSTADDR=127.0.0.1
export CRIS_CONCURRENCY_RUN_ID=18bd529e7d91a141866f116f4a4a65f3
export MIGRATION_DATABASE_URL=postgresql+psycopg://cris_poc_concurrency_migrator@127.0.0.1:55432/cris_application_1_poc_concurrency
alembic upgrade 0005_fitter_tracking:0006_qc_closure --sql > "$CRIS_PRIVATE/0006-review.sql"
pg_dump -w -h 127.0.0.1 -p 55432 -U cris_poc_concurrency_migrator \
  -d cris_application_1_poc_concurrency --format=custom --create --file="$CRIS_PRIVATE/pre-0006.dump"
pg_restore --list "$CRIS_PRIVATE/pre-0006.dump" > "$CRIS_PRIVATE/pre-0006.toc"
pg_restore --create --file=/dev/null "$CRIS_PRIVATE/pre-0006.dump"
shasum -a 256 "$CRIS_PRIVATE/pre-0006.dump" > "$CRIS_PRIVATE/pre-0006.sha256"
shasum -a 256 -c "$CRIS_PRIVATE/pre-0006.sha256"
# After matching the archive contents against the live baseline and reviewing the SQL
CRIS_CONCURRENCY_UPGRADE_0006=1 alembic upgrade 0006_qc_closure
```

Decode the archive into a private file and verify that both schemas, the sole starting revision and tracked row counts match. The checks confirm archive readability. An actual restore requires another approved target and separate authorization. After the migration, confirm exact 0006, validated Work Order and closure constraints, correct ownership and zero closure rows. Compare historical fingerprints and runtime ACLs. On execution failure, stop and inspect the revision and catalog read-only. Preserve diagnostics. Recovery after commit requires explicit approval and a separately approved restore rehearsal. Avoid manual stamping or destructive downgrade.

## Runtime and workflow verification

The prepared SQL grants SELECT on closure rows, INSERT on the six closure fields and five issue fields, and UPDATE on Work Order `billing_ready`. Existing assignment, transfer, stage, owner, version, receipt and audit grants cover the remaining mutations. Verify only the intended ACL additions, effective role restrictions, lack of unrelated database access or ERP DELETE/TRUNCATE, and append-only audit. The runtime service role reads closure rows only for billing-authorized API views. Production, QC and generic audit responses do not expose final identifiers. Existing profit/net-profit permission controls are unchanged.

```sh
psql -X -w -h 127.0.0.1 -p 55432 -U cris_poc_concurrency_migrator \
  -d cris_application_1_poc_concurrency -f sql/closure_rehearsal_privileges.sql
export CRIS_CONCURRENCY_MIGRATOR_PASSFILE="$CRIS_PRIVATE/migrator.pgpass"
export CRIS_CONCURRENCY_RUNTIME_PASSFILE="$CRIS_PRIVATE/runtime.pgpass"
CRIS_RUN_CLOSURE_POSTGRES=1 python -m pytest -q --tb=short tests/test_closure_postgres.py
```

The opt-in suite runs both paths with authenticated requests on the exact approved target and checks the sole revision before fixtures. It uses unique run prefixes, preserves original PO/DC values, checks controlled Fitter start/Hold/resume/completion, mismatched roles, QC issues, closure authorization, three Invoice/DC combinations, replay/stale rules, two independent close transactions, forced post-flush rollback, persisted records and a fresh FastAPI process. Historical records are fingerprinted even after failure. Keep committed fixtures until separately authorized cleanup. Prior standalone suites retain their own target and revision pins.

The preview gives MD some allocation, timer and final closure buttons that the connected backend reserves for the original Production assignee, assigned Fitter and assigned Accountant respectively. MD keeps approved oversight and Hold decisions. The frontend is unchanged. The production CAD gate remains fail-closed pending private storage validation. Only synthetic test-owned drawings are verified inside pytest.
