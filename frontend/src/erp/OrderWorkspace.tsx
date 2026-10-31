import { useEffect, useRef, useState } from "react";
import type { Dispatch, FormEvent } from "react";
import {
  can,
  currentRevision,
  dateLabel,
  drawingStatus,
  employee,
  employees,
  fileFormats,
  fileFormatLabels,
  isAssigned,
  shortTime,
  suggestWorkOrderNumber,
  totalHours,
  validFile,
} from "./model";
import type {
  Action,
  Attachment,
  Billing,
  Employee,
  Stage,
  State,
  WorkOrder,
} from "./model";
import { Badge, Empty, Icon, Modal } from "./ui";
function FilePreview({ file }: { file: Attachment }) {
  const anchor = useRef<HTMLAnchorElement>(null);
  const image = useRef<HTMLImageElement>(null);
  useEffect(() => {
    if (!file.file) return;
    const url = URL.createObjectURL(file.file);
    if (anchor.current) anchor.current.href = url;
    if (image.current) image.current.src = url;
    return () => URL.revokeObjectURL(url);
  }, [file.file]);
  return (
    <div className="erp-attachment">
      <Icon name="file" />
      <div>
        <strong>{file.name}</strong>
        <small>
          {file.file
            ? `${(file.size / 1024).toFixed(1)} KB · browser memory only`
            : "Fictional sample · no source file attached"}
        </small>
        {file.file && (
          <a ref={anchor} download={file.name}>
            Download selected file
          </a>
        )}
      </div>
      {file.file && file.type.startsWith("image/") && (
        <img ref={image} alt={`Preview of ${file.name}`} />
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
  const [adding, setAdding] = useState(false);
  const [project, setProject] = useState(state.projects[0]);
  const [number, setNumber] = useState(() =>
    suggestWorkOrderNumber(state.orders),
  );
  const [formError, setFormError] = useState("");
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (!number.trim()) {
      setFormError("Enter a Work Order number.");
      return;
    }
    if (
      state.orders.some(
        (o) => o.id.toLowerCase() === number.trim().toLowerCase(),
      )
    ) {
      setFormError(
        "This Work Order number already exists. Please enter a different number.",
      );
      return;
    }
    if (String(f.get("due")) < String(f.get("start"))) {
      setFormError("Due date must not precede start date.");
      return;
    }
    dispatch({
      type: "create",
      actorId: actor.id,
      order: {
        workOrderNumber: number,
        project,
        po: String(f.get("po") ?? ""),
        dc: String(f.get("dc") ?? ""),
        start: String(f.get("start")),
        due: String(f.get("due")),
        priority: f.get("priority") === "Urgent" ? "Urgent" : "Regular",
      },
    });
    onClose();
  }
  return (
    <Modal
      title="Create Work Order"
      kicker="Accounts · new work"
      onClose={onClose}
    >
      <p className="erp-muted">
        Create the work, then follow its drawing and production handoffs.
      </p>
      <form className="erp-form" onSubmit={submit}>
        <label className="full">
          Work Order number
          <div className="erp-inline">
            <input
              aria-label="Work Order number"
              required
              maxLength={80}
              value={number}
              onChange={(e) => {
                setNumber(e.target.value);
                setFormError("");
              }}
            />
            <button
              type="button"
              className="erp-btn secondary"
              onClick={() => {
                setNumber(suggestWorkOrderNumber(state.orders));
                setFormError("");
              }}
            >
              Use next suggestion
            </button>
          </div>
          <small>
            Suggested next number. Edit it to use your own manual numbering.
          </small>
        </label>
        {formError && (
          <p className="erp-form-error full" role="alert">
            {formError}
          </p>
        )}
        <label className="full">
          Project name
          <div className="erp-inline">
            {adding ? (
              <input
                autoFocus
                required
                value={project}
                onChange={(e) => setProject(e.target.value)}
                placeholder="Enter a new project name"
                maxLength={120}
              />
            ) : (
              <select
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
              {adding ? "Select existing" : "+ Add project"}
            </button>
          </div>
        </label>
        <label>
          PO number <small>Optional</small>
          <input name="po" placeholder="e.g. PO-2026-0142" maxLength={80} />
        </label>
        <label>
          DC number <small>Optional</small>
          <input name="dc" placeholder="e.g. DC-2026-0081" maxLength={80} />
        </label>
        <label>
          Start date
          <input type="date" name="start" required defaultValue="2026-10-31" />
        </label>
        <label>
          Due date
          <input type="date" name="due" required defaultValue="2026-11-07" />
        </label>
        <label className="full">
          Priority
          <select name="priority">
            <option>Regular</option>
            <option>Urgent</option>
          </select>
        </label>
        <p className="erp-field-note full">
          Demo routing sends new work to Nisha, the sample Designer. Final
          assignment rules remain for review. PO and DC can be supplied
          independently.
        </p>
        <div className="erp-form-actions full">
          <button type="button" className="erp-btn secondary" onClick={onClose}>
            Cancel
          </button>
          <button className="erp-btn primary">
            <Icon name="plus" size={16} />
            Create Work Order
          </button>
        </div>
      </form>
    </Modal>
  );
}
export function OrderWorkspace({
  order,
  state,
  actor,
  dispatch,
  onClose,
}: {
  order: WorkOrder;
  state: State;
  actor: Employee;
  dispatch: Dispatch<Action>;
  onClose: () => void;
}) {
  const [tab, setTab] = useState("Overview");
  const [files, setFiles] = useState<Attachment[]>(
    order.drawingDraft?.files ?? [],
  );
  const [fileError, setFileError] = useState("");
  const [note, setNote] = useState(order.drawingDraft?.note ?? "");
  const [recipient, setRecipient] = useState("operator-a");
  const [destination, setDestination] = useState<Stage>(
    order.stage === "Operator"
      ? "Fabricator"
      : order.stage === "Fabricator"
        ? "QC"
        : "Accounts",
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
  const drawAction =
    can(state, actor, "drawings") && owns && order.stage === "Designer";
  const canReview =
    can(state, actor, "approve") &&
    order.stage === "MD" &&
    rev &&
    !rev.decision;
  const canAssign =
    can(state, actor, "assign") &&
    order.stage === "Supervisor" &&
    rev?.decision === "Approved";
  const canForward =
    can(state, actor, "forward") &&
    owns &&
    ["Operator", "Fabricator", "QC"].includes(order.stage);
  const canHours =
    can(state, actor, "hours") &&
    ["Supervisor", "Operator"].includes(actor.role);
  const targets = employees.filter((e) => e.role === destination);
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
          <small>RESPONSIBLE EMPLOYEE</small>
          <strong>{employee(order.ownerId).name}</strong>
        </div>
      </div>
      <div className="erp-tabs" role="tablist" aria-label="Work Order sections">
        {["Overview", "Drawings", "Labour hours", "History"].map((t) => (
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
      {tab === "Overview" && (
        <>
          <section className="erp-current-stage">
            <span className="erp-stage-icon">
              <Icon name="flow" size={24} />
            </span>
            <div>
              <small>CURRENT HANDOFF</small>
              <h3>
                {order.stage === "MD"
                  ? "Drawing awaiting MD review"
                  : `${order.stage} workspace`}
              </h3>
              <p>
                {order.stage === "Supervisor"
                  ? "Approved drawing ready. Assign an Operator to begin the next handoff."
                  : `Current responsibility: ${employee(order.ownerId).name}.`}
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
          {canForward && (
            <section className="erp-action-panel">
              <h4>Forward this work</h4>
              <p>
                {order.stage === "Fabricator"
                  ? "Send through Quality Control or directly to Accounts."
                  : "Choose the employee receiving the next handoff."}
              </p>
              <form
                className="erp-form"
                onSubmit={(e) => {
                  e.preventDefault();
                  const f = new FormData(e.currentTarget);
                  submit({
                    type: "forward",
                    actorId: actor.id,
                    id: order.id,
                    to: destination,
                    recipientId: String(f.get("recipient")),
                    remarks: String(f.get("remarks") ?? ""),
                  });
                }}
              >
                <label>
                  Destination
                  <select
                    aria-label="Forward destination"
                    value={destination}
                    onChange={(e) => setDestination(e.target.value as Stage)}
                  >
                    {(order.stage === "Operator"
                      ? ["Fabricator"]
                      : order.stage === "Fabricator"
                        ? ["QC", "Accounts"]
                        : ["Accounts"]
                    ).map((t) => (
                      <option key={t}>{t}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Receiving employee
                  <select
                    key={destination}
                    name="recipient"
                    aria-label="Receiving employee"
                  >
                    {targets.map((e) => (
                      <option value={e.id} key={e.id}>
                        {e.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="full">
                  Handoff remarks <small>Optional</small>
                  <textarea
                    name="remarks"
                    rows={2}
                    placeholder="Add instructions for the receiving employee"
                  />
                </label>
                <div className="full erp-form-actions">
                  <button className="erp-btn primary">
                    Forward to {destination}
                    <Icon name="arrow" size={16} />
                  </button>
                </div>
              </form>
            </section>
          )}
          {order.stage === "Accounts" && (
            <section className="erp-action-panel">
              <h4>Billing / DC status</h4>
              <p>A DC reference does not mean an invoice has been completed.</p>
              {can(state, actor, "billing") ? (
                <form
                  className="erp-form"
                  onSubmit={(e) => {
                    e.preventDefault();
                    submit({
                      type: "billing",
                      actorId: actor.id,
                      id: order.id,
                      billing,
                    });
                  }}
                >
                  <div className="full erp-check-row">
                    <label>
                      <input
                        type="checkbox"
                        checked={billing.billing}
                        onChange={(e) =>
                          setBilling({ ...billing, billing: e.target.checked })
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
                    DC invoice status
                    <select
                      aria-label="DC invoice status"
                      disabled={!billing.dc}
                      value={billing.dc ? billing.invoice : "Not recorded"}
                      onChange={(e) =>
                        setBilling({
                          ...billing,
                          invoice: e.target.value as Billing["invoice"],
                        })
                      }
                    >
                      <option>Not recorded</option>
                      <option>Pending</option>
                      <option>Completed</option>
                    </select>
                  </label>
                  <div className="full erp-form-actions">
                    <button className="erp-btn primary">
                      Save Accounts status
                    </button>
                  </div>
                </form>
              ) : (
                <div className="erp-detail-grid">
                  <p>
                    Billed: <strong>{order.billing.billed}</strong>
                  </p>
                  <p>
                    DC invoice:{" "}
                    <strong>
                      {order.billing.dc
                        ? order.billing.invoice
                        : "Not applicable"}
                    </strong>
                  </p>
                </div>
              )}
            </section>
          )}
          {!canAssign && !canForward && order.stage !== "Accounts" && (
            <div className="erp-info-note">
              <Icon name="shield" size={17} />
              <p>
                {drawAction || canReview
                  ? "Open the Drawings tab to take the next action."
                  : "Actions appear for the employee responsible for this stage, with the relevant demo capability."}
              </p>
            </div>
          )}
        </>
      )}
      {tab === "Drawings" && (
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
                <FilePreview key={f.id} file={f} />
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
                    CAD drawings, documents and images · browser memory only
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
                <div className="full erp-form-actions">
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
          {canReview && (
            <section className="erp-action-panel">
              <h4>MD drawing review</h4>
              <label className="erp-label">
                Review note
                <textarea
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="Required when requesting changes"
                  rows={3}
                />
              </label>
              <div className="erp-form-actions">
                <button
                  className="erp-btn secondary"
                  disabled={!note.trim()}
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
                  Request changes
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
      {tab === "Labour hours" && (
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
                  defaultValue="2026-10-31"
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
          <h4 className="erp-subheading">Stage transfers</h4>
          {order.transfers.length ? (
            <div className="erp-timeline">
              {[...order.transfers].reverse().map((t) => (
                <div className="erp-timeline-item" key={t.id}>
                  <span className="erp-timeline-dot" />
                  <div>
                    <strong>
                      {t.from} → {t.to}
                    </strong>
                    <p>
                      {employee(t.actorId).name} forwarded to{" "}
                      {employee(t.recipientId).name}
                    </p>
                    {t.remarks && (
                      <p className="erp-transfer-remarks">{t.remarks}</p>
                    )}
                    <small>{shortTime(t.at)}</small>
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
