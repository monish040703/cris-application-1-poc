import { useState } from "react";
import type { Dispatch, FormEvent } from "react";
import { employee, employees } from "./model";
import type { Action, Employee, Stage, WorkOrder } from "./model";
import { Badge, Icon, Modal } from "./ui";
export function ForwardOrder({
  orders,
  actor,
  initialId,
  dispatch,
  onClose,
}: {
  orders: WorkOrder[];
  actor: Employee;
  initialId: string;
  dispatch: Dispatch<Action>;
  onClose: () => void;
}) {
  const [orderId, setOrderId] = useState(initialId);
  const order = orders.find((o) => o.id === orderId) ?? orders[0];
  const destinations: Stage[] =
    order.stage === "Operator"
      ? ["Fabricator"]
      : order.stage === "Fabricator"
        ? ["QC", "Accounts"]
        : ["Accounts"];
  const [choice, setChoice] = useState<Stage>(destinations[0]);
  const destination = destinations.includes(choice) ? choice : destinations[0];
  const recipients = employees.filter((e) => e.role === destination);
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    dispatch({
      type: "forward",
      actorId: actor.id,
      id: order.id,
      to: destination,
      recipientId: String(f.get("recipient")),
      remarks: String(f.get("remarks") ?? ""),
    });
    onClose();
  }
  return (
    <Modal
      title="Forward Work Order"
      kicker="Individual employee handoff"
      onClose={onClose}
    >
      <div className="erp-forward-context">
        <span>
          <Icon name="flow" size={24} />
        </span>
        <div>
          <strong>{order.id}</strong>
          <p>{order.project}</p>
        </div>
        <Badge stage={order.stage} />
      </div>
      <form className="erp-form" onSubmit={submit}>
        <label className="full">
          Select Work Order
          <select
            aria-label="Forward Work Order selection"
            value={order.id}
            onChange={(e) => setOrderId(e.target.value)}
          >
            {orders.map((o) => (
              <option key={o.id} value={o.id}>
                {o.id} · {o.project}
              </option>
            ))}
          </select>
        </label>
        <label>
          From employee
          <input readOnly value={`${actor.name} · ${actor.role}`} />
        </label>
        <label>
          Forward to role
          <select
            aria-label="Forward to role"
            value={destination}
            onChange={(e) => setChoice(e.target.value as Stage)}
          >
            {destinations.map((d) => (
              <option key={d}>{d}</option>
            ))}
          </select>
        </label>
        <label className="full">
          Receiving employee
          <select
            name="recipient"
            aria-label="Forward to employee"
            key={`${order.id}-${destination}`}
          >
            {recipients.map((e) => (
              <option key={e.id} value={e.id}>
                {e.name} · {e.role}
              </option>
            ))}
          </select>
        </label>
        <label className="full">
          Handoff remarks <small>Optional</small>
          <textarea
            name="remarks"
            rows={3}
            placeholder="Instructions or context for the receiving employee"
            maxLength={1000}
          />
        </label>
        <div className="erp-forward-summary full">
          <Icon name="file" size={17} />
          <p>
            The Work Order, approved drawing references and revision history
            stay linked. Forwarded by{" "}
            <strong>{employee(order.ownerId).name}</strong>; recipient and time
            are recorded.
          </p>
        </div>
        <div className="erp-form-actions full">
          <button type="button" className="erp-btn secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="erp-btn primary">
            Confirm forward
            <Icon name="arrow" size={16} />
          </button>
        </div>
      </form>
    </Modal>
  );
}
