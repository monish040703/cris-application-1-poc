import { useRef, useState } from "react";
import type { Dispatch, FormEvent } from "react";
import {
  allowedDestinations,
  allowedReforwardDestinations,
  isAssigned,
  roleLabel,
  stageFor,
  employee,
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
  fixedDestination,
  dispatch,
  onClose,
  mode = "forward",
}: {
  mode?: "forward" | "reforward";
  orders: WorkOrder[];
  state: State;
  onPrepareDrawing: (id: string) => void;
  actor: Employee;
  initialId: string;
  fixedDestination?: Stage;
  dispatch: Dispatch<Action>;
  onClose: () => void;
}) {
  const [orderId, setOrderId] = useState(initialId);
  const order = orders.find((o) => o.id === orderId) ?? orders[0];
  const reforward = mode === "reforward";
  const destinations = reforward
    ? allowedReforwardDestinations(state, order, actor)
    : allowedDestinations(state, order, actor).filter((stage) => !fixedDestination || stage === fixedDestination);
  const [choice, setChoice] = useState<Stage>(destinations[0]);
  const destination = destinations.includes(choice) ? choice : destinations[0];
  const recipients = state.employees.filter(
    (e) =>
      e.role === destination &&
      e.active !== false &&
      (!("operational" in e) || e.operational !== false) &&
      (!reforward || (e.id !== actor.id && !isAssigned(order, e))),
  );
  const stage = stageFor(order, actor),
    needsDrawing =
      !reforward &&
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
    if (reforward) {
      dispatch({
        ...base,
        type: "reforward",
        to: destination,
        recipientId: String(f.get("recipient")),
        remarks: String(f.get("remarks") ?? ""),
      });
    } else if (
      destination === "MD" &&
      stage === "Designer" &&
      order.drawingDraft
    ) {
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
      title={fixedDestination ? `Forward to ${fixedDestination === "Procurement" ? "Procurement" : roleLabel(fixedDestination)}` : reforward ? "Reforward Work Order" : order.manufacturing?.phase === "Procurement approval" ? "Approve for Material Procurement" : "Forward Work Order"}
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
        {!reforward && !fixedDestination && (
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
        )}
        <label>
          From employee
          <input readOnly value={`${employee(order.ownerId, state.employees).name} · ${roleLabel(order.stage)}`} />
        </label>
        <label>
          {reforward ? "Select Role" : "Forward to role"}
          <select
            aria-label={reforward ? "Reforward to role" : "Forward to role"}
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
          {reforward ? "Select Employee" : "Receiving employee"}
          <select
            name="recipient"
            aria-label={reforward ? "Select Employee" : "Forward to employee"}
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
          {reforward ? "Short note" : "Handoff remarks"} <small>Optional</small>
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
            stay linked. {reforward ? "Reforwarded" : "Forwarded"} by{" "}
            <strong>{actor.name}</strong>; recipient, time and previous employee
            duration{" "}
            {state.persistent
              ? "are saved in the server history."
              : "are recorded in this demo only."}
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
        {reforward && !destinations.length && (
          <p className="full erp-field-note">
            No permitted recipients. Check the employee's Reforward permission
            with MD. Production still needs an MD-approved drawing.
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
            {reforward ? "Confirm Reforward" : "Confirm Forward"}
            <Icon name="arrow" size={16} />
          </button>
        </div>
      </form>
    </Modal>
  );
}
