# Cris Application 1 — presentation demo

Frontend-only mock demo, authorized 19 October 2026. No authentication, backend RBAC, persistence, real file storage, database schema or deployment changes. The role switcher changes presentation views, not security permissions. Seeded customers/personas/orders are fictional examples; dates use the labeled 19 October 2026 demo snapshot. Reloading resets the session.

## Run

From the project folder:

```sh
cd frontend
npm ci
npm run dev
```

Open **http://127.0.0.1:5173**. Keep the terminal running; Ctrl+C stops it. No API/database start is needed. The optional Foundation check is the preserved connectivity screen and is not part of the mock presentation. No external fonts/images or new application libraries are needed.

## Five-minute walkthrough

1. **Admin:** show the overview, status counts, progress bars, action queue and shared activity. Explain the demo-data banner.
2. **Accountant:** select Explore as → Accountant, then Create PO & work order. Enter Sterling Engineering, PO-STR-2601 and Precision support brackets. Keep 100 units and create. The new ID is WO-1047 after a fresh reset.
3. **Designer:** switch roles, open WO-1047 and submit its ready-to-use sample filename with a note. A file picker is optional; only the filename is kept in memory, never file bytes. The diagram is an explicitly illustrative preview, not the file contents.
4. **Admin:** open WO-1047. Optional rejection path: enter feedback and Request revision; Designer resubmits revision 2. Then Admin approves. The order becomes Ready for production.
5. **Supervisor:** open WO-1047, name a production task and allocate 100 units. Record 40 completed units: progress becomes 40%. Record the remaining 60: status becomes Completed at 100%. Excess/negative/fractional quantities are blocked.
6. **Admin:** show the updated order/progress and Activity timeline. Work orders also support search/status filtering; Customer POs link back to orders.

Use Reset demo → Restore demo data before another presentation. It restores six seed orders, clears session changes and returns to Admin. Keep my changes cancels. Reload also restores the initial state. Avoid reload during a live workflow. This simplified demo workflow does not approve unresolved ERP business rules.

## Important source files

- `frontend/src/App.tsx`: sidebar/header, role/page selection and shared in-memory reducer state.
- `frontend/src/demo/data.ts` / `types.ts`: fictional seed records, role personas and simple types/progress helpers.
- `frontend/src/demo/workflow.ts`: PO/order creation, drawing review, task allocation and bounded quantity updates; activity and feedback are produced here.
- `frontend/src/demo/Dashboard.tsx` / `ui.tsx`: reusable tables, cards, status badges, progress and icons.
- `frontend/src/demo/OrderDialogs.tsx`: accessible native dialog forms for creation, drawing actions and production; no file transfer.
- `frontend/src/HealthCheck.tsx`: existing health screen moved intact in behavior; demo startup does not mount it or call health APIs.
- `frontend/src/styles.css`: responsive layout, mobile navigation and contained table scrolling. Profit and net profit are omitted everywhere; PO values appear only in Admin/Accountant presentation views, without claiming real access control.
