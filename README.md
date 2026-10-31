# Cris Application 1 POC

## Presentation demo — frontend only

Open **`cris erp new 1.code-workspace`** in VS Code. From the project folder, run `cd frontend`, `npm ci` on first setup, then `npm run dev`. Open **http://127.0.0.1:5173/**. No API/database start is needed.

The default seven-role frontend covers MD, Accounts, Designer, Supervisor, individual Operators, Fabricator and QC. Use **Explore employee workspace** to change the demo employee. Accounts can enter a manual Work Order number or use the editable next-number suggestion, separate PO/DC references, projects, dates and priority. Designer supports paste/drop/select, session-only draft saving, revision history and MD review. Workshop employees have explicit Forward buttons with recipient/remarks, daily labour hours and both confirmed Fabricator routes. Accounts records Billing/DC and invoice completion separately; MD has mock access controls and CSV/XLSX exports.

All examples are fictional and all changes/files stay in browser memory, resetting on reload. This is not authentication, enforceable RBAC, a private file service or persistent ERP implementation. It does not use camera/microphone APIs. The original four-role presentation is preserved at **http://127.0.0.1:5173/?legacy=1**, including its optional Foundation check. Profit/net-profit values remain absent.

See the [walkthrough and reference-feature decisions](docs/DEMO-WALKTHROUGH.md) and [frontend LLD](docs/LLD-FRONTEND-WORKFLOW.md). From `frontend/`, run `npm test`, `npm run lint`, `npm run typecheck` and `npm run build`.

## Backend foundation

Foundation only: React/Vite/TypeScript, FastAPI, SQLAlchemy/Psycopg connection plumbing and empty Alembic scaffolding. No authentication, business tables, migrations or deployment yet. See [approved foundation LLD](docs/LLD-FOUNDATION.md) and [change audit](docs/CHANGE_AUDIT.md).

## Requirements and safety

Use Python 3.13 and Node 22.13+ (22.x) or ≥24 (verified locally with Python 3.13.14, Node 26.4.0, npm 11.17.0). Phase 1B provisioned a dedicated local PostgreSQL 17 cluster outside tracked files, with separate development/test databases and non-owner users. See [local PostgreSQL operations](docs/LOCAL-POSTGRES.md) for start/stop commands and explicit integration testing. Never copy production credentials here. A URL alone cannot prove database isolation: confirm the target with its owner before configuring it.

Copy `backend/.env.example` to ignored `backend/.env` and fill `DATABASE_URL` privately. The driver URL must use `postgresql+psycopg`; remote hosts require `sslmode=verify-full` and provider certificate configuration. Local examples intentionally contain no usable credentials. Only `development`/`test` APP_ENV values are enabled in this slice. Settings load from that backend file regardless of working directory, with environment variables taking precedence. Invalid configuration stops startup without displaying raw inputs.

## Local setup and checks

From repository root:

```sh
python3.13 -m venv backend/.venv
source backend/.venv/bin/activate
cd backend
python -m pip install -r requirements-dev.lock
python -m ruff check .
python -m ruff format --check .
python -m pytest
python -m alembic heads
python -m alembic history
```

Pytest uses explicit fake configuration and never reads developer credentials for its unit/API tests. The integration test skips unless `TEST_DATABASE_URL` is explicitly set; it now checks the approved `cris_poc_test` target at `127.0.0.1:55432/cris_application_1_poc_test` before connecting. It executes read-only `SELECT 1` and catalog queries to check isolation/permissions, with no schema or migration actions. Default tests do not substitute `DATABASE_URL` for a missing test target. Alembic heads/history inspect revision files; empty output is expected. Do not run upgrade, downgrade, stamp or autogenerate.

After configuring the isolated development URL, run in the backend terminal:

```sh
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

In a separate terminal, from repository root:

```sh
cd frontend
npm ci
npm run lint
npm run typecheck
npm run build
npm run dev
```

For the optional connectivity screen, open `http://127.0.0.1:5173/?legacy=1` and select Foundation check. That screen checks API liveness and database connectivity independently; **Check again** retries both. Vite proxies `/api` to loopback port 8000. Each request has a five-second browser timeout and is cancelled on unmount/retry. A browser timeout can expire before the database's combined checkout/connect/query limits; the page reports unavailable, not an internal error.

Read-only local probes:

```sh
curl -i http://127.0.0.1:8000/api/v1/health/live
curl -i http://127.0.0.1:8000/api/v1/health/ready
```

Live returns 200 `{"status":"ok"}` without a DB connection. Ready executes `SELECT 1` and returns 200 `{"status":"ready"}` or sanitized 503 `{"status":"unavailable"}`. Both disable caching. Readiness does not verify schema, business services or storage. Shutdown disposes the engine; startup performs no database I/O or migration. Never disrupt shared services to test failures: tests use simulated database failures instead.

## Important files and functions

- `frontend/src/main.tsx` mounts React through `ErpEntry.tsx`; `src/erp/` contains the default seven-role frontend, pure workflow model, dialogs, export utilities and scoped styles. `src/App.tsx` and `src/demo/` preserve the original presentation. `HealthCheck.tsx` and `api.ts` preserve optional health probes.
- `backend/app/main.py`: `create_app` validates settings, constructs a lazy engine/session factory and wires routes/CORS; shutdown disposes the engine.
- `config.py`: `Settings` validates environment values; `load_settings` turns failures into a generic safe startup error. `db.py`: `build_engine` configures pooling/timeouts; `get_db` yields one session, rolls back unfinished work and always closes it. Future write services must explicitly commit.
- `health.py` contains only liveness/readiness handlers. `models.py` contains Base metadata with naming conventions and **no tables**.
- `backend/alembic/` prepares future migration tooling only. A future approved migration must receive separate `MIGRATION_DATABASE_URL` through the process environment; runtime credentials are never reused as fallback. No migration revision exists.
- `backend/tests/` covers configuration, sanitized health responses, session lifecycle, CORS, lazy startup and disposal; optional real PostgreSQL connectivity remains separate.

## Dependency maintenance

Python locks were generated with uv 0.11.26 from `backend/pyproject.toml`. From `backend/`, for a deliberate dependency update:

```sh
uv pip compile pyproject.toml --python-version 3.13 --default-index https://pypi.org/simple -o requirements.lock
uv pip compile pyproject.toml --extra dev --python-version 3.13 --default-index https://pypi.org/simple --constraint requirements.lock -o requirements-dev.lock
```

After generation, prepend `-r requirements.lock` to the dev lock so pip includes the runtime lock directly. Do not hand-edit transitive pins. npm generates `frontend/package-lock.json`; use `npm ci` for verification and review dependency updates before committing.

## Hosting boundary

`frontend/vercel.json` describes Vite settings only: project root `frontend`, `npm ci`, `npm run build`, output `dist`. No Vercel project/integration is created. Local proxying does not configure production routing. Before any deployment, choose a production API proxy or HTTPS backend URL plus explicit CORS origins. `VITE_API_BASE_URL` is public build configuration; never put secrets in any `VITE_*` variable.

FastAPI hosting remains undecided (Vercel Python Functions versus separate ASGI/container host). Pooler compatibility, connection budget, TLS, region, workers/private storage and provider limits remain unverified. No deployment is authorized. Profit/net-profit viewing policy and all business requirements remain in the HLD; no related feature is implemented here.
