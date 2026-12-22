import { useState } from "react";
import type { FormEvent } from "react";
import { authClient } from "./authClient";
import { Modal } from "./erp/ui";
import type { WorkOrder } from "./erp/model";
export function EditWorkOrder({
  order,
  onClose,
  onSaved,
}: {
  order: WorkOrder;
  onClose: () => void;
  onSaved: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const values = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await authClient.request(`/work-orders/${order.recordId}`, "PATCH", {
        project: String(values.get("project")),
        po: String(values.get("po")),
        dc: String(values.get("dc")),
        projectType: String(values.get("projectType")),
        quantity: Number(values.get("quantity")),
        unit: String(values.get("unit")),
        start: String(values.get("start")),
        due: String(values.get("due")),
        priority: String(values.get("priority")),
        expected_version: order.version,
        request_id: crypto.randomUUID(),
      });
      await onSaved();
      onClose();
    } catch (e) {
      setError(e instanceof Error ? e.message : "The changes were not saved.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Modal
      title={`Edit ${order.id}`}
      kicker="Work Order details"
      onClose={onClose}
    >
      <form className="erp-form" onSubmit={save}>
        {error && (
          <p role="alert" className="erp-form-error full">
            {error}
          </p>
        )}
        {(["project", "po", "dc", "projectType", "unit"] as const).map(
          (key) => (
            <label key={key}>
              {
                {
                  project: "Project name",
                  po: "PO Number",
                  dc: "DC Number",
                  projectType: "Project type",
                  unit: "Measurement unit",
                }[key]
              }
              <input
                name={key}
                defaultValue={order[key]}
                required={!["po", "dc"].includes(key)}
                maxLength={key === "project" ? 200 : 100}
              />
            </label>
          ),
        )}
        <label>
          Required quantity
          <input
            name="quantity"
            type="number"
            min="0.001"
            step="0.001"
            required
            defaultValue={order.quantity}
          />
        </label>
        <label>
          Start date
          <input type="date" name="start" required defaultValue={order.start} />
        </label>
        <label>
          Due date
          <input type="date" name="due" required defaultValue={order.due} />
        </label>
        <label>
          Priority
          <select name="priority" defaultValue={order.priority}>
            <option>Regular</option>
            <option>Urgent</option>
          </select>
        </label>
        <p className="erp-field-note full">
          The server checks access and conflicting changes. Approved production
          details cannot be silently changed.
        </p>
        <div className="erp-form-actions full">
          <button type="button" className="erp-btn secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="erp-btn primary" disabled={busy}>
            {busy ? "Saving..." : "Save changes"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
