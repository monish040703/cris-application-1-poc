# Dedicated local PostgreSQL — Phase 1B

Provisioned and verified with user approval on 19 October 2026. PostgreSQL 17.11 binaries are reused; the existing `/opt/homebrew/var/postgresql@17` cluster is untouched. This setup is local development only, with no business tables or Alembic revisions.

## What was configured

- `.local/postgres`: new cluster, initially verified absent, then empty and not a symlink before initialization. Directories are mode 0700; `.local/` is ignored by Git. Do not move, delete, reinitialize or replace this directory without approval.
- `postgresql.conf`: listens only at `127.0.0.1:55432`; Unix sockets disabled; SCRAM password encryption; query/parameter logging disabled to protect credentials. No auto-start service was installed. TCP is loopback-only without TLS, as approved; this is not a remote-host security configuration.
- `pg_hba.conf`: SCRAM authentication only; dev/test logins match their own database and loopback address, with all other host access rejected. Admin can connect within this dedicated cluster only.
- `cris_application_1_poc_dev` / `cris_poc_dev`: FastAPI development database and login.
- `cris_application_1_poc_test` / `cris_poc_test`: separate integration-test database and login.
- `cris_poc_dev_owner` / `cris_poc_test_owner`: separate non-login owners. Runtime users have no membership in them.
- Runtime users receive CONNECT only to their own database, no CREATE/TEMP database privileges, no public-schema access/creation grants, and no superuser, database/role creation, replication or bypass-RLS attributes. Default transactions are read-only with a five-second statement timeout. The read-only default is a safeguard, not an immutable security boundary; actual object/database privileges enforce access. Future write/migration permissions need a separate approved design.
- PUBLIC database privileges are revoked on the two new databases; PUBLIC CONNECT/TEMP are revoked on this new cluster's `postgres`/`template1` databases. PUBLIC schema privileges are revoked in the two new databases. No existing cluster/database was modified.
- `.local/credentials/admin.pgpass`: separate bootstrap administrator credential, mode 0600. Never use this account in application settings or print/commit the file. No migration credential is configured.
- `backend/.env`: mode 0600, ignored; development `DATABASE_URL`, separate `TEST_DATABASE_URL`, `APP_ENV=development`, empty CORS allowlist and foundation pool/timeouts. Passwords were generated randomly and never printed. The frontend still uses the local Vite proxy; no frontend credentials or CORS expansion is necessary.

Local database files and credentials are not in Git and are not backed up by a push. Both databases are empty of user tables. Do not use this cluster for production data.

## Start and stop

From the repository root, start only this dedicated cluster:

```sh
/opt/homebrew/opt/postgresql@17/bin/pg_ctl -D "$PWD/.local/postgres" -l "$PWD/.local/postgres.log" -w start
/opt/homebrew/opt/postgresql@17/bin/pg_ctl -D "$PWD/.local/postgres" status
```

Start FastAPI and Vite using the README commands. Open `http://127.0.0.1:5173`, not `frontend/index.html` as a file: React/TypeScript requires Vite's server/build. Click Check again to issue live and database-readiness requests.

Stop FastAPI and Vite with Ctrl+C in their terminals, then stop PostgreSQL cleanly:

```sh
/opt/homebrew/opt/postgresql@17/bin/pg_ctl -D "$PWD/.local/postgres" -m fast -w stop
```

`fast` disconnects remaining clients and rolls back open transactions; it performs a clean database shutdown, not deletion. After stopping, `pg_ctl ... status` reports no server running (exit code 3). Do not use `brew services start`, bare `postgres`, `initdb`, or default-port commands for this project. A port/path conflict requires investigation, not a port change or forced shutdown of another service.

## Explicit real integration check

With the dedicated cluster running, execute from the repository root. This loads only the test URL from the private file into the child test environment, without printing it or putting it in command history:

```sh
backend/.venv/bin/python - <<'PY'
import os
import subprocess
from dotenv import dotenv_values

values = dotenv_values('backend/.env')
if not values.get('TEST_DATABASE_URL'):
    raise SystemExit('Private TEST_DATABASE_URL is required')
result = subprocess.run(
    ['.venv/bin/python', '-m', 'pytest', '-m', 'integration', '-q'],
    cwd='backend',
    env={**os.environ, 'TEST_DATABASE_URL': values['TEST_DATABASE_URL']},
)
raise SystemExit(result.returncode)
PY
```

The test checks the exact approved host/port/database/user before connecting. It verifies `SELECT 1`, identity, read-only default, denied dev database CONNECT privilege, restricted role/schema permissions and absence of user tables. Provisioning verification separately tested actual cross-database rejection and invalid passwords for both runtime users; no table-creation attempts were used.

Real API probes are `GET http://127.0.0.1:8000/api/v1/health/live` and `/api/v1/health/ready`, also accessible through Vite on port 5173. Readiness confirms connectivity, not business-schema readiness. See [change audit](CHANGE_AUDIT.md) for actual results. Hosting, remote TLS and future migrations remain outside this completed local connectivity check.
