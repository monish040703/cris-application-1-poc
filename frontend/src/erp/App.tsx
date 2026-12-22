import { ManufacturingBoard } from "./Manufacturing";
import type { ConnectedMode } from "../ConnectedWorkspace";
import { isConnectedOrderEditable } from "../connectedWorkflow";
import { useReducer, useState } from "react";
import type {
  Action,
  Capability,
  Employee,
  Event,
  State,
  WorkOrder,
} from "./model";
import {
  can,
  activeAssignments,
  allowedDestinations,
  allowedReforwardDestinations,
  completed,
  isAssigned,
  roleLabel,
  workStatus,
  capabilities,
  dateLabel,
  employee as lookupEmployee,
  employees as seedEmployees,
  clientPreviewState,
  initialState,
  reducer,
  roles,
  shortTime,
  stages,
  totalHours,
  visibleOrders,
} from "./model";
import { download } from "./export";
import { ForwardOrder } from "./ForwardOrder";
import { CreateOrder, OrderWorkspace } from "./OrderWorkspace";
import { Badge, Empty, Icon, Modal, ConfirmDialog } from "./ui";
import { Employees } from "./Employees";
import { ReportIssue } from "./Issues";
import { BillingBoard } from "./BillingBoard";
import "./erp.css";
type Page =
  | "Dashboard"
  | "Work orders"
  | "Drawing studio"
  | "Production"
  | "Labour hours"
  | "Billing / DC"
  | "Team & access"
  | "Reported issues"
  | "Activity"
  | "Workflow guide";
const nav: { page: Page; icon: string; cap?: Capability }[] = [
  { page: "Dashboard", icon: "grid" },
  { page: "Work orders", icon: "orders" },
  { page: "Drawing studio", icon: "pen", cap: "drawings" },
  { page: "Production", icon: "factory" },
  { page: "Labour hours", icon: "clock", cap: "hours" },
  { page: "Billing / DC", icon: "file", cap: "billing" },
  { page: "Team & access", icon: "users", cap: "access" },
  { page: "Reported issues", icon: "file" },
  { page: "Activity", icon: "clock" },
  { page: "Workflow guide", icon: "flow" },
];
const descriptions: Record<Page, string> = {
  Dashboard: "Your people, drawings and production handoffs. All connected.",
  "Work orders": "Every project, reference and next handoff in one place.",
  "Drawing studio":
    "Prepare drawings, review revisions and move approved work forward.",
  Production: "Individual assignments and clear handoffs across the workshop.",
  "Labour hours":
    "Daily effort, recorded against the people and projects that matter.",
  "Billing / DC": "Track billing and invoice completion without assumptions.",
  "Team & access":
    "Demo account — switch employees and configurable demo permissions.",
  "Reported issues":
    "See the issues reported on your Work Orders. MD can see all reported issues.",
  Activity: "Follow the decisions and handoffs behind every Work Order.",
  "Workflow guide":
    "One connected manufacturing workflow. Seven clear responsibilities.",
};
const roleCopy: Record<Employee["role"], [string, string, string]> = {
  MD: [
    "A clear view of every handoff.",
    "Review drawings, follow your team and keep work moving.",
    "Review drawings",
  ],
  Accounts: [
    "Start the work. Close the loop.",
    "Create Work Orders and track Billing / DC when work returns.",
    "Create Work Order",
  ],
  Designer: [
    "Good work starts with a clear drawing.",
    "Prepare your next revision and keep MD feedback in view.",
    "Open drawing studio",
  ],
  Supervisor: [
    "The right work. The right person.",
    "Review approved drawings and assign work to an individual Operator.",
    "Open production",
  ],
  Operator: [
    "Your work, ready for the next step.",
    "Open your assignments, record daily hours and forward to Fabricator.",
    "View my work",
  ],
  Fabricator: [
    "Keep the workshop connected.",
    "Receive from Operator, then forward through QC or directly to Accounts.",
    "Open received work",
  ],
  Production: ["Production Department", "Manage procurement, fitter allocation, Holds and final handoffs.", " Open Production"],
  Procurement: ["Material Procurement", "Complete assigned procurement and return it to Production.", "Open procurement"],
  Fitter: ["Fitter dashboard", "Open your assigned Work Orders, track active time and log labour hours.", "Open work"],
  QC: [
    "A clear handoff to Accounts.",
    "View work received from Fabricator and forward it to Accounts.",
    "Open received work",
  ],
};
function OrderTable({
  orders,
  onOpen,
  onForward,
  forwardableIds,
  people = seedEmployees,
}: {
  orders: WorkOrder[];
  people?: Employee[];
  onOpen: (id: string) => void;
  onForward?: (id: string) => void;
  forwardableIds?: string[];
}) {
  const employee = (id: string) => lookupEmployee(id, people);
  return orders.length ? (
    <div className="erp-table-wrap">
      <table>
        <thead>
          <tr>
            <th>Work order / project</th>
            <th>References</th>
            <th>Current stage / status</th>
            <th>Active task assignees</th>
            <th>Due date</th>
            <th>Priority</th>
            <th>
              <span className="erp-sr-only">Open</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {orders.map((o) => (
            <tr key={o.id}>
              <td>
                <button className="erp-order-link" onClick={() => onOpen(o.id)}>
                  {o.id}
                </button>
                <span className="erp-table-project">{o.project}</span>
                <small>
                  {o.quantity} {o.unit} · {o.projectType}
                </small>
              </td>
              <td>
                <span>{o.po || "PO —"}</span>
                <small>{o.dc || "DC —"}</small>
              </td>
              <td>
                {activeAssignments(o).length > 1 ? (
                  <span className="erp-count">
                    {activeAssignments(o).length} active tasks
                  </span>
                ) : (
                  <Badge stage={o.stage} />
                )}
                <small>{workStatus(o)}</small>
              </td>
              <td>
                <span className="erp-person">
                  <span className="erp-avatar tiny">
                    {employee(o.ownerId).initials}
                  </span>
                  {activeAssignments(o)
                    .map((a) => employee(a.employeeId).name)
                    .join(", ")}
                </span>
              </td>
              <td>{dateLabel(o.due)}</td>
              <td>
                <span className={`erp-priority ${o.priority.toLowerCase()}`}>
                  <i />
                  {o.priority}
                </span>
              </td>
              <td>
                {onForward && forwardableIds?.includes(o.id) && (
                  <button
                    className="erp-row-forward"
                    aria-label={`Forward ${o.id}`}
                    onClick={() => onForward(o.id)}
                  >
                    <Icon name="arrow" size={15} />
                    Forward
                  </button>
                )}
                <button
                  className="erp-icon-btn"
                  aria-label={`Open ${o.id}`}
                  onClick={() => onOpen(o.id)}
                >
                  <Icon name="chevron" size={17} />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  ) : (
    <Empty
      title="No matching Work Orders"
      detail="Try a different search or stage, or switch to an employee with assigned work."
    />
  );
}
function Activity({
  events,
  onOpen,
  people = seedEmployees,
}: {
  events: Event[];
  onOpen: (id: string) => void;
  people?: Employee[];
}) {
  const employee = (id: string) => lookupEmployee(id, people);
  if (!events.length)
    return (
      <Empty
        title="No activity yet"
        detail="Your task updates, issues and forwarding history will appear here as work progresses."
      />
    );
  return (
    <div className="erp-activity">
      {events.map((e) => (
        <div className="erp-activity-item" key={e.id}>
          <span className="erp-avatar small">
            {employee(e.actorId).initials}
          </span>
          <div>
            <strong>{e.category ? `${e.category} · ` : ""}{e.title}</strong>
            <p>
              {e.orderId && (
                <button onClick={() => onOpen(e.orderId!)}>{e.orderId}</button>
              )}{" "}
              {e.detail}
            </p>
            <small>
              {employee(e.actorId).name} · {shortTime(e.at)}
            </small>
          </div>
        </div>
      ))}
    </div>
  );
}
function Workflow({ state }: { state: State }) {
  return (
    <div className="erp-workflow">
      <div className="erp-workflow-main">
        {(
          [
            "Accounts",
            "Designer",
            "MD",
            "Supervisor",
            "Operator",
            "Fabricator",
          ] as const
        ).map((s, i) => (
          <div className="erp-flow-node" key={s}>
            <span>{String(i + 1).padStart(2, "0")}</span>
            <h3>{s}</h3>
            <p>
              {
                {
                  Accounts: "Create Work Order",
                  Designer: "Submit drawing",
                  MD: "Review drawing",
                  Supervisor: "Assign Operator",
                  Operator: "Daily hours & handoff",
                  Fabricator: "Choose onward route",
                }[s]
              }
            </p>
            <small>
              {s === "Accounts"
                ? "Accountant chooses MD or Designer"
                : `${state.orders.filter((o) => o.stage === s).length} currently at stage`}
            </small>
            {i < 5 && <Icon name="arrow" size={18} />}
          </div>
        ))}
      </div>
      <div className="erp-route-options">
        <div>
          <Icon name="flow" />
          <strong>Fabricator → QC → Accounts</strong>
          <p>QC receives work and forwards it to Accounts.</p>
        </div>
        <div>
          <Icon name="arrow" />
          <strong>Operator / Fabricator → Accounts</strong>
          <p>Direct route for Billing / DC handling.</p>
        </div>
        <div>
          <Icon name="reset" />
          <strong>MD requests changes → Designer</strong>
          <p>Revise and resubmit. Earlier revisions remain available.</p>
        </div>
      </div>
      <div className="erp-info-note">
        <Icon name="shield" />
        <p>
          Only an approved drawing proceeds to Supervisor. No additional QC
          inspection fields or approval stages are introduced.
        </p>
      </div>
    </div>
  );
}
const capabilityLabels: Record<Capability, string> = {
  allWork: "View all work",
  drawings: "Drawings",
  assign: "Assign Operator",
  hours: "Labour hours",
  forward: "Forward work",
  reforward: "Reforward work",
  billing: "Billing / DC",
  create: "Create work",
  approve: "Approve drawings",
  export: "CSV / Excel",
  access: "Manage access",
  reportIssue: "Report issues",
  holdApproval: "Decide Holds",
  viewWork: "View assigned work",
  viewDrawing: "View drawings",
  reports: "View reports",
  edit: "Edit work",
  profit: "View Profit",
  netProfit: "View Net Profit",
};
type PreviewMode = {
  state: State;
  actorId: string;
  action: (action: Action) => void;
  signOut: () => void;
};

export default function ErpApp({
  remote, preview, previousDemo = false,
}: { remote?: ConnectedMode; preview?: PreviewMode; previousDemo?: boolean } = {}) {
  const [localState, reduce] = useReducer(reducer, undefined, () =>
    remote?.state ?? preview?.state ?? (previousDemo ? initialState() : clientPreviewState()),
  );
  const state = remote?.state ?? preview?.state ?? localState;
  const apply = (action: Action) =>
    remote ? remote.action(action) : preview ? preview.action(action) : reduce(action);
  const [confirmation, setConfirmation] = useState<{
    action: Action;
    title: string;
    description: string;
  } | null>(null);
  const dispatch = (action: Action) => {
    const significant = [
      "review",
      "assign",
      "billing",
      "grant",
      "userGrant",
      "createEmployee",
      "updateEmployee",
    ].includes(action.type);
    if (significant && !action.requestId) {
      setConfirmation({
        action: {
          ...action,
          requestId: action.requestId ?? crypto.randomUUID(),
        },
        title:
          action.type === "billing"
            ? "Save invoice status?"
            : action.type === "review"
              ? "Confirm drawing decision?"
              : action.type === "assign"
                ? "Assign this Operator?"
                : remote
                  ? "Confirm access change?"
                  : "Confirm demo account change?",
        description:
          action.type === "billing" && action.billing.invoice === "Completed"
            ? "The invoice will be marked completed and this Work Order will move to Completed Work Orders."
            : action.type === "review"
              ? "Your decision and note will be saved in the drawing history."
              : remote
                ? "This change is checked and saved by the server."
                : "This updates the frontend demo immediately. It does not change real accounts or backend permissions.",
      });
    } else apply(action);
  };
  const employees = state.employees.filter((e) => e.active !== false);
  const employee = (id: string) => lookupEmployee(id, state.employees);
  const [employeeId, setEmployeeId] = useState("md");
  const actor =
    employees.find((e) => e.id === (remote?.actorId ?? preview?.actorId ?? employeeId)) ??
    employees.find((e) => e.role === "MD") ??
    employees[0];
  const [page, setPage] = useState<Page>("Dashboard");
  const [search, setSearch] = useState("");
  const [auditCategory, setAuditCategory] = useState("");
  const [dashboardEmployee, setDashboardEmployee] = useState("");
  const dashboardActor = state.employees.find((person) => person.id === dashboardEmployee);
  const selectableStages = (state.clientPreview || remote) ? ["Designer", "MD", "Production", "Procurement", "Fitter", "QC", "Accounts"] as const : stages;
  const [stage, setStage] = useState("All stages");
  const [priority, setPriority] = useState("All priorities");
  const [selected, setSelected] = useState<string | null>(null);
  const [selectedTab, setSelectedTab] = useState("Overview");
  const [reporting, setReporting] = useState<string | null>(null);
  const [forwarding, setForwarding] = useState<string | null>(null);
  const [reforwarding, setReforwarding] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [menu, setMenu] = useState(false);
  const [reset, setReset] = useState(false);
  const available = visibleOrders(state, actor);
  const manufacturingMode = Boolean(state.clientPreview || remote);
  const orders = available.filter(
    (o) =>
      `${o.id} ${o.project} ${o.po} ${o.dc} ${employee(o.ownerId).name}`
        .toLowerCase()
        .includes(search.toLowerCase()) &&
      (stage === "All stages" || o.stage === stage) &&
      (priority === "All priorities" || o.priority === priority),
  );
  const forwardable = available.filter(
    (o) => allowedDestinations(state, o, actor).length > 0,
  );
  const selectedOrder = available.find((o) => o.id === selected);
  const mine = available.filter((o) => isAssigned(o, actor) && !completed(o));
  const queue =
    actor.role === "MD"
      ? available.filter((o) => o.stage === "MD" && !completed(o))
      : mine;
  const issues = available.flatMap((o) =>
    o.issues.map((issue) => ({ ...issue, order: o })),
  );
  const eventList = state.events.filter(
    (e) =>
      (!state.clientPreview || e.category !== "ADMIN / RBAC" || actor.role === "MD") &&
      (can(state, actor, "allWork") || e.actorId === actor.id ||
        available.some((o) => o.id === e.orderId)),
  );
  const auditEvents = eventList.filter((event) => !auditCategory || event.category === auditCategory
  );
  const pending = available.filter((o) => o.stage === "MD").length;
  const hours = available.reduce((s, o) => s + totalHours(o), 0);
  const canOpenActivity = !["Designer", "Fitter", "QC"].includes(actor.role);
  const pageCapability = nav.find((n) => n.page === page)?.cap;
  const mdReadPage =
    actor.role === "MD" && ["Labour hours", "Billing / DC"].includes(page);
  const actualPage =
    (page === "Activity" && !canOpenActivity) ||
    (pageCapability && !can(state, actor, pageCapability) && !mdReadPage)
      ? "Dashboard"
      : page;
  function navigate(p: Page) {
    setPage(p === "Activity" && !canOpenActivity ? "Dashboard" : p);
    setSearch("");
    setStage("All stages");
    setPriority("All priorities");
    setMenu(false);
  }
  function open(id: string, tab = "Overview") {
    setSelectedTab(tab);
    dispatch({ type: "clear" });
    setSelected(id);
  }
  function primary() {
    if (actor.role === "Accounts" && can(state, actor, "create"))
      setCreating(true);
    else if (queue[0])
      open(
        queue[0].id,
        ["Designer", "MD"].includes(actor.role) ? "Drawings" : "Overview",
      );
    else navigate("Work orders");
  }
  const filtered =
    actualPage === "Drawing studio"
      ? orders.filter((o) => ["Designer", "MD"].includes(o.stage))
      : actualPage === "Production"
        ? orders.filter((o) =>
            ["Supervisor", "Operator", "Fabricator", "QC"].includes(o.stage),
          )
        : actualPage === "Billing / DC"
          ? orders.filter((o) => o.stage === "Accounts")
          : orders;
  const taskInbox =
    mine.length > 0 ? (
      <section className="erp-task-inbox" aria-label="Your assigned tasks">
        <div className="erp-section-heading">
          <div>
            <h2>Your next tasks</h2>
            <p>
              Open a task to see the drawing, shared labour hours and next
              action.
            </p>
          </div>
        </div>
        <div className="erp-task-cards">
          {mine.slice(0, 4).map((o) => (
            <article key={o.id}>
              <div className="erp-row-between">
                <strong>{o.id}</strong>
                <span className={`erp-priority ${o.priority.toLowerCase()}`}>
                  {o.priority}
                </span>
              </div>
              <h3>{o.project}</h3>
              <p>{workStatus(o)}</p>
              <small>
                {o.quantity} {o.unit} · Due {dateLabel(o.due)}
              </small>
              <div className="erp-task-card-actions">
                <button
                  className="erp-btn primary"
                  onClick={() =>
                    open(
                      o.id,
                      actor.role === "Designer" ? "Drawings" : "Overview",
                    )
                  }
                >
                  Open task
                  <Icon name="arrow" size={17} />
                </button>
                {allowedDestinations(state, o, actor).length > 0 && (
                  <button
                    className="erp-btn secondary"
                    onClick={() => setForwarding(o.id)}
                  >
                    Forward
                  </button>
                )}
                {!remote && (
                <button
                  className="erp-btn secondary"
                  disabled={
                    !allowedReforwardDestinations(state, o, actor).length
                  }
                  onClick={() => setReforwarding(o.id)}
                  title={
                    can(state, actor, "reforward")
                      ? "Choose another permitted employee"
                      : "MD has restricted Reforward for this employee"
                  }
                >
                  Reforward
                </button>
                )}
                {can(state, actor, "reportIssue") && (
                  <button
                    className="erp-text-btn"
                    onClick={() => setReporting(o.id)}
                  >
                    Report Issue
                  </button>
                )}
              </div>
            </article>
          ))}
        </div>
      </section>
    ) : (
      <section className="erp-panel erp-task-inbox">
        <Empty
          title="No assigned tasks"
          detail="New work appears here when it is assigned to you. You can review previous work from My Work Orders."
        />
      </section>
    );
  return (
    <div
      className="erp-app"
      data-role={actor.role}
      aria-busy={remote?.busy}
      inert={remote?.busy}
    >
      {menu && (
        <button
          className="erp-scrim"
          onClick={() => setMenu(false)}
          aria-label="Close navigation"
        />
      )}
      <aside className={`erp-sidebar ${menu ? "open" : ""}`}>
        <a
          className="erp-brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            navigate("Dashboard");
          }}
        >
          <span className="erp-brand-mark">
            c<span>+</span>
          </span>
          <div>
            <strong>
              cris<span>.</span>
            </strong>
            <small>MANUFACTURING ERP</small>
          </div>
        </a>
        <div className="erp-workspace-label">
          <span>CE</span>
          <div>
            <strong>Cris Engineering</strong>
            <small>CRIS Manufacturing ERP</small>
          </div>
          <i />
        </div>
        <p className="erp-nav-label">WORKSPACE</p>
        <nav aria-label="Main navigation">
          {nav
            .filter(
              (n) =>
                !n.cap ||
                can(state, actor, n.cap) ||
                (actor.role === "MD" &&
                  ["Labour hours", "Billing / DC"].includes(n.page)),
            )
            .filter(
              (n) =>
                actor.role === "MD" ||
                (manufacturingMode && actor.role === "Production" && n.page === "Production") ||
                !["Workflow guide", "Production"].includes(n.page),
            )
            .filter((n) => n.page !== "Activity" || canOpenActivity)
            .map((n) => (
              <button
                key={n.page}
                className={actualPage === n.page ? "active" : ""}
                aria-current={actualPage === n.page ? "page" : undefined}
                onClick={() => navigate(n.page)}
              >
                <Icon name={n.icon} size={19} />
                <span>
                  {n.page === "Work orders" && actor.role !== "MD"
                    ? "My Work Orders"
                    : n.page === "Team & access"
                      ? "Employees & permissions"
                      : n.page}
                </span>
                {n.page === "Drawing studio" && pending > 0 && <b>{pending}</b>}
              </button>
            ))}
        </nav>
        <div className="erp-sidebar-bottom">
          <div className="erp-sidebar-note">
            <Icon name="flow" size={19} />
            <strong>
              One workflow.
              <br />
              Seven perspectives.
            </strong>
            <p>
              {remote || preview
                ? "Your assigned work and approved handoffs."
                : "Switch employees to explore each responsibility."}
            </p>
            <span>
              {remote || preview ? "EMPLOYEE WORKSPACE" : "INTERACTIVE FRONTEND"}
            </span>
          </div>
          {!remote && !preview && (
            <a className="erp-legacy" href="?legacy=1">
              <Icon name="external" size={16} />
              Original four-role demo
            </a>
          )}
          <div className="erp-sidebar-person">
            <span className="erp-avatar">{actor.initials}</span>
            <div>
              <strong>{actor.name}</strong>
              <small>
                {actor.title ?? roleLabel(actor.role)}
                {!remote && !preview && " · demo account"}
              </small>
            </div>
          </div>
        </div>
      </aside>
      <div className="erp-main">
        <header className="erp-topbar">
          <div className="erp-breadcrumb">
            <button
              className="erp-icon-btn erp-menu"
              aria-label="Open navigation"
              onClick={() => setMenu(!menu)}
            >
              <Icon name="menu" />
            </button>
            <span>Workspace</span>
            <Icon name="chevron" size={12} />
            <strong>{actualPage}</strong>
          </div>
          <div className="erp-topbar-right">
            {forwardable.length > 0 && (
              <button
                className="erp-btn primary erp-header-forward"
                onClick={() => {
                  dispatch({ type: "clear" });
                  setForwarding(forwardable[0].id);
                }}
              >
                <Icon name="arrow" size={15} />
                Forward Work Order
              </button>
            )}
            {can(state, actor, "reportIssue") && available.length > 0 && (
              <button
                className="erp-btn secondary erp-report-top"
                onClick={() => setReporting(available[0].id)}
              >
                Report Issue
              </button>
            )}
            {remote ? (
              <>
                <button
                  className="erp-btn secondary"
                  onClick={remote.refresh}
                  disabled={remote.busy}
                >
                  Refresh
                </button>
                <button className="erp-btn secondary" onClick={remote.signOut}>
                  Sign out
                </button>
              </>
            ) : !preview ? (
              <span className="erp-demo-chip">
                <i />
                DEMO
              </span>
            ) : null}
            <span className="erp-top-divider" />
            <span className="erp-avatar small">{actor.initials}</span>
            <span className="erp-current-role">{actor.role}</span>
          </div>
        </header>
        <main className="erp-content">
          {!remote && (
            <div className="erp-demo-banner">
              <div>
                <Icon name="shield" size={15} />
                <strong>Client Preview</strong>
                <span>
                  Fictional records · Work Order changes reset on refresh
                </span>
              </div>
              <button onClick={() => setReset(true)}>
                <Icon name="reset" size={14} />
                Restore sample records
              </button>
            </div>
          )}
          <div className="erp-page-heading">
            <div>
              <p className="erp-eyebrow">
                CRIS ENGINEERING <span>/</span> {actor.role.toUpperCase()}{" "}
                WORKSPACE
              </p>
              <h1>
                {actualPage === "Dashboard" ? "Workspace overview" : actualPage}
              </h1>
              <p>
                {remote && actualPage === "Team & access"
                  ? "Manage real employee accounts and permissions."
                  : descriptions[actualPage]}
              </p>
            </div>
            {preview ? (
              <div className="erp-preview-identity">
                <strong>{actor.name}</strong>
                <span>{actor.title ?? roleLabel(actor.role)}</span>
                <button className="erp-btn secondary" onClick={preview.signOut}>Sign Out</button>
              </div>
            ) : !remote ? (
              <label className="erp-employee-switch">
                <span>Client Preview — switch employee</span>
                <select
                  aria-label="Demo employee"
                  value={employeeId}
                  onChange={(e) => {
                    setEmployeeId(e.target.value);
                    setDashboardEmployee("");
                    setSelected(null);
                    setForwarding(null);
                    setReforwarding(null);
                    dispatch({ type: "clear" });
                    navigate("Dashboard");
                  }}
                >
                  {employees.map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.name} · {e.title ?? roleLabel(e.role)}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <p>
                Signed in as <strong>{actor.name}</strong>
              </p>
            )}
          </div>
          {state.notice && !selected && (
            <div
              className={`erp-notice ${state.error ? "error" : ""}`}
              role="status"
            >
              <Icon name={state.error ? "close" : "check"} size={17} />
              {state.notice}
              <button
                onClick={() => dispatch({ type: "clear" })}
                aria-label="Dismiss notification"
              >
                <Icon name="close" size={16} />
              </button>
            </div>
          )}
          {state.clientPreview && actualPage === "Dashboard" && actor.role === "MD" && (
            <section className="erp-panel erp-preview-panel">
              <label className="erp-employee-switch">
                View employee dashboard
                <select value={dashboardEmployee} onChange={(event) => setDashboardEmployee(event.target.value)}>
                  <option value="">MD dashboard</option>
                  {employees.filter((person) => person.id !== actor.id).map((person) =>
                    <option key={person.id} value={person.id}>{person.name} · {roleLabel(person.role)}</option>)}
                </select>
              </label>
              {dashboardActor && (["Production", "Procurement", "Fitter", "QC"].includes(dashboardActor.role)
                ? <ManufacturingBoard key={dashboardActor.id} state={state} actor={dashboardActor} orders={available} open={open} />
                : <OrderTable orders={available.filter((order) => isAssigned(order, dashboardActor))} onOpen={open} people={state.employees} />)}
            </section>
          )}
          {manufacturingMode && actualPage === "Dashboard" &&
            ["Production", "Procurement", "QC", "Fitter"].includes(actor.role) &&
            <ManufacturingBoard state={state} actor={actor} orders={available} open={open} dispatch={dispatch} />}
          {actualPage === "Dashboard" && !(manufacturingMode && (dashboardActor || ["Production", "Procurement", "QC", "Fitter"].includes(actor.role))) && (
            <>
              {!["MD", "Accounts"].includes(actor.role) && taskInbox}
              <section className="erp-hero">
                <div>
                  <p className="erp-eyebrow">
                    {actor.role === "MD"
                      ? "CONNECTED OPERATIONS"
                      : "YOUR DAILY WORKSPACE"}
                  </p>
                  <h2>{(state.clientPreview ? ({ MD: "Review drawings and track every handoff", Accounts: "Create and close Work Orders", Designer: "Prepare drawings for MD approval" } as Partial<Record<Employee["role"], string>>)[actor.role] : undefined) ?? roleCopy[actor.role][0]}</h2>
                  <p>{roleCopy[actor.role][1]}</p>
                  <button className="erp-btn hero" onClick={primary}>
                    {actor.role === "Accounts" && can(state, actor, "create")
                      ? "Create Work Order"
                      : queue.length
                        ? actor.role === "MD"
                          ? "Open next drawing review"
                          : "Open my next task"
                        : "View Work Orders"}
                    <Icon name="arrow" size={17} />
                  </button>
                </div>
                <div className="erp-hero-diagram" aria-hidden="true">
                  <div className="erp-hero-label">WORK ORDER JOURNEY</div>
                  <div className="erp-hero-step">
                    <Icon name="file" />
                    <span>Drawing</span>
                    <i>01</i>
                  </div>
                  <div className="erp-hero-step">
                    <Icon name="shield" />
                    <span>Approval</span>
                    <i>02</i>
                  </div>
                  <div className="erp-hero-step">
                    <Icon name="factory" />
                    <span>Production</span>
                    <i>03</i>
                  </div>
                  <div className="erp-hero-caption">
                    <i />
                    Every handoff, connected.
                  </div>
                </div>
              </section>
              <section className="erp-stats" aria-label="Workspace statistics">
                {[
                  {
                    label: can(state, actor, "allWork")
                      ? "Visible Work Orders"
                      : "My Work Orders",
                    value: available.length,
                    detail: can(state, actor, "allWork")
                      ? "Across the manufacturing workflow"
                      : "Current and previous assignments",
                    icon: "orders",
                  },
                  {
                    label:
                      actor.role === "MD"
                        ? "Awaiting MD review"
                        : "My current queue",
                    value: actor.role === "MD" ? pending : mine.length,
                    detail:
                      actor.role === "MD"
                        ? "Drawing decisions needing attention"
                        : "Assigned to you right now",
                    icon: "pen",
                  },
                  {
                    label: "Urgent Work Orders",
                    value: available.filter((o) => o.priority === "Urgent")
                      .length,
                    detail: "Priority explicitly set to Urgent",
                    icon: "spark",
                  },
                  {
                    label: "Recorded labour hours",
                    value: hours.toLocaleString("en-IN"),
                    detail: "Total recorded on visible work",
                    icon: "clock",
                  },
                ].map((s, i) => (
                  <article className="erp-stat" key={s.label}>
                    <div>
                      <span>{s.label}</span>
                      <span className={`erp-stat-icon tone-${i}`}>
                        <Icon name={s.icon} />
                      </span>
                    </div>
                    <strong>{s.value}</strong>
                    <p>{s.detail}</p>
                  </article>
                ))}
              </section>
              {["MD", "Accounts"].includes(actor.role) && taskInbox}
              {issues.length > 0 && (
                <div className="erp-info-note">
                  <Icon name="file" />
                  <div>
                    <strong>
                      {issues.length} reported issue
                      {issues.length === 1 ? "" : "s"} on visible work
                    </strong>
                    <p>{issues[0].description}</p>
                    <button
                      className="erp-text-btn"
                      onClick={() => navigate("Reported issues")}
                    >
                      View reported issues
                    </button>
                  </div>
                </div>
              )}
              <div className="erp-dashboard-grid">
                <section className="erp-panel">
                  <div className="erp-panel-heading">
                    <div>
                      <h2>
                        {actor.role === "MD"
                          ? "Work Order register"
                          : "My work & handoffs"}
                        <span className="erp-heading-count">
                          {available.length}
                        </span>
                      </h2>
                      <p>A clear view of responsibility and the next stage.</p>
                    </div>
                    <button
                      className="erp-text-btn"
                      onClick={() => navigate("Work orders")}
                    >
                      View all
                      <Icon name="arrow" size={15} />
                    </button>
                  </div>
                  <OrderTable
                    people={state.employees}
                    orders={available.slice(0, 5)}
                    onOpen={open}
                  />
                </section>
                <section className="erp-panel erp-attention">
                  <div className="erp-panel-heading">
                    <div>
                      <h2>
                        {actor.role === "MD"
                          ? "Needs your attention"
                          : "Your action queue"}
                      </h2>
                      <p>
                        {queue.length} item{queue.length !== 1 ? "s" : ""} in
                        your current queue
                      </p>
                    </div>
                    <span className="erp-attention-count">{queue.length}</span>
                  </div>
                  {queue.length ? (
                    queue.slice(0, 4).map((o) => (
                      <button
                        className="erp-queue-card"
                        key={o.id}
                        onClick={() => open(o.id)}
                      >
                        <div>
                          <span>{o.id}</span>
                          <span
                            className={`erp-priority ${o.priority.toLowerCase()}`}
                          >
                            {o.priority}
                          </span>
                        </div>
                        <strong>{o.project}</strong>
                        <p>
                          {o.stage === "MD"
                            ? "Drawing ready for review"
                            : `${o.stage} · assigned to you`}
                        </p>
                        <span className="erp-queue-link">
                          Open workspace
                          <Icon name="arrow" size={15} />
                        </span>
                      </button>
                    ))
                  ) : (
                    <Empty
                      title="Your queue is clear"
                      detail="New assignments will appear here."
                    />
                  )}
                </section>
              </div>
              <div className="erp-bottom-grid">
                <section className="erp-panel">
                  <div className="erp-panel-heading">
                    <div>
                      <h2>Workflow at a glance</h2>
                      <p>Stage counts, not quantity-based progress.</p>
                    </div>
                    <button
                      className="erp-text-btn"
                      onClick={() => navigate("Workflow guide")}
                    >
                      View workflow
                      <Icon name="arrow" size={15} />
                    </button>
                  </div>
                  <div className="erp-stage-strip">
                    {selectableStages.map((s, i) => (
                      <button
                        key={s}
                        onClick={() => {
                          navigate("Work orders");
                          setStage(s);
                        }}
                      >
                        <span className={i === 1 ? "review" : ""}>
                          {available.filter((o) => o.stage === s).length}
                        </span>
                        <strong>{s === "MD" ? "MD review" : roleLabel(s)}</strong>
                        <small>
                          {s === "Accounts" ? "Final stage" : "Work Orders"}
                        </small>
                      </button>
                    ))}
                  </div>
                </section>
                {canOpenActivity && (
                  <section className="erp-panel">
                    <div className="erp-panel-heading">
                      <div>
                        <h2>Recent activity</h2>
                        <p>People and decisions behind the work.</p>
                      </div>
                      <button
                        className="erp-text-btn"
                        onClick={() => navigate("Activity")}
                      >
                        View all
                        <Icon name="arrow" size={15} />
                      </button>
                    </div>
                    <Activity
                      people={state.employees}
                      events={eventList.slice(0, 3)}
                      onOpen={open}
                    />
                  </section>
                )}
              </div>
            </>
          )}
          {["Work orders", "Drawing studio", "Production"].includes(
            actualPage,
          ) && !(manufacturingMode && actualPage === "Production") && (
            <>
              <section className="erp-panel">
                <div className="erp-panel-heading">
                  <div>
                    <h2>
                      {actualPage === "Production"
                        ? "Workshop handoffs"
                        : actualPage === "Drawing studio"
                          ? "Drawings & review queue"
                          : actualPage === "Billing / DC"
                            ? "Received by Accounts"
                            : "Work Order register"}
                      <span className="erp-heading-count">
                        {filtered.length}
                      </span>
                    </h2>
                    <p>
                      {actualPage === "Billing / DC"
                        ? "DC does not automatically indicate an issued or completed invoice."
                        : "Select a Work Order to open its details and available actions."}
                    </p>
                  </div>
                  <div className="erp-toolbar-actions">
                    {can(state, actor, "export") && (!state.clientPreview || can(state, actor, "reports")) && (
                      <>
                        <button
                          className="erp-btn secondary"
                          onClick={() =>
                            remote
                              ? remote.export("csv", filtered)
                              : download(filtered, "csv", state.employees)
                          }
                        >
                          <Icon name="download" size={15} />
                          CSV
                        </button>
                        <button
                          className="erp-btn secondary"
                          onClick={() =>
                            remote
                              ? remote.export("xlsx", filtered)
                              : download(filtered, "xlsx", state.employees)
                          }
                        >
                          Excel
                        </button>
                      </>
                    )}
                    {can(state, actor, "create") && (
                      <button
                        className="erp-btn primary"
                        onClick={() => setCreating(true)}
                      >
                        <Icon name="plus" size={16} />
                        Create Work Order
                      </button>
                    )}
                  </div>
                </div>
                <div className="erp-list-toolbar">
                  <label className="erp-search">
                    <Icon name="search" size={18} />
                    <input
                      aria-label="Search Work Orders"
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder="Search orders, projects, PO or DC…"
                    />
                  </label>
                  <select
                    aria-label="Filter by stage"
                    value={stage}
                    onChange={(e) => setStage(e.target.value)}
                  >
                    <option>All stages</option>
                    {selectableStages.map((s) => (
                      <option key={s}>{s}</option>
                    ))}
                  </select>
                  <select
                    aria-label="Filter by priority"
                    value={priority}
                    onChange={(e) => setPriority(e.target.value)}
                  >
                    <option>All priorities</option>
                    <option>Regular</option>
                    <option>Urgent</option>
                  </select>
                </div>
                <OrderTable
                  people={state.employees}
                  orders={filtered}
                  onOpen={open}
                  forwardableIds={forwardable.map((o) => o.id)}
                  onForward={
                    forwardable.length
                      ? (id) => {
                          if (forwardable.some((o) => o.id === id))
                            setForwarding(id);
                          else open(id);
                        }
                      : undefined
                  }
                />
              </section>
              <p className="erp-list-caption">
                {filtered.length} Work Orders · Your employee view: {actor.name}
              </p>
            </>
          )}
          {manufacturingMode && (actualPage === "Production" || actualPage === "Billing / DC") &&
            <ManufacturingBoard state={state} actor={actualPage === "Billing / DC" && actor.role === "MD" ? { ...actor, role: "Accounts" } : actor} orders={available} open={open} dispatch={dispatch} />}
          {actualPage === "Billing / DC" && !manufacturingMode && (
            <BillingBoard
              orders={available}
              state={state}
              actor={actor}
              dispatch={dispatch}
              onOpen={open}
            />
          )}
          {actualPage === "Reported issues" && (
            <section className="erp-panel">
              <div className="erp-panel-heading">
                <div>
                  <h2>Reported issues</h2>
                  <p>
                    Every issue is linked to its Work Order and reporting
                    employee. No extra escalation stages.
                  </p>
                </div>
                {can(state, actor, "reportIssue") && available.length > 0 && (
                  <button
                    className="erp-btn primary"
                    onClick={() => setReporting(available[0].id)}
                  >
                    Report Issue
                  </button>
                )}
              </div>
              {issues.length ? (
                <div className="erp-issues-list">
                  {issues.map((issue) => (
                    <article className="erp-issue-card" key={issue.id}>
                      <div className="erp-row-between">
                        <button
                          className="erp-order-link"
                          onClick={() => open(issue.order.id, "History")}
                        >
                          {issue.order.id} · {issue.order.project}
                        </button>
                        <small>{shortTime(issue.at)}</small>
                      </div>
                      <p>{issue.description}</p>
                      <small>Reported by {employee(issue.actorId).name}</small>
                    </article>
                  ))}
                </div>
              ) : (
                <Empty
                  title="No issues reported"
                  detail="Use Report Issue on any relevant task. The MD and employees who can view that Work Order will see the report here."
                />
              )}
            </section>
          )}
          {actualPage === "Labour hours" && (
            <section className="erp-panel">
              <div className="erp-panel-heading">
                <div>
                  <h2>Daily labour register</h2>
                  <p>
                    Open a Work Order to record hours. Labour people do not
                    require ERP accounts.
                  </p>
                </div>
                <span className="erp-count">{hours} h recorded</span>
              </div>
              {available.some((o) => o.hours.length) ? (
                <div className="erp-table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Work Order / project</th>
                        <th>Labour person</th>
                        <th>Work date</th>
                        <th>Hours</th>
                        <th>Recorded by</th>
                      </tr>
                    </thead>
                    <tbody>
                      {available.flatMap((o) =>
                        o.hours.map((h) => (
                          <tr key={h.id}>
                            <td>
                              <button
                                className="erp-order-link"
                                onClick={() => open(o.id)}
                              >
                                {o.id}
                              </button>
                              <small>{o.project}</small>
                            </td>
                            <td>
                              <strong>{h.person}</strong>
                            </td>
                            <td>{dateLabel(h.date)}</td>
                            <td>{h.hours} h</td>
                            <td>{employee(h.actorId).name}</td>
                          </tr>
                        )),
                      )}
                    </tbody>
                  </table>
                </div>
              ) : (
                <Empty
                  title="No hours recorded"
                  detail="Open a visible Work Order and choose its Labour hours tab."
                />
              )}
              <div className="erp-panel-heading">
                <h3>Available Work Orders</h3>
              </div>
              <OrderTable
                people={state.employees}
                orders={available}
                onOpen={open}
              />
            </section>
          )}
          {actualPage === "Team & access" &&
            (remote ? (
              remote.adminPanel
            ) : (
              <>
                <div className="erp-info-note">
                  <Icon name="shield" />
                  <p>
                    <strong>Presentation settings only.</strong> These controls
                    change demo capabilities and visibility in this browser.
                    Real RBAC requires backend enforcement; no login or security
                    implementation is included.
                  </p>
                </div>
                <Employees state={state} actor={actor} dispatch={dispatch} />
                <details className="erp-advanced">
                  <summary>Advanced settings: role defaults</summary>
                  <section className="erp-panel erp-access-panel">
                    <div className="erp-panel-heading">
                      <div>
                        <h2>Role capabilities</h2>
                        <p>
                          Viewing, editing and approval are separate. Changes
                          are session-only.
                        </p>
                      </div>
                    </div>
                    <div className="erp-table-wrap">
                      <table className="erp-access-table">
                        <thead>
                          <tr>
                            <th>Capability</th>
                            {roles.filter((r) => !["Production", "Procurement", "Fitter"].includes(r)).map((r) => (
                              <th key={r}>{r}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {capabilities.map((cap) => (
                            <tr key={cap}>
                              <td>
                                <strong>{capabilityLabels[cap]}</strong>
                              </td>
                              {roles.map((role) => (
                                <td key={role}>
                                  <input
                                    type="checkbox"
                                    aria-label={`${role}: ${capabilityLabels[cap]}`}
                                    checked={state.grants[role].includes(cap)}
                                    disabled={
                                      (role === "MD" && cap === "access") ||
                                      (role !== "MD" &&
                                        ["approve", "access"].includes(cap))
                                    }
                                    onChange={(e) =>
                                      dispatch({
                                        type: "grant",
                                        actorId: actor.id,
                                        role,
                                        capability: cap,
                                        enabled: e.target.checked,
                                      })
                                    }
                                  />
                                </td>
                              ))}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                    <p className="erp-panel-note">
                      Capabilities do not bypass workflow-stage or
                      individual-assignment checks. Profit/net-profit data and
                      finance calculations are not part of this frontend.
                    </p>
                  </section>
                </details>
              </>
            ))}
          {actualPage === "Activity" && (
            <section className="erp-panel">
              <div className="erp-panel-heading">
                <div>
                  <h2>Activity timeline</h2>
                  <p>Actions recorded in this browser session.</p>
                </div>
                <span className="erp-count">{auditEvents.length} events</span>
              </div>
              {state.clientPreview && <div className="erp-list-toolbar">
                <label>Activity category <select value={auditCategory} onChange={(event) => setAuditCategory(event.target.value)}>
                  <option value="">All categories</option>
                  {[...new Set(eventList.flatMap((event) => event.category ? [event.category] : []))].sort()
                    .map((category) => <option key={category}>{category}</option>)}
                </select></label>
              </div>}
              <Activity
                people={state.employees}
                events={auditEvents}
                onOpen={open}
              />
            </section>
          )}
          {actualPage === "Workflow guide" && (remote || state.clientPreview) &&
            <section className="erp-panel erp-preview-panel">
              <h2>Work Order route</h2>
              <ol>
                <li>Accountant creates the Work Order with a PO number, a DC number, or both, then forwards it to Designer.</li>
                <li>Designer uploads CAD files. MD reviews each file and forwards the Work Order to Production with the approved drawings.</li>
                <li>Production sends the Work Order to Material Procurement, which completes its work and returns it to the original Production employee.</li>
                <li>Production assigns a Fitter or team. The Fitter records time and labour, then returns the completed work to Production.</li>
                <li>If QC is needed, Production sends the Work Order to QC. QC records findings and returns it to Production.</li>
                <li>Production forwards the Work Order to Accountant, who enters the final invoice number, DC number, or both and closes it.</li>
              </ol>
            </section>}
          {actualPage === "Workflow guide" && !remote && !state.clientPreview && (
            <section className="erp-panel">
              <div className="erp-panel-heading">
                <div>
                  <h2>From Work Order to Accounts</h2>
                  <p>
                    Confirmed routes, clear responsibilities and preserved
                    handoff history.
                  </p>
                </div>
              </div>
              <Workflow state={state} />
              <div className="erp-responsibilities">
                {roles.filter((r) => !["Production", "Procurement", "Fitter"].includes(r)).map((r) => (
                  <article key={r}>
                    <span>{r}</span>
                    <p>
                      {
                        {
                          MD: "View operations, review drawings, manage employee permissions and export CSV / Excel.",
                          Accounts:
                            "Create Work Orders with independent PO/DC references, project, dates and priority. Record final Billing / DC status.",
                          Designer:
                            "Paste or select drawings, submit to MD, revise after feedback and preserve revision history.",
                          Supervisor:
                            "View approved drawings, assign an individual Operator, add labour names and record hours.",
                          Operator:
                            "View assigned work, reuse shared labour records, report issues and forward to Fabricator or directly to Accounts.",
                          Fabricator:
                            "Receive from Operator; forward through QC or directly to Accounts.",
                          QC: "Receive from Fabricator and forward to Accounts.",
                          Production: "Coordinate manufacturing.",
                          Procurement: "Complete procurement and return to Production.",
                          Fitter: "Track work and return it to Production.",
                        }[r]
                      }
                    </p>
                  </article>
                ))}
              </div>
            </section>
          )}
          <footer className="erp-footer">
            <span>
              <strong>cris.</strong> Engineering, connected.
            </span>
            <span>
              {remote ? (
                "CRIS Engineering ERP · Server-connected workspace"
              ) : (
                <>
                  CRIS Engineering ERP <span>·</span> Client Preview
                </>
              )}
            </span>
          </footer>
        </main>
      </div>
      {confirmation && (
        <ConfirmDialog
          title={confirmation.title}
          description={confirmation.description}
          onClose={() => setConfirmation(null)}
          onConfirm={() => {
            apply(confirmation.action);
            setConfirmation(null);
          }}
        />
      )}
      {reporting && (
        <ReportIssue
          orders={available}
          actor={actor}
          initialId={reporting}
          dispatch={dispatch}
          onClose={() => setReporting(null)}
        />
      )}
      {forwarding && forwardable.length > 0 && (
        <ForwardOrder
          key={`${actor.id}-${forwarding}`}
          orders={forwardable}
          state={state}
          onPrepareDrawing={(id) => {
            setForwarding(null);
            open(id, "Drawings");
          }}
          actor={actor}
          initialId={forwarding}
          dispatch={dispatch}
          onClose={() => setForwarding(null)}
        />
      )}
      {creating && (
        <CreateOrder
          state={state}
          actor={actor}
          dispatch={dispatch}
          onClose={() => setCreating(false)}
        />
      )}
      {selectedOrder && (
        <OrderWorkspace
          key={`${selectedOrder.id}-${actor.id}-${selectedTab}`}
          order={selectedOrder}
          initialTab={selectedTab}
          onForward={() => setForwarding(selectedOrder.id)}
          onReforward={() => setReforwarding(selectedOrder.id)}
          onEdit={
            remote && can(state, actor, "create") && isConnectedOrderEditable(selectedOrder)
              ? () => remote.edit(selectedOrder)
              : undefined
          }
          onIssue={() => setReporting(selectedOrder.id)}
          state={state}
          actor={actor}
          dispatch={dispatch}
          onClose={() => {
            setSelected(null);
            dispatch({ type: "clear" });
          }}
        />
      )}
      {reforwarding && available.some((o) => o.id === reforwarding) && (
        <ForwardOrder
          key={`reforward-${actor.id}-${reforwarding}`}
          mode="reforward"
          orders={available.filter((o) => o.id === reforwarding)}
          state={state}
          actor={actor}
          initialId={reforwarding}
          dispatch={dispatch}
          onPrepareDrawing={(id) => {
            setReforwarding(null);
            open(id, "Drawings");
          }}
          onClose={() => setReforwarding(null)}
        />
      )}
      {!remote && reset && (
        <Modal
          title="Restore the preview workspace?"
          kicker="Restore fictional examples"
          onClose={() => setReset(false)}
        >
          <p className="erp-muted">
            Clear this session's Work Orders, files, review decisions, hours and
            demo permission changes. No database records are affected.
          </p>
          <div className="erp-form-actions">
            <button
              className="erp-btn secondary"
              onClick={() => setReset(false)}
            >
              Keep my changes
            </button>
            <button
              className="erp-btn primary"
              onClick={() => {
                dispatch({ type: "reset" });
                setSelected(null);
                setCreating(false);
                setEmployeeId("md");
                setReset(false);
                navigate("Dashboard");
              }}
            >
              Restore sample records
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}
