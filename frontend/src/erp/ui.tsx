import { useEffect, useRef } from "react";
import type { ReactNode } from "react";
import type { Stage, WorkOrder } from "./model";
import { completed, currentRevision, roleLabel } from "./model";
const paths: Record<string, string> = {
  grid: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  orders: "M8 3h8v4H8z M6 5H4v16h16V5h-2 M8 12h8 M8 16h5",
  pen: "M15 4l5 5 M4 20l5-1L21 7l-5-5L4 14z",
  factory: "M3 21V10l6 3V8l6 4V3h4v18z M7 17h1 M11 17h1 M15 17h1",
  clock: "M12 8v5l3 2 M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0",
  arrow: "M5 12h14 M14 7l5 5-5 5",
  plus: "M12 5v14 M5 12h14",
  check: "M5 12l4 4L19 6",
  search: "M21 21l-5-5 M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0",
  close: "M6 6l12 12 M6 18L18 6",
  menu: "M4 6h16 M4 12h16 M4 18h16",
  shield: "M12 2l9 4v6c0 5-9 10-9 10S3 17 3 12V6z M8 12l3 3 5-6",
  users:
    "M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2 M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8 M20 21v-2a4 4 0 0 0-3-3.87 M16 3.13a4 4 0 0 1 0 7.75",
  file: "M14 2H5v20h14V7z M14 2v6h5 M8 12h8 M8 16h5",
  upload: "M12 16V3 M7 8l5-5 5 5 M3 15v6h18v-6",
  download: "M12 3v13 M7 11l5 5 5-5 M3 16v5h18v-5",
  flow: "M3 3h6v6H3z M15 15h6v6h-6z M3 15h6v6H3z M6 9v6 M9 6h9v9",
  chevron: "M9 5l7 7-7 7",
  reset: "M3 10a9 9 0 1 1 0 5 M3 4v6h6",
  spark: "M12 3l2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z",
  external: "M14 3h7v7 M21 3L10 14 M10 3H3v18h18v-7",
};
export function Icon({ name, size = 20 }: { name: string; size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.65"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <path d={paths[name] ?? paths.grid} />
    </svg>
  );
}
export function Badge({ stage }: { stage: Stage }) {
  return (
    <span className={`erp-badge stage-${stage.toLowerCase()}`}>
      <i />
      {stage === "MD" ? "MD review" : roleLabel(stage)}
    </span>
  );
}
export function Empty({ title, detail }: { title: string; detail: string }) {
  return (
    <div className="erp-empty">
      <span>
        <Icon name="orders" size={26} />
      </span>
      <h3>{title}</h3>
      <p>{detail}</p>
    </div>
  );
}
export function Modal({
  title,
  kicker,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  kicker: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => {
      dialog?.close();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={`erp-modal ${wide ? "wide" : ""}`}
      onCancel={onClose}
      aria-label={title}
    >
      <header>
        <div>
          <p className="erp-eyebrow">{kicker}</p>
          <h2>{title}</h2>
        </div>
        <button
          className="erp-icon-btn"
          aria-label="Close dialog"
          onClick={onClose}
        >
          <Icon name="close" />
        </button>
      </header>
      {children}
    </dialog>
  );
}
export function ConfirmDialog({
  title,
  description,
  onConfirm,
  onClose,
}: {
  title: string;
  description: string;
  onConfirm: () => void;
  onClose: () => void;
}) {
  const submitted = useRef(false);
  return (
    <Modal title={title} kicker="Please confirm" onClose={onClose}>
      <p className="erp-muted">{description}</p>
      <div className="erp-form-actions">
        <button className="erp-btn secondary" onClick={onClose}>
          Go back
        </button>
        <button
          className="erp-btn primary"
          onClick={() => {
            if (submitted.current) return;
            submitted.current = true;
            onConfirm();
          }}
        >
          Confirm
        </button>
      </div>
    </Modal>
  );
}

export function WorkflowProgress({ order }: { order: WorkOrder }) {
  const steps = [
    {
      label: "Drawing approved",
      done: currentRevision(order)?.decision === "Approved",
    },
    {
      label: "Production started",
      done: order.assignments.some((a) =>
        ["Operator", "Fabricator", "QC"].includes(a.stage),
      ),
    },
    { label: "Received by Accounts", done: order.billingReady },
    { label: "Invoice completed", done: completed(order) },
  ];
  return (
    <div className="erp-work-progress" aria-label="Work Order progress">
      {steps.map((step, i) => (
        <div key={step.label} className={step.done ? "done" : ""}>
          <span>{step.done ? <Icon name="check" size={17} /> : i + 1}</span>
          <strong>{step.label}</strong>
          <small>{step.done ? "Done" : "Not yet"}</small>
        </div>
      ))}
    </div>
  );
}
