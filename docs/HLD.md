# Cris Application 1 — High-Level Design

Status: proposed for approval · 18 October 2026. Source: [POC plan](POC-IMPLEMENTATION-PLAN.md), with the user's corrected finance rule. This HLD does not approve unresolved business rules.

## Architecture

React + Vite + TypeScript renders role-aware pages and calls FastAPI. FastAPI owns authorization, validation, workflow transitions and progress calculation. SQLAlchemy persists business records and access policy in PostgreSQL; Alembic manages reviewed schema changes. Private object storage holds drawing files; PostgreSQL holds their metadata and Work Order links. Authorized, short-lived URLs support file transfer.

Browser → FastAPI → PostgreSQL. Browser ↔ private storage through API-authorized transfer URLs. The browser never receives database or storage credentials.

## Roles and configurable RBAC

Initial responsibilities: Accountant creates customer POs and Work Orders; Designer uploads linked drawings; Admin approves/rejects drawings and monitors all Work Orders; Supervisor creates production tasks and records completed quantities.

Roles and permission assignments are configurable through backend-controlled administration. Permissions separate viewing, editing and approval; default role responsibilities do not authorize unrelated actions. Exact endpoint grants and record visibility are defined in the module LLDs.

Profit and net profit viewing are Admin-only by default. Admin may explicitly grant another user viewing permission for either metric and revoke it. Such a grant gives no edit, approval or delegation rights. Finance modules/calculations remain future scope; their edit/approval rules are unresolved.

## Work Order lifecycle

Accountant creates PO/Work Order → Designer uploads drawing → Admin reviews → approved work proceeds to Supervisor tasks and quantity recording → system calculates progress → Admin monitors status.

The plan proposes `DRAFT → AWAITING_DRAWING → AWAITING_APPROVAL → READY_FOR_PRODUCTION → IN_PRODUCTION → COMPLETED`. Rejection leads back to drawing revision/review. These state names, precise transition triggers, corrections, cancellation and reopening need confirmation. Drawing approval gates production in the proposed workflow.

Progress is calculated by the backend from persisted production quantities. The plan's completed/required quantity formula depends on confirming units and whether tasks represent batches or sequential operations; it is not yet a finalized business rule.

## Modules and responsibilities

- Identity/RBAC: secure login/session lifecycle, users, roles, permissions and explicit user finance viewing grants.
- Customer PO/Work Orders: PO capture, linked Work Orders, details and validated workflow transitions.
- Drawings/approval: private file handling, Work Order links, revision history and Admin decisions.
- Production/progress: tasks, quantity records, concurrency-safe updates and calculated progress.
- Monitoring/audit: Admin Work Order overview and traceable security/workflow history.
- Platform: configuration, persistence/migrations, storage integration, tests and deployment packaging.

## Entity relationship overview

Proposed logical relationships; cardinalities and constraints are finalized in each module's LLD:

- Users ↔ roles ↔ permissions through membership/assignment records; users → sessions. Explicit user permission grants record Admin-issued finance viewing access.
- Customer → POs → PO lines; PO → Work Orders → Work Order lines linked to PO lines.
- Work Order → drawing revisions → private file metadata; drawing revision → approval/rejection decision and deciding user.
- Work Order line → production tasks → quantity entries; tasks reference the approved drawing revision.
- Users → audit events; events reference affected records and actions.

The plan proposes one PO per Work Order and multiple Work Orders per PO. Validate this before schema implementation. No profit database model is introduced here.

## Security and audit boundaries

FastAPI denies unauthorized operations and checks record access, response fields and file URL issuance. Separate permission checks protect view/edit/approval and Admin-managed grants. Do not send unauthorized financial data to the client, including exports and aggregates.

The plan calls for password hashing, revocable sessions, HTTPS, secure cookies/CSRF protection, restricted CORS, validated uploads, private storage and least-privilege database access. Keep credentials out of frontend builds and logs; confirm hosting-specific session and upload behavior before implementation.

Application audit events capture actor, time, action, target and request ID for authentication, role/permission changes, finance grants/revocations, drawing decisions and production corrections. Preserve history; omit tokens, passwords, signed URLs and sensitive financial payloads. Retention and audit visibility require confirmation. `CHANGE_AUDIT.md` tracks development changes separately from runtime audit events.

## Deployment options

Frontend target: Vercel, serving the Vite build with SPA routing. Backend options from the plan: FastAPI on Vercel Python Functions, or a separate containerized ASGI service while retaining the frontend on Vercel. Neither backend option is selected.

Before selection, evaluate PostgreSQL pooling, regional placement, function/request limits, cookies/CORS or same-origin proxying, private transfers and durable scanning/cleanup workers. Database, storage and worker providers, secrets, preview/staging isolation, backups and recovery targets remain undecided. Revalidate current provider capabilities during the compatibility spike; this document authorizes no deployment.

## Module-by-module LLD strategy

Use one short `docs/lld/<module>.md` per module when that module is ready. Cover purpose, entities/constraints, API inputs/outputs/errors, permission checks, UI actions, transactions/concurrency, audit events, migration/recovery impact and acceptance tests. Reference shared conventions rather than repeat them.

Order: platform/hosting design → identity/RBAC → PO/Work Orders → drawings/approval → production/progress → monitoring and integration hardening. Do not implement a module with unresolved business rules that affect its contracts. Verify backend authorization, real-PostgreSQL invariants and migrations, frontend behavior, and the four-role end-to-end flow as described in the POC plan.

## Unresolved decisions

- Workflow: exact state triggers, rejection/resubmission, cancellation, reopening and corrections; post-production drawing/quantity changes.
- Data: PO/Work Order cardinality and allocation, quantity units, batch versus sequential tasks, progress formula and completion criteria.
- Drawings: allowed formats/sizes, one or multiple files per revision, scanning and retention.
- Access: organization/record visibility, commercial price visibility, provisioning/reset delivery, finance grant duration/scope and future edit/approval defaults.
- Hosting/operations: backend/provider choices, session routing, workers, region, connection budget, performance targets and backup/recovery/retention requirements.
- Existing external data: inventory any actual database/storage before planning migrations against it. Local repository audit found no application or database configuration.

Next gate: user review of this HLD and repository guidance. Resolve blocking decisions in the relevant LLD before dependent implementation; documentation approval alone is not database or deployment authorization.
