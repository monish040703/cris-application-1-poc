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
  "billing",
  "create",
  "approve",
  "export",
  "access",
] as const;
export type Capability = (typeof capabilities)[number];
export interface Employee {
  id: string;
  name: string;
  role: Role;
  initials: string;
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
  id: string;
  from: Stage;
  to: Stage;
  actorId: string;
  at: string;
  recipientId: string;
  remarks?: string;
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
  orders: WorkOrder[];
  projects: string[];
  grants: Record<Role, Capability[]>;
  events: Event[];
  notice: string;
  error: boolean;
}
export type Action =
  | { type: "reset" }
  | { type: "clear" }
  | {
      type: "create";
      actorId: string;
      order: Pick<
        WorkOrder,
        "project" | "po" | "dc" | "start" | "due" | "priority"
      > & { workOrderNumber?: string };
    }
  | {
      type: "drawing";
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
  | { type: "billing"; actorId: string; id: string; billing: Billing }
  | {
      type: "grant";
      actorId: string;
      role: Role;
      capability: Capability;
      enabled: boolean;
    };
export const employee = (id: string) => employees.find((e) => e.id === id)!;
export const totalHours = (order: WorkOrder) =>
  order.hours.reduce((sum, entry) => sum + entry.hours, 0);
export const can = (s: State, e: Employee, capability: Capability) =>
  s.grants[e.role].includes(capability);
export const isAssigned = (o: WorkOrder, e: Employee) => o.ownerId === e.id;
export const visibleOrders = (s: State, e: Employee) =>
  can(s, e, "allWork")
    ? s.orders
    : s.orders.filter(
        (o) =>
          o.ownerId === e.id ||
          o.assignments.some((a) => a.employeeId === e.id),
      );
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
    orders,
    projects,
    grants: {
      MD: ["allWork", "drawings", "approve", "export", "access"],
      Accounts: ["allWork", "create", "billing"],
      Designer: ["drawings"],
      Supervisor: ["allWork", "assign", "hours"],
      Operator: ["hours", "forward"],
      Fabricator: ["forward"],
      QC: ["forward"],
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
  const actor = employees.find((e) => e.id === action.actorId);
  const fail = (notice: string): State => ({ ...state, notice, error: true });
  if (!actor) return fail("Select a valid demo employee.");
  const at = new Date().toISOString();
  const uid = () => crypto.randomUUID();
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
    ...extra,
  });
  if (action.type === "grant") {
    if (actor.role !== "MD" || !can(state, actor, "access"))
      return fail("Only the MD demo persona can manage access.");
    if (
      action.role === "MD" &&
      action.capability === "access" &&
      !action.enabled
    )
      return fail("Keep MD access management available in this demo.");
    const allowed: Capability[] = action.enabled
      ? [...new Set([...state.grants[action.role], action.capability])]
      : state.grants[action.role].filter((c) => c !== action.capability);
    return success(
      state.orders,
      event(
        "Demo permission updated",
        `${action.role} · ${action.capability} · ${action.enabled ? "enabled" : "disabled"}`,
      ),
      "Demo visibility updated. This is not backend RBAC.",
      { grants: { ...state.grants, [action.role]: allowed } },
    );
  }
  if (action.type === "create") {
    if (!can(state, actor, "create"))
      return fail(
        "Work Order creation is not available to this demo employee.",
      );
    const o = action.order;
    if (
      !o.project.trim() ||
      !/^\d{4}-\d{2}-\d{2}$/.test(o.start) ||
      !/^\d{4}-\d{2}-\d{2}$/.test(o.due) ||
      o.due < o.start ||
      !["Regular", "Urgent"].includes(o.priority)
    )
      return fail(
        "Enter a project and valid start/due dates. Due date must not precede start date.",
      );
    const number =
      o.workOrderNumber === undefined
        ? suggestWorkOrderNumber(state.orders)
        : o.workOrderNumber.trim();
    if (!number || number.length > 80)
      return fail("Enter a Work Order number of up to 80 characters.");
    if (
      state.orders.some(
        (existing) => existing.id.toLowerCase() === number.toLowerCase(),
      )
    )
      return fail(
        "This Work Order number is already in use. Enter a different number.",
      );
    const order: WorkOrder = {
      ...o,
      project: o.project.trim(),
      po: o.po.trim(),
      dc: o.dc.trim(),
      id: number,
      ownerId: "designer",
      stage: "Designer",
      createdBy: actor.id,
      revisions: [],
      assignments: [
        {
          id: uid(),
          employeeId: "designer",
          assignedBy: actor.id,
          stage: "Designer",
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
        `${order.project} · routed to the demo Designer`,
        order.id,
      ),
      `${order.id} created. Open the Designer workspace to prepare its drawing.`,
      { projects: [...new Set([...state.projects, order.project])] },
    );
  }
  const order = state.orders.find((o) => o.id === action.id);
  if (!order) return fail("This Work Order is no longer available.");
  const owns = isAssigned(order, actor);
  let updated = { ...order };
  let evt: Event;
  const route = (to: Stage, recipientId: string, remarks = "") => {
    updated = {
      ...updated,
      stage: to,
      ownerId: recipientId,
      assignments: [
        ...order.assignments.map((a) =>
          !a.endedAt ? { ...a, endedAt: at } : a,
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
          from: order.stage,
          to,
          actorId: actor.id,
          recipientId,
          remarks: remarks.trim(),
          at,
        },
      ],
    };
  };
  if (action.type === "drawing" || action.type === "saveDrawingDraft") {
    if (!can(state, actor, "drawings") || !owns || order.stage !== "Designer")
      return fail("Only the assigned Designer can submit at this stage.");
    if (!action.files.length || action.files.some((f) => !validFile(f.name)))
      return fail(
        "Choose PDF, PNG, JPG/JPEG, DWG, DXF, STEP, STP or STF drawing files.",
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
          "Files staged in browser memory; not yet sent to MD.",
          order.id,
        ),
        `${order.id}: drawing draft saved in this browser session.`,
      );
    }
    updated.drawingDraft = undefined;
    const revision: Revision = {
      id: uid(),
      number: order.revisions.length + 1,
      files: action.files,
      note: action.note.trim(),
      submittedBy: actor.id,
      at,
    };
    updated.revisions = [...order.revisions, revision];
    route("MD", "md");
    evt = event(
      "Drawing submitted",
      `Revision ${revision.number} · ${action.files.length} file(s)`,
      order.id,
    );
  } else if (action.type === "review") {
    const rev = currentRevision(order);
    if (
      !can(state, actor, "approve") ||
      order.stage !== "MD" ||
      !rev ||
      rev.id !== action.revisionId ||
      rev.decision
    )
      return fail(
        "Only the current submitted revision can be reviewed by an authorized demo employee.",
      );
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
    route(
      action.approve ? "Supervisor" : "Designer",
      action.approve ? "supervisor" : "designer",
    );
    evt = event(
      action.approve ? "Drawing approved" : "Drawing changes requested",
      action.note.trim() || `Revision ${rev.number}`,
      order.id,
    );
  } else if (action.type === "assign") {
    const recipient = employees.find(
      (e) => e.id === action.employeeId && e.role === "Operator",
    );
    if (
      !can(state, actor, "assign") ||
      order.stage !== "Supervisor" ||
      currentRevision(order)?.decision !== "Approved" ||
      !recipient
    )
      return fail(
        "An approved drawing and valid Operator are required for assignment.",
      );
    route("Operator", recipient.id);
    evt = event("Operator assigned", recipient.name, order.id);
  } else if (action.type === "hours") {
    if (
      !can(state, actor, "hours") ||
      !visibleOrders(state, actor).some((o) => o.id === order.id) ||
      !["Supervisor", "Operator"].includes(actor.role)
    )
      return fail(
        "Labour recording is available to the Supervisor and assigned Operator demo personas.",
      );
    if (
      !action.person.trim() ||
      !/^\d{4}-\d{2}-\d{2}$/.test(action.date) ||
      !Number.isFinite(action.hours) ||
      action.hours <= 0
    )
      return fail("Enter a labour name, work date and positive hours.");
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
  } else if (action.type === "forward") {
    const paths: Partial<Record<Stage, Stage[]>> = {
      Operator: ["Fabricator"],
      Fabricator: ["QC", "Accounts"],
      QC: ["Accounts"],
    };
    const recipient = employees.find(
      (e) => e.id === action.recipientId && e.role === action.to,
    );
    if (
      !can(state, actor, "forward") ||
      !owns ||
      actor.role !== order.stage ||
      !paths[order.stage]?.includes(action.to) ||
      !recipient
    )
      return fail(
        "Choose a valid recipient on the permitted route for your assigned work.",
      );
    route(action.to, recipient.id, action.remarks);
    evt = event(
      "Work forwarded",
      `${order.stage} → ${action.to} · ${recipient.name}${action.remarks?.trim() ? ` · ${action.remarks.trim()}` : ""}`,
      order.id,
    );
  } else {
    if (!can(state, actor, "billing") || order.stage !== "Accounts")
      return fail(
        "Accounts status can be updated only after work reaches Accounts.",
      );
    if (
      !["Not checked", "Yes", "No"].includes(action.billing.billed) ||
      !["Not recorded", "Pending", "Completed"].includes(action.billing.invoice)
    )
      return fail("Choose a valid billing and invoice status.");
    updated.billing = {
      ...action.billing,
      invoice: action.billing.dc ? action.billing.invoice : "Not recorded",
      actorId: actor.id,
      at,
    };
    evt = event(
      "Accounts status updated",
      `Billed: ${updated.billing.billed} · DC invoice: ${updated.billing.invoice}`,
      order.id,
    );
  }
  return success(
    state.orders.map((o) => (o.id === order.id ? updated : o)),
    evt,
    `${order.id}: ${evt.title.toLowerCase()}.`,
  );
}
