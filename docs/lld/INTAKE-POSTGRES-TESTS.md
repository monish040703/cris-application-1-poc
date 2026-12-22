# Opt-in live intake verification

This suite uses real FastAPI requests, SQLAlchemy sessions and PostgreSQL. It accepts only 127.0.0.1:55432/cris_application_1_poc_test on PostgreSQL 17.11. The original live run used revision 0003_revised_intake. The current ORM and read-only probe require 0004_production_procurement. Review and obtain approval for the target migration and any scoped grant changes before rerunning this suite. The runtime connection verifies both server identities and the database-scoped writable default before creating fixtures. Use an idle test database. The Foundation test still describes an empty read-only baseline and is excluded.

From backend, with the project Python environment active:

```sh
CRIS_RUN_INTAKE_POSTGRES=1 \
CRIS_TEST_RUNTIME_PASSFILE=/absolute/private/runtime.pgpass \
CRIS_TEST_MIGRATOR_PASSFILE=/absolute/private/test-migrator.pgpass \
CRIS_TEST_ADMIN_FILE=/absolute/private/admin-login.json \
CRIS_TEST_RESTART_FIXTURE=/absolute/private/restart-login.json \
python -m pytest -q --tb=short tests/test_intake_postgres.py
```

Use operator-owned mode-0600 regular files outside Git. Use existing isolated credentials. The admin JSON contains email and password for the previously provisioned fictional Admin. The optional restart JSON contains identity with email and password for the previously provisioned fictional Designer, order_id for that Designer's previously committed PO-only handoff, and designer_id. Omit CRIS_TEST_RESTART_FIXTURE to skip the restart check. Never echo these files or run with shell tracing or pytest local-variable reporting. Leave TEST_DATABASE_URL unset or use only the exact password-free runtime URL for this target.

New accounts and orders use a run-specific identifier. The ASGI app keeps its normal authentication and transaction behavior, with real request sessions attached to PostgreSQL savepoints inside an outer transaction. The outer rollback removes all new fixtures, and catalog/data snapshots verify the prior fixture baseline remains intact. No cleanup SQL or additional runtime grants are used. The child-process check reads the previous committed handoff and also rolls back its temporary authentication changes.

Committed concurrency is a separate test module and opt-in. It never runs on the rollback database. See [Disposable concurrency rehearsal](INTAKE-CONCURRENCY.md) for the provisioning and cleanup gates.
