import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";

const source = await readFile(new URL("../src/connectedWorkflow.ts", import.meta.url), "utf8");
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
}).outputText;
const { connectedOrder, connectedMutation, connectedWorkspaceOrder, eligibleFitters, isConnectedOrderEditable } = await import(
  "data:text/javascript;base64," + Buffer.from(js).toString("base64")
);

test("connected final actions use dedicated endpoints and the server version", () => {
  const order = { recordId: "uuid", version: 12 };
  const action = (command) => ({ type: "manufacturing", command });
  for (const [kind, suffix] of [["procured", "/procurement/complete"], ["qcReturn", "/qc/return"],
    ["start", "/fitter/timer"], ["approveHold", "/fitter/hold"]]) {
    const request = connectedMutation(order, action({ kind }), "receipt");
    assert.equal(request.path, "/work-orders/uuid" + suffix);
    assert.equal(request.body.expected_version, 12);
    assert.equal(request.body.request_id, "receipt");
  }
  assert.deepEqual(connectedMutation(order, action({
    kind: "close", invoice: "", dc: "FINAL-DC", dcDate: "",
  }), "receipt"), {
    path: "/work-orders/uuid/close",
    body: { expected_version: 12, request_id: "receipt", invoice: "", dc: "FINAL-DC", dc_date: null },
  });
});

test("connected state maps optional QC and closed orders without changing intake DC", () => {
  const order = { stage: "Production", workflowVersion: 2, dc: "INTAKE" };
  const completed = { status: "Completed", elapsedSeconds: 1200, running: false };
  assert.equal(connectedOrder(order, completed).manufacturing.phase, "Fitter completed");
  assert.equal(connectedOrder({ ...order, qcStatus: "Completed" }, completed).manufacturing.phase,
    "Ready for Accounts");
  const closed = connectedOrder({ ...order, stage: "CLOSED", closure: { invoice: "I", dc: "FINAL" } });
  assert.equal(closed.manufacturing.phase, "Closed");
  assert.equal(closed.manufacturing.closure.dc, "FINAL");
  assert.equal(closed.dc, "INTAKE");
});

test("connected file review sends only the selected file decisions", () => {
  const order = { recordId: "order", version: 20 };
  const action = { type: "reviewFiles", revisionId: "revision",
    decisions: [{ fileId: "a", decision: "Approved" }, { fileId: "b", decision: "Rejected" }] };
  const result = connectedMutation(order, action, "receipt");
  assert.equal(result.path, "/work-orders/order/drawings/files/review");
  assert.deepEqual(result.body.decisions, [
    { file_id: "a", decision: "Approved" }, { file_id: "b", decision: "Rejected" },
  ]);
});

test("Fitter queue updates tracking without replacing the workspace CAD decisions", () => {
  const files = ["Approved", "Rejected", "On Hold", "Pending"].map((decision, id) => ({
    id, decision, decisionHistory: [{ decision }],
  }));
  const base = { stage: "Fitter", workflowVersion: 2, version: 20,
    revisions: [{ files }], drawingDraft: { files: [] } };
  const track = { ...base, version: 21, revisions: [{ files: files.slice(0, 1) }],
    drawingDraft: undefined, fitter: { status: "Active", elapsedSeconds: 12, running: true } };
  const md = connectedWorkspaceOrder(base, track);
  assert.deepEqual(md.revisions, base.revisions);
  assert.deepEqual(md.drawingDraft, base.drawingDraft);
  assert.equal(md.manufacturing.fitter.status, "Active");
  const downstream = { ...base, revisions: track.revisions };
  assert.deepEqual(connectedWorkspaceOrder(downstream, track).revisions, downstream.revisions);
  assert.equal(connectedWorkspaceOrder(base, { ...track, version: 19 }).version, 20);
});

test("connected editing is unavailable on closed orders", () => {
  const base = { stage: "Accounts", workflowVersion: 2 };
  assert.equal(isConnectedOrderEditable(connectedOrder(base)), true);
  const closed = connectedWorkspaceOrder({ ...base, stage: "CLOSED" }, {
    ...base, stage: "CLOSED", version: 2,
  });
  assert.equal(isConnectedOrderEditable(closed), false);
});

test("allocation options include all named active Fitters, including multi-role employees", () => {
  const named = ["Arun", "Jaya", "Vijay", "Nila"].map(name => ({ id: name, name, role: "Fitter", active: true }));
  const multiRole = { id: "Meena", name: "Meena", role: "Designer", fitterEligible: true, active: true };
  const options = eligibleFitters([
    ...named, multiRole,
    { id: "prod", name: "Current actor", role: "Production", fitterEligible: true },
    { id: "inactive", name: "Disabled", role: "Fitter", active: false },
    { id: "other", name: "Other", role: "Production" },
  ], "prod");
  assert.deepEqual(options.map(person => person.name), ["Arun", "Jaya", "Vijay", "Nila", "Meena"]);
});
