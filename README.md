# Cris Application 1 POC

For the connected ERP on macOS, use the [local development and staging runbook](docs/MAC-DEVELOPMENT.md). The historical frontend-only walkthrough below describes the preview.

## Collaborator quick start - frontend review

This is the existing **CRIS New ERP frontend prototype**, with a React/Vite/TypeScript interface and fictional, in-memory workflow data. The repository is **private**: collaborators must already have GitHub access before cloning. Ask the repository owner for access if GitHub reports the repository is unavailable. Never put access tokens or passwords into clone commands or source files.

### 1. Clone and open in VS Code

Requirements: Git, Node.js **24 or newer** (or supported Node **22.13+ within 22.x**), and npm **10 or newer**. See `frontend/package.json` for the supported runtime ranges. Python, PostgreSQL, environment files and backend credentials are **not needed to review this frontend**.

```sh
git clone https://github.com/monish040703/cris-application-1-poc.git
cd cris-application-1-poc
```

In VS Code, choose **File -> Open Workspace from File**, then open **`cris erp new 1.code-workspace`** from the cloned folder. If the `code` command is installed, you can instead run:

```sh
code "cris erp new 1.code-workspace"
```

### 2. Install and run

From the cloned repository root:

```sh
cd frontend
npm ci
npm run dev
```

Open the **Local URL printed by Vite**, normally **http://127.0.0.1:5173/**. Leave the terminal running; Ctrl+C stops it. Open the Vite URL, not `index.html` directly. If the default port is occupied, run:

```sh
npm run dev -- --port 5175
```

No backend/API/database start or `.env` setup is required. The current prototype has **no real login**; use **Demo account - switch employee** at the top to explore it.

### 3. Review the complete demonstration

- **Accountant:** create a Work Order with an editable suggested/manual number, PO or DC reference, project/type, quantity/unit, dates and priority. Use Forward to choose an MD or Designer and a specific employee.
- **Designer / MD 1 / MD 2:** select/drop/paste drawing files, save a session-only draft, submit for MD review, request changes with a note or approve. Both MD accounts share the Admin role. Approved work can be forwarded to Supervisor.
- **Supervisor / Machine Operator:** assign an individual Operator, see the same shared labour records, record daily hours, report issues and forward work. Operators can send to Fabricator or directly to Accounts; Fabricator can choose QC or Accounts; QC can forward to Accounts.
- **Accountant / Billing / DC:** review pending work and explicitly confirm **Invoice Completed** to move a Work Order to Completed Work Orders.
- **MD / Admin:** view operations/issues/history, create/manage fictional employee accounts, change individual demo permissions, and grant/revoke CSV/Excel exports. Separate employee inboxes and assignment/forwarding history update immediately.

For exact steps, supported drawing formats and source-file responsibilities, read [the presentation walkthrough](docs/DEMO-WALKTHROUGH.md). The previous four-role demo remains available at **`?legacy=1`** on the same Vite URL; its Foundation check is optional and is not needed for frontend review.

**Demo limits:** all records are fictional. Data, selected files, draft drawings and permission changes stay only in browser memory and reset on refresh/reset. Files are not uploaded to a private server. Demo account switching and frontend capability checks are not secure backend authentication/RBAC. No profit/net-profit values or calculations are present. Camera/microphone APIs are not used. There is no client portal.

### 4. Run checks before proposing changes

From `frontend/`:

```sh
npm test
npm run lint
npm run typecheck
npm run build
```

The latest frontend implementation was verified with **32 automated tests**, lint, typecheck, production build and desktop/laptop/mobile browser walkthroughs. Actual dated results and limitations are recorded in [the developer change audit](docs/CHANGE_AUDIT.md); this is not a guarantee that an untested machine or later change passes.

### 5. Collaborate without replacing the existing application

Read [AGENTS.md](AGENTS.md), [the frontend LLD](docs/LLD-FRONTEND-WORKFLOW.md) and [the walkthrough](docs/DEMO-WALKTHROUGH.md) first. Review the current prototype and propose changes on a separate branch. For example, from the repository root, using a new branch name:

```sh
git switch -c codex/frontend-review
```

Make focused frontend edits, run the checks above and update `docs/CHANGE_AUDIT.md` with the files changed and tests actually run. Review the diff for credentials or private files before committing. To share an approved frontend proposal:

```sh
git add frontend docs/CHANGE_AUDIT.md
git diff --cached
git commit -m "Describe the frontend change"
git push -u origin codex/frontend-review
```

Open a pull request in this same repository, explaining the user-facing change and verification. Do not force-push, replace remotes, commit credentials/private uploads, or change `cris-application-1`. Backend/API/authentication/database changes, migrations and deployment are outside the current authorization and need separate approval. The sections below preserve foundation reference information; **they are not steps required to run the frontend demo**.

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
