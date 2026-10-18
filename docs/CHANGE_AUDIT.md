# Development change audit

Repository documentation/setup process authorized on 18 October 2026. Tracks repository work; runtime application audit events are separate. Unresolved business proposals remain unapproved.

## Process

1. Before a meaningful change, record purpose, affected files/module, authorization and unresolved decisions. Reference the HLD/LLD rather than copying it.
2. Identify security, data/migration and deployment impact. Prepare a migration/recovery plan before any database change; do not assume a supplied database is empty.
3. Make the scoped change and run relevant checks. Record exact checks/results or why they were not run. Never claim unperformed verification.
4. Summarize the actual diff, risks and remaining work. Mark proposed/reviewed/approved accurately and link approval evidence or a commit/PR when available. Do not fabricate references.
5. Update the owning design document when an approved decision changes. Keep one compact entry per meaningful change; preserve prior history and append corrections.

## Entry format

`Date · ID · status` — purpose; authorization/evidence; files; checks/results; security/data/deployment impact; open decisions/next gate; commit/PR if available.

## Entries

2026-10-18 · DOC-001 · Proposed, awaiting approval

- Purpose: concise HLD, repository guidance, development audit process and correction of the earlier finance restriction.
- Authorization: user requested documentation preparation and review before coding; explicitly allowed Admin-issued user viewing grants for profit/net profit.
- Files: add `AGENTS.md`, `docs/HLD.md`, this file; update finance wording and proposal clarification in `docs/POC-IMPLEMENTATION-PLAN.md`.
- Checks: read prior plan and Git status; reviewed documentation for scope, finance consistency and unresolved decisions. No application tests run: no application code exists.
- Impact: documentation only; no application implementation, database access/change or deployment. No commits/PRs created.
- Next gate: user approval of proposed documents; resolve module-blocking decisions before implementation.

2026-10-18 · REPO-001 · In progress — GitHub authentication required

- Authorization: user approved all seven setup operations and initial commit/push to the new private `monish040703/cris-application-1-poc`; application implementation remains paused.
- Files: add `.gitignore`; update `AGENTS.md` with session checks/audit/commit/push guidance and repository safeguards; preserve all design documents and earlier audit history.
- Checks: local `main` has no commits or remotes. Ignore checks cover environment files, dependencies, private uploads and backups; sanitized environment examples, migration files and lockfiles remain eligible for tracking. Known credential-pattern scan of all five current files found no matches; this is not an exhaustive secret detector.
- Environment: installed missing GitHub CLI using Homebrew. CLI reports no authenticated GitHub hosts; interactive device login started and requires user completion.
- Impact: documentation only; no application code, database operations or deployment. Existing `cris-application-1` was not accessed or changed.
- Outstanding: verify authenticated account, check target repository availability, create private repository, commit, push and compare local/remote hashes. No commit or push claimed yet.

2026-10-18 · REPO-002 · Local setup verified; push pending

- Continuation of REPO-001: user completed device authentication; GitHub CLI and API verified active account `monish040703`. Target lookup returned 404 before creation.
- Created `https://github.com/monish040703/cris-application-1-poc` using `gh repo create --private --source . --remote origin`; no existing remote was overwritten. Privacy and origin URL checked before push.
- Verified initial documentation commit `c4af5e167bfb7cad6ba3597540d0a941432730a6` on `main`, containing `.gitignore`, `AGENTS.md` and the three design/audit documents. Staged whitespace check passed and working tree was clean after that commit.
- This follow-up audit-only commit records authentication and repository creation. No application functions changed; application tests are inapplicable. No database operations or deployment occurred.
- Next: push `main` and verify private visibility and matching local/remote HEAD. Final verification results will be reported in chat; this entry intentionally does not claim a future push succeeded.

2026-10-19 · DESIGN-001 · Draft complete; implementation approval pending

- Authorization: user requested foundation LLD and audit update only; standing instructions authorize committing/pushing meaningful verified documentation. No application implementation authorized.
- Files: add `docs/LLD-FOUNDATION.md`; append this entry. Existing HLD, plan, guidance and audit history preserved.
- Design: minimal file responsibilities, entry points, sync SQLAlchemy sessions, empty Alembic scaffolding, safe configuration, health contracts, verification commands and hosting decisions. All application paths/commands are proposals; no business rules added.
- Checks: read the four required documents; initial Git status clean on `main`, origin points to the intended POC repository. Reviewed scope, links, whitespace and known credential patterns before commit. Application tests/builds not run because no application files exist; no database or deployment commands run.
- Historical verification: previous session verified private repository and remote/local `main` at `0cf67b1ddb3efb64dad1d32b9a70efa9753e09f1` after push, closing REPO-002's pending verification.
- Next gate: user approval of draft before creating application files. Commit/push results for this documentation change will be verified and reported in chat.

2026-10-19 · FOUNDATION-001 · Implemented and checked; real DB/hosting unverified

- Authorization: user approved Foundation LLD implementation only, relevant checks, audit, commit and push. No business modules, schema changes, migrations, production connections or deployment authorized.
- Files: add `frontend/` React/Vite/TypeScript page, typed health client, CSS, configuration and npm lock; add `backend/` FastAPI/config/SQLAlchemy/empty Base, health endpoints, Alembic scaffolding, pytest tests and generated dependency locks; add setup/function guide in `README.md`. Update `AGENTS.md` and LLD status for foundation-only approval; preserve prior documents and audit history.
- Important behavior: `create_app` prepares a lazy engine without database I/O; `get_db` rolls back unfinished transactions and closes sessions; readiness runs only `SELECT 1`, returning generic 503 on SQLAlchemy failure; liveness never requests a session. API responses disable caching. Remote database URLs require verified TLS; query parameters cannot override the validated target. Frontend checks both probes with timeout, cancellation and explicit retry.
- Runtime/dependencies: Python 3.13.14 installed via uv; Node 26.4.0/npm 11.17.0. Runtime/development locks generated using uv 0.11.26; npm package-lock generated by npm. Supported Node range aligned with ESLint requirements. Dependencies installed in ignored local directories; real environment files/credentials were not added.
- Backend checks: `python -m ruff check .` and `ruff format --check .` passed (11 Python files); `pytest -q`: **25 passed, 1 skipped**. Missing TEST_DATABASE_URL intentionally skips real PostgreSQL. Tests cover safe configuration, exact CORS, live/ready, response/log redaction, lazy engine creation, empty metadata, rollback/close paths and shutdown disposal. One upstream Starlette TestClient deprecation warning advises migrating from HTTPX in future; tests still pass. Initial style findings were corrected before final checks.
- Dependency/migration checks: documented pip install from dev lock succeeded; `pip check` reports no broken requirements. `alembic heads` and `alembic history` both succeeded with empty output; no migration execution/autogeneration/stamp and no revision files. pip cache warning was environmental; dependency check succeeded.
- Frontend checks: clean `npm ci`, `npm run lint`, `npm run typecheck`, `npm run build` passed. `npm audit --audit-level=high`: zero reported vulnerabilities. npm noted an unapproved optional fsevents install script; no additional script permission was granted, and development/build checks passed.
- Browser verification: loopback Vite → FastAPI worked with a temporary out-of-repository dependency override; confirmed both available, simulated DB unavailable with API available, API stopped with both unavailable, and recovery through Check again. These are simulated readiness results, not proof of a real DB connection. Temporary harness and servers were removed/stopped after verification.
- Security/scope: no database target was supplied or contacted; no tables/seeds/business routes/storage integration created; no deploy or Vercel integration. Vercel file is configuration only. Before commit, reviewed staged paths/whitespace, ignored artifacts and known credential patterns. GitHub repository remains private and remote main matched local starting HEAD; existing `cris-application-1` untouched.
- Outstanding: explicitly isolated PostgreSQL connectivity, provider/pooler/TLS and deployment compatibility remain unverified. Business decisions remain unresolved. Commit/push hash and remote equality will be verified and reported in chat after this entry is committed.

2026-10-19 · POSTGRES-001 · Real isolated local connectivity verified

- Authorization: user approved all eight Phase 1B operations, including a new private PostgreSQL 17 cluster, dedicated dev/test databases/users, permission checks, real connectivity tests, audit, commit/push and shutdown. Authentication/RBAC/business modules, migrations and deployment remain unauthorized.
- Preflight: PostgreSQL 17.11 installed, no running PostgreSQL detected; proposed `.local/`, data/credential destinations and backend `.env` absent and not symlinks; port 55432 unused. New data directory was checked empty and non-symlink before initdb. A before/after inode/size/mtime/mode metadata fingerprint of `/opt/homebrew/var/postgresql@17` was unchanged; no existing database was connected to or modified.
- Local-only provisioning: created `.local/postgres` with SCRAM auth, TCP listener only `127.0.0.1:55432`, no Unix socket or startup service. Created `cris_application_1_poc_dev`/`cris_application_1_poc_test`, separate restricted `cris_poc_dev`/`cris_poc_test` logins, non-login owners and separate bootstrap admin. Database setup wrote only new-cluster system catalogs; no business tables, seeds or migration/version table created.
- Security: removed PUBLIC access to the two databases and public schemas; runtime roles have CONNECT only to their own database, no CREATE/TEMP or elevated flags/owner membership, and read-only transaction defaults. Default maintenance DB access also restricted within the new cluster. Actual cross-database connections and invalid passwords were rejected for both users. Read-only defaults are not immutable privileges. SCRAM password storage and valid HBA rules confirmed without printing hashes/passwords.
- Private state: `.local/` and backend `.env` ignored; data/credential directories 0700 and credential files 0600. Random passwords retained only in private files; bootstrap temporary password file removed. Backend `.env` holds separate dev/test URLs and no migration credentials. Generated passwords were checked absent from the dedicated server log and candidate committed files; values never printed.
- Repository files: `.gitignore` excludes `.local/`; `AGENTS.md` records the approved target; `backend/.env.example` documents separate test configuration; `backend/tests/test_db.py` checks exact target before connection and verifies read-only SELECT/identity/permissions/zero user tables. `README.md` and new `docs/LOCAL-POSTGRES.md` explain configuration, safe start/stop and explicit test enablement. No application/business functions changed.
- Actual checks: real SELECT 1 passed in both databases; development/test identities, database isolation, permissions and zero user tables confirmed through read-only catalogs. Pytest unit/API: **25 passed, 1 integration deselected**. Explicit real integration: **1 passed, 25 deselected**, not skipped. Ruff lint/format passed (11 Python files); pip check passed. Existing upstream Starlette/HTTPX deprecation warning and pip cache warning remain non-blocking. Initial test line-length finding was fixed before final checks.
- Frontend/API: ESLint, TypeScript and production build passed. FastAPI live/ready and Vite-proxied ready all returned HTTP 200 with no-store; browser showed both available and retry succeeded with real PostgreSQL, without dependency overrides.
- Cleanup: FastAPI/Vite stopped; dedicated cluster cleanly stopped with pg_ctl fast mode. Status exit 3 and no listeners on 55432/8000/5173 verified. Existing Homebrew cluster untouched. No migrations, production connections, deployments or old-repository changes.
- Remaining: remote hosting/TLS/pooler compatibility, future migration/write privileges and business decisions remain outside scope. Local database state/credentials are not backed up in Git. Final commit/push hash and matching remote HEAD will be reported after verification in chat.

2026-10-19 · AUTH-DESIGN-001 · Draft complete; implementation not authorized

- Authorization: user requested Phase 2 authentication/RBAC LLD and audit update only. Standing instructions permit committing/pushing meaningful verified documentation; no code, table creation, migrations, data/privilege changes or deployment authorized.
- Files: add `docs/LLD-AUTH-RBAC.md`; append this entry, preserving existing design/audit history and all application code.
- Design: opaque sessions/CSRF, Argon2id/provisioning, four seed roles with seven-plus configurable-role support, protected Admin management, explicit individual finance viewing grants, separate finance view/edit/approval, security audit, API/file/function responsibilities and security acceptance tests. Proposed settings and security choices are explicitly awaiting approval.
- Boundaries: Phase 1B users remain read-only/no-table-privilege; future authentication requires a separately approved migration/privilege plan. Reset/recovery, MFA, cookie policy, throttle/retention and seed-role editing remain decisions, not implied requirements.
- Checks: read all five required documents and inspected existing foundation interfaces/Git status (clean starting main). Reviewed relative document links, whitespace, scope and known credential patterns before commit. Consulted OWASP primary guidance. No application tests/builds needed for documentation-only changes; no database connection or service startup.
- Next gate: user approval of design/blocking security choices; later separate migration/grant approval. Commit/push and remote equality will be verified and reported in chat.

2026-10-19 · AUTH-DESIGN-002 · Revised defaults and migration/privilege proposal; awaiting approval

- Authorization: user provisionally approved Auth/RBAC direction with explicit defaults and requested comparison, simplification, initial migration/least-privilege setup plan, stages/tests/rollback. Final implementation approval is still required. Standing documentation commit/push authorization applies.
- Files: revise `docs/LLD-AUTH-RBAC.md`; add `docs/PHASE-2-SECURITY-MIGRATION-PLAN.md`; append this entry. No Python/TypeScript/SQL revision, dependency, credential or database configuration files changed.
- Defaults aligned: 30-minute idle/12-hour absolute, minimum 12-character Argon2id passwords, required single-use recovery, Secure/HttpOnly/SameSite=Lax plus CSRF without HTTP exception, Admin MFA production gate, configurable 90-day audit retention, Admin-only provisioning/access management and separate finance view/edit/approval with individual viewing grants.
- Proposal: ten auth/security tables in dedicated cris_auth schema, create-only revision, four seed roles/14 permission codes/no user passwords; per-database schema-owning migrators, explicit runtime table/column rights, temporary bootstrap credentials and separately bounded maintenance. No blanket future-table grants or runtime owner/admin credentials. Current read-only roles/settings remain untouched.
- Open choices: local certificate trust, delivery/recovery/bootstrap operator, MFA method/local scope, thresholds and remaining session/password/email/grant/role/cleanup policies. Removed stale draft conflicts and avoided JWT, role hierarchies, extra services and unused MFA structures. Exact SQL/HBA artifacts require code-preparation approval before later execution approval.
- Verification: read repository guidance/LLD/local DB runbook/audit and inspected migration scaffolding/permission test interfaces; reviewed links, whitespace, credential patterns and security consistency before commit. Consulted primary PostgreSQL/OWASP guidance. No application tests/builds, service starts, database connections, migrations, grants, user-data changes or deployment during this documentation-only work.
- Next gate: final security/migration direction approval and explicit authorization for code/revision preparation only. Applying grants/migrations, provisioning and data-write tests remain separately gated. Commit/push/hash equality will be verified and reported in chat.

2026-10-19 · DEMO-001 · Frontend presentation demo implemented and browser-verified

- Authorization: user urgently approved a working four-role React/Vite/TypeScript frontend demo with in-memory mock workflows, relevant frontend checks, browser verification, audit and commit/push. This is a presentation exception, not approval of Phase 2 or unresolved business/security requirements.
- Files: replace the default App with an ERP shell/sidebar/header and role switcher; preserve the existing connectivity component in `frontend/src/HealthCheck.tsx`. Add modular `frontend/src/demo/` types/data/workflow reducer, reusable dashboard/table/status/progress/icons and dialog forms; responsive CSS. Update README/AGENTS and add `docs/DEMO-WALKTHROUGH.md`. No dependency-manifest or backend changes.
- Important functions: `demoReducer` applies creation/drawing review/task/quantity transitions and creates session-only activity; `progress` derives completed/required units; App owns shared state across role/page switches; dialog forms pass validated actions. Navigation reflects the chosen demo persona only and does not implement authentication/RBAC. Financial profit/net-profit values are omitted everywhere; commercial PO values are displayed only in Admin/Accountant demo views, without claiming real security.
- Mock boundaries: six fictional work orders/personas, clearly labeled demo snapshot; no localStorage or persistence. Reload/reset restores initial data. Drawing submission records only a filename/note, never reads/uploads file bytes; engineering preview is labeled illustrative. No external fonts/images or new application libraries. Demo startup requires only Vite; the optional preserved Foundation check is not mounted by default.
- Frontend checks: `npm run lint`, `npm run typecheck`, `npm run build` passed from frontend/. Initial Fast Refresh lint warning was fixed by moving shared role metadata into data.ts. Source formatted for readability. Backend/database tests were not run because backend/auth/database work was out of scope.
- Browser: verified at 1440px desktop and 390px mobile. Full path: Accountant created Sterling PO/WO-1047 (100 units) → Designer revision 1 → Admin rejection with feedback → Designer revision 2 → Admin approval → Supervisor task allocation → 40 units/40% → excess 61 blocked with balance 60 and no progress change → remaining 60/100% Completed. Search/status filtering and empty state verified. Final-code mobile smoke additionally submitted/approved/completed WO-1044 (120 units), rejected empty review feedback, and confirmed no commercial/profit display in Designer/Supervisor detail.
- Reset/navigation: native browser confirmation blocked browser automation, so replaced it with an accessible in-page confirmation; Restore demo data verified with return to Admin/baseline. Mobile drawer navigation, accessible hidden sidebar, contained table scrolling, and mobile drawing/task controls checked. Reload restored sample records; final fresh browser console had no errors. Presentation tab reset to Admin/six seed orders and local Vite left running for the user.
- Security/scope: no authentication, backend RBAC, APIs, database connections/schema/privileges, migrations, TLS/trust configuration or deployment changed. Existing private cluster/credentials and `cris-application-1` untouched. Reviewed staged paths/whitespace, known credential patterns and documented run steps before commit. No claim of persisted records or real file storage.
- Remaining: presentation mock only; auth/RBAC, persistent workflows, secure storage, hosting and pending security/migration decisions remain unimplemented. Commit/push and local/remote hash equality will be verified and reported in chat.
