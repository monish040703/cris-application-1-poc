import { useRef, useState } from "react";
import type { Dispatch, FormEvent } from "react";
import {
  allowedDestinations,
  roleLabel,
  stageFor,
  currentRevision,
} from "./model";
import type { Action, Employee, Stage, State, WorkOrder } from "./model";
import { Badge, Icon, Modal } from "./ui";
export function ForwardOrder({
  orders,
  state,
  onPrepareDrawing,
  actor,
  initialId,
  dispatch,
  onClose,
}: {
  orders: WorkOrder[];
  state: State;
  onPrepareDrawing: (id: string) => void;
  actor: Employee;
  initialId: string;
  dispatch: Dispatch<Action>;
  onClose: () => void;
}) {
  const [orderId, setOrderId] = useState(initialId);
  const order = orders.find((o) => o.id === orderId) ?? orders[0];
  const destinations = allowedDestinations(state, order, actor);
  const [choice, setChoice] = useState<Stage>(destinations[0]);
  const destination = destinations.includes(choice) ? choice : destinations[0];
  const recipients = state.employees.filter(
    (e) => e.role === destination && e.active !== false,
  );
  const stage = stageFor(order, actor),
    needsDrawing =
      stage === "Designer" &&
      destination === "MD" &&
      !order.drawingDraft?.files.length;
  const sent = useRef(false),
    requestId = useRef(crypto.randomUUID());
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (sent.current || needsDrawing || !destination) return;
    sent.current = true;
    const base = {
      actorId: actor.id,
      id: order.id,
      requestId: requestId.current,
    };
    if (destination === "MD" && stage === "Designer" && order.drawingDraft) {
      dispatch({
        ...base,
        type: "drawing",
        files: order.drawingDraft.files,
        note: order.drawingDraft.note,
        recipientId: String(f.get("recipient")),
      });
    } else if (stage === "Supervisor" && destination === "Operator")
      dispatch({
        ...base,
        type: "assign",
        employeeId: String(f.get("recipient")),
      });
    else
      dispatch({
        ...base,
        type: "forward",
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
          <input readOnly value={`${actor.name} · ${roleLabel(actor.role)}`} />
        </label>
        <label>
          Forward to role
          <select
            aria-label="Forward to role"
            value={destination}
            onChange={(e) => setChoice(e.target.value as Stage)}
          >
            {destinations.map((d) => (
              <option key={d} value={d}>
                {roleLabel(d)}
              </option>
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
                {e.name} · {e.title ?? roleLabel(e.role)}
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
            stay linked. Forwarded by <strong>{actor.name}</strong>; recipient
            and time are recorded.
          </p>
        </div>
        {needsDrawing && (
          <div className="full erp-info-note">
            <Icon name="pen" />
            <div>
              <p>
                Save a drawing draft before sending this Work Order to MD for
                approval.
              </p>
              <button
                type="button"
                className="erp-btn secondary"
                onClick={() => onPrepareDrawing(order.id)}
              >
                Add a drawing
              </button>
            </div>
          </div>
        )}
        {stage === "MD" && currentRevision(order)?.decision !== "Approved" && (
          <p className="full erp-field-note">
            Production recipients become available only after MD approves the
            drawing.
          </p>
        )}
        <div className="erp-form-actions full">
          <button type="button" className="erp-btn secondary" onClick={onClose}>
            Cancel
          </button>
          <button
            className="erp-btn primary"
            disabled={needsDrawing || !destination || !recipients.length}
          >
            Confirm Forward
            <Icon name="arrow" size={16} />
          </button>
        </div>
      </form>
    </Modal>
  );
}
