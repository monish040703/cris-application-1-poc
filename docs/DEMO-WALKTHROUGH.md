# CRIS ERP - frontend presentation

Updated 2 November 2026 to the user's premium, simple frontend brief. This extends the existing application. All employees/records are fictional; changes and selected files live only in memory and reset on refresh. The account switcher and feature controls are not authentication or secure backend RBAC. No backend, API, database, migration or deployment changes. No camera/microphone access.

## Run and switch accounts

Open `cris erp new 1.code-workspace` in VS Code. From repository root:

```sh
cd frontend
npm ci
npm run dev
```

Open the Local URL printed by Vite (default `http://127.0.0.1:5173/`). Use `npm run dev -- --port 5175` if the default port is occupied. No backend or database is required.

Use **Demo account - switch employee** at the top of each page. Monish is **MD 1 / Admin** and Meera is **MD 2 / Admin**; both share the same role and defaults. Other sample accounts cover Accountant, Designer, Supervisor, two individual Machine Operators, Fabricator/Fitter and Quality Control. There is no client role/portal. Shop-floor dashboards put assigned task cards first; Open task shows approved drawings, shared labour records, Forward and Report Issue in one workspace.

The original four-role presentation is preserved at `?legacy=1`, including its original quantity demonstration and optional Foundation check. It does not define the new workflow's completion rules.

## Full walkthrough

1. **Accountant / Priya:** Create Work Order. Keep or override the suggested number; Use next suggestion regenerates it. Enter PO or DC (at least one required; both allowed). Select/add project, choose/customize Fabrication/Profile Cutting/Laser Cutting, enter positive quantity and a unit (pieces/kg/custom), dates and Regular/Urgent priority. Inline errors keep values; the final confirmation can be cancelled without losing the form.
2. The new order stays with the Accountant. **Forward** opens Work Order, role, specific employee and optional note. Choose Designer or either MD; it never goes automatically to both. Their inbox updates immediately.
3. **Designer:** Open task, select/drop PDF, PNG, JPG/JPEG, DWG, DXF, STEP, STP or STF; or paste an image into the upload surface. Save revisions stages a session-only draft; close/reopen to see it. The browser previews real selected PDFs/images; unsupported CAD has a download link and explanation. Seed records contain metadata only and do not pretend source files exist. Select the MD reviewer and forward the drawing for approval.
4. **MD 1 or MD 2:** Review the current revision. Request changes needs a short note and confirmation. Designer revises/resubmits; earlier files/notes remain. Approve, confirm, then use Forward to select the Supervisor. Production destinations remain unavailable before drawing approval. MD may also prepare/upload/paste a drawing directly when work is assigned to MD, submit it for review and approve; no extra approval stage or CAD editor is implied.
5. **Supervisor:** Open approved work. Record a named labour person, work date and hours if needed; assign an individual Operator and confirm. External labour names do not become ERP accounts.
6. **Assigned Machine Operator:** Open task to see the approved drawing and the same Supervisor-entered labour records. Do not enter them again. Exact person/date/hour duplicates are rejected with a clear explanation; distinct entries remain possible. Record new daily work if needed. Forward to Fabricator/Fitter **or directly to Accountant**. Arjun and Kiran have separate queues.
7. **Fabricator:** Forward to Quality Control or directly to Accountant. **Quality Control:** forward to Accountant. No invented inspections, mandatory rework, scrap or extra approval stage.
8. **Any permitted employee:** Report Issue records the Work Order, description, reporting employee and time. The issue appears in that order's history and the MD's Reported issues screen. No escalation/resolution policy is invented.
9. **Accountant / Billing / DC:** Production-received work appears in Awaiting invoice. Update handling/billing details if needed. Each relevant order has **Invoice Completed**. Checking it opens a confirmation; confirming moves it to Completed Work Orders. A DC does not imply invoice completion. Marking billed alone does not complete the Work Order. This records status, not real invoice generation or physical dispatch.
10. **MD / Employees & permissions:** Add a fictional employee, assign/change their role, activate/deactivate and confirm changes. New active accounts appear in the switcher and eligible recipient lists. Under Individual employee permissions, choose one employee and allow/restrict features such as CSV/Excel exports or viewing all Work Orders; changes apply immediately. Advanced role defaults are collapsed until needed. MD-only approval/account management cannot be delegated to a non-MD through those controls. No profit/net-profit values or computations are exposed; existing finance access requirements remain unchanged.
11. **MD / tracking:** Work Orders show stage/status, assignees, dates and priority; details show workflow milestones, issue/history and time spent at prior stages. Separate active task assignments are listed separately when present. Milestones are workflow evidence, not an invented quantity-progress formula. CSV/XLSX export uses the currently filtered visible rows and includes project type, quantity/unit, status, assignments and invoice state. CSV formula text is neutralized; XLSX stores text as strings.

Reset demo -> Restore demo data restores nine fictional employees and eight sample Work Orders. Refresh also resets changes. No production, customer or personal files are required for the walkthrough.

## Important source files

- `src/ErpEntry.tsx`: selects the current or preserved legacy presentation.
- `src/erp/App.tsx`: existing shell, account switcher, task-first dashboards, shared confirmations, filters and activity.
- `src/erp/model.ts`: mock state/reducer, permission/ownership checks, routing, shared hours, issue/employee records, invoice completion and repeat-request protection.
- `src/erp/OrderWorkspace.tsx`: grouped creation form, drawing previews/revisions, shared hours, assignments and history.
- `src/erp/ForwardOrder.tsx`: permitted routes and individual recipients from shared model rules.
- `src/erp/BillingBoard.tsx`, `Employees.tsx`, `Issues.tsx`: narrowly scoped screens using the existing dialogs, icons and reducer.
- `src/erp/ui.tsx`, `erp.css`: reusable dialogs/confirmation/progress, larger touch targets and responsive navy/soft-blue styling.
- `src/erp/export.ts`: valid CSV/XLSX downloads without a new runtime dependency.
- `tests/workflow.test.mjs`: workflow, permission, invoice, duplicate, assignment and export regression checks.

Run `npm test`, `npm run lint`, `npm run typecheck`, `npm run build` from `frontend/`. Actual verification and Git evidence belong in [CHANGE_AUDIT.md](CHANGE_AUDIT.md). Scope/contracts are in [LLD-FRONTEND-WORKFLOW.md](LLD-FRONTEND-WORKFLOW.md).
