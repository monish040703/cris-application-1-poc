import { ManufacturingActions, ProductionHandoffs } from "./Manufacturing";
import { authClient } from "../authClient";
import { useEffect, useRef, useState } from "react";
import { BillingInputs } from "./BillingInputs";
import type { Dispatch, FormEvent } from "react";
import {
  can,
  currentRevision,
  dateLabel,
  drawingStatus,
  employee as lookupEmployee,
  fileFormats,
  fileFormatLabels,
  isAssigned,
  activeAssignments,
  allowedDestinations,
  allowedReforwardDestinations,
  completed,
  durationLabel,
  roleLabel,
  stageMinutes,
  stageFor,
  workStatus,
  shortTime,
  suggestWorkOrderNumber,
  suggestPreviewNumber,
  totalHours,
  validFile,
} from "./model";
import type {
  Action,
  Attachment,
  Billing,
  DrawingDecision,
  Employee,
  State,
  WorkOrder,
} from "./model";
import {
  Badge,
  Empty,
  Icon,
  Modal,
  ConfirmDialog,
  WorkflowProgress,
} from "./ui";
function localDate(offset = 0) {
  const now = new Date();
  now.setDate(now.getDate() + offset);
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"),
    String(now.getDate()).padStart(2, "0")].join("-");
}

function FilePreview({ file }: { file: Attachment }) {
  const [requested, setRequested] = useState(false);
  const [previewState, setPreviewState] = useState<
    "loading" | "ready" | "failed"
  >("loading");
  const anchor = useRef<HTMLAnchorElement>(null);
  const image = useRef<HTMLImageElement>(null);
  const pdf = useRef<HTMLIFrameElement>(null);
  const isImage =
    file.type.startsWith("image/") || /\.(png|jpe?g)$/i.test(file.name);
  const isPdf = file.type === "application/pdf" || /\.pdf$/i.test(file.name);
  useEffect(() => {
    let disposed = false;
    let url: string | undefined;
    const show = (blob: Blob) => {
      if (disposed) return;
      url = URL.createObjectURL(blob);
      if (anchor.current) anchor.current.href = url;
      if (image.current) image.current.src = url;
      if (pdf.current) pdf.current.src = url;
    };
    if (file.file) show(file.file);
    else if (file.url && requested)
      void authClient
        .download(file.url)
        .then(show)
        .catch(() => {
          if (!disposed) setPreviewState("failed");
        });
    else if (file.previewUrl === "/client-preview/sample-drawing.png")
      void fetch(file.previewUrl, { credentials: "omit" })
        .then((response) => {
          if (!response.ok) throw new Error("Sample drawing unavailable");
          return response.blob();
        })
        .then(show)
        .catch(() => {
          if (!disposed) setPreviewState("failed");
        });
    return () => {
      disposed = true;
      if (url) URL.revokeObjectURL(url);
    };
  }, [file.file, file.url, file.previewUrl, requested]);
  if (file.url && !requested) return (
    <div className="erp-attachment">
      <span>{file.name}</span>
      <button type="button" className="erp-btn secondary" onClick={() => setRequested(true)}>
        View or download
      </button>
    </div>
  );
  return (
    <div className="erp-attachment">
      <Icon name="file" />
      <div>
        <strong>{file.name}</strong>
        <small>
          {file.previewUrl
            ? "Fictional sample drawing · not for production"
            : file.url
              ? `${(file.size / 1024).toFixed(1)} KB · private server file`
              : file.file
                ? `${(file.size / 1024).toFixed(1)} KB · browser memory only`
                : "Fictional sample · no source file attached"}
        </small>
        {(file.file || file.url || file.previewUrl) && (
          <a ref={anchor} download={file.name}>
            {file.previewUrl
              ? "Download sample drawing"
              : file.url
                ? "Download original file"
                : "Download selected file"}
          </a>
        )}
      </div>
      {(file.file || file.url || file.previewUrl) &&
        (isImage || isPdf) &&
        previewState === "loading" && (
          <p className="erp-field-note" role="status">
            Loading drawing preview...
          </p>
        )}
      {(file.file || file.url || file.previewUrl) &&
        (isImage || isPdf) &&
        previewState === "failed" && (
          <p className="erp-field-note">
            The preview could not load. Download the original file above to view
            it.
          </p>
        )}
      {(file.file || file.url || file.previewUrl) && isImage && (
        <img
          ref={image}
          alt={`Preview of ${file.name}`}
          onLoad={() => setPreviewState("ready")}
          onError={() => setPreviewState("failed")}
          style={previewState === "failed" ? { display: "none" } : undefined}
        />
      )}
      {(file.file || file.url || file.previewUrl) && isPdf && (
        <iframe
          className="erp-pdf-preview"
          ref={pdf}
          title={`PDF preview: ${file.name}`}
          onLoad={() => setPreviewState("ready")}
          onError={() => setPreviewState("failed")}
        />
      )}
      {(file.file || file.url || file.previewUrl) && !isImage && !isPdf && (
        <p className="erp-field-note">
          This CAD format has no browser preview. Download the original file
          above to open it in your CAD software.
        </p>
      )}
    </div>
  );
}
export function CreateOrder({
  state,
  actor,
  dispatch,
  onClose,
}: {
  state: State;
  actor: Employee;
  dispatch: Dispatch<Action>;
  onClose: () => void;
}) {
  const [adding, setAdding] = useState(state.projects.length === 0),
    [project, setProject] = useState(state.projects[0] ?? "");
  const [autoNumber, setAutoNumber] = useState(true);
  const [number, setNumber] = useState(() =>
    (state.clientPreview ? suggestPreviewNumber : suggestWorkOrderNumber)(state.orders),
  );
  const [customType, setCustomType] = useState(false),
    [customUnit, setCustomUnit] = useState(false);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [pending, setPending] = useState<Action | null>(null);
  const fieldError = (key: string) =>
    errors[key] ? (
      <span id={`error-${key}`} className="erp-form-error" role="alert">
        {errors[key]}
      </span>
    ) : null;
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget),
      next: Record<string, string> = {};
    const po = String(f.get("po") ?? "").trim(),
      dc = String(f.get("dc") ?? "").trim(),
      start = String(f.get("start")),
      due = String(f.get("due")),
      quantity = Number(f.get("quantity")),
      projectType = String(f.get("projectType") ?? "").trim(),
      unit = String(f.get("unit") ?? "").trim();
    if (!number.trim()) next.number = "Enter a Work Order number.";
    else if (
      (!state.persistent || !autoNumber) &&
      state.orders.some(
        (o) => o.id.toLowerCase() === number.trim().toLowerCase(),
      )
    )
      next.number =
        "This number is already used. Enter another or use the next suggestion.";
    if (!po && !dc)
      next.references = "Enter a PO number or DC number. You can enter both.";
    if (!project.trim()) next.project = "Choose or enter a project.";
    if (!projectType) next.projectType = "Choose or enter a project type.";
    if (!Number.isFinite(quantity) || quantity <= 0)
      next.quantity = "Enter a quantity greater than zero.";
    if (!unit) next.unit = "Choose or enter a unit.";
    if (!start || !due || due < start)
      next.due = "Due date must be on or after the start date.";
    setErrors(next);
    if (Object.keys(next).length) return;
    setPending({
      type: "create",
      actorId: actor.id,
      requestId: crypto.randomUUID(),
      order: {
        workOrderNumber: state.persistent && !state.clientPreview && autoNumber ? undefined : number,
        project,
        po,
        dc,
        start,
        due,
        quantity,
        projectType,
        unit,
        priority: f.get("priority") === "Urgent" ? "Urgent" : "Regular",
      },
    });
  }
  return (
    <Modal
      title="Create Work Order"
      kicker="Accountant · start new work"
      onClose={onClose}
    >
      <p className="erp-muted">
        Enter the order details. You will choose the receiving MD or Designer
        after saving.
      </p>
      <form className="erp-form" onSubmit={submit} noValidate>
        <h3 className="full erp-form-section">1. Order references</h3>
        <label className="full">
          Work Order number
          <div className="erp-inline">
            <input
              aria-label="Work Order number"
              aria-invalid={!!errors.number}
              aria-describedby={errors.number ? "error-number" : undefined}
              required
              maxLength={80}
              value={number}
              onChange={(e) => {
                setNumber(e.target.value);
                setAutoNumber(false);
              }}
            />
            <button
              type="button"
              className="erp-btn secondary"
              onClick={() => {
                setNumber((state.clientPreview ? suggestPreviewNumber : suggestWorkOrderNumber)(state.orders));
                setAutoNumber(true);
              }}
            >
              Use next suggestion
            </button>
          </div>
          <small>
            {state.persistent && autoNumber
              ? "The server assigns the next unique number when saved. Edit to use a manual number."
              : "You can change the suggested number."}
          </small>
          {fieldError("number")}
        </label>
        <label>
          PO number
          <input
            aria-label="PO number"
            name="po"
            maxLength={80}
            placeholder="Purchase Order reference"
            aria-invalid={!!errors.references}
          />
        </label>
        <label>
          DC number
          <input
            aria-label="DC number"
            name="dc"
            maxLength={80}
            placeholder="Delivery Challan reference"
            aria-invalid={!!errors.references}
          />
        </label>
        <div className="full erp-field-note">
          At least one reference is required. Both are allowed.
          {fieldError("references")}
        </div>
        <h3 className="full erp-form-section">2. Project and quantity</h3>
        <label className="full">
          Project name
          <div className="erp-inline">
            {adding ? (
              <input
                aria-label="New project name"
                value={project}
                onChange={(e) => setProject(e.target.value)}
                maxLength={120}
                placeholder="Enter a new project name"
              />
            ) : (
              <select
                aria-label="Project name"
                value={project}
                onChange={(e) => setProject(e.target.value)}
              >
                {state.projects.map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            )}
            <button
              type="button"
              className="erp-btn secondary"
              onClick={() => {
                setAdding(!adding);
                setProject(adding ? state.projects[0] : "");
              }}
            >
              {adding ? "Select existing" : "+ Add New Project"}
            </button>
          </div>
          {fieldError("project")}
        </label>
        <label className="full">
          Project type
          <div className="erp-inline">
            {customType ? (
              <input
                aria-label="Custom project type"
                name="projectType"
                maxLength={80}
                placeholder="Enter project type"
              />
            ) : (
              <select name="projectType" aria-label="Project type">
                {state.projectTypes.map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
            )}
            <button
              type="button"
              className="erp-btn secondary"
              onClick={() => setCustomType(!customType)}
            >
              {customType ? "Select existing" : "+ Custom type"}
            </button>
          </div>
          {fieldError("projectType")}
        </label>
        <label>
          Required quantity
          <input
            aria-label="Required quantity"
            name="quantity"
            type="number"
            step="any"
            min="0.01"
            defaultValue="1"
            aria-invalid={!!errors.quantity}
          />
          {fieldError("quantity")}
        </label>
        <label>
          Measurement unit
          {customUnit ? (
            <input
              name="unit"
              aria-label="Custom measurement unit"
              placeholder="Enter unit"
              maxLength={30}
            />
          ) : (
            <select name="unit" aria-label="Measurement unit">
              {state.units.map((u) => (
                <option key={u}>{u}</option>
              ))}
            </select>
          )}
          <button
            type="button"
            className="erp-text-btn"
            onClick={() => setCustomUnit(!customUnit)}
          >
            {customUnit ? "Choose an existing unit" : "+ Add custom unit"}
          </button>
          {fieldError("unit")}
        </label>
        <h3 className="full erp-form-section">3. Schedule</h3>
        <label>
          Start date
          <input
            aria-label="Start date"
            type="date"
            name="start"
            defaultValue={state.persistent && !state.clientPreview ? localDate() : "2026-11-02"}
            required
          />
        </label>
        <label>
          Due date
          <input
            aria-label="Due date"
            type="date"
            name="due"
            defaultValue={state.persistent && !state.clientPreview ? localDate(7) : "2026-11-09"}
            aria-invalid={!!errors.due}
          />
          {fieldError("due")}
        </label>
        <label className="full">
          Priority
          <select name="priority" aria-label="Priority">
            <option>Regular</option>
            <option>Urgent</option>
          </select>
        </label>
        <div className="erp-form-actions full">
          <button type="button" className="erp-btn secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="erp-btn primary">
            <Icon name="plus" size={18} />
            Create Work Order
          </button>
        </div>
      </form>
      {pending && (
        <ConfirmDialog
          title="Create this Work Order?"
          description={`${number} · ${project}. It will stay in your inbox until you choose Forward and a receiving employee.`}
          onClose={() => setPending(null)}
          onConfirm={() => {
            dispatch(pending);
            onClose();
          }}
        />
      )}
    </Modal>
  );
}

export function OrderWorkspace({
  order,
  state,
  actor,
  dispatch,
  onClose,
  onForward,
  onReforward,
  onEdit,
  onIssue,
  initialTab = "Overview",
}: {
  order: WorkOrder;
  onForward: () => void;
  onReforward: () => void;
  onEdit?: () => void;
  onIssue: () => void;
  initialTab?: string;
  state: State;
  actor: Employee;
  dispatch: Dispatch<Action>;
  onClose: () => void;
}) {
  const [tab, setTab] = useState(initialTab);
  const employees = state.employees.filter((e) => e.active !== false);
  const employee = (id: string) => lookupEmployee(id, state.employees);
  const [files, setFiles] = useState<Attachment[]>(
    order.drawingDraft?.files ?? [],
  );
  const [fileError, setFileError] = useState("");
  const [decisions, setDecisions] = useState<Record<string, DrawingDecision | "">>({});
  const [note, setNote] = useState(order.drawingDraft?.note ?? "");
  const [recipient, setRecipient] = useState(
    () =>
      state.employees.find((e) => e.role === "Operator" && e.active !== false)
        ?.id ?? "",
  );
  const [billing, setBilling] = useState<Billing>(order.billing);
  const rev = currentRevision(order);
  const owns = isAssigned(order, actor);
  const submit = (action: Action) => dispatch(action);
  function addFiles(list: File[]) {
    if (list.some((f) => !validFile(f.name))) {
      setFileError(
        "Supported formats: PDF, PNG, JPG/JPEG, DWG, DXF, STEP, STP and STF.",
      );
      return;
    }
    setFileError("");
    setFiles((prev) => [
      ...prev,
      ...list.map((file) => ({
        id: crypto.randomUUID(),
        name: file.name,
        size: file.size,
        type: file.type,
        file,
      })),
    ]);
  }
  function recordHours(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      f = new FormData(form);
    const value = Number(f.get("hours"));
    if (!Number.isFinite(value) || value <= 0) return;
    submit({
      type: "hours",
      actorId: actor.id,
      id: order.id,
      person: String(f.get("person")),
      date: String(f.get("date")),
      hours: value,
    });
    form.reset();
  }
  const connected = state.persistent && !state.clientPreview;
  const drawAction =
    can(state, actor, "drawings") &&
    ((owns && actor.role === "Designer") || !connected && actor.role === "MD") &&
    ["Accounts", "MD", "Designer"].includes(stageFor(order, actor)) &&
    !order.billingReady &&
    (!order.manufacturing || order.manufacturing.phase === "Drawing") &&
    (connected || !rev || rev.decision === "Changes requested");
  const canReview =
    actor.role === "MD" && (!connected || owns) &&
    can(state, actor, "approve") &&
    order.stage === "MD" &&
    rev &&
    (connected || !rev.decision || Boolean(order.manufacturing && rev.decision === "On Hold"));
  const canAssign =
    can(state, actor, "assign") &&
    ((stageFor(order, actor) === "Supervisor" && owns) ||
      (actor.role === "MD" && order.stage === "Supervisor")) &&
    rev?.decision === "Approved";
  const canForward = allowedDestinations(state, order, actor).length > 0;
  const productionHandoff = Boolean(order.manufacturing && actor.role === "Production");
  const canHours =
    can(state, actor, "hours") &&
    (order.manufacturing
      ? !completed(order) && ((!connected && (actor.role === "MD" || actor.role === "Production")) || actor.role === "Fitter" && owns)
      : ["MD", "Supervisor", "Operator"].includes(actor.role));
  const canViewDrawing = !order.manufacturing || can(state, actor, "viewDrawing");
  return (
    <Modal
      title={order.id}
      kicker="Work Order workspace"
      onClose={onClose}
      wide
    >
      <div className="erp-order-title">
        <div>
          <h3>{order.project}</h3>
          <p>
            Created by {employee(order.createdBy).name} ·{" "}
            <span className={order.priority === "Urgent" ? "urgent-text" : ""}>
              {order.priority} priority
            </span>
          </p>
        </div>
        <Badge stage={order.stage} />
      </div>
      <div className="erp-workspace-actions">
        <div>
          <span
            className={`erp-order-status ${completed(order) ? "done" : ""}`}
          >
            {workStatus(order)}
          </span>
          <p className="erp-muted">
            {order.quantity} {order.unit} · {order.projectType}
          </p>
        </div>
        <div>
          {productionHandoff && <ProductionHandoffs state={state} actor={actor} order={order} dispatch={dispatch} />}
          {canForward && !productionHandoff && (
            <button className="erp-btn primary" onClick={onForward}>
              <Icon name="arrow" size={18} />
              {order.manufacturing?.phase === "Procurement approval" ? "Approve for Material Procurement" : "Forward"}
            </button>
          )}
          {!connected && (owns || order.manufacturing && actor.role === "MD") && !completed(order) && (
            <button
              className="erp-btn secondary"
              onClick={onReforward}
              disabled={
                !allowedReforwardDestinations(state, order, actor).length
              }
              title={
                completed(order)
                  ? "This Work Order is completed"
                  : !can(state, actor, "reforward")
                    ? "MD has restricted Reforward for this employee"
                    : "Choose another permitted employee"
              }
            >
              <Icon name="flow" size={18} />
              Reforward
            </button>
          )}
          {!completed(order) && can(state, actor, "reportIssue") && (!connected || owns && order.stage === "QC") && (
            <button className="erp-btn secondary" onClick={onIssue}>
              <Icon name="file" size={18} />
              Report Issue
            </button>
          )}
        </div>
      </div>
      <div className="erp-detail-metrics">
        <div>
          <small>PO NUMBER</small>
          <strong>{order.po || "Not supplied"}</strong>
        </div>
        <div>
          <small>DC NUMBER</small>
          <strong>{order.dc || "Not supplied"}</strong>
        </div>
        <div>
          <small>DUE DATE</small>
          <strong>{dateLabel(order.due)}</strong>
        </div>
        <div>
          <small>ACTIVE TASK ASSIGNEES</small>
          <strong>
            {activeAssignments(order)
              .map((a) => employee(a.employeeId).name)
              .join(", ")}
          </strong>
        </div>
      </div>
      <div className="erp-tabs" role="tablist" aria-label="Work Order sections">
        {["Overview", "Drawings", "Labour hours", "History"].filter((section) => section !== "Drawings" || canViewDrawing).map((t) => (
          <button
            key={t}
            role="tab"
            aria-selected={tab === t}
            onClick={() => setTab(t)}
          >
            {t}
            {t === "Drawings" && <span>{order.revisions.length}</span>}
          </button>
        ))}
      </div>
      {state.notice && (
        <div
          className={`erp-notice ${state.error ? "error" : ""}`}
          role="status"
        >
          <Icon name={state.error ? "close" : "check"} size={17} />
          {state.notice}
        </div>
      )}
      {onEdit && (
        <button className="erp-btn secondary" onClick={onEdit}>
          Edit Work Order
        </button>
      )}
      {tab === "Overview" && (
        <>
          {order.manufacturing ? <ManufacturingActions state={state} actor={actor} order={order} dispatch={dispatch} /> : <WorkflowProgress order={order} />}
          {canViewDrawing && rev?.decision === "Approved" && (
            <section className="erp-approved-drawing">
              <div className="erp-section-heading">
                <div>
                  <h3>Approved drawing · Revision {rev.number}</h3>
                  <p>Use this drawing for the assigned work.</p>
                </div>
                <span className="erp-mini-badge success">MD approved</span>
              </div>
              {rev.files.map((f) => (
                <FilePreview file={f} key={f.id} />
              ))}
            </section>
          )}
          {activeAssignments(order).length > 1 && (
            <div className="erp-info-note">
              <Icon name="users" />
              <div>
                <strong>Separate active tasks</strong>
                {activeAssignments(order).map((a) => (
                  <p key={a.id}>
                    {employee(a.employeeId).name} · {roleLabel(a.stage)} ·{" "}
                    {durationLabel(stageMinutes(a.at))}
                  </p>
                ))}
              </div>
            </div>
          )}

          <section className="erp-current-stage">
            <span className="erp-stage-icon">
              <Icon name="flow" size={24} />
            </span>
            <div>
              <small>CURRENT HANDOFF</small>
              <h3>
                {order.stage === "MD"
                  ? rev?.decision === "Approved"
                    ? "Drawing approved — ready to forward"
                    : "Drawing awaiting MD review"
                  : `${order.stage} workspace`}
              </h3>
              <p>
                {order.stage === "Supervisor"
                  ? "Approved drawing ready. Assign an Operator to begin the next handoff."
                  : `Active task: ${activeAssignments(order)
                      .map((a) => employee(a.employeeId).name)
                      .join(", ")}.`}
              </p>
            </div>
          </section>
          <div className="erp-detail-grid">
            <div className="erp-inset">
              <h4>Drawing status</h4>
              <strong>{drawingStatus(order)}</strong>
              <p>
                {rev
                  ? `Revision ${String(rev.number).padStart(2, "0")} · ${rev.files.length} attachment(s)`
                  : "No drawing submitted yet."}
              </p>
              <button
                className="erp-text-btn"
                onClick={() => setTab("Drawings")}
              >
                Open drawing history <Icon name="arrow" size={15} />
              </button>
            </div>
            <div className="erp-inset">
              <h4>Recorded labour</h4>
              <strong>
                {totalHours(order).toLocaleString("en-IN")} <small>hours</small>
              </strong>
              <p>
                {order.hours.length} daily entr
                {order.hours.length === 1 ? "y" : "ies"} · person and date
                recorded
              </p>
              <button
                className="erp-text-btn"
                onClick={() => setTab("Labour hours")}
              >
                View daily entries <Icon name="arrow" size={15} />
              </button>
            </div>
          </div>
          {canAssign && (
            <section className="erp-action-panel">
              <h4>Assign an Operator</h4>
              <p>
                Choose the individual employee responsible for this Work Order.
              </p>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  submit({
                    type: "assign",
                    actorId: actor.id,
                    id: order.id,
                    employeeId: recipient,
                  });
                }}
                className="erp-inline"
              >
                <label className="erp-grow">
                  Operator
                  <select
                    aria-label="Assign Operator"
                    value={recipient}
                    onChange={(e) => setRecipient(e.target.value)}
                  >
                    {employees
                      .filter((e) => e.role === "Operator")
                      .map((e) => (
                        <option value={e.id} key={e.id}>
                          {e.name}
                        </option>
                      ))}
                  </select>
                </label>
                <button className="erp-btn primary">
                  Assign Operator
                  <Icon name="arrow" size={16} />
                </button>
              </form>
            </section>
          )}
          {canForward && !productionHandoff && (
            <section className="erp-action-panel">
              <h4>Ready for the next handoff?</h4>
              <p>
                Choose the receiving role and employee. Approved drawings and
                history stay linked.
              </p>
              <button className="erp-btn primary" onClick={onForward}>
                <Icon name="arrow" size={18} />
                Forward Work Order
              </button>
            </section>
          )}
          {order.billingReady && !order.manufacturing && (
            <section className="erp-action-panel">
              <h4>Billing / DC status</h4>
              <p>A DC reference does not mean an invoice has been completed.</p>
              {can(state, actor, "billing") ? (
                <form
                  className="erp-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    const values = new FormData(e.currentTarget);
                    submit({
                      type: "billing",
                      actorId: actor.id,
                      id: order.id,
                      billing: {
                        ...billing,
                        dcDate: String(values.get("dcDate") ?? ""),
                        billNumber: String(values.get("billNumber") ?? ""),
                      },
                    });
                  }}
                >
                  <BillingInputs order={order} />
                  {!order.dc && (
                    <>
                      <div className="full erp-check-row">
                        <label>
                          <input
                            type="checkbox"
                            checked={billing.billing}
                            onChange={(e) =>
                              setBilling({
                                ...billing,
                                billing: e.target.checked,
                              })
                            }
                          />
                          Handled through Billing
                        </label>
                        <label>
                          <input
                            type="checkbox"
                            checked={billing.dc}
                            onChange={(e) =>
                              setBilling({ ...billing, dc: e.target.checked })
                            }
                          />
                          Handled through DC
                        </label>
                      </div>
                      <label>
                        Billed?
                        <select
                          aria-label="Billed status"
                          value={billing.billed}
                          onChange={(e) =>
                            setBilling({
                              ...billing,
                              billed: e.target.value as Billing["billed"],
                            })
                          }
                        >
                          <option>Not checked</option>
                          <option>Yes</option>
                          <option>No</option>
                        </select>
                      </label>
                      <label>
                        Invoice status
                        <select
                          aria-label="DC invoice status"
                          value={billing.invoice}
                          disabled={billing.invoice === "Completed"}
                          onChange={(e) =>
                            setBilling({
                              ...billing,
                              invoice: e.target.value as Billing["invoice"],
                            })
                          }
                        >
                          <option>Not recorded</option>
                          <option>Pending</option>
                          {billing.invoice === "Completed" && (
                            <option>Completed</option>
                          )}
                        </select>
                      </label>
                    </>
                  )}
                  <label className="full erp-invoice-checkbox">
                    <input
                      type="checkbox"
                      aria-label="Invoice Completed"
                      checked={billing.invoice === "Completed"}
                      onChange={(e) =>
                        setBilling({
                          ...billing,
                          invoice: e.target.checked ? "Completed" : "Pending",
                        })
                      }
                    />
                    <span>
                      <strong>Invoice Completed</strong>
                      <small>
                        Checking this completes the Work Order when you save.
                      </small>
                    </span>
                  </label>
                  <div className="full erp-form-actions">
                    <button className="erp-btn primary">
                      Save Accounts status
                    </button>
                  </div>
                </form>
              ) : (
                <div className="erp-detail-grid">
                  {order.dc && (
                    <p>
                      DC Date:{" "}
                      <strong>
                        {order.billing.dcDate
                          ? dateLabel(order.billing.dcDate)
                          : "Not entered"}
                      </strong>
                    </p>
                  )}
                  <p>
                    Bill Number:{" "}
                    <strong>{order.billing.billNumber || "Not entered"}</strong>
                  </p>
                  <p>
                    Billed: <strong>{order.billing.billed}</strong>
                  </p>
                  <p>
                    Invoice:{" "}
                    <strong>
                      {completed(order) ? "Completed" : "Pending"}
                    </strong>
                  </p>
                </div>
              )}
            </section>
          )}
          {!canAssign && !canForward && !order.billingReady && (!order.manufacturing || drawAction || canReview) && (
            <div className="erp-info-note">
              <Icon name="shield" size={17} />
              <p>
                {drawAction || canReview
                  ? "Open the Drawings tab to take the next action."
                  : state.persistent
                    ? "Actions depend on your server permissions and assigned task."
                    : "Actions appear for the employee responsible for this stage, with the relevant demo capability."}
              </p>
            </div>
          )}
        </>
      )}
      {tab === "Drawings" && canViewDrawing && (
        <>
          <div className="erp-section-heading">
            <div>
              <h3>Drawing revisions</h3>
              <p>
                Original files, review decisions and MD notes stay together.
              </p>
            </div>
            <span className="erp-count">
              {order.revisions.length} revisions
            </span>
          </div>
          {!order.revisions.length && (
            <Empty
              title="Ready for the first drawing"
              detail="The assigned Designer can upload a file or paste an image below."
            />
          )}
          {[...order.revisions].reverse().map((r) => (
            <article className="erp-revision" key={r.id}>
              <div className="erp-row-between">
                <h4>Revision {String(r.number).padStart(2, "0")}</h4>
                <span
                  className={`erp-mini-badge ${r.decision === "Approved" ? "success" : r.decision === "Changes requested" ? "danger" : "warning"}`}
                >
                  {r.decision ?? "Awaiting review"}
                </span>
              </div>
              <p className="erp-muted">
                {employee(r.submittedBy).name} · {shortTime(r.at)}
              </p>
              {r.note && <p>{r.note}</p>}
              {r.files.map((f) => (
                <div key={f.id}>
                  <FilePreview file={f} />
                  {connected && f.decision && <p>{f.decision}</p>}
                  {connected && canReview && r.id === rev.id && (
                    <label>
                      Decision for {f.name}
                      <select value={decisions[f.id] ?? ""} onChange={event => {
                        const decision = event.target.value as DrawingDecision | "";
                        setDecisions(previous => ({ ...previous, [f.id]: decision }));
                      }}>
                        <option value="">Keep current decision</option>
                        <option>Approved</option><option>Rejected</option><option>On Hold</option>
                      </select>
                    </label>
                  )}
                  {connected && Boolean(f.decisionHistory?.length) && <details>
                    <summary>Decision history</summary>
                    {f.decisionHistory?.map((entry, index) =>
                      <p key={index}>{entry.decision} · {employee(entry.actorId).name} · {shortTime(entry.at)}</p>)}
                  </details>}
                </div>
              ))}
              {r.decision && (
                <div className="erp-review-note">
                  <strong>
                    {r.decision} by{" "}
                    {r.reviewedBy ? employee(r.reviewedBy).name : "MD"}
                  </strong>
                  <p>{r.reviewNote || "No additional note."}</p>
                </div>
              )}
            </article>
          ))}
          {drawAction && (
            <section className="erp-action-panel">
              <h4>
                {order.revisions.length
                  ? "Submit revised drawing"
                  : "Submit drawing to MD"}
              </h4>
              <form
                className="erp-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  submit({
                    type: "drawing",
                    actorId: actor.id,
                    id: order.id,
                    files,
                    note,
                    recipientId: String(
                      new FormData(e.currentTarget).get("reviewer") ?? "",
                    ),
                  });
                }}
              >
                <div
                  className="erp-upload full"
                  onDragOver={(e) => e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault();
                    addFiles(Array.from(e.dataTransfer.files));
                  }}
                  tabIndex={0}
                  aria-label="Paste drawing image here"
                  onPaste={(e) => {
                    const pasted = Array.from(e.clipboardData.files).filter(
                      (f) => f.type.startsWith("image/"),
                    );
                    if (pasted.length) {
                      e.preventDefault();
                      addFiles(pasted);
                    }
                  }}
                >
                  <Icon name="upload" size={29} />
                  <strong>
                    Drop drawings, choose files or paste an image here
                  </strong>
                  <p>
                    CAD drawings, documents and images{!connected && " · browser memory only"}
                  </p>
                  <div className="erp-format-badges">
                    {fileFormatLabels.map((format) => (
                      <span key={format}>{format}</span>
                    ))}
                  </div>
                  <input
                    aria-label="Choose drawing files"
                    type="file"
                    multiple
                    accept={fileFormats}
                    onChange={(e) => {
                      addFiles(Array.from(e.target.files ?? []));
                      e.target.value = "";
                    }}
                  />
                </div>
                {files.map((f) => (
                  <div className="erp-selected-file full" key={f.id}>
                    <Icon name="file" size={16} />
                    <span>{f.name}</span>
                    <button
                      type="button"
                      aria-label={`Remove ${f.name}`}
                      onClick={() =>
                        setFiles(files.filter((x) => x.id !== f.id))
                      }
                    >
                      <Icon name="close" size={16} />
                    </button>
                  </div>
                ))}
                {fileError && (
                  <p className="erp-form-error full" role="alert">
                    {fileError}
                  </p>
                )}
                <label className="full">
                  Designer note <small>Optional</small>
                  <textarea
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                    placeholder="Add context for the MD review"
                    rows={3}
                  />
                </label>
                <label className="full">
                  Send for approval to
                  <select name="reviewer" aria-label="Drawing reviewer">
                    {employees
                      .filter((e) => e.role === "MD")
                      .map((e) => (
                        <option key={e.id} value={e.id}>
                          {e.name} · {e.title}
                        </option>
                      ))}
                  </select>
                </label>
                <div className="full erp-form-actions">
                  {!connected && (
                  <button
                    type="button"
                    className="erp-btn secondary"
                    disabled={!files.length}
                    onClick={() =>
                      submit({
                        type: "saveDrawingDraft",
                        actorId: actor.id,
                        id: order.id,
                        files,
                        note,
                      })
                    }
                  >
                    Save revisions
                  </button>
                  )}
                  <button
                    className="erp-btn primary"
                    aria-label="Submit to MD"
                    disabled={!files.length}
                  >
                    Forward drawing & Work Order to MD
                    <Icon name="arrow" size={16} />
                  </button>
                </div>
              </form>
            </section>
          )}
          {canReview && connected && (
            <div className="erp-form-actions">
            <button type="button" className="erp-btn primary"
              disabled={!rev.files.some(file => Boolean(decisions[file.id]))}
              onClick={() => submit({
                type: "reviewFiles", id: order.id, actorId: actor.id, revisionId: rev.id,
                decisions: rev.files.flatMap(file => {
                  const decision = decisions[file.id];
                  return decision ? [{ fileId: file.id, decision }] : [];
                }),
              })}>
              Save file decisions
            </button>
            <button type="button" className="erp-btn secondary" onClick={() => submit({
              type: "returnDrawing", id: order.id, actorId: actor.id, revisionId: rev.id,
            })}>Return to Designer</button>
            </div>
          )}
          {canReview && !connected && (
            <section className="erp-action-panel">
              <h4>MD drawing review</h4>
              {!order.manufacturing && <label className="erp-label">
                Review note
                <textarea
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Required when requesting changes"
                  rows={3}
                />
              </label>}
              <div className="erp-form-actions">
                <button
                  className="erp-btn secondary"
                  disabled={order.manufacturing ? rev.decision === "On Hold" : !note.trim()}
                  onClick={() =>
                    submit({
                      type: "review",
                      actorId: actor.id,
                      id: order.id,
                      revisionId: rev.id,
                      approve: false,
                      note,
                    })
                  }
                >
                  {order.manufacturing ? "On Hold" : "Request changes"}
                </button>
                <button
                  className="erp-btn primary"
                  onClick={() =>
                    submit({
                      type: "review",
                      actorId: actor.id,
                      id: order.id,
                      revisionId: rev.id,
                      approve: true,
                      note,
                    })
                  }
                >
                  <Icon name="check" size={16} />
                  Approve drawing
                </button>
              </div>
            </section>
          )}
        </>
      )}
      {(tab === "Labour hours" ||
        (tab === "Overview" &&
          ["Supervisor", "Operator", "Fitter"].includes(actor.role))) && (
        <>
          <div className="erp-section-heading">
            <div>
              <h3>Daily labour hours</h3>
              <p>People working on the project do not need an ERP account.</p>
            </div>
            <strong>{totalHours(order)} h</strong>
          </div>
          {canHours && (
            <form className="erp-form erp-action-panel" onSubmit={recordHours}>
              <label>
                Labour name
                <input
                  name="person"
                  required
                  maxLength={100}
                  placeholder="Full name"
                  list="labour-names"
                />
              </label>
              <datalist id="labour-names">
                {[
                  ...new Set(
                    state.orders.flatMap((o) => o.hours.map((h) => h.person)),
                  ),
                ].map((n) => (
                  <option key={n}>{n}</option>
                ))}
              </datalist>
              <label>
                Work date
                <input
                  type="date"
                  name="date"
                  defaultValue={state.persistent && !state.clientPreview ? localDate() : "2026-11-02"}
                  required
                />
              </label>
              <label>
                Hours worked
                <input
                  type="number"
                  name="hours"
                  min="0.01"
                  step="0.01"
                  required
                  placeholder="e.g. 7.5"
                />
              </label>
              <div className="erp-align-end">
                <button className="erp-btn primary">Record hours</button>
              </div>
              <p className="erp-field-note full">
                Separate entries are preserved. Supervisor/Operator duplicate
                handling remains a business decision.
              </p>
            </form>
          )}
          {order.hours.length ? (
            <div className="erp-table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Labour person</th>
                    <th>Work date</th>
                    <th>Hours</th>
                    <th>Recorded by</th>
                  </tr>
                </thead>
                <tbody>
                  {[...order.hours].reverse().map((h) => (
                    <tr key={h.id}>
                      <td>
                        <strong>{h.person}</strong>
                      </td>
                      <td>{dateLabel(h.date)}</td>
                      <td>{h.hours} h</td>
                      <td>{employee(h.actorId).name}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <Empty
              title="No labour hours yet"
              detail="Recorded entries will show the person, work date, hours and recording employee."
            />
          )}
        </>
      )}
      {tab === "History" && (
        <>
          <div className="erp-section-heading">
            <div>
              <h3>Assignments & forwarding</h3>
              <p>
                A clear record of individual responsibility and stage handoffs.
              </p>
            </div>
          </div>
          <h4 className="erp-subheading">Employee assignments</h4>
          <div className="erp-timeline">
            {[...order.assignments].reverse().map((a) => (
              <div className="erp-timeline-item" key={a.id}>
                <span className="erp-timeline-dot" />
                <div>
                  <strong>
                    {employee(a.employeeId).name}{" "}
                    <span className="erp-muted">· {a.stage}</span>
                  </strong>
                  <p>
                    Assigned by {employee(a.assignedBy).name} ·{" "}
                    {shortTime(a.at)}
                  </p>
                  <small>
                    {a.endedAt
                      ? `Ended ${shortTime(a.endedAt)}`
                      : "Current responsibility"}
                  </small>
                </div>
              </div>
            ))}
          </div>
          <h4 className="erp-subheading">Reported issues</h4>
          {order.issues.length ? (
            order.issues.map((issue) => (
              <article className="erp-issue-card" key={issue.id}>
                <strong>{employee(issue.actorId).name}</strong>
                <p>{issue.description}</p>
                <small>{shortTime(issue.at)}</small>
              </article>
            ))
          ) : (
            <p className="erp-muted">No issues reported for this Work Order.</p>
          )}
          <h4 className="erp-subheading">Stage transfers</h4>
          {order.transfers.length ? (
            <div className="erp-timeline">
              {[...order.transfers].reverse().map((t) => (
                <div className="erp-timeline-item" key={t.id}>
                  <span className="erp-timeline-dot" />
                  <div>
                    <strong>
                      {t.action === "Reforward" ? "Reforward · " : "Forward · "}
                      {roleLabel(t.from)} → {roleLabel(t.to)}
                    </strong>
                    <p>
                      {employee(t.actorId).name}{" "}
                      {t.action === "Reforward" ? "reforwarded" : "forwarded"}{" "}
                      to {employee(t.recipientId).name}
                    </p>
                    {t.remarks && (
                      <p className="erp-transfer-remarks">{t.remarks}</p>
                    )}
                    <small>
                      {shortTime(t.at)} ·{" "}
                      {t.action === "Reforward"
                        ? "Time with previous employee:"
                        : "Previous stage:"}{" "}
                      {durationLabel(t.elapsedMinutes ?? 0)}
                      {t.fromEmployeeId &&
                        ` with ${employee(t.fromEmployeeId).name}`}
                    </small>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="erp-muted">
              No recorded transfers in this sample yet.
            </p>
          )}
        </>
      )}
    </Modal>
  );
}
