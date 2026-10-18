import { useEffect, useRef, useState } from "react";
import type { Dispatch, FormEvent, ReactNode } from "react";
import { completed, dateLabel, money, progress } from "./types";
import type { DemoAction, DemoRole, WorkOrder } from "./types";
import { Icon, ProgressBar, StatusBadge } from "./ui";

export function Dialog({
  title,
  subtitle,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  subtitle: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    ref.current?.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className={wide ? "order-dialog" : "create-dialog"}
      aria-label={title}
      onCancel={onClose}
    >
      <div className="dialog-heading">
        <div>
          <p className="eyebrow">{subtitle}</p>
          <h2>{title}</h2>
        </div>
        <button
          className="icon-button"
          onClick={onClose}
          aria-label="Close dialog"
        >
          <Icon name="close" />
        </button>
      </div>
      {children}
    </dialog>
  );
}

export function CreateOrderDialog({
  dispatch,
  onClose,
}: {
  dispatch: Dispatch<DemoAction>;
  onClose: () => void;
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    dispatch({
      type: "create",
      order: {
        customer: String(values.get("customer")).trim(),
        po: String(values.get("po")).trim(),
        project: String(values.get("project")).trim(),
        quantity: Number(values.get("quantity")),
        due: String(values.get("due")),
        value: Number(values.get("value")),
        priority: values.get("priority") === "High" ? "High" : "Normal",
      },
    });
    onClose();
  }
  return (
    <Dialog
      title="Create a customer PO & work order"
      subtitle="Accountant workspace · demo"
      onClose={onClose}
    >
      <p className="muted dialog-intro">
        Start the journey from customer order to production. This creates an
        in-memory demo record only.
      </p>
      <form onSubmit={submit} className="form-grid">
        <label className="full">
          Customer name
          <input
            name="customer"
            placeholder="e.g. Sterling Engineering"
            required
            maxLength={100}
          />
        </label>
        <label>
          Customer PO number
          <input
            name="po"
            placeholder="e.g. PO-STR-2601"
            required
            maxLength={60}
          />
        </label>
        <label>
          Priority
          <select name="priority">
            <option>Normal</option>
            <option>High</option>
          </select>
        </label>
        <label className="full">
          Work order / project name
          <input
            name="project"
            placeholder="e.g. Precision support brackets"
            required
            maxLength={120}
          />
        </label>
        <label>
          Required quantity (units)
          <input
            name="quantity"
            type="number"
            min="1"
            max="1000000"
            step="1"
            defaultValue="100"
            required
          />
        </label>
        <label>
          Due date
          <input name="due" type="date" defaultValue="2026-10-29" required />
        </label>
        <label className="full">
          PO value (INR)
          <input
            name="value"
            type="number"
            min="0"
            max="1000000000"
            step="0.01"
            defaultValue="125000"
            required
          />
        </label>
        <div className="form-tip full">
          <Icon name="arrow" size={16} />
          <span>Next: Designer submits a drawing for Admin review.</span>
        </div>
        <div className="dialog-actions full">
          <button type="button" className="button secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="button primary" type="submit">
            <Icon name="plus" size={17} />
            Create PO & work order
          </button>
        </div>
      </form>
    </Dialog>
  );
}

function DrawingPreview() {
  return (
    <div className="drawing-preview">
      <span>ILLUSTRATIVE ENGINEERING PREVIEW</span>
      <svg
        viewBox="0 0 420 150"
        role="img"
        aria-label="Illustrative mounting plate diagram, not the submitted file contents"
      >
        <g fill="none" stroke="currentColor" strokeWidth="1.4">
          <path d="M90 40h240v80H90z M90 30v-12 M330 30V18 M90 22h240 M78 40H58 M78 120H58 M66 40v80" />
          <path strokeDasharray="4 4" d="M65 80h290 M130 25v110 M290 25v110" />
          <circle cx="130" cy="80" r="14" />
          <circle cx="290" cy="80" r="14" />
        </g>
        <g fill="currentColor" fontSize="12" fontFamily="monospace">
          <text x="190" y="16">
            240 mm
          </text>
          <text x="17" y="85">
            80
          </text>
          <text x="165" y="145">
            MOUNTING DETAIL · DEMO
          </text>
        </g>
      </svg>
      <small>
        Sample diagram only. Selected file contents are never read or uploaded.
      </small>
    </div>
  );
}

export function OrderDetailDialog({
  order,
  role,
  dispatch,
  onClose,
  notice,
  hasError,
}: {
  order: WorkOrder;
  role: DemoRole;
  dispatch: Dispatch<DemoAction>;
  onClose: () => void;
  notice: string;
  hasError: boolean;
}) {
  const [filename, setFilename] = useState(
    `${order.id}_fabrication_Rev-${(order.drawing?.revision ?? 0) + 1}.pdf`,
  );
  const [reason, setReason] = useState("");
  const isCommercial = role === "Admin" || role === "Accountant";
  const canDraw =
    role === "Designer" &&
    ["Awaiting drawing", "Drawing rejected"].includes(order.status);
  const canReview = role === "Admin" && order.status === "Pending approval";
  const canProduce =
    role === "Supervisor" &&
    ["Ready for production", "In production"].includes(order.status);
  const unallocated =
    order.quantity - order.tasks.reduce((sum, task) => sum + task.quantity, 0);

  function submitDrawing(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    dispatch({
      type: "drawing",
      id: order.id,
      filename,
      note: String(values.get("note") ?? ""),
    });
  }

  function createTask(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    dispatch({
      type: "task",
      id: order.id,
      name: String(values.get("task")),
      quantity: Number(values.get("quantity")),
    });
    event.currentTarget.reset();
  }

  return (
    <Dialog
      title={order.id}
      subtitle="Work order workspace · demo record"
      onClose={onClose}
      wide
    >
      <div className="detail-title">
        <h3>{order.project}</h3>
        <StatusBadge status={order.status} />
      </div>
      <p className="muted">
        {order.customer} <span className="dot-divider">·</span> {order.po}
      </p>
      <div className="detail-metrics">
        <div>
          <span>Required</span>
          <strong>
            {order.quantity} <small>units</small>
          </strong>
        </div>
        <div>
          <span>Completed</span>
          <strong>
            {completed(order)} <small>units</small>
          </strong>
        </div>
        <div>
          <span>Due date</span>
          <strong>{dateLabel(order.due)}</strong>
        </div>
        {isCommercial && (
          <div>
            <span>PO value</span>
            <strong>{money(order.value)}</strong>
          </div>
        )}
      </div>
      <div className="detail-progress">
        <span>Overall completion</span>
        <ProgressBar value={progress(order)} />
      </div>
      {notice && (
        <div
          className={`inline-notice ${hasError ? "error-notice" : ""}`}
          role="status"
        >
          {notice}
        </div>
      )}
      <section className="detail-section">
        <div className="section-line">
          <h3>Drawing & approval</h3>
          {order.drawing && (
            <span className="revision">REV {order.drawing.revision}</span>
          )}
        </div>
        {order.drawing ? (
          <>
            <div className="file-row">
              <span className="file-icon">
                <Icon name="file" />
              </span>
              <div>
                <strong>{order.drawing.filename}</strong>
                <small>
                  {order.drawing.note ||
                    "Manufacturing drawing submitted for review."}
                </small>
              </div>
            </div>
            <DrawingPreview />
            {order.drawing.rejection && (
              <p className="rejection-note">
                <strong>Revision requested:</strong> {order.drawing.rejection}
              </p>
            )}
          </>
        ) : (
          <p className="empty-inline">
            No drawing submitted yet. Switch to Designer to continue this work
            order.
          </p>
        )}
        {canDraw && (
          <form className="stack-form" onSubmit={submitDrawing}>
            <label>
              Drawing filename (sample is ready to use)
              <input
                value={filename}
                onChange={(event) => setFilename(event.target.value)}
                required
                maxLength={160}
              />
            </label>
            <label className="file-picker">
              Or choose a local drawing — filename only
              <input
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.dwg,.dxf"
                onChange={(event) => {
                  const file = event.target.files?.[0];
                  if (file) setFilename(file.name);
                }}
              />
            </label>
            <label>
              Submission note
              <textarea
                name="note"
                placeholder="Add a note for the reviewer"
                maxLength={500}
              />
            </label>
            <p className="micro-copy">
              Demo submission stores the filename only in memory. No file is
              uploaded.
            </p>
            <button className="button primary" type="submit">
              <Icon name="pen" size={17} />
              Submit drawing for approval
            </button>
          </form>
        )}
        {canReview && (
          <div className="stack-form">
            <label>
              Review feedback (required for rejection)
              <textarea
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Describe any changes needed…"
                maxLength={500}
              />
            </label>
            <div className="action-pair">
              <button
                className="button secondary danger-text"
                onClick={() =>
                  dispatch({
                    type: "review",
                    id: order.id,
                    approve: false,
                    reason,
                  })
                }
              >
                Request revision
              </button>
              <button
                className="button primary"
                onClick={() =>
                  dispatch({
                    type: "review",
                    id: order.id,
                    approve: true,
                    reason: "",
                  })
                }
              >
                <Icon name="check" size={17} />
                Approve drawing
              </button>
            </div>
          </div>
        )}
      </section>
      <section className="detail-section">
        <div className="section-line">
          <h3>Production tasks</h3>
          <span className="muted">{order.tasks.length} tasks</span>
        </div>
        {order.tasks.length === 0 && (
          <p className="empty-inline">
            {[
              "Awaiting drawing",
              "Pending approval",
              "Drawing rejected",
            ].includes(order.status)
              ? "Production starts after Admin drawing approval."
              : "Drawing approved. The Supervisor can allocate a production batch."}
          </p>
        )}
        {order.tasks.map((task) => (
          <div className="task-card" key={task.id}>
            <div className="section-line">
              <strong>{task.name}</strong>
              <span>
                {task.completed} / {task.quantity}
              </span>
            </div>
            <ProgressBar
              value={Math.round((task.completed / task.quantity) * 100)}
            />
            {canProduce && task.completed < task.quantity && (
              <form
                className="quantity-form"
                onSubmit={(event) => {
                  event.preventDefault();
                  const form = event.currentTarget;
                  dispatch({
                    type: "quantity",
                    id: order.id,
                    taskId: task.id,
                    quantity: Number(new FormData(form).get("completed")),
                  });
                  form.reset();
                }}
              >
                <label>
                  Additional completed units
                  <input
                    name="completed"
                    type="number"
                    min="1"
                    max={task.quantity - task.completed}
                    step="1"
                    defaultValue={Math.min(10, task.quantity - task.completed)}
                    required
                  />
                </label>
                <button className="button primary" type="submit">
                  Record quantity
                </button>
              </form>
            )}
          </div>
        ))}
        {canProduce && unallocated > 0 && (
          <form className="form-grid task-form" onSubmit={createTask}>
            <label>
              Task / batch name
              <input
                name="task"
                placeholder="e.g. Fabrication batch A"
                required
                maxLength={100}
              />
            </label>
            <label>
              Allocate units ({unallocated} available)
              <input
                name="quantity"
                type="number"
                min="1"
                max={unallocated}
                step="1"
                defaultValue={unallocated}
                required
                key={unallocated}
              />
            </label>
            <button className="button secondary full" type="submit">
              <Icon name="plus" size={17} />
              Create production task
            </button>
          </form>
        )}
      </section>
      <p className="micro-copy">
        Presentation workflow only · Role switching is not authentication or
        backend authorization.
      </p>
    </Dialog>
  );
}
