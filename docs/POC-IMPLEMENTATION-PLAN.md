# Cris Application 1 — repository audit and phased POC plan

Date: 18 October 2026. Status: planning complete; application implementation has not started.

Design clarification: this document mixes POC scope with proposed implementation details. Proposed rules are not approvals. See `HLD.md` for the concise design proposal and unresolved decisions. The finance correction below follows the user’s latest instruction.

## 1. Repository audit

Inspected the workspace root, hidden-file inventory, tracked files, Git status, history, remotes, and ancestor AGENTS.md locations.

- Workspace: `/Users/monishlingamt/Documents/ChatGPT/cris enginerring erp`.
- Only `.git/` existed when the audit started. No source, README, architecture documentation, dependency manifests, environment examples, SQL, Alembic migrations, CI, or deployment configuration existed.
- Git is initialized on `main`, with no commits, tracked files, configured remotes, or working-tree changes at audit time.
- No applicable AGENTS.md was found in the inspected workspace/ancestor locations.
- No database credentials or connection configuration were available. No database or storage service was contacted. Absence of configuration does not establish absence of an external database.
- This plan is the only repository addition. No application code was deleted or implemented, and no database was changed.

Consequence: this is a greenfield codebase locally. Before connecting to any supplied database, inventory its schema, Alembic history, data ownership, and backups. Do not assume it is empty.

## 2. Proposed architecture and boundaries

- `frontend/`: React + Vite + TypeScript SPA; route guards for usability, typed API client, server-state caching, forms with client validation, and accessible loading/error states.
- `backend/`: FastAPI, Pydantic request/response schemas, SQLAlchemy, PostgreSQL driver, Alembic, service layer for workflow transactions and shared authorization dependencies.
- PostgreSQL is authoritative for users, access policy, business records, workflow state, and file metadata. Use UUID keys, timezone-aware UTC timestamps, and explicit foreign keys.
- Private object storage holds drawings. The browser receives short-lived, scoped upload/download URLs only after API authorization. Database records never contain publicly accessible file URLs.
- Separate deployed frontend and API services with a same-origin `/api` proxy where supported; production cookies and routing must be validated in the deployment spike.
- POC is one organization, with organization-wide operational read access for the four roles. Multi-tenant ERP, accounting ledgers, invoicing, inventory, payroll, procurement, cost allocation and profit computation are outside scope.
- Proposed POC upload types: PDF, PNG and JPEG, maximum 20 MiB. CAD originals and their preview conversion require a later decision. These are proposed product limits, not hosting guarantees.
- Quantities use positive whole units for this POC. Fractional units require a deliberate schema/rule revision before implementation. Currency amounts use fixed-precision decimals, never floating point.

## 3. Workflow and invariants

Accountant creates a customer, PO with lines, and Work Order with deliverable lines. One PO may have multiple Work Orders; a Work Order belongs to exactly one PO. Each Work Order line references a PO line. Allocation across active Work Orders must not exceed that PO line's ordered quantity.

Work Order states: `DRAFT → AWAITING_DRAWING → AWAITING_APPROVAL → READY_FOR_PRODUCTION → IN_PRODUCTION → COMPLETED`; `CANCELLED` is an audited terminal exception available to Admin with a reason. Rejection returns the Work Order to `AWAITING_DRAWING` and preserves the rejected revision and decision. Require at least one line before submitting a draft.

Designer uploads immutable drawing revisions and explicitly submits one revision for approval. The POC uses one drawing revision package per Work Order. Admin approves or rejects the current submitted revision; rejection requires a reason. Superseded/stale revisions cannot be approved. The approved drawing and Work Order quantities are locked once production begins. Revisions after production starts are outside the POC; require a future change-control workflow rather than silently invalidating completed work.

Supervisor creates production tasks only against an approved Work Order. Tasks allocate quantities to Work Order lines and reference the approved drawing revision. In the POC, tasks represent disjoint batches of final deliverables, not multiple manufacturing operations on the same units. Total active task allocation per line cannot exceed that line's required quantity.

Completion is an append-only quantity entry with actor, timestamp and idempotency key. Do not permit completed quantity above a task's allocation. Corrections append a reversal linked to the original entry with a reason; no editing history or negative resulting totals. Supervisor can correct entries while the Work Order is open; Admin must explicitly reopen a completed Work Order before correction, with a reason. Audit all exceptions. Cancellation preserves history and excludes the Work Order from active totals.

Progress = `100 × sum(net completed final units) / sum(required Work Order units)`. Reject zero-total submissions. Derive progress from completion records; do not trust client percentages. Return numerator/denominator plus a rounded display percentage. If mixed units are introduced, replace this formula with an agreed weighted metric. `IN_PRODUCTION` begins with the first completion; `COMPLETED` requires every line's required quantity to be met, not merely every currently created task to be finished. Return partial-task coverage distinctly from production progress.

Use transactions and row locks on parent PO/Work Order lines and tasks for allocation and completion checks. Use a version column for optimistic concurrency on editable records and approval decisions. Return 409 on stale transitions; use unique constraints and idempotency keys to make retries safe.

## 4. Database model proposal

All mutable business tables include `created_at`, `updated_at`, creator/updater references and a version where concurrent edits matter. Archive master data; restrict deletion of referenced records.

- `users`: id, normalized unique email, password_hash, display_name, active, must_change_password, auth_version. No public registration.
- `roles`: id, unique name, description, system-role marker. Seed Admin, Accountant, Designer, Supervisor.
- `permissions`: id, unique immutable code, description, classification (`operational` or `finance`); finance viewing defaults to Admin and supports explicit Admin-managed user grants. Permission codes are code-owned; role assignments are configurable.
- `user_roles`, `role_permissions`: composite unique memberships, actor/timestamps for assignment changes. Multiple roles are additive for ordinary permissions.
- `user_permission_grants` (proposed): user_id, permission_id, granted_by, granted_at, revoked_by/at; explicit Admin-managed finance viewing grants, with no implied edit/approval rights.
- `sessions`: user_id, hashed random session token, expiry, last_seen, revoked_at, auth_version snapshot. No plaintext bearer secret at rest.
- `password_reset_tokens`: user_id, token_hash, expiry, used_at; single-use, short-lived and revoked after password reset. Initial users provisioned by a secured administrative command/invite process.
- `customers`: id, customer_code unique, legal/display name, contact details, archived_at. Keep personal information minimal.
- `purchase_orders`: id, customer_id, customer_po_number, po_date, currency, status, version; unique `(customer_id, customer_po_number)`.
- `purchase_order_lines`: po_id, line_number, description, unit, ordered_quantity, unit_price; unique `(po_id, line_number)`, positive quantities, nonnegative decimal prices. PO amounts are commercial data, distinct from profit.
- `work_orders`: id, unique wo_number, po_id, due_date, state, current_submitted_revision_id, approved_revision_id, version. Validate revision references belong to the same Work Order.
- `work_order_lines`: work_order_id, po_line_id, line_number, required_quantity; enforce PO ownership and allocation transactionally, positive quantity and unique line numbering.
- `drawing_revisions`: id, work_order_id, revision_number, file_object_id, status, submitted_by/at; unique `(work_order_id, revision_number)`. Immutable file association after submission.
- `file_objects`: id, unpredictable unique storage_key, original_filename, detected_mime, size_bytes, sha256, upload_state (`pending`, `quarantined`, `clean`, `rejected`), uploader_id, verified_at. Link only clean, verified objects to submitted drawings.
- `drawing_decisions`: revision_id, decision, reason, decided_by, decided_at; one final decision per revision. Decision and Work Order transition commit atomically.
- `production_tasks`: id, work_order_line_id, approved_revision_id, title, allocated_quantity, assigned_supervisor_id, status, version. Task state derived consistently from net completion; allocation edits cannot invalidate recorded completion.
- `production_entries`: task_id, positive quantity, entry_type (`completion`, `reversal`), reverses_entry_id, reason, recorded_by/at, idempotency_key; unique actor/key with stored request fingerprint. Prevent duplicate/full excess reversals and reject reused keys with different payloads.
- `audit_events`: actor_id, action, entity_type/id, request_id, timestamp, sanitized change details. Append-only for application identities; record authentication, RBAC, drawing decisions, production corrections, cancellation and reopen actions. Never log passwords, session tokens or signed URLs.

Indexes: all foreign keys, Work Order state/due date, PO customer/number, drawing Work Order/status, task line, production task/time and audit entity/time. Database CHECK constraints back positive amounts, enum states and required reasons where applicable. Cross-record invariants live in transaction services with concurrent integration tests.

No profit tables are needed now. Later finance records and response models must be separate from general Work Order serializers; do not add nullable profit fields to shared DTOs.

## 5. RBAC and security controls

Default role grants:

- Admin: all operational reads/actions, user/role administration, drawing approval/rejection, cancellation/reopen and audit viewing.
- Accountant: customer and PO creation/editing, draft Work Order creation/editing/submission, operational reads. Editing submitted quantities or PO allocations is restricted.
- Designer: operational Work Order reads, drawing upload/revision submission and decision history.
- Supervisor: operational Work Order and approved drawing reads, task management and quantity entries/corrections on open Work Orders.
- Commercial prices default to Admin and Accountant only. Designer and Supervisor receive production DTOs without prices. All four can view relevant operational status.

Permission families: `customers.read/write`, `po.read/write`, `commercial.read`, `wo.read/create/edit/submit/cancel/reopen`, `drawings.read/upload/submit/approve`, `production.read/manage/record/correct`, `users.manage`, `rbac.manage`, `audit.read`. Final endpoint-to-permission registry is a Phase 1 artifact.

**Corrected finance boundary:** profit and net profit viewing are Admin-only by default. Admin can explicitly grant another user `finance.profit.view` and/or `finance.net_profit.view` and revoke those grants. Non-Admin users cannot delegate permissions. Keep view, edit and approval permissions separate: a viewing grant confers neither editing nor approval. Finance editing and approval defaults/workflows remain undecided; no finance module is implemented in this POC. Enforce grants in backend authorization, response fields, aggregates, exports, files and dashboards, and audit grant/revocation actions. Refresh access after permission changes. Protect Admin role/membership management from self-escalation.

Additional controls:

- Argon2id passwords; secure reset/bootstrap without committed/default credentials; generic login errors, account/IP throttling in shared infrastructure, session rotation at login, idle and absolute expiry, logout revocation and immediate role-change/deactivation enforcement.
- HttpOnly Secure SameSite cookies, CSRF protection on cookie-authenticated mutations including login, exact CORS allowlist, HTTPS and trusted proxy/host configuration. Never put tokens in localStorage. Validate deployed proxy cookie behavior.
- Deny by default in FastAPI dependencies and service methods. Recheck object ownership/visibility on every ID-based operation and signed URL request. UI routes are convenience guards only.
- Prevent last active Admin removal/deactivation with transactional checks. No self-escalation through user/profile endpoints. Limit role administration to protected Admin membership.
- Explicit request allowlists and role-specific response schemas prevent mass assignment and financial field leaks. Parameterized SQLAlchemy operations, validated lengths/enums, pagination and bounded filters.
- Private buckets; short-lived URLs scoped to one unique object; MIME signature and size verification, quarantine and malware scanning before approval/download, attachment disposition and safe filenames. Never render active content inline. Expire abandoned uploads and reconcile orphaned objects asynchronously. A finalized revision cannot be overwritten using a reused upload URL: copy/version the validated object to an immutable final key.
- Runtime database identity has no schema-change privilege; dedicated migration identity. Separate environments, secret manager, encrypted network/storage, dependency scanning, security headers and sanitized logs. Financial secrets never enter Vite environment variables, which are public build output.

## 6. API contract proposal

Prefix `/api/v1`. JSON errors include stable code, message and request ID; validation 422, unauthenticated 401, forbidden 403, invisible/not-found object 404, state/concurrency conflict 409. List endpoints support bounded pagination/filtering. Document schemas in OpenAPI.

- Auth: `POST /auth/login`, `/auth/logout`, `/auth/password-reset/request`, `/auth/password-reset/confirm`, `/auth/change-password`; `GET /auth/me`, `/auth/csrf`. Reset requests always respond generically; production email delivery needs a configured provider.
- Administration: `GET/POST /users`; `PATCH /users/{id}`; `PUT /users/{id}/roles`; `GET/POST /roles`; `PATCH /roles/{id}`; `PUT /roles/{id}/permissions`; `GET /permissions`. All administration restricted to Admin; password hashes never serialized.
- Customers: `GET/POST /customers`, `GET/PATCH /customers/{id}`.
- POs: `GET/POST /purchase-orders`, `GET/PATCH /purchase-orders/{id}`; draft line mutations in the same aggregate transaction. Price-bearing responses require `commercial.read`; expose a separate production reference DTO where needed.
- Work Orders: `GET/POST /work-orders`, `GET/PATCH /work-orders/{id}`; `POST /work-orders/{id}/submit`, `/cancel`, `/reopen`; `GET /work-orders/{id}/progress` and `/history`. Updates carry expected version.
- Drawings: `POST /work-orders/{id}/drawing-uploads` creates a pending object and signed upload; `POST /drawing-uploads/{id}/finalize` verifies and schedules scanning; `GET /drawing-uploads/{id}` reports readiness; `POST /work-orders/{id}/drawings` creates a revision from a clean owned upload; `GET /work-orders/{id}/drawings`; `POST /drawings/{id}/submit`, `/approve`, `/reject`; `POST /drawings/{id}/download-url`. Recheck policy for every step.
- Production: `GET/POST /work-orders/{id}/tasks`; `PATCH /tasks/{id}`; `POST /tasks/{id}/completions` with `Idempotency-Key`; `GET /tasks/{id}/entries`; `POST /production-entries/{id}/reverse` with reason and idempotency key.
- Monitoring: `GET /dashboard/work-orders` for Admin summary counts/filtering, `/audit-events` for Admin with bounded filters; `/health/live` and `/health/ready` with minimal public output. No profit endpoint in the POC.

## 7. Frontend pages

- Login, forgot/reset password, mandatory password change, access denied and session-expired handling.
- Role-aware navigation and shared Work Order list/detail: state, lines, calculated progress, revision timeline, production entries, history and authorized actions.
- Accountant: customer list/form, PO list/create/detail and Work Order draft editor/submit.
- Designer: assigned-action queue based on Work Order status, revision upload with quarantine/scan progress, submission and rejection feedback.
- Admin: Work Order dashboard with state/customer/due filters, approval queue and drawing review, users/role-permission editor and audit log. Finance viewing grants are explicitly managed by Admin; editing and approval remain separate.
- Supervisor: approved Work Order queue, task allocation editor, completed-quantity form, correction history and progress view.
- All forms prevent duplicate clicks but rely on server idempotency; handle stale version conflicts with reload/review. Provide empty, forbidden, validation and network retry states. No financial data included in unauthorized client payloads or caches.

## 8. Phased delivery and exit gates

### Phase 0 — audit and design baseline (this deliverable)

Complete repository audit, proposed schema/workflow, endpoints, permissions, tests and deployment/migration plan. No application implementation during this phase. Remaining assumptions are listed below for confirmation before dependent implementation.

### Phase 1 — foundation and deployment compatibility spike

Create frontend/backend structure, dependency locks, formatting/type checks, configuration validation, local PostgreSQL/private-storage setup, CI and API conventions. Produce ERD, exact permission registry and initial Alembic migration proposal. Inventory any supplied database before applying anything. Spike FastAPI hosting, database pooling, cookie/CSRF routing, signed object transfers and scanner execution.

Exit: minimal frontend/API deployment works in isolated staging; database and storage connectivity, request limits and connection budgets are demonstrated. Choose backend host with recorded results. No business workflow yet.

### Phase 2 — identity and enforceable access

Implement secure user provisioning, login/reset/session lifecycle, four default roles, configurable ordinary grants, protected Admin administration and explicit finance viewing grants, admin UI and audit trail.

Exit: permission matrix, session revocation, privilege escalation and finance isolation tests pass on PostgreSQL. A non-Admin cannot access Admin actions through direct API requests or altered frontend state.

### Phase 3 — customer PO and Work Orders

Implement customer/PO forms, draft Work Orders, allocation constraints, submission and operational lists/details. Apply reviewed additive migrations.

Exit: Accountant can persist and reload customer → PO → Work Order; duplicate identifiers, excess allocation and concurrent edits are rejected safely.

### Phase 4 — private drawings and approval

Implement signed upload/finalization, quarantine scanning, immutable revisions, private downloads, Designer queue and Admin decisions.

Exit: rejected revision can be replaced and resubmitted; only current clean revision can be approved; stale approvals and unauthorized storage access fail; history remains intact.

### Phase 5 — production and monitoring

Implement tasks, quantity ledger/reversals, transactional progress and completion transitions, Supervisor screens and Admin dashboard.

Exit: the four-role end-to-end scenario completes with correct progress after restart. Duplicate and concurrent quantity submissions cannot inflate totals. No production before approval.

### Phase 6 — hardening, UAT and release readiness

Run full acceptance/security/concurrency suites, staging load checks, backup/restore exercise, migration rehearsal, monitoring/alert setup and user walkthrough. Document operations, recovery and known limitations.

Exit: agreed UAT scenarios pass; deployment is reproducible; database restore and object recovery are demonstrated; no unresolved critical/high security defects. Release only against the selected environment and approved migration runbook.

## 9. Automated test strategy

- Backend pytest unit tests: permission evaluation, finance defaults and explicit viewing grants, transition rules, quantity/progress math, corrections, input validation and response redaction.
- Integration tests against real ephemeral PostgreSQL, not SQLite: constraints, transactions/locking, PO/task allocation races, concurrent approval, duplicate idempotency keys, reversals and immediate access changes. Assert failed operations leave no partial writes.
- Endpoint authorization matrix: every protected route × all four roles × anonymous/disabled user; custom roles, combined roles, forged payload fields and unauthorized object IDs. As finance modules are added, verify ungranted users receive no profit/net-profit data; explicitly granted users can view only the granted metric, cannot edit/approve/delegate, and lose access after revocation.
- Storage tests: unauthorized signing/download, wrong MIME/size, pending/infected objects, URL expiry, overwritten upload detection, cross-Work Order linking and cleanup after failed transactions. Use provider sandbox contract tests in staging as well as mocks.
- Frontend Vitest/Testing Library: forms, visible actions, state/conflict handling and server-derived progress. Playwright exercises four isolated users: create PO/WO → upload → reject → revise → approve → task → partial/full completion → Admin dashboard. Include logout, stale session and denied direct URL/API access.
- Alembic tests: upgrade empty database to head, upgrade representative prior schema/data, metadata drift detection, preservation checks and documented recovery rehearsal. Never auto-downgrade production data merely because app deployment fails.
- CI gates: dependency lock install, lint/type checks, backend and frontend tests, production frontend build, migration checks, secret/dependency scans. Staging smoke tests cover cookies/CSRF/CORS, PostgreSQL persistence, private uploads and readiness.

## 10. Migration and data preservation plan

1. Obtain the intended database identity and read-only schema/history inventory. Record whether it is new, shared or already contains business data. Identify owners and existing storage objects.
2. For an empty database, review initial Alembic create-only migration and least-privilege role setup. For an existing schema, design mapping/backfill and a baseline against actual objects; never use `alembic stamp` to conceal schema mismatch.
3. Capture a restorable database backup and object-storage inventory/version policy; verify restoration in an isolated environment. Rehearse migration against a sanitized clone.
4. Prefer expand → backfill → validate → contract across releases. No drops/renames/destructive type changes in the initial POC release. Add constraints after validation when existing rows need repair.
5. Run migrations once in a controlled release job with a dedicated identity, advisory locking, timeout and version checks. Do not execute migrations or `create_all()` on API startup.
6. Deploy compatible API then frontend, smoke-test and monitor. Roll back application builds only when schema-compatible; otherwise forward-fix or execute the rehearsed restore procedure with an explicit write-stop and data-loss assessment.

## 11. Deployment requirements and host decision

Frontend target is Vercel: Vite production output `dist`, SPA deep-link rewrite, environment-specific API base URL and HTTPS/custom domain. Keep API proxy routes ahead of SPA fallback.

Vercel officially supports FastAPI as a Python function. That establishes feasibility, not suitability for this workflow. Evaluate it in Phase 1 against a containerized ASGI service option. Record observed cold/warm latency, database connection counts, timeouts, request limits, cookie behavior, regional placement and operational cost. Do not select a provider purely from framework support.

- Use private managed PostgreSQL with TLS and provider-supported pooling. Budget connections across concurrent instances; use direct migration connections separately. Validate SQLAlchemy pool/driver behavior with the selected pooler; avoid assuming Node-specific Vercel pool helpers work in Python.
- Vercel function storage is not durable application storage. Drawings go directly to private object storage; function request/body and duration limits must be checked for the chosen plan at implementation time.
- Scanning, orphan cleanup and retryable jobs require a durable queue/worker or supported external service. Do not depend on in-process background tasks surviving a serverless response. If these cannot be supported reliably, host FastAPI and a worker on a container platform while keeping the SPA on Vercel.
- Isolate development, preview, staging and production databases/buckets/secrets. Preview builds never point to production. Configure exact allowed origins, production cookie domain and trusted proxy handling.
- Secrets: database runtime/migration credentials, session signing/encryption material if used, storage credentials, mail/scanner configuration and monitoring tokens. Only public configuration uses `VITE_*`.
- Structured request logs, request IDs, error reporting and alerts for API errors, denied access spikes, database saturation, failed scans/jobs and migration failures. Define retention, backups, restore objectives and storage lifecycle before release; proposed POC targets are daily backups, RPO ≤24 hours and RTO ≤4 hours, subject to verified provider support.
- Baseline staging load acceptance proposal: 20 simultaneous users, common read/write API p95 under 1 second excluding file transfer/scanning, no lost/duplicated quantities and no pool exhaustion. Revise with expected usage before implementation.

Hosting references checked on 18 October 2026:

- [FastAPI on Vercel](https://vercel.com/docs/frameworks/backend/fastapi)
- [Python runtime](https://vercel.com/docs/functions/runtimes/python)
- [Function limitations](https://vercel.com/docs/functions/limitations)
- [Runtime filesystem constraints](https://vercel.com/docs/functions/runtimes)
- [PostgreSQL integrations](https://vercel.com/docs/postgres)

## 12. Decisions to validate before dependent implementation

Proposed defaults: one organization; whole-unit final-deliverable batches; one drawing package per Work Order; PDF/PNG/JPEG up to 20 MiB; no drawing/quantity revision after production starts; shared operational visibility; prices restricted to Admin/Accountant; profit/net profit viewing defaults to Admin, with explicit Admin-managed user viewing grants permitted.

Confirm actual drawing formats, quantity units and whether production tasks instead represent sequential operations before implementing those models. Select database/storage/scanner/mail providers, backend region/host, retention and recovery targets in Phase 1. Identify any existing external data before migration design is finalized. These decisions do not justify modifying an unknown database.

POC acceptance: each role completes its authorized step; all records survive service restart; uploads remain private; approval gates production; progress is accurate under retries and concurrency; Admin can monitor all Work Orders; non-Admin users cannot grant themselves Admin/finance access. Full ERP development begins only after this POC is accepted.
