# QC and final closure

Production controls the exit from manufacturing. A current Production assignment and a completed Fitter allocation are required. The original Production employee can assign QC once or send straight to an active Accountant. QC can record an issue or return to that same Production employee. An active QC assignment is required for both.

Use the existing issue, assignment, transfer, receipt and audit tables. A separate one-row closure record keeps final invoice and DC identifiers separate from intake identifiers and legacy billing fields. A closed order has no active assignment. Only the assigned Accountant with billing completion permission may close it, with at least one trimmed identifier. A DC date is optional and applies only to a final DC.

Mutations use the same Work Order row lock, expected version and request receipt. Successful closure replay returns the existing result after authenticating the original actor, and every other mutation is rejected once closed. Audit history stores closure category and actor without invoice/DC values. Only billing-authorized order views can read final identifiers. Existing report and general audit permissions remain intact.

Revision 0006 adds the closure table and expands stage and procurement checks. A scoped online guard is prepared. Exercise it only after separate approval, preflight and backup. The CAD verifier remains unchanged. The preview exposes MD closure controls, while connected closure is Accountant-only under the approved rule.

The prepared opt-in suite is `backend/tests/test_closure_postgres.py`. It checks the same dedicated test identity and a sole `0006_qc_closure` revision, fingerprints prior rows, and creates run-owned orders including both QC paths. It exercises invoice-only, DC-only and combined closure, two independent close requests, post-flush rollback, replay and billing-field redaction. Run it only after separate approval for the migration, scoped grants and live test writes:

```sh
CRIS_RUN_CLOSURE_POSTGRES=1 python -m pytest -q --tb=short tests/test_closure_postgres.py
```

Future runtime review must cover SELECT and INSERT of closure rows, INSERT of QC issues, and necessary Work Order and assignment column updates. Evidence must include preserved baseline rows, append-only audit privileges, the one-row closure key and the single winning concurrent transaction. The existing Fitter rehearsal describes target verification and backup/recovery procedures. See the [isolated QC and closure rehearsal](QC-CLOSURE-POSTGRES-REHEARSAL.md) for the prepared guard, grant script and execution sequence.
