import type { Action, Employee, FitterWork, Manufacturing, Stage, WorkOrder } from "./erp/model";

export interface ServerOrder extends Omit<WorkOrder, "stage"> {
  stage: Stage | "CLOSED";
  workflowVersion: number;
  productionId?: string;
  procurementCompletedAt?: string;
  qcStatus?: "In progress" | "Completed";
  fitter?: Omit<FitterWork, "sessions"> & {
    elapsedSeconds: number;
    running: boolean;
  };
  closure?: { invoice: string; dc: string; dcDate: string | null; closedBy: string; closedAt: string };
}

export function eligibleFitters(people: Employee[], actorId: string) {
  return people.filter(
    (person) => person.id !== actorId && person.active !== false &&
      (person.fitterEligible ?? person.role === "Fitter"),
  );
}

export function connectedWorkspaceOrder(order: ServerOrder, tracking?: ServerOrder) {
  if (!tracking || (tracking.version ?? 0) < (order.version ?? 0))
    return connectedOrder(order);
  // The workspace API supplies the actor-specific drawing history. The Fitter
  // queue includes a downstream drawing projection even when read by Admin.
  return connectedOrder(
    { ...order, ...tracking, revisions: order.revisions, drawingDraft: order.drawingDraft },
    tracking.fitter,
  );
}

export function isConnectedOrderEditable(order: WorkOrder) {
  return order.manufacturing?.phase !== "Closed";
}

export function connectedOrder(order: ServerOrder, tracking?: ServerOrder["fitter"], now = Date.now()): WorkOrder {
  const stage = order.stage === "CLOSED" ? "Accounts" : order.stage;
  if (order.workflowVersion !== 2) return { ...order, stage };
  let phase: Manufacturing["phase"];
  switch (order.stage) {
    case "CLOSED": phase = "Closed"; break;
    case "Accounts": phase = order.billingReady ? "Invoice / DC" : "Intake"; break;
    case "Designer": phase = "Drawing"; break;
    case "MD": phase = "Review"; break;
    case "Procurement": phase = "Procurement"; break;
    case "Fitter": phase = "Fitting"; break;
    case "QC": phase = "QC"; break;
    case "Production":
      phase = order.qcStatus === "Completed" ? "Ready for Accounts" :
        tracking?.status === "Completed" ? "Fitter completed" :
        order.procurementCompletedAt ? "Allocation" : "Procurement approval";
      break;
    default: return { ...order, stage };
  }
  const final = order.closure;
  return {
    ...order,
    stage,
    manufacturing: {
      phase, productionId: order.productionId, procurementCompletedAt: order.procurementCompletedAt,
      fitter: tracking ? { ...tracking, sessions: [], sampledAt: now } : undefined,
      closure: final ? {
        invoice: final.invoice, dc: final.dc, dcDate: final.dcDate ?? "",
        actorId: final.closedBy, at: final.closedAt,
      } : undefined,
    },
  };
}

type OrderAction = Extract<Action, { id: string }>;

export function connectedMutation(order: WorkOrder, value: OrderAction, requestId: string, fileIds: string[] = []) {
  if (!order.recordId || !order.version) throw new Error("Reload this Work Order before saving.");
  const path = `/work-orders/${order.recordId}`;
  const base = { expected_version: order.version, request_id: requestId };
  switch (value.type) {
    case "forward": return {
      path: path + "/forward",
      body: { ...base, to: value.to, recipient_id: value.recipientId, note: value.remarks ?? "" },
    };
    case "drawing": return {
      path: path + "/drawings/submit",
      body: { ...base, file_ids: fileIds, recipient_id: value.recipientId, note: value.note },
    };
    case "returnDrawing": return {
      path: path + "/drawings/return", body: { ...base, revision_id: value.revisionId },
    };
    case "reviewFiles": return {
      path: path + "/drawings/files/review",
      body: { ...base, revision_id: value.revisionId, decisions: value.decisions.map(row => ({
        file_id: row.fileId, decision: row.decision,
      })) },
    };
    case "review": return {
      path: path + "/drawings/review",
      body: { ...base, type: "review", revision_id: value.revisionId, approve: value.approve, note: value.note },
    };
    case "hours": return {
      path: path + "/fitter/labour",
      body: { ...base, type: "hours", person: value.person, date: value.date, hours: value.hours },
    };
    case "issue": return {
      path: path + "/qc/issues", body: { ...base, type: "issue", description: value.description },
    };
    case "manufacturing": {
      const cmd = value.command;
      switch (cmd.kind) {
        case "allocate": return {
          path: path + "/fitter/allocate", body: { ...base, recipient_id: cmd.employeeId, helpers: cmd.helpers },
        };
        case "start": case "resume": case "requestHold": case "complete": return {
          path: path + "/fitter/timer", body: { ...base, type: cmd.kind === "requestHold" ? "request_hold" : cmd.kind },
        };
        case "approveHold": case "rejectHold": return {
          path: path + "/fitter/hold", body: { ...base, approve: cmd.kind === "approveHold" },
        };
        case "procured": return { path: path + "/procurement/complete", body: base };
        case "qcReturn": return { path: path + "/qc/return", body: base };
        case "close": return {
          path: path + "/close", body: { ...base, invoice: cmd.invoice, dc: cmd.dc, dc_date: cmd.dc ? cmd.dcDate || null : null },
        };
        case "edit": return {
          path, method: "PATCH" as const,
          body: { ...base, project: cmd.project, due: cmd.due, priority: cmd.priority, po: order.po,
            dc: order.dc, projectType: order.projectType, quantity: order.quantity, unit: order.unit, start: order.start },
        };
      }
      break;
    }
  }
  throw new Error("This action is unavailable in the connected workflow.");
}
