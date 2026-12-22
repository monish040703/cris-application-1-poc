import { clientPreviewState, currentRevision, reducer } from "../erp/model";
import type { Action, ManufacturingCommand, Stage, State } from "../erp/model";

export function stagedPreviewState(): State {
  let state = clientPreviewState();
  const apply = (action: Action) => {
    state = reducer(state, action);
    if (state.error) throw new Error(state.notice);
  };
  const examples = [
    ["WO-1101", "Conveyor support frames", "Procurement approval"],
    ["WO-1102", "Precision mounting brackets", "Allocation"],
    ["WO-1103", "Control panel enclosures", "Fitter completed"],
    ["WO-1104", "Stainless steel base plates", "Ready for Accounts"],
    ["WO-1105", "Pump skid assemblies", "Drawing"],
    ["WO-1106", "Structural connection cleats", "Review"],
    ["WO-1107", "Conveyor guard brackets", "Procurement"],
    ["WO-1108", "Motor mounting plates", "QC"],
    ["WO-1109", "Inspection access panels", "Invoice / DC"],
    ["WO-1110", "Drive assembly plates", "Fitting", "team-a"],
    ["WO-1111", "Pump mounting brackets", "Fitting", "team-b"],
    ["WO-1112", "Conveyor inspection covers", "Fitting", "team-c"],
  ] as const;

  for (const [id, project, stage, fitter = "team-a"] of examples) {
    const forward = (actorId: string, to: Stage, recipientId: string) =>
      apply({ type: "forward", actorId, id, to, recipientId });
    const command = (actorId: string, command: ManufacturingCommand) =>
      apply({ type: "manufacturing", actorId, id, command });
    apply({ type: "create", actorId: "accounts", order: {
      workOrderNumber: id, project, po: "PO-DEMO-" + id, dc: "",
      start: "2026-11-02", due: "2026-11-09", priority: "Regular",
      projectType: "Fabrication", quantity: 12, unit: "pieces",
    } });
    forward("accounts", "Designer", "designer");
    if (stage === "Drawing") continue;
    apply({
      type: "drawing", id, actorId: "designer", recipientId: "md",
      note: "Fictional preview drawing",
      files: [{
        id: id + "-drawing", name: "sample-drawing.png", size: 1, type: "image/png",
        previewUrl: "/client-preview/sample-drawing.png",
      }],
    });
    if (stage === "Review") continue;
    const order = state.orders.find((item) => item.id === id)!;
    apply({ type: "review", id, actorId: "md", revisionId: currentRevision(order)!.id, approve: true, note: "" });
    forward("md", "Production", "production");
    if (stage === "Procurement approval") continue;
    forward("production", "Procurement", "procurement");
    if (stage === "Procurement") continue;
    command("procurement", { kind: "procured" });
    if (stage === "Allocation") continue;
    command("production", { kind: "allocate", employeeId: fitter, helpers: 2 });
    if (stage === "Fitting") continue;
    command("team-a", { kind: "start" });
    command("team-a", { kind: "complete" });
    if (stage === "Fitter completed") continue;
    forward("production", "QC", "qc");
    if (stage === "QC") continue;
    command("qc", { kind: "qcReturn" });
    if (stage === "Ready for Accounts") continue;
    forward("production", "Accounts", "accounts");
  }
  return { ...state, events: [], notice: "", error: false };
}
