# Disposable committed-concurrency rehearsal

The commands below document the verified 0003 rehearsal. The current ORM and concurrency preflight require 0004_production_procurement. Before a new live run, separately review and approve a migration path for the populated dedicated target and the scoped runtime grants. The existing initialization guard and provisioning script remain unchanged.

Code and runbook only. Provisioning, HBA/credentials, migration, live fixture writes, and cleanup require separate approval. The rollback test database remains outside this lifecycle.

## Exact target and initial provisioning

Use the existing project-owned PostgreSQL 17.11 cluster at 127.0.0.1:55432. The dedicated database is `cris_application_1_poc_concurrency`, owned by `cris_poc_admin`. Only `cris_poc_concurrency_migrator` and `cris_poc_concurrency_runtime` receive application connections. Use distinct private mode-0600 SCRAM passfiles. No password appears in a URL, shell argument, SQL file or Git.

1. Verify the active process and data directory match the project cluster. Obtain a random 32-character lowercase hex provisioning ID (for example, `openssl rand -hex 16`). Record it privately as `CRIS_CONCURRENCY_RUN_ID`. In the examples below, `cluster_directory` is the previously verified absolute project cluster directory. Run only after approval, starting from the repository root. The admin passfile is assumed private and already authorized.
   ```sh
   PGPASSFILE="$CRIS_OPERATOR_PASSFILE" psql -X -w -h 127.0.0.1 -p 55432 \
     -U cris_poc_admin -d postgres -v create_target=true \
     -v run_id="$CRIS_CONCURRENCY_RUN_ID" -v cluster_directory="$cluster_directory" \
     -f backend/sql/intake_concurrency_provision.sql
   ```
   This phase refuses an existing database or either role even if the name matches. Save the resulting database OID privately as `CRIS_CONCURRENCY_DATABASE_OID`. If creation is interrupted, stop and inventory partial state. Do not retry blindly.
2. Reconnect explicitly to the disposable database. Prepare empty schemas owned by the migrator with the guarded setup phase:
   ```sh
   PGPASSFILE="$CRIS_OPERATOR_PASSFILE" psql -X -w -h 127.0.0.1 -p 55432 \
     -U cris_poc_admin -d cris_application_1_poc_concurrency -v create_target=false \
     -v grant_runtime=false -v run_id="$CRIS_CONCURRENCY_RUN_ID" \
     -v cluster_directory="$cluster_directory" -v database_oid="$CRIS_CONCURRENCY_DATABASE_OID" \
     -f backend/sql/intake_concurrency_provision.sql
   ```
3. Under separately approved HBA changes, back up the existing file privately and add only these rules before fallback rejects. Preserve the existing rules byte-for-byte. Check `pg_hba_file_rules` for parse errors and verify the exact database/user match before reloading. Set SCRAM passwords with private `psql \password` prompts. Enable LOGIN only after reviewing the HBA and credentials. Verify that other databases are excluded by HBA. Catalog CONNECT may be inherited from PUBLIC on other databases, so do not infer isolation from ACLs alone or test isolation by connecting to a prohibited database.
   ```text
   host cris_application_1_poc_concurrency cris_poc_concurrency_migrator 127.0.0.1/32 scram-sha-256
   host cris_application_1_poc_concurrency cris_poc_concurrency_runtime  127.0.0.1/32 scram-sha-256
   ```
4. After separate migration approval, from backend set the private migrator PGPASSFILE and the exact password-free URL below. Review SQL via `alembic upgrade head --sql` before running `alembic upgrade head`. Use the existing 0001 → 0002 → 0003 chain. Online Alembic verifies the marker, identities, owning administrator, version and the two empty migrator-owned schemas on its actual connection. It refuses reinitialization of an already-migrated target.
   ```sh
   export MIGRATION_DATABASE_URL=postgresql+psycopg://cris_poc_concurrency_migrator@127.0.0.1:55432/cris_application_1_poc_concurrency
   export CRIS_CONCURRENCY_RUN_ID
   ```
5. Verify 0003_revised_intake and schema owners before applying runtime grants. Repeat the setup command with `grant_runtime=true`. The SQL grants only the required auth/intake paths and append-only audit access. The command has no cleanup branch.

## Run the test after separate approval

From backend, activate the existing Python environment. Set operator-owned mode-0600 files for the two passfiles and fictional admin JSON. The admin JSON needs email `race-<CRIS_CONCURRENCY_RUN_ID>-admin@example.test` and distinct random initial and final credentials in `initial` and `password`. The test uses the existing bootstrap service only when the Admin is absent, then changes its password through HTTP. Never print the file or enable shell tracing, pytest locals or debug logs.

```sh
CRIS_RUN_INTAKE_CONCURRENCY=1 \
CRIS_CONCURRENCY_RUN_ID="$CRIS_CONCURRENCY_RUN_ID" \
CRIS_CONCURRENCY_RUNTIME_PASSFILE=/absolute/private/race-runtime.pgpass \
CRIS_CONCURRENCY_MIGRATOR_PASSFILE=/absolute/private/race-migrator.pgpass \
CRIS_CONCURRENCY_ADMIN_FILE=/absolute/private/race-admin.json \
python -m pytest -q --tb=short tests/test_intake_concurrency.py
```

The run verifies its live identities and revision. It refuses users or orders outside the provisioning prefix and gives each new Accountant, Designer and Work Order a unique run suffix. Two independently authenticated FastAPI clients use separate engine pools and PostgreSQL backends. The test commits both requests normally, then checks one successful transition, one conflict, one Designer assignment, transfer, forward receipt and audit event. It verifies exact replay and stale rejection against the committed records. The existing rollback suite continues to verify atomic failure independently.

## Recovery and separately approved cleanup

A failed run may leave committed, marked fixtures. Preserve evidence and use the same verified target for a new run with a new fixture suffix, or request cleanup. Never clear tables, reset schemas, stamp a revision or re-run provisioning to hide partial state. A new test run verifies the original marker, owner, role identities and revision before reuse.

For separately approved whole-database cleanup, connect only to the verified project cluster's maintenance database as the operator. Confirm exact name, OID, original marker, owner, schema and fixture ownership, plus no active sessions. Stop if any differ. After approval, the operator may drop only `cris_application_1_poc_concurrency` without FORCE and remove only the two dedicated roles after checking dependencies. Remove the matching HBA entries while preserving all others, reload, and retire the private credentials. There is no automated deletion and no cleanup command is part of the runtime test.
