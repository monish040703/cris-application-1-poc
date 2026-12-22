import { useState } from "react";
import type { Dispatch, FormEvent } from "react";
import { can, capabilities, roleLabel, roles, previewRoles } from "./model";
import type { Action, Employee, Role, State } from "./model";
import { Icon, Modal, ConfirmDialog } from "./ui";
const featureNames: Record<(typeof capabilities)[number], string> = {
  allWork: "View all Work Orders",
  drawings: "Upload drawings",
  assign: "Allocate production work",
  hours: "Record labour hours",
  forward: "Forward Work Orders",
  reforward: "Reforward Work Orders",
  billing: "Update Billing / DC",
  create: "Create Work Orders",
  approve: "Approve drawings",
  export: "Download CSV / Excel",
  access: "Manage employee access",
  reportIssue: "Report issues",
  holdApproval: "Decide Fitter Hold requests",
  viewWork: "View assigned Work Orders",
  viewDrawing: "View drawings",
  reports: "View reports",
  edit: "Edit authorised Work Order fields",
  profit: "View Profit",
  netProfit: "View Net Profit",
};
export function Employees({
  state,
  actor,
  dispatch,
}: {
  state: State;
  actor: Employee;
  dispatch: Dispatch<Action>;
}) {
  const availableRoles = state.clientPreview ? previewRoles : roles.filter((role) => !["Production", "Procurement", "Fitter"].includes(role));
  const availableFeatures = state.clientPreview ? capabilities : capabilities.slice(0, 12);
  const [creating, setCreating] = useState(false);
  const [pendingCreate, setPendingCreate] = useState<Action | null>(null);
  const [selected, setSelected] = useState("operator-a");
  const [query, setQuery] = useState("");
  const target =
    state.employees.find((e) => e.id === selected) ?? state.employees[0];
  function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    setPendingCreate({
      type: "createEmployee",
      actorId: actor.id,
      name: String(f.get("name")),
      role: f.get("role") as Role,
      requestId: crypto.randomUUID(),
    });
  }
  return (
    <>
      <section className="erp-panel">
        <div className="erp-panel-heading">
          <div>
            <h2>Employee accounts</h2>
            <p>
              Demo accounts only. Both MD accounts have the same Admin role.
            </p>
          </div>
          <button className="erp-btn primary" onClick={() => setCreating(true)}>
            <Icon name="plus" size={18} />
            Add employee
          </button>
        </div>
        <div className="erp-list-toolbar">
          <label className="erp-search">
            <Icon name="search" />
            <input
              aria-label="Search employees"
              placeholder="Find an employee by name or role"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </label>
        </div>
        <div className="erp-table-wrap">
          <table>
            <thead>
              <tr>
                <th>Employee</th>
                <th>Role</th>
                <th>Account status</th>
                <th>Individual permissions</th>
              </tr>
            </thead>
            <tbody>
              {state.employees
                .filter((e) =>
                  `${e.name} ${roleLabel(e.role)}`
                    .toLowerCase()
                    .includes(query.toLowerCase()),
                )
                .map((e) => (
                  <tr key={e.id}>
                    <td>
                      <span className="erp-person">
                        <span className="erp-avatar small">{e.initials}</span>
                        <strong>{e.name}</strong>
                      </span>
                      <small>{e.title}</small>
                    </td>
                    <td>
                      <select
                        aria-label={`Role for ${e.name}`}
                        value={e.role}
                        onChange={(ev) =>
                          dispatch({
                            type: "updateEmployee",
                            actorId: actor.id,
                            employeeId: e.id,
                            role: ev.target.value as Role,
                            active: e.active !== false,
                          })
                        }
                      >
                        {availableRoles.map((r) => (
                          <option key={r} value={r}>
                            {roleLabel(r)}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <button
                        className={`erp-status-switch ${e.active === false ? "inactive" : ""}`}
                        onClick={() =>
                          dispatch({
                            type: "updateEmployee",
                            actorId: actor.id,
                            employeeId: e.id,
                            role: e.role,
                            active: e.active === false,
                          })
                        }
                      >
                        {e.active === false
                          ? "Inactive — activate"
                          : "Active — deactivate"}
                      </button>
                    </td>
                    <td>
                      <button
                        className="erp-btn secondary"
                        onClick={() => setSelected(e.id)}
                      >
                        Manage features
                      </button>
                    </td>
                  </tr>
                ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="erp-panel erp-access-panel">
        <div className="erp-panel-heading">
          <div>
            <h2>Individual employee permissions</h2>
            <p>
              Allow or restrict one employee without changing everyone in their
              role.
            </p>
          </div>
          <select
            aria-label="Employee permissions"
            value={target.id}
            onChange={(e) => setSelected(e.target.value)}
          >
            {state.employees.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name} · {roleLabel(e.role)}
              </option>
            ))}
          </select>
        </div>
        <div className="erp-feature-grid">
          {availableFeatures.map((c) => (
            <label key={c}>
              <span>
                <strong>{featureNames[c]}</strong>
                <small>
                  {can(state, target, c)
                    ? "Currently allowed"
                    : "Currently restricted"}
                </small>
              </span>
              <select
                aria-label={`${target.name}: ${featureNames[c]}`}
                value={
                  state.userGrants[target.id]?.[c] === undefined
                    ? "default"
                    : String(state.userGrants[target.id][c])
                }
                onChange={(e) =>
                  dispatch({
                    type: "userGrant",
                    actorId: actor.id,
                    employeeId: target.id,
                    capability: c,
                    enabled:
                      e.target.value === "default"
                        ? null
                        : e.target.value === "true",
                  })
                }
                disabled={
                  (target.role === "MD" && c === "access") ||
                  (target.role !== "MD" && ["approve", "access"].includes(c))
                }
              >
                <option value="default">Use role setting</option>
                <option value="true">Allow for this employee</option>
                <option value="false">Restrict for this employee</option>
              </select>
            </label>
          ))}
        </div>
        <p className="erp-panel-note">
          These are browser demonstration controls, not backend authorization.
          No profit or net-profit values are included. Existing Admin-only
          finance-viewing rules remain unchanged.
        </p>
      </section>
      {creating && (
        <Modal
          title="Add a demo employee"
          kicker="Admin only · no real account created"
          onClose={() => setCreating(false)}
        >
          <form className="erp-form" onSubmit={create}>
            <label className="full">
              Employee name
              <input
                name="name"
                required
                autoFocus
                maxLength={100}
                placeholder="Enter the employee's name"
              />
            </label>
            <label className="full">
              Role
              <select name="role" aria-label="New employee role">
                {availableRoles.map((r) => (
                  <option key={r} value={r}>
                    {roleLabel(r)}
                  </option>
                ))}
              </select>
            </label>
            <p className="erp-field-note full">
              No password or email is needed for this prototype. The new person
              will appear in the demo switcher and permitted recipient lists.
            </p>
            <div className="full erp-form-actions">
              <button
                type="button"
                className="erp-btn secondary"
                onClick={() => setCreating(false)}
              >
                Cancel
              </button>
              <button className="erp-btn primary">Create demo employee</button>
            </div>
          </form>
          {pendingCreate && (
            <ConfirmDialog
              title="Create this demo employee?"
              description="This adds an individual account to the frontend switcher and permitted recipient lists. No real login account is created."
              onClose={() => setPendingCreate(null)}
              onConfirm={() => {
                dispatch(pendingCreate);
                setPendingCreate(null);
                setCreating(false);
              }}
            />
          )}
        </Modal>
      )}
    </>
  );
}
