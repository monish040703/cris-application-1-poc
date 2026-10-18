# Cris Application 1 — repository guidance

Applies throughout this repository. Repository setup and documentation commit/push authorized by the user on 18 October 2026; business proposals remain subject to review.

- Read `docs/HLD.md` and `docs/POC-IMPLEMENTATION-PLAN.md` before work. Follow explicit user decisions over earlier proposals; never treat an unresolved proposal as approved.
- Current authorization: implement only the approved Foundation LLD (19 October 2026). Do not implement business modules, create business tables, run migrations, use production data or deploy. Database connections require an explicitly configured isolated development/test target.
- Phase 1B authorization: provision/use only this project's isolated `.local/postgres` PostgreSQL 17 cluster at `127.0.0.1:55432`, with dedicated development/test databases and restricted users. Preserve `/opt/homebrew/var/postgresql@17` completely. Keep `.local/` and credentials untracked; no authentication/RBAC implementation or migrations. See `docs/LOCAL-POSTGRES.md` for lifecycle commands.
- Presentation exception (19 October 2026): user explicitly authorized an urgent frontend-only four-role demo using in-memory mock workflow data. Role switching is presentation UI, not authentication/RBAC. No backend/database/schema/migration/deployment changes; Phase 2 implementation remains unapproved. See `docs/DEMO-WALKTHROUGH.md`.
- Keep the POC within its agreed scope and stack: React/Vite/TypeScript, FastAPI, PostgreSQL, SQLAlchemy, Alembic and private file storage.
- Enforce configurable RBAC in the backend. Frontend hiding is not authorization.
- Profit and net profit viewing default to Admin. Admin may explicitly grant another user viewing access. View, edit and approval permissions are separate; viewing never implies either other action or delegation.
- Do not add finance computation/modules merely to reserve future permissions.
- Preserve existing code and data. Before database changes, inventory the actual schema and prepare an Alembic migration, data preservation and recovery plan. Never run schema creation on application startup.
- Keep files private and secrets out of source, client builds and logs. Audit access changes and significant workflow actions without logging sensitive payloads.
- Before each module, prepare a short LLD covering contracts, permissions, invariants, migration impact and tests. Resolve only the decisions that block that module.
- Follow `docs/CHANGE_AUDIT.md` for each meaningful change. Record actual verification and approval status; do not claim tests or approvals that did not occur.
- Keep documentation concise. Update the owning document rather than duplicating specifications across files.
- At the end of every development session/day with meaningful completed changes, run relevant checks, update the development audit, commit and push. Do not create empty commits or commit unfinished/unverified changes as completed. Explain changed files, important functions, checks and Git commands in plain language.
- Use only `monish040703/cris-application-1-poc` for this project. Preserve `cris-application-1`; never overwrite remotes, force-push or modify that repository.
- Inspect Git status and review staged files for secrets before committing. Verify pushes by comparing local HEAD with remote main; verify repository privacy after setup. Never claim success without evidence.
- Stop and ask the user before conflicts requiring resolution, destructive operations or major changes. Routine authorized checks, commits and pushes need no repeated approval.
