export const roles = [
  "MD",
  "Accounts",
  "Designer",
  "Supervisor",
  "Operator",
  "Fabricator",
  "QC",
] as const;
export type Role = (typeof roles)[number];
export type Stage = Exclude<Role, "MD"> | "MD";
export const stages: Stage[] = [
  "Designer",
  "MD",
  "Supervisor",
  "Operator",
  "Fabricator",
  "QC",
  "Accounts",
];
export const capabilities = [
  "allWork",
  "drawings",
  "assign",
  "hours",
  "forward",
  "reforward",
  "billing",
  "create",
  "approve",
  "export",
  "access",
  "reportIssue",
] as const;
export type Capability = (typeof capabilities)[number];
export interface Employee {
  id: string;
  name: string;
  role: Role;
  initials: string;
  active?: boolean;
  title?: string;
}
export const employees: Employee[] = [
  { id: "md", name: "Monish Kumar", role: "MD", initials: "MK" },
  { id: "accounts", name: "Priya Raman", role: "Accounts", initials: "PR" },
  { id: "designer", name: "Nisha Thomas", role: "Designer", initials: "NT" },
  {
    id: "supervisor",
    name: "Suresh Menon",
    role: "Supervisor",
    initials: "SM",
  },
  { id: "operator-a", name: "Arjun Kumar", role: "Operator", initials: "AK" },
  { id: "operator-b", name: "Kiran Raj", role: "Operator", initials: "KR" },
  {
    id: "fabricator",
    name: "Ravi Shankar",
    role: "Fabricator",
    initials: "RS",
  },
  { id: "qc", name: "Divya Nair", role: "QC", initials: "DN" },
];
export const roleLabel = (role: Role) =>
  ({
    MD: "MD / Admin",
    Accounts: "Accountant",
    Designer: "Designer",
    Supervisor: "Supervisor",
    Operator: "Machine Operator",
    Fabricator: "Fabricator / Fitter",
    QC: "Quality Control",
  })[role];
export interface Issue {
  id: string;
  description: string;
  actorId: string;
  at: string;
}
export interface Attachment {
  id: string;
  name: string;
  size: number;
  type: string;
  file?: File;
}
export interface Revision {
  id: string;
  number: number;
  files: Attachment[];
  note: string;
  submittedBy: string;
  at: string;
  decision?: "Approved" | "Changes requested";
  reviewNote?: string;
  reviewedBy?: string;
  reviewedAt?: string;
}
export interface Assignment {
  id: string;
  employeeId: string;
  assignedBy: string;
  stage: Stage;
  at: string;
  endedAt?: string;
}
export interface Transfer {
  action?: "Forward" | "Reforward";
  fromEmployeeId?: string;
  billingReadyBeforeTransfer?: boolean;
  id: string;
  from: Stage;
  to: Stage;
  actorId: string;
  at: string;
  recipientId: string;
  remarks?: string;
  elapsedMinutes?: number;
}
export interface Hours {
  id: string;
  person: string;
  date: string;
  hours: number;
  actorId: string;
  at: string;
}
export interface Billing {
  dcDate?: string;
  billNumber?: string;
  billing: boolean;
  dc: boolean;
  billed: "Not checked" | "Yes" | "No";
  invoice: "Not recorded" | "Pending" | "Completed";
  actorId?: string;
  at?: string;
}
export interface WorkOrder {
  id: string;
  project: string;
  po: string;
  dc: string;
  start: string;
  due: string;
  priority: "Regular" | "Urgent";
  stage: Stage;
  ownerId: string;
  createdBy: string;
  projectType: string;
  quantity: number;
  unit: string;
  billingReady: boolean;
  issues: Issue[];
  revisions: Revision[];
  assignments: Assignment[];
  transfers: Transfer[];
  hours: Hours[];
  billing: Billing;
  drawingDraft?: {
    files: Attachment[];
    note: string;
    savedBy: string;
    at: string;
  };
}
export interface Event {
  id: string;
  actorId: string;
  orderId?: string;
  title: string;
  detail: string;
  at: string;
}
export interface State {
  employees: Employee[];
  userGrants: Record<string, Partial<Record<Capability, boolean>>>;
  handledRequests: string[];
  projectTypes: string[];
  units: string[];
  orders: WorkOrder[];
  projects: string[];
  grants: Record<Role, Capability[]>;
  events: Event[];
  notice: string;
  error: boolean;
}
type Mutation =
  | { type: "reset" }
  | { type: "clear" }
  | {
      type: "create";
      actorId: string;
      order: Pick<
        WorkOrder,
        | "project"
        | "po"
        | "dc"
        | "start"
        | "due"
        | "priority"
        | "projectType"
        | "quantity"
        | "unit"
      > & { workOrderNumber?: string };
    }
  | {
      type: "drawing";
      recipientId?: string;
      actorId: string;
      id: string;
      files: Attachment[];
      note: string;
    }
  | {
      type: "saveDrawingDraft";
      actorId: string;
      id: string;
      files: Attachment[];
      note: string;
    }
  | {
      type: "review";
      actorId: string;
      id: string;
      revisionId: string;
      approve: boolean;
      note: string;
    }
  | { type: "assign"; actorId: string; id: string; employeeId: string }
  | {
      type: "hours";
      actorId: string;
      id: string;
      person: string;
      date: string;
      hours: number;
    }
  | {
      type: "forward";
      actorId: string;
      id: string;
      to: Stage;
      recipientId: string;
      remarks?: string;
    }
  | {
      type: "reforward";
      actorId: string;
      id: string;
      to: Stage;
      recipientId: string;
      remarks?: string;
    }
  | { type: "billing"; actorId: string; id: string; billing: Billing }
  | {
      type: "grant";
      actorId: string;
      role: Role;
      capability: Capability;
      enabled: boolean;
    };
export type Action = (
  | Mutation
  | { type: "issue"; actorId: string; id: string; description: string }
  | { type: "createEmployee"; actorId: string; name: string; role: Role }
  | {
      type: "updateEmployee";
      actorId: string;
      employeeId: string;
      role: Role;
      active: boolean;
    }
  | {
      type: "userGrant";
      actorId: string;
      employeeId: string;
      capability: Capability;
      enabled: boolean | null;
    }
) & { requestId?: string };
export const employee = (
  id: string,
  people: Employee[] = employees,
): Employee =>
  people.find((e) => e.id === id) ?? {
    id,
    name: "Former demo employee",
    role: "Operator",
    initials: "--",
    active: false,
  };
export const totalHours = (order: WorkOrder) =>
  order.hours.reduce((sum, entry) => sum + entry.hours, 0);
export const can = (s: State, e: Employee, c: Capability) => {
  if (
    e.active === false ||
    (e.role !== "MD" && ["access", "approve"].includes(c))
  )
    return false;
  if (e.role === "MD" && c === "access") return true;
  return s.userGrants[e.id]?.[c] ?? s.grants[e.role].includes(c);
};
export const activeAssignments = (o: WorkOrder) =>
  o.assignments.filter((a) => !a.endedAt);
export const isAssigned = (o: WorkOrder, e: Employee) =>
  activeAssignments(o).some((a) => a.employeeId === e.id);
export const stageFor = (o: WorkOrder, e: Employee): Stage =>
  activeAssignments(o).find((a) => a.employeeId === e.id)?.stage ?? o.stage;
export const visibleOrders = (s: State, e: Employee) =>
  e.active === false
    ? []
    : can(s, e, "allWork")
      ? s.orders
      : s.orders.filter(
          (o) =>
            o.createdBy === e.id ||
            o.assignments.some((a) => a.employeeId === e.id),
        );
export const completed = (o: WorkOrder) =>
  o.billingReady && o.billing.invoice === "Completed";
export const workStatus = (o: WorkOrder) =>
  completed(o)
    ? "Completed"
    : o.billingReady
      ? "Invoice pending"
      : currentRevision(o)?.decision === "Changes requested"
        ? "Drawing changes requested"
        : o.stage === "MD" &&
            currentRevision(o) &&
            !currentRevision(o)?.decision
          ? "Drawing awaiting approval"
          : o.stage === "Accounts"
            ? "Choose the first recipient"
            : currentRevision(o)?.decision === "Approved"
              ? "Approved work in progress"
              : "Drawing needed";
export const stageMinutes = (at: string, now = Date.now()) =>
  Math.max(0, Math.floor((now - new Date(at).getTime()) / 60000));
export const durationLabel = (minutes: number) =>
  minutes === 0
    ? "Less than 1 min"
    : minutes < 60
      ? `${minutes} min`
      : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
export const allowedDestinations = (
  s: State,
  o: WorkOrder,
  e: Employee,
): Stage[] => {
  if (
    !can(s, e, "forward") ||
    completed(o) ||
    !(isAssigned(o, e) || e.role === "MD")
  )
    return [];
  if (e.role !== "MD" && stageFor(o, e) !== e.role) return [];
  const stage = stageFor(o, e),
    approved = currentRevision(o)?.decision === "Approved";
  const paths: Partial<Record<Stage, Stage[]>> = {
    Accounts: o.billingReady ? [] : ["Designer", "MD"],
    Designer: ["MD"],
    MD: approved ? ["Supervisor"] : ["Designer"],
    Supervisor: ["Operator"],
    Operator: ["Fabricator", "Accounts"],
    Fabricator: ["QC", "Accounts"],
    QC: ["Accounts"],
  };
  return (paths[stage] ?? [])
    .filter(
      (to) =>
        !(stage === "Supervisor" && to === "Operator") || can(s, e, "assign"),
    )
    .filter(
      (to) => !(stage === "Designer" && to === "MD") || can(s, e, "drawings"),
    )
    .filter(
      (to) =>
        !["Supervisor", "Operator", "Fabricator", "QC"].includes(to) ||
        approved,
    )
    .filter((to) =>
      s.employees.some((p) => p.role === to && p.active !== false),
    );
};
// Presentation permissions only. Reforward is deliberately not the next-stage route.
export const allowedReforwardDestinations = (
  s: State,
  o: WorkOrder,
  e: Employee,
): Stage[] => {
  if (
    !can(s, e, "reforward") ||
    completed(o) ||
    !isAssigned(o, e) ||
    stageFor(o, e) !== e.role
  )
    return [];
  const approved = currentRevision(o)?.decision === "Approved";
  return stages.filter(
    (to) =>
      (!["Supervisor", "Operator", "Fabricator", "QC"].includes(to) ||
        approved) &&
      s.employees.some(
        (p) =>
          p.role === to &&
          p.active !== false &&
          p.id !== e.id &&
          !isAssigned(o, p),
      ),
  );
};
export const validBillingDate = (value: string) => {
  if (!value) return true;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const date = new Date(`${value}T00:00:00Z`);
  return (
    Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value
  );
};
export const suggestWorkOrderNumber = (orders: WorkOrder[]) =>
  `WO-${
    Math.max(
      1040,
      ...orders
        .map((o) => /^WO-(\d+)$/i.exec(o.id))
        .filter((match): match is RegExpExecArray => match !== null)
        .map((match) => Number(match[1])),
    ) + 1
  }`;
export const currentRevision = (order: WorkOrder) => order.revisions.at(-1);
export const drawingStatus = (order: WorkOrder) =>
  currentRevision(order)?.decision ??
  (order.revisions.length ? "Awaiting review" : "Drawing needed");
export const dateLabel = (date: string) =>
  new Date(`${date}T12:00:00`).toLocaleDateString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
export const shortTime = (at: string) =>
  new Date(at).toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
export const fileFormats = ".pdf,.png,.jpg,.jpeg,.dwg,.dxf,.step,.stp,.stf";
export const fileFormatLabels = [
  "DWG",
  "DXF",
  "STEP",
  "STP",
  "STF",
  "PDF",
  "PNG",
  "JPG / JPEG",
];
export const validFile = (name: string) =>
  /\.(pdf|png|jpe?g|dwg|dxf|step|stp|stf)$/i.test(name);
const snapshot = "2026-10-31T04:30:00Z";
const blankBilling = (): Billing => ({
  billing: false,
  dc: false,
  billed: "Not checked",
  invoice: "Not recorded",
  dcDate: "",
  billNumber: "",
});
export function initialState(): State {
  const projects = [
    "Conveyor support frames",
    "Precision mounting brackets",
    "Control panel enclosures",
    "Stainless steel base plates",
    "Pump skid assemblies",
    "Structural connection cleats",
  ];
  const setup: [Stage, string, string, string][] = [
    ["Operator", "operator-a", "PO-2618", ""],
    ["MD", "md", "PO-0924", "DC-0118"],
    ["Designer", "designer", "", "DC-0120"],
    ["Supervisor", "supervisor", "PO-1830", ""],
    ["Fabricator", "fabricator", "PO-5520", ""],
    ["QC", "qc", "PO-2106", "DC-0109"],
    ["Accounts", "accounts", "", "DC-0105"],
    ["Operator", "operator-b", "PO-2621", ""],
  ];
  const orders = setup.map(([stage, ownerId, po, dc], i): WorkOrder => {
    const id = `WO-${1048 - i}`;
    const revisions: Revision[] =
      stage === "Designer"
        ? []
        : [
            {
              id: `revision-${i}`,
              number: 1,
              files: [
                {
                  id: `file-${i}`,
                  name: `${id}_drawing_rev01.pdf`,
                  size: 148000,
                  type: "application/pdf",
                },
              ],
              note: "Manufacturing drawing submitted for review.",
              submittedBy: "designer",
              at: snapshot,
              ...(stage !== "MD"
                ? {
                    decision: "Approved" as const,
                    reviewedBy: "md",
                    reviewedAt: snapshot,
                    reviewNote: "Drawing approved.",
                  }
                : {}),
            },
          ];
    return {
      id,
      project: projects[i % projects.length],
      po,
      dc,
      start: "2026-10-28",
      due: `2026-11-${String(2 + i).padStart(2, "0")}`,
      priority: i === 0 || i === 3 ? "Urgent" : "Regular",
      stage,
      ownerId,
      createdBy: "accounts",
      projectType: i % 2 ? "Laser Cutting" : "Fabrication",
      quantity: i % 2 ? 250 : 80,
      unit: i % 2 ? "kg" : "pieces",
      billingReady: stage === "Accounts",
      issues: [],
      revisions,
      assignments: [
        {
          id: `assignment-${i}`,
          employeeId: ownerId,
          assignedBy: stage === "Operator" ? "supervisor" : "accounts",
          stage,
          at: snapshot,
        },
      ],
      transfers: [],
      hours:
        i === 0
          ? [
              {
                id: "hours-seed",
                person: "Mani",
                date: "2026-10-30",
                hours: 6.5,
                actorId: "operator-a",
                at: snapshot,
              },
            ]
          : [],
      billing: blankBilling(),
    };
  });
  return {
    employees: [
      ...employees.map((e) => ({
        ...e,
        active: true,
        title: e.id === "md" ? "MD 1 / Admin" : roleLabel(e.role),
      })),
      {
        id: "md2",
        name: "Meera Krishnan",
        role: "MD",
        initials: "MK",
        active: true,
        title: "MD 2 / Admin",
      },
    ],
    userGrants: {},
    handledRequests: [],
    projectTypes: ["Fabrication", "Profile Cutting", "Laser Cutting"],
    units: ["pieces", "kg", "mm", "metres"],
    orders,
    projects,
    grants: {
      MD: [...capabilities],
      Accounts: ["create", "billing", "forward", "reforward", "reportIssue"],
      Designer: ["drawings", "forward", "reforward", "reportIssue"],
      Supervisor: ["assign", "hours", "forward", "reforward", "reportIssue"],
      Operator: ["hours", "forward", "reforward", "reportIssue"],
      Fabricator: ["forward", "reforward", "reportIssue"],
      QC: ["forward", "reforward", "reportIssue"],
    },
    events: [
      {
        id: "seed-event-1",
        actorId: "designer",
        orderId: "WO-1047",
        title: "Drawing submitted",
        detail: "Revision 01 is awaiting MD review.",
        at: "2026-10-31T05:45:00Z",
      },
      {
        id: "seed-event-2",
        actorId: "supervisor",
        orderId: "WO-1048",
        title: "Operator assigned",
        detail: "Arjun Kumar is responsible for this work.",
        at: "2026-10-31T05:15:00Z",
      },
      {
        id: "seed-event-3",
        actorId: "operator-a",
        orderId: "WO-1048",
        title: "Daily labour hours recorded",
        detail: "Mani · 30 Oct · 6.5 hours",
        at: snapshot,
      },
    ],
    notice: "",
    error: false,
  };
}
export function reducer(state: State, action: Action): State {
  if (action.type === "reset") return initialState();
  if (action.type === "clear") return { ...state, notice: "", error: false };
  if (action.requestId && state.handledRequests.includes(action.requestId))
    return state;
  const actor = state.employees.find(
    (e) => e.id === action.actorId && e.active !== false,
  );
  const fail = (notice: string): State => ({ ...state, notice, error: true });
  if (!actor) return fail("Choose an active demo employee.");
  const at = new Date().toISOString(),
    uid = () => crypto.randomUUID();
  const event = (title: string, detail: string, orderId?: string): Event => ({
    id: uid(),
    actorId: actor.id,
    orderId,
    title,
    detail,
    at,
  });
  const success = (
    orders: WorkOrder[],
    evt: Event,
    notice: string,
    extra: Partial<State> = {},
  ): State => ({
    ...state,
    orders,
    events: [evt, ...state.events],
    notice,
    error: false,
    handledRequests: action.requestId
      ? [...state.handledRequests, action.requestId]
      : state.handledRequests,
    ...extra,
  });
  if (
    action.type === "grant" ||
    action.type === "userGrant" ||
    action.type === "createEmployee" ||
    action.type === "updateEmployee"
  ) {
    if (actor.role !== "MD" || !can(state, actor, "access"))
      return fail(
        "Only an Admin demo account can manage employees and permissions.",
      );
    if (action.type === "grant") {
      if (
        action.role !== "MD" &&
        ["approve", "access"].includes(action.capability) &&
        action.enabled
      )
        return fail(
          "Drawing approval and account management are reserved for MD / Admin.",
        );
      if (
        action.role === "MD" &&
        action.capability === "access" &&
        !action.enabled
      )
        return fail("Admin access management must remain available.");
      const grants = action.enabled
        ? [...new Set([...state.grants[action.role], action.capability])]
        : state.grants[action.role].filter((c) => c !== action.capability);
      return success(
        state.orders,
        event(
          "Role permission updated",
          `${roleLabel(action.role)} · ${action.capability}: ${action.enabled ? "allowed" : "restricted"}`,
        ),
        "Demo role permissions updated.",
        { grants: { ...state.grants, [action.role]: grants } },
      );
    }
    if (action.type === "userGrant") {
      const target = state.employees.find((e) => e.id === action.employeeId);
      if (!target) return fail("Choose an existing demo employee.");
      if (
        target.role !== "MD" &&
        ["approve", "access"].includes(action.capability) &&
        action.enabled === true
      )
        return fail("This feature is reserved for MD / Admin accounts.");
      if (
        target.role === "MD" &&
        action.capability === "access" &&
        action.enabled === false
      )
        return fail("Keep Admin access management enabled.");
      const overrides = { ...state.userGrants[target.id] };
      if (action.enabled === null) delete overrides[action.capability];
      else overrides[action.capability] = action.enabled;
      return success(
        state.orders,
        event(
          "Employee permission updated",
          `${target.name} · ${action.capability}: ${action.enabled === null ? "role default" : action.enabled ? "allowed" : "restricted"}`,
        ),
        "Individual demo permission updated immediately.",
        { userGrants: { ...state.userGrants, [target.id]: overrides } },
      );
    }
    if (action.type === "createEmployee") {
      if (!action.name.trim() || !roles.includes(action.role))
        return fail("Enter an employee name and choose a role.");
      const name = action.name.trim(),
        id = uid();
      const person: Employee = {
        id,
        name,
        role: action.role,
        initials: name
          .split(/\s+/)
          .slice(0, 2)
          .map((n) => n[0])
          .join("")
          .toUpperCase(),
        active: true,
        title: roleLabel(action.role),
      };
      return success(
        state.orders,
        event("Demo employee created", `${name} · ${roleLabel(action.role)}`),
        `${name} can now be selected in the demo account switcher.`,
        { employees: [...state.employees, person] },
      );
    }
    const target = state.employees.find((e) => e.id === action.employeeId);
    if (!target || !roles.includes(action.role))
      return fail("Choose an existing employee and valid role.");
    if (target.id === actor.id && (!action.active || action.role !== "MD"))
      return fail(
        "Use another Admin account to change your own Admin role or deactivate it.",
      );
    if (
      target.role === "MD" &&
      (!action.active || action.role !== "MD") &&
      !state.employees.some(
        (e) => e.id !== target.id && e.role === "MD" && e.active !== false,
      )
    )
      return fail("Keep at least one active Admin account.");
    return success(
      state.orders,
      event(
        "Demo employee updated",
        `${target.name} · ${roleLabel(action.role)} · ${action.active ? "active" : "inactive"}`,
      ),
      "Demo employee updated. Existing assignment history is preserved.",
      {
        employees: state.employees.map((e) =>
          e.id === target.id
            ? {
                ...e,
                role: action.role,
                active: action.active,
                title: roleLabel(action.role),
              }
            : e,
        ),
      },
    );
  }
  if (action.type === "create") {
    if (!can(state, actor, "create"))
      return fail("Your demo account cannot create Work Orders.");
    const o = action.order,
      number =
        o.workOrderNumber?.trim() ?? suggestWorkOrderNumber(state.orders);
    if (!number || number.length > 80)
      return fail("Enter a Work Order number of up to 80 characters.");
    if (state.orders.some((e) => e.id.toLowerCase() === number.toLowerCase()))
      return fail("This Work Order number is already in use.");
    if (!o.po.trim() && !o.dc.trim())
      return fail("Enter a PO number or a DC number. Both are allowed.");
    if (
      !o.project.trim() ||
      !o.projectType.trim() ||
      !o.unit.trim() ||
      !Number.isFinite(o.quantity) ||
      o.quantity <= 0
    )
      return fail(
        "Enter a project, project type, positive required quantity and measurement unit.",
      );
    if (
      !/^\d{4}-\d{2}-\d{2}$/.test(o.start) ||
      !/^\d{4}-\d{2}-\d{2}$/.test(o.due) ||
      !Number.isFinite(Date.parse(o.start)) ||
      !Number.isFinite(Date.parse(o.due)) ||
      o.due < o.start
    )
      return fail(
        "Enter valid dates. Due date must be on or after the start date.",
      );
    const order: WorkOrder = {
      ...o,
      id: number,
      project: o.project.trim(),
      po: o.po.trim(),
      dc: o.dc.trim(),
      stage: "Accounts",
      ownerId: actor.id,
      createdBy: actor.id,
      billingReady: false,
      issues: [],
      revisions: [],
      assignments: [
        {
          id: uid(),
          employeeId: actor.id,
          assignedBy: actor.id,
          stage: "Accounts",
          at,
        },
      ],
      transfers: [],
      hours: [],
      billing: blankBilling(),
    };
    return success(
      [order, ...state.orders],
      event(
        "Work Order created",
        "Ready for the Accountant to choose an MD or Designer recipient.",
        number,
      ),
      `${number} created. Choose Forward to select its first recipient.`,
      {
        projects: [...new Set([...state.projects, o.project.trim()])],
        projectTypes: [
          ...new Set([...state.projectTypes, o.projectType.trim()]),
        ],
        units: [...new Set([...state.units, o.unit.trim()])],
      },
    );
  }
  const order = state.orders.find((o) => o.id === action.id);
  if (!order) return fail("This Work Order is not available.");
  if (!visibleOrders(state, actor).some((o) => o.id === order.id))
    return fail("This Work Order is not in your demo workspace.");
  const owns = isAssigned(order, actor),
    actorStage = stageFor(order, actor);
  let updated = { ...order };
  let evt: Event;
  const route = (
    to: Stage,
    recipientId: string,
    remarks = "",
    kind: "Forward" | "Reforward" = "Forward",
  ) => {
    const active = activeAssignments(order),
      affected =
        active.find((a) => a.employeeId === actor.id) ??
        (actor.role === "MD"
          ? active.find((a) => a.stage === order.stage)
          : undefined);
    updated = {
      ...updated,
      stage: to,
      ownerId: recipientId,
      billingReady:
        kind === "Reforward"
          ? to === "Accounts" &&
            currentRevision(order)?.decision === "Approved" &&
            (order.billingReady ||
              order.transfers.some((t) => t.billingReadyBeforeTransfer) ||
              order.assignments.some((a) =>
                ["Operator", "Fabricator", "QC"].includes(a.stage),
              ))
          : updated.billingReady ||
            (to === "Accounts" &&
              ["Operator", "Fabricator", "QC"].includes(actorStage)),
      assignments: [
        ...order.assignments.map((a) =>
          a.id === affected?.id ? { ...a, endedAt: at } : a,
        ),
        {
          id: uid(),
          employeeId: recipientId,
          assignedBy: actor.id,
          stage: to,
          at,
        },
      ],
      transfers: [
        ...order.transfers,
        {
          id: uid(),
          action: kind,
          fromEmployeeId: affected?.employeeId,
          billingReadyBeforeTransfer: order.billingReady,
          from: actorStage,
          to,
          actorId: actor.id,
          recipientId,
          remarks: remarks.trim(),
          at,
          elapsedMinutes: affected
            ? stageMinutes(affected.at, new Date(at).getTime())
            : 0,
        },
      ],
    };
  };
  if (action.type === "issue") {
    if (!can(state, actor, "reportIssue") || !action.description.trim())
      return fail("Enter a short issue description.");
    updated.issues = [
      ...order.issues,
      {
        id: uid(),
        description: action.description.trim(),
        actorId: actor.id,
        at,
      },
    ];
    evt = event("Issue reported", action.description.trim(), order.id);
  } else if (action.type === "drawing" || action.type === "saveDrawingDraft") {
    if (
      !can(state, actor, "drawings") ||
      !(actor.role === "MD" || (owns && actor.role === "Designer")) ||
      !["Accounts", "Designer", "MD"].includes(actorStage) ||
      order.billingReady ||
      currentRevision(order)?.decision === "Approved"
    )
      return fail(
        "Drawings can be prepared by the assigned Designer or MD before production approval.",
      );
    if (!action.files.length || action.files.some((f) => !validFile(f.name)))
      return fail(
        "Choose supported drawing files: PDF, PNG, JPG/JPEG, DWG, DXF, STEP, STP or STF.",
      );
    if (action.type === "saveDrawingDraft") {
      updated.drawingDraft = {
        files: action.files,
        note: action.note.trim(),
        savedBy: actor.id,
        at,
      };
      return success(
        state.orders.map((o) => (o.id === order.id ? updated : o)),
        event(
          "Drawing draft saved",
          "Files remain in this demo browser session.",
          order.id,
        ),
        `${order.id}: drawing draft saved. It has not been sent for approval.`,
      );
    }
    if (currentRevision(order) && !currentRevision(order)?.decision)
      return fail(
        "This drawing is already awaiting MD review. Review it before submitting another revision.",
      );
    const reviewer = state.employees.find(
      (e) =>
        e.id === (action.recipientId ?? "md") &&
        e.role === "MD" &&
        e.active !== false,
    );
    if (!reviewer) return fail("Choose an active MD for drawing approval.");
    updated.drawingDraft = undefined;
    updated.revisions = [
      ...order.revisions,
      {
        id: uid(),
        number: order.revisions.length + 1,
        files: action.files,
        note: action.note.trim(),
        submittedBy: actor.id,
        at,
      },
    ];
    route("MD", reviewer.id, "Drawing submitted for approval.");
    evt = event(
      "Drawing submitted",
      `Revision ${updated.revisions.length} sent to ${reviewer.name}.`,
      order.id,
    );
  } else if (action.type === "review") {
    const rev = currentRevision(order);
    if (
      !can(state, actor, "approve") ||
      actor.role !== "MD" ||
      order.stage !== "MD" ||
      !rev ||
      rev.id !== action.revisionId ||
      rev.decision
    )
      return fail("Only an MD can review the current submitted drawing.");
    if (!action.approve && !action.note.trim())
      return fail("Add a short note explaining the requested changes.");
    updated.revisions = order.revisions.map((r) =>
      r.id === rev.id
        ? {
            ...r,
            decision: action.approve ? "Approved" : "Changes requested",
            reviewNote: action.note.trim(),
            reviewedBy: actor.id,
            reviewedAt: at,
          }
        : r,
    );
    if (!action.approve) {
      const designer =
        state.employees.find(
          (e) => e.id === rev.submittedBy && e.active !== false,
        ) ??
        state.employees.find(
          (e) => e.role === "Designer" && e.active !== false,
        );
      if (!designer)
        return fail("An active drawing author is needed for revision.");
      route(designer.role, designer.id, action.note);
    }
    evt = event(
      action.approve ? "Drawing approved" : "Drawing changes requested",
      action.note.trim() || "Ready for MD to forward to a Supervisor.",
      order.id,
    );
  } else if (action.type === "assign") {
    const recipient = state.employees.find(
      (e) =>
        e.id === action.employeeId &&
        e.role === "Operator" &&
        e.active !== false,
    );
    if (
      !can(state, actor, "assign") ||
      !(
        (owns && actorStage === "Supervisor") ||
        (actor.role === "MD" && order.stage === "Supervisor")
      ) ||
      currentRevision(order)?.decision !== "Approved" ||
      !recipient ||
      completed(order)
    )
      return fail("Assign an active Operator only after drawing approval.");
    route("Operator", recipient.id);
    evt = event("Operator assigned", recipient.name, order.id);
  } else if (action.type === "hours") {
    if (
      !can(state, actor, "hours") ||
      !["MD", "Supervisor", "Operator"].includes(actor.role)
    )
      return fail("You do not have permission to record labour hours.");
    if (
      !action.person.trim() ||
      !/^\d{4}-\d{2}-\d{2}$/.test(action.date) ||
      !Number.isFinite(action.hours) ||
      action.hours <= 0
    )
      return fail("Enter the labour name, work date and positive hours.");
    const normalize = (v: string) =>
      v.trim().replace(/\s+/g, " ").toLowerCase();
    if (
      order.hours.some(
        (h) =>
          normalize(h.person) === normalize(action.person) &&
          h.date === action.date &&
          h.hours === action.hours,
      )
    )
      return fail(
        "These hours are already recorded. Use the shared entry below; you do not need to enter it again.",
      );
    updated.hours = [
      ...order.hours,
      {
        id: uid(),
        person: action.person.trim(),
        date: action.date,
        hours: action.hours,
        actorId: actor.id,
        at,
      },
    ];
    evt = event(
      "Daily labour hours recorded",
      `${action.person.trim()} · ${action.date} · ${action.hours} hours`,
      order.id,
    );
  } else if (action.type === "reforward") {
    const recipient = state.employees.find(
      (e) =>
        e.id === action.recipientId &&
        e.role === action.to &&
        e.active !== false,
    );
    if (
      !recipient ||
      recipient.id === actor.id ||
      isAssigned(order, recipient) ||
      !allowedReforwardDestinations(state, order, actor).includes(action.to)
    )
      return fail(
        "Choose a permitted role and another active employee. MD approval is required before production.",
      );
    route(action.to, recipient.id, action.remarks, "Reforward");
    evt = event(
      "Work reforwarded",
      `${actor.name} → ${recipient.name} · ${roleLabel(action.to)}${action.remarks?.trim() ? ` · ${action.remarks.trim()}` : ""}`,
      order.id,
    );
  } else if (action.type === "forward") {
    const recipient = state.employees.find(
      (e) =>
        e.id === action.recipientId &&
        e.role === action.to &&
        e.active !== false,
    );
    if (
      !recipient ||
      !allowedDestinations(state, order, actor).includes(action.to)
    )
      return fail(
        "Choose a permitted role and active receiving employee. Production needs an MD-approved drawing.",
      );
    if (
      actorStage === "Designer" &&
      action.to === "MD" &&
      !currentRevision(order)
    )
      return fail(
        "Attach and submit a drawing from the Drawings section first.",
      );
    if (
      action.to === "MD" &&
      currentRevision(order)?.decision === "Changes requested"
    )
      return fail(
        "Submit a revised drawing before sending it back for approval.",
      );
    route(action.to, recipient.id, action.remarks);
    evt = event(
      "Work forwarded",
      `${roleLabel(actorStage)} → ${roleLabel(action.to)} · ${recipient.name}${action.remarks?.trim() ? ` · ${action.remarks.trim()}` : ""}`,
      order.id,
    );
  } else {
    if (!can(state, actor, "billing") || !order.billingReady)
      return fail(
        "Billing is available after production forwards this Work Order to Accounts.",
      );
    if (
      !["Not checked", "Yes", "No"].includes(action.billing.billed) ||
      !["Not recorded", "Pending", "Completed"].includes(action.billing.invoice)
    )
      return fail("Choose a valid billing and invoice status.");
    const dcDate = order.dc ? (action.billing.dcDate ?? "").trim() : "";
    const billNumber = (action.billing.billNumber ?? "").trim();
    if (!validBillingDate(dcDate) || billNumber.length > 100)
      return fail(
        "Enter a valid DC Date and a Bill Number of up to 100 characters.",
      );
    updated.billing = {
      ...action.billing,
      dcDate,
      billNumber,
      actorId: actor.id,
      at,
    };
    const invoiceChanged = action.billing.invoice !== order.billing.invoice;
    evt = event(
      invoiceChanged
        ? action.billing.invoice === "Completed"
          ? "Invoice completed"
          : "Invoice status updated"
        : "Billing details saved",
      invoiceChanged
        ? action.billing.invoice === "Completed"
          ? "Work Order fully completed."
          : `Invoice: ${action.billing.invoice}`
        : `Bill Number: ${billNumber || "Not entered"}${order.dc ? ` · DC Date: ${dcDate || "Not entered"}` : ""}`,
      order.id,
    );
  }
  return success(
    state.orders.map((o) => (o.id === order.id ? updated : o)),
    evt,
    `${order.id}: ${evt.title.toLowerCase()}.`,
  );
}
