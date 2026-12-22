# Revised manufacturing client preview

Approved scope is the 20 November frontend specification. The existing React workspace owns browser-memory state. The authenticated frontend and its API contracts retain their existing workflow. No migration or storage change applies.

The preview reducer validates each handoff against the current owner, permissions and completed prerequisites. Reforward reassigns within the current eligible department. Production receives procurement, fitter and QC returns and controls the final Accounts handoff. Final invoice and DC references are stored separately from intake. Closed orders are immutable.

Fitter sessions use timestamps and stop reasons. Starting or resuming work closes the fitter's other running session. A manual Hold stops the session while a Production or MD decision is pending. Labour entries remain separate. The audit records actual changes in browser memory and resets with the preview.

Verify both Accounts paths, mandatory gates, Hold decisions, timer switching, role overrides, and preservation of the existing connected contracts.
