# CRIS ERP local development and staging

## Mac setup

Use Python 3.13, the project's Node/npm requirements and PostgreSQL 17 tools (Apple Silicon Homebrew default path `/opt/homebrew/opt/postgresql@17/bin`). From the repository root:

```sh
python3.13 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements-dev.lock
npm --prefix frontend ci
VITE_APP_MODE=real npm --prefix frontend run build
(cd backend && PYTHONPATH=. .venv/bin/python scripts/mac_dev.py init)
(cd backend && PYTHONPATH=. .venv/bin/python scripts/mac_dev.py serve)
```

Initialize once. The dedicated development cluster lives in ignored `.local/mac-dev`, listens only on 127.0.0.1:55433, and uses per-role SCRAM passfiles. The initializer refuses an existing data directory. It checks the database OID, private marker, owner, role and PostgreSQL version before migrations and before the restricted runtime serves requests. It uses revisions 0001–0008 and generates a fictional first Admin. The private `.local/mac-dev/admin.json` contains the one-time temporary credential. Use `local.admin`, change its temporary password at first sign-in, and store the replacement privately. The service never reads production credentials.

Open https://127.0.0.1:5443 using the local rehearsal certificate. Verify its fingerprint against `openssl x509 -in .local/mac-dev/tls-cert.pem -noout -fingerprint -sha256` before trusting it for this profile. FastAPI serves the real frontend and API on the same origin. The HTTP Vite preview does not exercise secure session behavior. For a frontend edit, rebuild the real assets and refresh the browser. For a backend edit, stop the server with Ctrl+C and rerun `serve`. Stop only the dedicated PostgreSQL cluster with `pg_ctl -D "$PWD/.local/mac-dev/postgres" -m fast stop` using PostgreSQL 17 tools. Never use a shared service stop command.

Check `/api/v1/health/live` and `/api/v1/health/ready` on the local HTTPS origin. Startup configuration diagnostics list failing field names. For the legacy `backend/.env`, inspect `PUBLIC_APP_ORIGIN` (exact HTTPS origin without a trailing slash) and `AUTH_THROTTLE_HMAC_KEY` (at least 32 characters). The isolated launcher provides its own values and preserves that file. If a fresh initialization fails midway, keep its data and logs. Diagnose the failure before any separately authorized deletion, reset or retry.

## Verification and Git

Run `cd backend && .venv/bin/python -m pytest -q` for the default backend suite. From the root, run `npm --prefix frontend test`, `npm --prefix frontend run lint`, `VITE_APP_MODE=real npm --prefix frontend run build`, backend Ruff lint/format checks and `git diff --check`. Follow the [isolated integration runbook](lld/INTAKE-POSTGRES-TESTS.md) for its separately configured live test targets. The default suite skips those tests. Run the reproducible HTTPS smoke checks against the running Mac profile:

```sh
(cd backend && PYTHONPATH=. .venv/bin/python scripts/mac_smoke.py --create-fictional-fixtures)
node backend/scripts/mac_browser.mjs
```

The API smoke creates uniquely named fictional accounts and Work Orders, leaves evidence in the local database, honors the login retry window, and rotates the generated Admin password on the first run. The private credential file is updated. The Chrome smoke uses a disposable browser profile and pins the local certificate. Use the dedicated local database and fictional accounts for additional browser workflow checks. Verify Admin sign-in, employee permissions, both approved manufacturing routes and CAD access. Retain screenshots or test output and distinguish tests actually executed from prior evidence.

Review `git status`, review the exact intended diff and scan staged files for secrets before requesting commit and push approval. Keep credentials, TLS keys, databases, CAD fixtures, caches and build outputs local. Use the currently approved source remote and branch. Record the reviewed commit SHA in the release ticket. Future migrations require a new reviewed target/revision rule and a pre-upgrade recovery point. Startup never runs migrations.

## Company staging laptop preparation

The staging laptop is separate from production and needs its own reviewed host, staging-only identities, database marker, restricted runtime, private CAD path and firewall rules. Keep PostgreSQL and origin listeners on loopback. Serve HTTPS with a staging certificate over approved LAN or VPN, and allow key-only SSH administration only over the approved private network. Keep the existing production origin and migration guard reserved for production. The Windows service and backup templates provide a reference in [the Windows runbook](../deploy/windows/README.md). Before installing, authorize the staging identity, origin, target guard and service configuration. No staging server has been configured by this runbook.

After approval, on staging: fetch the approved branch and verify the exact reviewed commit SHA. Stage a new release directory and preserve the current one. Quiesce writers, capture and verify a paired database/CAD backup, review the full migration SQL and run only the authorized migration on the verified staging target. Verify the sole revision and scoped grants before starting the service. Set automatic startup and service recovery. Test reboot, liveness, readiness, RBAC, CAD and both closure paths with fictional accounts. Capture protected service logs. If a release fails, stop writes and preserve evidence. For a code-only failure, restore the previous compatible release. For a schema or data failure, restore the verified paired backup into approved replacement targets and reconcile later writes before cutover. Never roll back dependent data by assuming an Alembic downgrade is sufficient.

### Staging release checklist

- Confirm the laptop OS, disk capacity, stable power, network segment and operator access. Install PostgreSQL 17 and the pinned Python/Node dependencies appropriate to that OS. Keep the staging database on a dedicated local cluster. Restrict the service account to the release, protected passfile and CAD directory. Give the migration identity separate credentials.
- Use a private staging hostname and trusted HTTPS on the LAN or VPN. Configure an exact staging public origin and a private, random throttle key in staging-only settings. Bind the API and database to loopback. Disable password-based SSH and restrict the SSH listener and firewall to the private admin network. The supplied Windows production service checks the company production origin, so it needs a separately reviewed staging launcher and service definition.
- On the approved staging laptop, run `git fetch <approved-remote> <approved-branch>` and compare `git rev-parse FETCH_HEAD` with the release ticket SHA. Use a separate checkout or worktree at that commit. Install the lockfile dependencies and build the real frontend. Keep the previous release and its configuration.
- Before opening employee access, verify the restricted DB roles, working HTTPS and origin, service-account CAD read/write, startup after reboot and protected logs. Use fictional accounts and run both workflow routes. Document the full paired restore drill. Obtain a separate decision before any promotion to production.
