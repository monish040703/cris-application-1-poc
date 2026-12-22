# Fitter allocation and work tracking

The preview models Team A/B/C as individually authenticated Fitter employees. Reuse active Fitter role memberships and display names as team endpoints. Production's single Allocate action records helpers and forwards atomically after Procurement completion. The original Production controller stays on the order. The connected contracts are deliberately backend-only in this milestone.

Allocate, timer Start/Resume, Hold request/decision, labour and completion are versioned Work Order mutations and use the existing transactional receipt and audit. Fitter mutations require the active assignment. The original Production controller or MD/Admin can decide pending Hold with the matching permission. Only active work can request Hold or complete, and either Hold outcome requires explicit Resume. Labour uses the existing person/date/hours fields and duplicate guard.

Each session records UTC start/end. A partial unique index protects one open session per Fitter; a transaction advisory lock keyed by Fitter serializes competing starts before taking Work Order locks. Hold and completion take the current Work Order lock, so switching rechecks the previous session once that lock is acquired. Switching updates both orders and logs both sides in one transaction. Durations are derived from stored timestamps and live responses include a server sample time.

Revision 0005 is prepared only. Review target guard, runtime grants for new tables, recovery and real concurrency before applying it. Existing 0004 integration suites stay pinned to their approved target revision. No QC, closure, private storage or frontend integration is added.
