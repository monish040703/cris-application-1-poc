import { useRef, useState } from "react";
import type { Dispatch } from "react";
import type { Action, Employee, State, WorkOrder } from "./model";
import { can, completed, dateLabel } from "./model";
import { Empty, Icon } from "./ui";
import { BillingInputs } from "./BillingInputs";
function BillingRow({
  order: o,
  state,
  actor,
  dispatch,
  onOpen,
}: {
  order: WorkOrder;
  state: State;
  actor: Employee;
  dispatch: Dispatch<Action>;
  onOpen: (id: string) => void;
}) {
  const form = useRef<HTMLFormElement>(null);
  function details() {
    const values = form.current ? new FormData(form.current) : null;
    return {
      ...o.billing,
      dcDate: String(values?.get("dcDate") ?? ""),
      billNumber: String(values?.get("billNumber") ?? ""),
    };
  }
  const editable = can(state, actor, "billing");
  return (
    <tr>
      <td>
        <button className="erp-order-link" onClick={() => onOpen(o.id)}>
          {o.id}
        </button>
        <small>{o.project}</small>
      </td>
      <td>
        <span>PO: {o.po || "Not supplied"}</span>
        <small>DC Number: {o.dc || "Not supplied"}</small>
      </td>
      <td>{dateLabel(o.due)}</td>
      <td>
        <span className={`erp-order-status ${completed(o) ? "done" : ""}`}>
          {completed(o) ? "Completed" : "Pending"}
        </span>
      </td>
      <td>
        {editable ? (
          <form
            className="erp-billing-inputs"
            ref={form}
            onSubmit={(e) => {
              e.preventDefault();
              dispatch({
                type: "billing",
                actorId: actor.id,
                id: o.id,
                billing: details(),
                requestId: crypto.randomUUID(),
              });
            }}
          >
            <BillingInputs order={o} />
            <button className="erp-btn secondary">Save billing details</button>
          </form>
        ) : (
          <div className="erp-billing-readonly">
            {o.dc && (
              <p>
                DC Date:{" "}
                <strong>
                  {o.billing.dcDate
                    ? dateLabel(o.billing.dcDate)
                    : "Not entered"}
                </strong>
              </p>
            )}
            <p>
              Bill Number:{" "}
              <strong>{o.billing.billNumber || "Not entered"}</strong>
            </p>
          </div>
        )}
      </td>
      <td>
        <label className="erp-invoice-toggle">
          <input
            type="checkbox"
            aria-label={`Invoice Completed for ${o.id}`}
            checked={completed(o)}
            disabled={!editable}
            onChange={(e) =>
              dispatch({
                type: "billing",
                actorId: actor.id,
                id: o.id,
                billing: {
                  ...details(),
                  invoice: e.target.checked ? "Completed" : "Pending",
                },
              })
            }
          />
          <span>{completed(o) ? "Completed" : "Mark complete"}</span>
        </label>
      </td>
      <td>
        <button className="erp-btn secondary" onClick={() => onOpen(o.id)}>
          View Work Order
          <Icon name="arrow" size={16} />
        </button>
      </td>
    </tr>
  );
}
export function BillingBoard({
  orders,
  state,
  actor,
  dispatch,
  onOpen,
}: {
  orders: WorkOrder[];
  state: State;
  actor: Employee;
  dispatch: Dispatch<Action>;
  onOpen: (id: string) => void;
}) {
  const [filter, setFilter] = useState("Awaiting invoice");
  const ready = orders.filter((o) => o.billingReady),
    pending = ready.filter((o) => !completed(o)),
    done = ready.filter(completed);
  const shown =
    filter === "Completed Work Orders"
      ? done
      : filter === "All received work"
        ? ready
        : pending;
  return (
    <>
      <div className="erp-billing-summary">
        <article>
          <span>Awaiting billing / invoice</span>
          <strong>{pending.length}</strong>
          <p>Received from production. Invoice not completed.</p>
        </article>
        <article>
          <span>Invoice Completed</span>
          <strong>{done.length}</strong>
          <p>Fully completed Work Orders.</p>
        </article>
      </div>
      <section className="erp-panel">
        <div className="erp-panel-heading">
          <div>
            <h2>Billing / DC dashboard</h2>
            <p>
              Check Invoice Completed only when the invoice is complete. This is
              the final completion step.
            </p>
          </div>
        </div>
        <div
          className="erp-filter-tabs"
          role="group"
          aria-label="Billing filter"
        >
          {[
            "Awaiting invoice",
            "Completed Work Orders",
            "All received work",
          ].map((f) => (
            <button
              aria-pressed={filter === f}
              key={f}
              onClick={() => setFilter(f)}
            >
              {f}
            </button>
          ))}
        </div>
        {shown.length ? (
          <div className="erp-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Work Order / project</th>
                  <th>PO / DC references</th>
                  <th>Due date</th>
                  <th>Invoice status</th>
                  <th>Billing details</th>
                  <th>Invoice Completed</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((o) => (
                  <BillingRow
                    key={`${o.id}-${o.billing.dcDate ?? ""}-${o.billing.billNumber ?? ""}-${o.billing.invoice}`}
                    order={o}
                    state={state}
                    actor={actor}
                    dispatch={dispatch}
                    onOpen={onOpen}
                  />
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <Empty
            title={
              filter === "Completed Work Orders"
                ? "No completed invoices yet"
                : "No Work Orders awaiting invoice completion"
            }
            detail="Work forwarded from the Operator, Fabricator or Quality Control appears here. The invoice checkbox controls final completion."
          />
        )}
      </section>
    </>
  );
}
