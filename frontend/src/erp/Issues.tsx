import { useRef, useState } from "react";
import type { Dispatch, FormEvent } from "react";
import type { Action, Employee, WorkOrder } from "./model";
import { Modal, Icon } from "./ui";
export function ReportIssue({
  orders,
  actor,
  initialId,
  dispatch,
  onClose,
}: {
  orders: WorkOrder[];
  actor: Employee;
  initialId?: string;
  dispatch: Dispatch<Action>;
  onClose: () => void;
}) {
  const [orderId, setOrderId] = useState(initialId ?? orders[0]?.id ?? "");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const sent = useRef(false);
  const requestId = useRef(crypto.randomUUID());
  function submit(e: FormEvent) {
    e.preventDefault();
    if (!description.trim()) {
      setError("Describe the issue so the MD can understand what happened.");
      return;
    }
    if (sent.current) return;
    sent.current = true;
    dispatch({
      type: "issue",
      actorId: actor.id,
      id: orderId,
      description,
      requestId: requestId.current,
    });
    onClose();
  }
  return (
    <Modal title="Report an issue" kicker="Let the MD know" onClose={onClose}>
      <p className="erp-muted">
        Describe the problem in a few words. It will appear in this Work Order's
        history and the MD's issue list.
      </p>
      <form className="erp-form" onSubmit={submit}>
        <label className="full">
          Work Order
          <select
            aria-label="Issue Work Order"
            value={orderId}
            onChange={(e) => setOrderId(e.target.value)}
          >
            {orders.map((o) => (
              <option key={o.id} value={o.id}>
                {o.id} · {o.project}
              </option>
            ))}
          </select>
        </label>
        <label className="full">
          What happened?
          <textarea
            autoFocus
            required
            aria-label="Issue description"
            value={description}
            onChange={(e) => {
              setDescription(e.target.value);
              setError("");
            }}
            rows={4}
            maxLength={1500}
            placeholder="For example: the drawing dimension is unclear."
          />
          {error && (
            <span className="erp-form-error" role="alert">
              {error}
            </span>
          )}
        </label>
        <p className="erp-field-note full">
          Reported by {actor.name}. The report time is recorded automatically.
        </p>
        <div className="full erp-form-actions">
          <button type="button" className="erp-btn secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="erp-btn primary" disabled={!orderId}>
            <Icon name="file" size={18} />
            Submit issue
          </button>
        </div>
      </form>
    </Modal>
  );
}
