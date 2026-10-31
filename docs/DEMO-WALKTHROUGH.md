# CRIS ERP - frontend presentation

Seven-role frontend authorized 31 October 2026; expands the original four-role presentation. All example employees, projects and Work Orders are fictional. Records and selected files live only in browser memory; refresh/reset restores samples. No real login, backend RBAC, file upload service, persistent data, database or deployment. No camera/microphone access. See [frontend LLD](LLD-FRONTEND-WORKFLOW.md) for contracts, reference-source conflicts and outstanding business decisions.

## Open and run

Open `cris erp new 1.code-workspace` in VS Code. From repository root:

```sh
cd frontend
npm ci
npm run dev
```

Open **http://127.0.0.1:5173/**. No backend or database is required. Use **Explore employee workspace** to switch employees. The legacy four-role presentation remains at `?legacy=1`, with its original quantity workflow and optional Foundation check. It does not define the new workflow's completion rules.

## Full walkthrough

1. **Accounts / Priya:** choose Create Work Order. The next number is a suggestion; replace it with a manual number if needed. Duplicate numbers show an error without closing the form. Select or add a project; enter PO, DC, both or leave references unspecified pending the final business rule; set start/due dates and Regular/Urgent priority. The demo routes new work to Nisha (Designer).
2. **Designer / Nisha:** open the Work Order, then Drawings. Select or drop PDF, PNG, JPG/JPEG, DWG, DXF, STEP, STP or STF files, or focus the upload surface and paste a clipboard image. Save revisions stages a draft only in this browser session; close/reopen to see it. Remove unsubmitted attachments as needed. Forward drawing & Work Order to MD submits the next revision. Sample records have metadata only; their labels do not pretend actual files exist. Selected files have real session-only download links/image previews.
3. **MD / Monish:** open Drawings and review the submitted revision. Request changes requires a short note. Designer revises/resubmits, preserving the earlier file and decision. Approve releases to Supervisor, not directly to an Operator.
4. **Supervisor / Suresh:** open approved work and assign Arjun or Kiran individually. Labour hours can also be recorded against a named person/date/Work Order. External labour names are not ERP user accounts.
5. **Assigned Operator:** only that Operator receives the new assignment. On Labour hours, enter a labour person's name, work date and positive hours. Forward through the Work Order panel or use the visible Forward Work Order button: select the order, allowed role, receiving employee and optional remarks. Operator forwards only to Fabricator.
6. **Fabricator / Ravi:** forward to QC / Divya or directly to Accounts / Priya. The forwarding modal allows only those confirmed destinations. Both retain individual responsibility, timestamp and remarks.
7. **QC / Divya:** receive from Fabricator and forward to Accounts. No inspection measurements, pass/fail, rework/scrap or additional approval stage is implied.
8. **Accounts / Priya:** work received from Fabricator/QC appears at the Accounts stage. Set Billing/DC handling independently, record whether billed and set DC invoice Not recorded/Pending/Completed. A DC reference does not auto-complete an invoice. No invoice generation or automatic Work Order completion is added.
9. **MD:** view the team's activity, assignment/forwarding history and labour register. Team & access changes mock role capabilities; those are not a security boundary. Work orders supports search/stage/priority filters and real CSV/XLSX downloads of the currently filtered visible records. CSV neutralizes formula cells; XLSX stores text as inline strings.

Arjun and Kiran demonstrate separate Operator queues. The default Designer/Supervisor routing and single current owner are presentation choices, not approved production assignment policies. Duplicate Supervisor/Operator hour handling, real file limits/counts, MD/Admin mapping and production access policies still require review. No profit/net-profit values are present.

Reset demo -> Restore demo data clears only this browser session; Keep my changes cancels. Reload also restores the eight fictional initial orders.

## Important files and checks

- `src/ErpEntry.tsx`: selects new default or preserved legacy demo.
- `src/erp/App.tsx`: application shell, employee views, role dashboards, filters, activity and mock access matrix.
- `src/erp/model.ts`: typed in-memory data, numbering, assignment/approval/forwarding/hour/billing invariants and selectors.
- `src/erp/OrderWorkspace.tsx`: editable Work Order form, draft/revision files, MD review, assignment, hours, Accounts and history.
- `src/erp/ForwardOrder.tsx`: explicit permitted-route forwarding with individual recipient and remarks.
- `src/erp/export.ts`: CSV and valid ZIP/OOXML XLSX generation without new runtime dependencies.
- `src/erp/ui.tsx` / `erp.css`: accessible dialogs/icons and scoped responsive navy/soft-blue styling.
- `tests/workflow.test.mjs`: pure-model, manual numbering, reference-format, draft/history and export checks.

Run `npm test`, `npm run lint`, `npm run typecheck`, `npm run build` from `frontend/`. Browser verification results and Git evidence belong in [CHANGE_AUDIT.md](CHANGE_AUDIT.md).
