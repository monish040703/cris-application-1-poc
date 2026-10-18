# Foundation LLD

Approved for foundation implementation only · 19 October 2026. Based on [HLD](HLD.md) and [POC plan](POC-IMPLEMENTATION-PLAN.md). Paths and commands below define the approved foundation; actual verification results belong in CHANGE_AUDIT.md.

## Scope and choices

Foundation only: application boot, configuration, database connection plumbing, health/connectivity checks, migration scaffolding and verification tooling. No authentication, RBAC, business entities, uploads or finance implementation. No database changes or deployment are authorized. This is a subset of Phase 1, not completion of its hosting/storage spike.

Prefer built-in browser `fetch`, React state, plain CSS, FastAPI dependencies and synchronous SQLAlchemy with Psycopg 3. No router, global state library, generic repository layer, async database stack or storage SDK is needed yet. Exact supported runtime/dependency versions will be checked and locked during approved implementation.

## Proposed files and responsibilities

Keep existing documentation and `.gitignore`. Files authorized for this implementation:

```text
frontend/
  package.json                 Scripts and direct dependencies
  package-lock.json            Reproducible npm dependency versions
  index.html                   Browser document and React root element
  vite.config.ts               React plugin; local /api proxy to FastAPI
  tsconfig.json                TypeScript project references
  tsconfig.app.json            Strict browser TypeScript settings
  tsconfig.node.json           TypeScript settings for Vite configuration
  eslint.config.js             TypeScript/React hooks lint rules
  .env.example                 Public API base URL example only
  vercel.json                  Vite build settings; routing after host decision
  src/
    main.tsx                   Mount React App into index.html
    App.tsx                    Small connectivity page and retry action
    api.ts                     Typed health requests, timeout and error handling
    styles.css                 Minimal readable layout and status presentation
    vite-env.d.ts              Vite environment typings
backend/
  pyproject.toml               Package metadata, pytest and Ruff configuration
  requirements.lock           Pinned runtime dependencies for pip installation
  requirements-dev.lock       Pinned development/test dependencies
  .env.example                 Placeholder backend settings; no credentials
  app/
    __init__.py                Python package marker
    main.py                    create_app(), exported app and shutdown cleanup
    config.py                  Validated settings loading
    db.py                      Engine/session factory and get_db dependency
    models.py                  Shared declarative Base only; no entity tables
    health.py                  Liveness/readiness router and response contracts
  alembic.ini                  Migration paths/logging; no embedded DB URL
  alembic/
    env.py                     Settings, Base.metadata, online/offline modes
    script.py.mako             Standard future revision template
    versions/.gitkeep          Preserve empty revision directory
  tests/
    conftest.py                Explicit test settings and dependency overrides
    test_config.py             Missing/invalid settings and secret redaction
    test_health.py             Health responses and simulated DB failures
    test_db.py                 Session cleanup; opt-in PostgreSQL SELECT test
README.md                      Setup/check commands and safety boundaries
```

Lock files will be generated from declared dependencies with a documented tool/version; never hand-maintain transitive pins. Runtime dependencies: FastAPI, Uvicorn, SQLAlchemy, Psycopg, Alembic and pydantic-settings. Development dependencies: pytest, HTTPX for FastAPI TestClient, Ruff and the selected lock-generation tool. Frontend uses React/React DOM and Vite/TypeScript/ESLint tooling. Avoid adding frontend testing libraries in this slice; add behavioral UI tests when modules warrant them.

## Application flow and important functions

`index.html → src/main.tsx → App.tsx → api.ts → /api/v1/health/*`. `main.tsx` mounts the component; `App` shows checking/available/unavailable states, without exposing internal error details. A manual retry repeats the check. `api.ts` uses AbortController for a proposed five-second timeout, checks HTTP status and minimal JSON shape, and distinguishes API liveness from database readiness. Cancel outstanding checks when the component unmounts; do not automatically retry indefinitely.

`uvicorn app.main:app` loads FastAPI. `create_app()` validates settings, prepares one engine/session factory per process/app instance, registers the health router and stores dependencies on the app. Engine creation is lazy with respect to network connections: startup does not probe, create or migrate the database. Lifespan shutdown disposes the engine. Tests can pass explicit settings and override the DB dependency without loading a developer's environment.

## PostgreSQL and session management

Use `postgresql+psycopg` URLs, SQLAlchemy 2-style APIs and a shared `sessionmaker`. `get_db` yields a fresh Session for each request and closes it in a finally block, rolling back unfinished work. Never share a Session across requests/threads. Future write services explicitly commit their own transactions; the dependency must not silently commit. Database handlers using this synchronous driver use normal `def` routes so blocking calls do not run on the async event loop.

Proposed local pool: size 5, overflow 0, five-second checkout timeout and pre-ping; proposed connection/statement timeout five seconds. These are engineering starting values, not approved performance requirements. Account for pool size × process/instance count before hosting. Disable SQL echo and parameter logging. Configure verified TLS for remote connections according to the selected provider; loopback development is separate.

`models.py` initially contains only Base and constraint naming conventions. There are no tables, seeds or `create_all()` calls. Runtime credentials must not have schema-change privileges. Readiness executes only `SELECT 1` and closes the session. No existing database is contacted in this documentation task.

## Alembic setup without database changes

`env.py` uses Base.metadata and reads a separate `MIGRATION_DATABASE_URL` directly from protected settings/environment, never from a committed URL or runtime fallback. Runtime startup must not require migration credentials. Online mode will use a separate short-lived connection/NullPool; offline mode generates SQL without connecting. Do not print settings or URLs, including failures.

Create scaffolding only after approval. Keep `versions/` empty: no initial business revision, autogeneration, stamp, upgrade, downgrade or database version-table creation in this slice. `alembic heads` and `alembic history` inspect local revision files without connecting. Empty output is expected. Real migration design begins only after schema inventory, data-preservation/recovery planning and approval under the existing POC plan.

## Environment and secrets

- Backend `APP_ENV`, `DATABASE_URL`, `CORS_ORIGINS` (explicit JSON list), pool/timeouts: validate types and bounds; require the database URL with no production fallback. Load ignored `backend/.env` locally; hosted environment variables take precedence. Invalid settings fail clearly without secret values. Migration URL is required only for migration execution, not health/API startup.
- Frontend `VITE_API_BASE_URL`: public, proposed default `/api/v1`. All `VITE_*` values become public build data. Validate supported relative/HTTP(S) values; never include secrets, credential-bearing URLs or internal DB addresses.
- Local Vite proxy sends `/api` unchanged to `http://127.0.0.1:8000`; it is a development setting only. Default backend CORS allowlist is empty with credentials disabled; direct cross-origin use requires an explicit origin. Authentication cookie decisions remain for the identity LLD.
- Track placeholder `.env.example` files; ignore real `.env*`, virtual environments, build artifacts and private data. Never log credentials or include them in commands committed to docs. Do not add storage/session secrets until the modules need them. Clear configuration errors must not reveal raw validation input.

## Health API contracts

- `GET /api/v1/health/live`: 200 `{"status":"ok"}`; no DB dependency, writes or provider calls.
- `GET /api/v1/health/ready`: 200 `{"status":"ready"}` after successful `SELECT 1`; 503 `{"status":"unavailable"}` on database failure. Do not return exceptions, server addresses, credentials or schema information. Log a sanitized failure category, not the exception's raw connection string. No schema readiness is claimed before migrations exist.
- Both endpoints are public operational probes; return `Cache-Control: no-store`. Use bounded timeouts. They expose no business data and do not establish an authentication policy for future routes.

## Checks and testing strategy

Pytest covers missing/invalid/redacted settings; liveness without a DB; readiness success/failure via overrides; session close/rollback paths; and app shutdown disposal. Unit/API tests use fake dependencies and need no DB. An `integration` marker enables only read-only `SELECT 1` against explicitly supplied `TEST_DATABASE_URL`, never DATABASE_URL fallback; skip with a clear reason if absent. No schema/migration tests execute against an existing DB in this slice.

Ruff checks Python style/imports and formatting. TypeScript runs strict `tsc -b` separately from Vite, which does not replace type checking. ESLint checks React hooks and TypeScript rules. Frontend connectivity/error/retry behavior is checked manually for this slice; lint/type/build checks are not UI behavioral tests. Later modules add the plan's Vitest/Testing Library and Playwright suites. Record commands and real results in the audit; no checks below have been run against application code yet.

## Vercel and backend hosting

Proposed Vercel project root `frontend`, install `npm ci`, build `npm run build`, output `dist`, with public API base URL supplied per environment. No deployment or Git-to-Vercel connection now: connecting a project can enable deployment on pushes.

`vercel.json` will declare Vite/build/output settings. Foundation has only `/`, so no SPA catch-all rewrite is necessary yet. When routes are added, put API proxy routing ahead of SPA fallback and ensure backend 404s are not rewritten into HTML. Vite's local proxy does not exist in production. Choose either a validated production API proxy with relative URLs or explicit HTTPS backend URL plus narrow CORS before deploying.

Backend candidates remain Vercel Python Functions or a separate ASGI/container host. Revalidate runtime support, entry-point packaging, connection/pooler behavior, cold starts, timeout/body limits, TLS, region and costs. Container startup can use the same `app.main:app`; any provider adapter/configuration waits for the host choice. Private storage/scanning and durable workers remain future compatibility-spike decisions, not local filesystem persistence. Foundation readiness checks PostgreSQL only, not yet-unimplemented storage.

## Acceptance and local verification after implementation approval

Accept when installs are reproducible; React and FastAPI start; live stays available without DB; ready returns 200 with the approved local/test DB and sanitized 503 when unavailable; frontend displays both states and retry works; lint/type/build/pytest pass; examples are safe; Alembic has no revisions; no business routes, tables, migrations or deployments are introduced.

Run from repository root unless shown otherwise, only after proposed files exist. Proposed local ports are 5173 and 8000. Supply credentials privately in ignored files; do not copy real URLs into shared shell history.

```sh
# Backend terminal: create ignored environment, install locked dependencies
python3 -m venv backend/.venv
source backend/.venv/bin/activate
cd backend
python -m pip install -r requirements-dev.lock
python -m ruff check .
python -m ruff format --check .
python -m pytest -m "not integration"
python -m alembic heads
python -m alembic history
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# Separate terminal, repository root
cd frontend
npm ci
npm run lint
npm run typecheck
npm run build
npm run dev -- --host 127.0.0.1

# Separate terminal: read-only probes, once local API is running
curl -i http://127.0.0.1:8000/api/v1/health/live
curl -i http://127.0.0.1:8000/api/v1/health/ready
# Optional, backend directory: approved isolated TEST_DATABASE_URL must be set
python -m pytest -m integration
```

Dev lock must include runtime lock (`-r requirements.lock`). Proposed npm scripts: `lint` → ESLint, `typecheck` → `tsc -b`, `build` → typecheck plus Vite build, `dev` → Vite. Open the dev URL and verify successful/unavailable API states; mock DB failure in tests instead of disrupting any shared database.

## Approval gate and open decisions

The user approved this foundation layout, sync driver/session choice and health contracts for implementation only. Select runtime versions during implementation; confirm an isolated development/test PostgreSQL target before any connection. Backend host, provider/pooler, production API routing/TLS, region, storage/workers and operational targets remain unresolved and do not block documentation. They do block dependent integration/deployment work. Unresolved business rules in HLD remain unchanged.

References checked 19 October 2026: [SQLAlchemy sessions](https://docs.sqlalchemy.org/en/20/orm/session_basics.html), [connection pooling](https://docs.sqlalchemy.org/en/20/core/pooling.html), [Alembic tutorial](https://alembic.sqlalchemy.org/en/latest/tutorial.html), [offline mode](https://alembic.sqlalchemy.org/en/latest/offline.html), [Vite on Vercel](https://vercel.com/docs/frameworks/frontend/vite).
