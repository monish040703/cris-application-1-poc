# Seven-role frontend workflow demo

User authorized the complete frontend and GitHub update on 31 October 2026. This expands the presentation exception; backend, authentication, real RBAC, database, migration and deployment implementation remain unapproved.

## Contracts and boundaries

React/Vite/TypeScript, using the existing dependency versions. A new `src/erp/` presentation runs by default; the previous demo remains accessible with `?legacy=1`. `cris erp new 1.code-workspace` names the existing authorized checkout in VS Code, without moving it or changing its Git remote.

Mock employees have individual IDs and assignments. The employee switcher is not login. Session-only state includes projects, Work Orders, immutable drawing revision snapshots, MD review notes, assignments, forwarding events, named-person daily hours and Accounts status. Selected/pasted files remain in browser memory; image previews use revocable object URLs. Nothing uploads, persists or contacts the backend. Refresh/reset restores fictional examples. No production data, credentials, SQL or schema changes.

## Confirmed actions

Accounts creates independent optional PO/DC references, selects/adds projects, sets dates and Regular/Urgent priority. Work Order numbering is manually editable with a next-number suggestion and case-insensitive duplicate protection. Designer selects existing formats PDF/PNG/JPG/JPEG/DWG/DXF/STEP/STP/STF or pastes an image, submits and resubmits after change requests. MD approves or requests changes with a note. Approval releases to Supervisor; Supervisor assigns an individual Operator. Supervisor/Operator record a person/date/positive hours against a Work Order. Operator forwards to Fabricator; Fabricator chooses QC or direct Accounts; QC forwards to Accounts. Accounts records billing and DC invoice status independently; DC never implies invoice completion. MD views operations, changes mock role capabilities/information visibility and exports CSV or valid XLSX. No QC inspection fields, extra approvals, quantity-derived completion or finance modules.

## Presentation decisions, not business approvals

Use one fictional default Designer/Supervisor for initial routing. Explicitly choose individual recipients at later handoffs; this demonstrates individual queues without finalizing real assignment cardinality. Current-stage ownership is an illustrative single-owner presentation. Labour entries are individual person/date/hour records; preserve separately entered records rather than silently deduplicate Supervisor/Operator entries. Multiple drawing attachments are a presentation capability; final file-count and upload limits remain pending. MD is a display persona; protected Admin mapping remains unresolved. Billing and DC flags can coexist, with unknown/not-recorded states. No inferred final completion.

## Permissions and invariants

Mock role capability sets gate pages/actions in the reducer as well as presentation controls; deny ungranted actions, stale approval and incorrect-stage forwarding. Operator and other non-management employees act on their own assigned work. MD's operational overview spans employees. Changing the switcher never changes assignment ownership. Mock settings cannot remove MD's own access-management capability. Real backend access enforcement remains a separate approved phase; browser state is editable and is never a security boundary. Preserve existing finance default/grant design without exposing any finance values here.

## Verification and migration impact

No migration impact. Test pure state transitions for drawing approval gates, revision preservation, actor/assignment isolation, both Fabricator routes, positive daily hours, optional PO/DC and independent invoice state. Test CSV formula neutralization and XLSX package generation. Run ESLint, TypeScript, production build and browser checks for desktop/mobile, files, workflow and export. Record only actual results in CHANGE_AUDIT.md before commit/push.

## Existing frontend reference (31 October 2026)

The user explicitly identified `monish040703/cris-new-erp` as a read-only frontend reference. Inspected its named Designer, ForwardOrderModal, NewWorkOrderModal and operational view source files; reference main was `5912eb2542bf3800600d9cb5c0820241bfa36169`. No credentials or live business data were read, no reference repository was modified, and no remote was replaced. Temporary source snippets are in ignored `.local/frontend-reference/` only.

Adapted: explicit Forward Work Order controls, Work Order/role/individual-recipient selectors, optional handoff remarks preserved in history, CAD format badges, STEP/STP/STF alongside prior formats, drag/drop and clipboard-image intake, session-only Save revisions, and real selected-file download links. Draft saving does not submit or approve a drawing. Draft removal affects only unsubmitted selections; submitted history stays intact. Formats keep their original names (including STF) instead of relabeling unknown files as STEP.

Conflicts kept out: arbitrary Designer-to-Supervisor forwarding bypasses confirmed MD review; Operator-to-QC bypasses the confirmed Fabricator stage; distinct MD1/MD2 responsibilities are unconfirmed. The reference also includes QC rework/scrap fields, generated invoices/gate passes, timers/acknowledgment workflows, quantity/unit/classification data and unverifiable encrypted-vault/compliance claims. These are not approved by the confirmed workflow and are not copied. No 150 MB production upload/security policy is inferred from reference UI text.

## 2 November 2026 - approved frontend usability revision

The user's pasted brief authorizes extending this same existing frontend, not replacing the project. Frontend-only mock state; no backend/API/authentication/database/migration/deployment work. Existing legacy view, drawing formats, drafts, downloads and exports stay available.

New explicit decisions supersede earlier demo assumptions: require PO or DC (both valid); collect project type, positive required quantity and unit including custom entries; create work in the Accountant's inbox until an explicitly selected MD/Designer recipient receives it. Both MD personas share the Admin role and capabilities. MD may prepare drawings and forward approved work; Operator may forward to Fabricator or directly to Accounts. Only invoice completion makes a Work Order fully completed.

Extend model/state with demo employee management, per-employee capability overrides, issues, explicit billing readiness, stage duration and request deduplication. Preserve separate active assignment records when present; displays must list active task assignees rather than claim a single exclusive owner. Inboxes and transitions use those assignments. Shared labour entries are visible to Supervisor/Operator; identical person/date/hour entries are rejected as duplicates instead of requiring another entry. Forward destinations and active recipient options come from one shared evaluator and always retain the approved-drawing production gate.

UI changes: larger contrast/touch controls; obvious next action and assignment cards; one-workspace drawing/hours/forward actions for shop-floor staff; universal Forward and Report Issue; short confirmation dialogs; inline creation errors; pending/completed billing lists with Invoice Completed checkbox; PDF/image preview and download-only unsupported CAD; MD-created demo employees, role changes, individual export/feature grants, and issues/history. No client role, escalation rules, CAD editor or invented inspections. Any progress display describes workflow milestones, not an inferred quantity-completion formula.

Significant files reviewed before implementation: existing `model.ts`, `App.tsx`, `OrderWorkspace.tsx`, `ForwardOrder.tsx`, `ui.tsx`, `export.ts`, `erp.css` and tests. Add narrowly scoped employee/issues components, reusing dialogs/icons and existing reducer. Verify new decisions, regression workflows, duplicate submissions, approval gate, shared hours, individual grants, invoice completion, active assignments, exports and desktop/mobile accessibility. Developer verification and commit/push evidence remain in CHANGE_AUDIT.md.

## 18 November 2026 — Reforward and Billing/DC extension

User explicitly authorizes only these changes to the existing frontend. Add independent MD-managed demo `reforward` capability using the existing role/employee overrides; all initial operational roles receive it, subject to MD restriction. An active assigned employee can choose any permitted role/other active employee, including an earlier department; recipients already assigned and completed orders are excluded. Production destinations always require the current MD-approved drawing. Preserve regular Forward paths and separate active assignments. Reforward ends only the sender's assignment, records actor/recipient/time/note/elapsed time distinctly, updates current owner/stage and inboxes. Leaving Billing clears current billing readiness; returning Accounts enables billing only after an approved production assignment. This is browser demonstration logic, not backend RBAC/audit.

Extend Billing with optional DC date and Bill Number; keep the single WorkOrder.dc reference. DC date is displayed only when that reference exists; no new mandatory date/bill-number gate is imposed on invoice completion. Preserve regular billing fields for no-DC orders and the existing Invoice Completed final action/confirmation. Dashboard and workspace share reducer records; MD reads the same saved data. Date validation, allowed recipients, independent Reforward permission, backward/same-role handoff, parallel assignments, duration/history, billing synchronization and existing workflows need tests. No backend, persistence, database, migration or deployment changes.
