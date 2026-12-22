import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import ts from "typescript";
const compile = (source) =>
  ts.transpileModule(source, {
    compilerOptions: {
      module: ts.ModuleKind.ESNext,
      target: ts.ScriptTarget.ES2022,
    },
  }).outputText;
const modelUrl =
  "data:text/javascript;base64," +
  Buffer.from(
    compile(
      await readFile(new URL("../src/erp/model.ts", import.meta.url), "utf8"),
    ),
  ).toString("base64");
const m = await import(modelUrl);
const exportSource = compile(
  await readFile(new URL("../src/erp/export.ts", import.meta.url), "utf8"),
).replace(/from ['"]\.\/model['"]/g, `from '${modelUrl}'`);
const ex = await import(
  "data:text/javascript;base64," + Buffer.from(exportSource).toString("base64")
);
const get = (s, id) => s.orders.find((o) => o.id === id);
const base = {
  project: "Demo support frame",
  po: "PO-DEMO-1",
  dc: "",
  start: "2026-11-02",
  due: "2026-11-09",
  priority: "Regular",
  projectType: "Fabrication",
  quantity: 100,
  unit: "pieces",
};
const file = {
  id: "file-test",
  name: "drawing.pdf",
  size: 123,
  type: "application/pdf",
};
const create = (s, fields = {}) =>
  m.reducer(s, {
    type: "create",
    actorId: "accounts",
    order: { ...base, ...fields },
  });
const forward = (s, id, actorId, to, recipientId, remarks = "") =>
  m.reducer(s, { type: "forward", actorId, id, to, recipientId, remarks });
const submit = (s, id, actorId = "designer", recipientId = "md") =>
  m.reducer(s, {
    type: "drawing",
    actorId,
    id,
    files: [file],
    note: "Review this revision",
    recipientId,
  });
const review = (s, id, approve = true, note = "Approved", actorId = "md") =>
  m.reducer(s, {
    type: "review",
    actorId,
    id,
    revisionId: m.currentRevision(get(s, id)).id,
    approve,
    note,
  });
const person = (s, id) => m.employee(id, s.employees);
test("requires PO or DC, supports either and both without inferring invoices", () => {
  for (const refs of [
    { po: "P1", dc: "" },
    { po: "", dc: "D1" },
    { po: "P1", dc: "D1" },
  ]) {
    const s = create(m.initialState(), refs);
    assert(!s.error);
    assert.equal(s.orders[0].billing.invoice, "Not recorded");
  }
  assert(create(m.initialState(), { po: "", dc: "" }).error);
});
test("creation stays with Accountant until an explicit first handoff", () => {
  const s = create(m.initialState());
  assert(!s.error);
  assert.equal(s.orders[0].stage, "Accounts");
  assert.equal(s.orders[0].ownerId, "accounts");
  assert.equal(s.orders[0].billingReady, false);
  assert.equal(s.orders[0].transfers.length, 0);
});
test("Accountant selects Designer or either equivalent MD recipient", () => {
  for (const [to, id] of [
    ["Designer", "designer"],
    ["MD", "md"],
    ["MD", "md2"],
  ]) {
    let s = create(m.initialState());
    const wo = s.orders[0].id;
    s = forward(s, wo, "accounts", to, id);
    assert(!s.error);
    assert.equal(get(s, wo).ownerId, id);
    assert.equal(get(s, wo).assignments.length, 2);
  }
});
test("project type, quantity and custom units are preserved and reusable", () => {
  const s = create(m.initialState(), {
    project: "New project",
    projectType: "Custom machining",
    quantity: 12.5,
    unit: "custom unit",
  });
  assert(!s.error);
  assert(s.projects.includes("New project"));
  assert(s.projectTypes.includes("Custom machining"));
  assert(s.units.includes("custom unit"));
  assert.equal(s.orders[0].quantity, 12.5);
  for (const quantity of [0, -1, NaN, Infinity])
    assert(create(m.initialState(), { quantity }).error);
});
test("manual Work Order numbers and editable next-number suggestions survive", () => {
  const initial = m.initialState();
  assert.equal(m.suggestWorkOrderNumber(initial.orders), "WO-1049");
  const s = create(initial, { workOrderNumber: "CRIS/2026/001" });
  assert(!s.error);
  assert.equal(s.orders[0].id, "CRIS/2026/001");
  assert.equal(m.suggestWorkOrderNumber(s.orders), "WO-1049");
  assert(create(initial, { workOrderNumber: " wo-1048 " }).error);
});
test("creation rejects invalid dates and unauthorized employees", () => {
  assert(create(m.initialState(), { due: "2026-10-01" }).error);
  const s = m.reducer(m.initialState(), {
    type: "create",
    actorId: "operator-a",
    order: base,
  });
  assert(s.error);
  assert.equal(s.orders.length, 8);
});
test("production destinations are unavailable before drawing approval", () => {
  let s = create(m.initialState());
  const id = s.orders[0].id;
  for (const to of ["Supervisor", "Operator", "Fabricator", "QC"])
    assert(
      !m.allowedDestinations(s, get(s, id), person(s, "accounts")).includes(to),
    );
  s = forward(s, id, "accounts", "MD", "md");
  assert(forward(s, id, "md", "Supervisor", "supervisor").error);
  assert(
    m.reducer(s, {
      type: "assign",
      actorId: "supervisor",
      id,
      employeeId: "operator-a",
    }).error,
  );
});
test("revision requests require notes and preserve earlier drawing files and decisions", () => {
  let s = submit(m.initialState(), "WO-1046");
  assert(review(s, "WO-1046", false, " ").error);
  s = review(s, "WO-1046", false, "Clarify spacing");
  s = submit(s, "WO-1046");
  s = review(s, "WO-1046");
  const o = get(s, "WO-1046");
  assert.equal(o.revisions.length, 2);
  assert.equal(o.revisions[0].reviewNote, "Clarify spacing");
  assert.equal(o.revisions[0].files[0].name, "drawing.pdf");
  assert.equal(o.revisions[1].decision, "Approved");
  assert.equal(o.stage, "MD");
  s = forward(s, o.id, "md", "Supervisor", "supervisor");
  assert.equal(get(s, o.id).stage, "Supervisor");
});
test("stale review or duplicate drawing submission cannot change the current revision", () => {
  let s = submit(m.initialState(), "WO-1046");
  const old = m.currentRevision(get(s, "WO-1046")).id;
  s = review(s, "WO-1046", false, "Revise");
  s = submit(s, "WO-1046");
  assert(
    m.reducer(s, {
      type: "review",
      actorId: "md",
      id: "WO-1046",
      revisionId: old,
      approve: true,
      note: "",
    }).error,
  );
  assert(submit(s, "WO-1046").error);
});
test("MD 1 and MD 2 have the same default operational/Admin capabilities", () => {
  const s = m.initialState();
  for (const capability of m.capabilities) {
    assert.equal(m.can(s, person(s, "md"), capability), true);
    assert.equal(m.can(s, person(s, "md2"), capability), true);
  }
});
test("MD can upload a drawing directly, submit and approve without inventing extra stages", () => {
  let s = create(m.initialState());
  const id = s.orders[0].id;
  s = forward(s, id, "accounts", "MD", "md2");
  s = submit(s, id, "md2", "md2");
  assert(!s.error);
  assert(submit(s, id, "md2", "md2").error);
  s = review(s, id, true, "Reviewed", "md2");
  assert(!s.error);
  s = forward(s, id, "md2", "Supervisor", "supervisor");
  assert.equal(get(s, id).stage, "Supervisor");
});
test("saved drawing drafts reopen without creating a submitted revision", () => {
  let s = m.reducer(m.initialState(), {
    type: "saveDrawingDraft",
    actorId: "designer",
    id: "WO-1046",
    files: [file],
    note: "Draft",
  });
  assert(!s.error);
  assert.equal(get(s, "WO-1046").revisions.length, 0);
  assert.equal(get(s, "WO-1046").drawingDraft.note, "Draft");
  s = submit(s, "WO-1046");
  assert.equal(get(s, "WO-1046").drawingDraft, undefined);
});
test("preserves all referenced CAD/image formats and rejects unsupported names", () => {
  for (const ext of [
    "pdf",
    "png",
    "jpg",
    "jpeg",
    "dwg",
    "dxf",
    "step",
    "stp",
    "stf",
  ])
    assert(m.validFile(`drawing.${ext}`));
  assert(!m.validFile("drawing.exe"));
});
test("Supervisor assigns an individual Operator and their inbox updates", () => {
  let s = m.reducer(m.initialState(), {
    type: "assign",
    actorId: "supervisor",
    id: "WO-1045",
    employeeId: "operator-b",
  });
  assert(!s.error);
  assert(m.isAssigned(get(s, "WO-1045"), person(s, "operator-b")));
  assert(
    !m
      .visibleOrders(s, person(s, "operator-a"))
      .some((o) => o.id === "WO-1045"),
  );
});
test("Operator may forward to Fabricator or directly to Accounts", () => {
  for (const [to, recipient] of [
    ["Fabricator", "fabricator"],
    ["Accounts", "accounts"],
  ]) {
    const s = forward(m.initialState(), "WO-1048", "operator-a", to, recipient);
    assert(!s.error);
    assert.equal(get(s, "WO-1048").stage, to);
    assert.equal(get(s, "WO-1048").billingReady, to === "Accounts");
  }
});
test("Fabricator routes through QC or directly to Accounts; QC forwards to Accounts", () => {
  for (const [to, id] of [
    ["QC", "qc"],
    ["Accounts", "accounts"],
  ]) {
    let s = forward(m.initialState(), "WO-1044", "fabricator", to, id);
    assert(!s.error);
    if (to === "QC") s = forward(s, "WO-1044", "qc", "Accounts", "accounts");
    assert.equal(get(s, "WO-1044").billingReady, true);
  }
});
test("another Operator and wrong-role recipients cannot forward a task", () => {
  assert(
    forward(
      m.initialState(),
      "WO-1048",
      "operator-b",
      "Fabricator",
      "fabricator",
    ).error,
  );
  assert(
    forward(m.initialState(), "WO-1048", "operator-a", "Fabricator", "qc")
      .error,
  );
});
test("shared Supervisor hours remain visible to Operator without duplicate entry", () => {
  let s = m.reducer(m.initialState(), {
    type: "hours",
    actorId: "supervisor",
    id: "WO-1045",
    person: "External labour",
    date: "2026-11-02",
    hours: 7.5,
  });
  assert(!s.error);
  s = m.reducer(s, {
    type: "assign",
    actorId: "supervisor",
    id: "WO-1045",
    employeeId: "operator-a",
  });
  assert.equal(get(s, "WO-1045").hours.length, 1);
  s = m.reducer(s, {
    type: "hours",
    actorId: "operator-a",
    id: "WO-1045",
    person: " external   labour ",
    date: "2026-11-02",
    hours: 7.5,
  });
  assert(s.error);
  assert.equal(get(s, "WO-1045").hours.length, 1);
  assert(!s.employees.some((e) => e.name === "External labour"));
});
test("hours require a positive finite value and work visibility", () => {
  for (const hours of [0, -1, NaN, Infinity])
    assert(
      m.reducer(m.initialState(), {
        type: "hours",
        actorId: "operator-a",
        id: "WO-1048",
        person: "Mani",
        date: "2026-11-02",
        hours,
      }).error,
    );
  assert(
    m.reducer(m.initialState(), {
      type: "hours",
      actorId: "operator-b",
      id: "WO-1048",
      person: "Mani",
      date: "2026-11-02",
      hours: 1,
    }).error,
  );
});
test("issues retain associated Work Order, reporting employee and time without escalation", () => {
  const s = m.reducer(m.initialState(), {
    type: "issue",
    actorId: "operator-a",
    id: "WO-1048",
    description: "Drawing is unclear.",
  });
  assert(!s.error);
  const o = get(s, "WO-1048");
  assert.equal(o.issues[0].actorId, "operator-a");
  assert.equal(o.issues[0].description, "Drawing is unclear.");
  assert(o.issues[0].at);
  assert.equal(o.stage, "Operator");
  assert(m.visibleOrders(s, person(s, "md")).some((o) => o.issues.length));
});
test("forward history records time spent, recipient and optional note", () => {
  let s = m.initialState();
  get(s, "WO-1048").assignments[0].at = new Date(
    Date.now() - 125000,
  ).toISOString();
  s = forward(
    s,
    "WO-1048",
    "operator-a",
    "Fabricator",
    "fabricator",
    "Use approved revision.",
  );
  const t = get(s, "WO-1048").transfers.at(-1);
  assert.equal(t.elapsedMinutes, 2);
  assert.equal(t.remarks, "Use approved revision.");
  assert.equal(t.recipientId, "fabricator");
});
test("separate active assignments stay visible and forwarding closes only the relevant task", () => {
  let s = m.initialState(),
    o = get(s, "WO-1048");
  o.assignments.push({
    id: "parallel",
    employeeId: "operator-b",
    assignedBy: "supervisor",
    stage: "Operator",
    at: new Date().toISOString(),
  });
  assert(m.isAssigned(o, person(s, "operator-b")));
  s = forward(s, o.id, "operator-b", "Accounts", "accounts");
  assert(!s.error);
  const active = m.activeAssignments(get(s, o.id));
  assert(active.some((a) => a.employeeId === "operator-a"));
  assert(active.some((a) => a.employeeId === "accounts"));
  assert(!active.some((a) => a.employeeId === "operator-b"));
});
test("only invoice completion marks the Work Order fully completed, for Billing or DC", () => {
  for (const dc of [false, true]) {
    let s = m.initialState();
    const id = "WO-1042";
    assert(!m.completed(get(s, id)));
    s = m.reducer(s, {
      type: "billing",
      actorId: "accounts",
      id,
      billing: { billing: !dc, dc, billed: "Yes", invoice: "Pending" },
    });
    assert(!m.completed(get(s, id)));
    s = m.reducer(s, {
      type: "billing",
      actorId: "accounts",
      id,
      billing: { billing: !dc, dc, billed: "Yes", invoice: "Completed" },
    });
    assert(m.completed(get(s, id)));
    assert.equal(m.workStatus(get(s, id)), "Completed");
  }
});
test("new PO/DC records cannot be completed before reaching Billing", () => {
  let s = create(m.initialState());
  s = m.reducer(s, {
    type: "billing",
    actorId: "accounts",
    id: s.orders[0].id,
    billing: { billing: true, dc: false, billed: "Yes", invoice: "Completed" },
  });
  assert(s.error);
});
test("Admin creates employees, roles and individual export grants using demo state", () => {
  let s = m.reducer(m.initialState(), {
    type: "createEmployee",
    actorId: "md",
    name: "New Demo Operator",
    role: "Operator",
  });
  assert(!s.error);
  const e = s.employees.at(-1);
  assert.equal(e.active, true);
  s = m.reducer(s, {
    type: "userGrant",
    actorId: "md",
    employeeId: e.id,
    capability: "export",
    enabled: true,
  });
  assert(m.can(s, person(s, e.id), "export"));
  assert(!m.can(s, person(s, "operator-a"), "export"));
  s = m.reducer(s, {
    type: "userGrant",
    actorId: "md",
    employeeId: e.id,
    capability: "export",
    enabled: false,
  });
  assert(!m.can(s, person(s, e.id), "export"));
});
test("role updates preserve employee identity; deactivated recipients are not selectable", () => {
  let s = m.reducer(m.initialState(), {
    type: "updateEmployee",
    actorId: "md",
    employeeId: "operator-b",
    role: "Designer",
    active: true,
  });
  assert.equal(person(s, "operator-b").role, "Designer");
  s = m.reducer(s, {
    type: "updateEmployee",
    actorId: "md",
    employeeId: "fabricator",
    role: "Fabricator",
    active: false,
  });
  assert(
    !m
      .allowedDestinations(s, get(s, "WO-1048"), person(s, "operator-a"))
      .includes("Fabricator"),
  );
  assert(forward(s, "WO-1048", "operator-a", "Fabricator", "fabricator").error);
});
test("non-Admins cannot change accounts/permissions or escalate their access", () => {
  for (const action of [
    { type: "createEmployee", name: "Fake Admin", role: "MD" },
    {
      type: "userGrant",
      employeeId: "operator-a",
      capability: "access",
      enabled: true,
    },
    { type: "grant", role: "Operator", capability: "approve", enabled: true },
  ])
    assert(
      m.reducer(m.initialState(), { ...action, actorId: "operator-a" }).error,
    );
});
test("request identity prevents accidental duplicate issues and handoffs", () => {
  const action = {
    type: "issue",
    actorId: "operator-a",
    id: "WO-1048",
    description: "One report",
    requestId: "one-request",
  };
  let s = m.reducer(m.initialState(), action);
  s = m.reducer(s, action);
  assert.equal(get(s, "WO-1048").issues.length, 1);
  assert.equal(s.events.filter((e) => e.title === "Issue reported").length, 1);
});
test("CSV escapes formula text and correctly exports new employee names", () => {
  const s = m.initialState();
  s.orders[0].project = '=HYPERLINK("bad")';
  const csv = ex.csv(s.orders, s.employees);
  assert(csv.includes('"\'=HYPERLINK(""bad"")"'));
  assert.equal(csv.split("\r\n").length, 9);
  assert(csv.includes("Arjun Kumar"));
});
test("XLSX remains a ZIP/OOXML workbook with text cells, not formulas", () => {
  const s = m.initialState();
  s.orders[0].project = "=1+1";
  const bytes = ex.xlsx(s.orders, s.employees),
    text = new TextDecoder().decode(bytes);
  assert.equal(new DataView(bytes.buffer).getUint32(0, true), 0x04034b50);
  assert(text.includes("xl/worksheets/sheet1.xml"));
  assert(text.includes('<t xml:space="preserve">=1+1</t>'));
  assert(!text.includes("<f>"));
  assert.equal(
    new DataView(bytes.buffer).getUint32(bytes.length - 22, true),
    0x06054b50,
  );
});
test("role changes do not allow an employee to forward under a previous task role", () => {
  const s = m.reducer(m.initialState(), {
    type: "updateEmployee",
    actorId: "md",
    employeeId: "operator-a",
    role: "Designer",
    active: true,
  });
  assert.equal(
    m.allowedDestinations(s, get(s, "WO-1048"), person(s, "operator-a")).length,
    0,
  );
});
test("permission controls cannot delegate MD-only approval or employee management to non-Admins", () => {
  const s = m.initialState();
  for (const capability of ["approve", "access"]) {
    const changed = m.reducer(s, {
      type: "userGrant",
      actorId: "md",
      employeeId: "operator-a",
      capability,
      enabled: true,
    });
    assert(changed.error);
    assert(!m.can(changed, person(changed, "operator-a"), capability));
  }
});

const reforward = (s, id, actorId, to, recipientId, remarks = "", requestId) =>
  m.reducer(s, {
    type: "reforward",
    id,
    actorId,
    to,
    recipientId,
    remarks,
    requestId,
  });

test("all assigned operational roles and both MDs can Reforward to an earlier or other department", () => {
  for (const [id, actorId, to, recipientId] of [
    ["WO-1042", "accounts", "Designer", "designer"],
    ["WO-1047", "md", "Designer", "designer"],
    ["WO-1046", "designer", "MD", "md2"],
    ["WO-1045", "supervisor", "Designer", "designer"],
    ["WO-1048", "operator-a", "Designer", "designer"],
    ["WO-1044", "fabricator", "Operator", "operator-b"],
    ["WO-1043", "qc", "Accounts", "accounts"],
  ]) {
    const s = reforward(m.initialState(), id, actorId, to, recipientId);
    assert(!s.error, `${actorId}: ${s.notice}`);
    assert.equal(get(s, id).ownerId, recipientId);
    assert.equal(get(s, id).stage, to);
    assert(m.isAssigned(get(s, id), person(s, recipientId)));
    assert(!m.isAssigned(get(s, id), person(s, actorId)));
    assert.equal(s.events[0].title, "Work reforwarded");
  }
  const s = m.initialState();
  const o = get(s, "WO-1047");
  o.ownerId = "md2";
  o.assignments[0].employeeId = "md2";
  assert(!reforward(s, o.id, "md2", "MD", "md").error);
});

test("Reforward permits a different employee in the same role without altering normal Forward routes", () => {
  const s = m.initialState(),
    o = get(s, "WO-1048"),
    actor = person(s, "operator-a");
  assert(!m.allowedDestinations(s, o, actor).includes("Operator"));
  assert(m.allowedReforwardDestinations(s, o, actor).includes("Operator"));
  const changed = reforward(s, o.id, actor.id, "Operator", "operator-b");
  assert(!changed.error);
  assert.equal(get(changed, o.id).ownerId, "operator-b");
});

test("MD can revoke Reforward per role or employee without revoking normal Forward", () => {
  let s = m.reducer(m.initialState(), {
    type: "grant",
    actorId: "md",
    role: "QC",
    capability: "reforward",
    enabled: false,
  });
  assert(reforward(s, "WO-1043", "qc", "Designer", "designer").error);
  assert(!forward(s, "WO-1043", "qc", "Accounts", "accounts").error);
  s = m.reducer(s, {
    type: "userGrant",
    actorId: "md2",
    employeeId: "qc",
    capability: "reforward",
    enabled: true,
  });
  assert(!reforward(s, "WO-1043", "qc", "Designer", "designer").error);
  s = m.reducer(s, {
    type: "userGrant",
    actorId: "md",
    employeeId: "qc",
    capability: "reforward",
    enabled: false,
  });
  assert(reforward(s, "WO-1043", "qc", "Designer", "designer").error);
});

test("Reforward never bypasses MD drawing approval for production recipients", () => {
  for (const [to, recipientId] of [
    ["Supervisor", "supervisor"],
    ["Operator", "operator-a"],
    ["Fabricator", "fabricator"],
    ["QC", "qc"],
  ]) {
    const s = m.initialState(),
      o = get(s, "WO-1046");
    assert(
      !m.allowedReforwardDestinations(s, o, person(s, "designer")).includes(to),
    );
    assert(reforward(s, o.id, "designer", to, recipientId).error);
  }
});

test("Reforward rejects self, inactive/wrong-role/already-assigned recipients and an unassigned MD", () => {
  const s = m.initialState();
  assert(reforward(s, "WO-1048", "operator-a", "Operator", "operator-a").error);
  assert(reforward(s, "WO-1043", "qc", "Designer", "accounts").error);
  assert(reforward(s, "WO-1043", "md2", "Designer", "designer").error);
  s.employees.find((e) => e.id === "designer").active = false;
  assert(reforward(s, "WO-1043", "qc", "Designer", "designer").error);
  get(s, "WO-1048").assignments.push({
    id: "existing",
    employeeId: "operator-b",
    assignedBy: "supervisor",
    stage: "Operator",
    at: new Date().toISOString(),
  });
  assert(reforward(s, "WO-1048", "operator-a", "Operator", "operator-b").error);
});

test("Reforward preserves parallel assignments and records distinct actor, recipient, timestamp, note and elapsed time", () => {
  const s = m.initialState(),
    o = get(s, "WO-1043");
  o.assignments[0].at = new Date(Date.now() - 15 * 60000).toISOString();
  o.assignments.push({
    id: "parallel",
    employeeId: "operator-b",
    assignedBy: "supervisor",
    stage: "Operator",
    at: new Date().toISOString(),
  });
  const next = reforward(
    s,
    o.id,
    "qc",
    "Designer",
    "designer",
    "Check the drawing reference",
    "reforward-1",
  );
  const changed = get(next, o.id),
    transfer = changed.transfers.at(-1);
  assert(m.isAssigned(changed, person(next, "operator-b")));
  assert(!m.isAssigned(changed, person(next, "qc")));
  assert.equal(transfer.action, "Reforward");
  assert.equal(transfer.fromEmployeeId, "qc");
  assert.equal(transfer.actorId, "qc");
  assert.equal(transfer.recipientId, "designer");
  assert.equal(transfer.remarks, "Check the drawing reference");
  assert(transfer.elapsedMinutes >= 15);
  assert(Number.isFinite(Date.parse(transfer.at)));
  assert.equal(
    reforward(
      next,
      o.id,
      "qc",
      "Designer",
      "designer",
      "duplicate",
      "reforward-1",
    ),
    next,
  );
  assert(reforward(next, o.id, "qc", "Accounts", "accounts").error);
});

test("Reforward away from Billing removes current billing readiness, and returning from production history restores it", () => {
  let s = reforward(m.initialState(), "WO-1043", "qc", "Accounts", "accounts");
  assert(get(s, "WO-1043").billingReady);
  s = reforward(s, "WO-1043", "accounts", "Designer", "designer");
  assert(!get(s, "WO-1043").billingReady);
  assert(
    m.reducer(s, {
      type: "billing",
      actorId: "accounts",
      id: "WO-1043",
      billing: { ...get(s, "WO-1043").billing, invoice: "Completed" },
    }).error,
  );
  s = reforward(s, "WO-1043", "designer", "Accounts", "accounts");
  assert(get(s, "WO-1043").billingReady);
});

test("returning an unapproved drawing to Accountant does not make it final billing work", () => {
  const s = reforward(
    m.initialState(),
    "WO-1046",
    "designer",
    "Accounts",
    "accounts",
  );
  assert(!s.error);
  assert(!get(s, "WO-1046").billingReady);
  assert(!m.completed(get(s, "WO-1046")));
});

test("DC billing keeps one original DC reference and saves date/number without completing the invoice", () => {
  let s = m.initialState();
  const o = get(s, "WO-1042"),
    originalDC = o.dc;
  s = m.reducer(s, {
    type: "billing",
    actorId: "accounts",
    id: o.id,
    billing: {
      ...o.billing,
      dcDate: "2026-11-18",
      billNumber: "  INV-2026-018  ",
      invoice: "Pending",
    },
  });
  assert(!s.error);
  assert.equal(get(s, o.id).dc, originalDC);
  assert.equal(get(s, o.id).billing.dcDate, "2026-11-18");
  assert.equal(get(s, o.id).billing.billNumber, "INV-2026-018");
  assert.equal(m.workStatus(get(s, o.id)), "Invoice pending");
  s = m.reducer(s, {
    type: "billing",
    actorId: "accounts",
    id: o.id,
    billing: { ...get(s, o.id).billing, invoice: "Completed" },
  });
  assert(m.completed(get(s, o.id)));
  assert(reforward(s, o.id, "accounts", "Designer", "designer").error);
  s = m.reducer(s, {
    type: "billing",
    actorId: "accounts",
    id: o.id,
    billing: { ...get(s, o.id).billing, invoice: "Pending" },
  });
  assert(!m.completed(get(s, o.id)));
  assert.equal(get(s, o.id).billing.billNumber, "INV-2026-018");
});

test("regular no-DC billing preserves existing flags and never requires or retains a DC date", () => {
  let s = forward(
    m.initialState(),
    "WO-1048",
    "operator-a",
    "Accounts",
    "accounts",
  );
  const o = get(s, "WO-1048");
  s = m.reducer(s, {
    type: "billing",
    actorId: "accounts",
    id: o.id,
    billing: {
      ...o.billing,
      billing: true,
      billed: "Yes",
      dcDate: "",
      billNumber: "BILL-100",
      invoice: "Completed",
    },
  });
  assert(!s.error);
  assert(m.completed(get(s, o.id)));
  assert.equal(get(s, o.id).billing.dcDate, "");
  assert.equal(get(s, o.id).billing.billed, "Yes");
  assert.equal(get(s, o.id).billing.billNumber, "BILL-100");
});

test("invalid billing dates/numbers do not mutate saved billing state", () => {
  for (const invalid of [
    { dcDate: "2026-02-30" },
    { dcDate: "not-a-date" },
    { billNumber: "x".repeat(101) },
  ]) {
    const s = m.initialState(),
      before = get(s, "WO-1042").billing;
    const next = m.reducer(s, {
      type: "billing",
      actorId: "accounts",
      id: "WO-1042",
      billing: { ...before, ...invalid },
    });
    assert(next.error);
    assert.deepEqual(get(next, "WO-1042").billing, before);
  }
});

test("saved billing date and number survive unrelated work and permission updates", () => {
  let s = m.initialState();
  const billing = {
    ...get(s, "WO-1042").billing,
    dcDate: "2026-11-18",
    billNumber: "INV-118",
    invoice: "Pending",
  };
  s = m.reducer(s, {
    type: "billing",
    actorId: "accounts",
    id: "WO-1042",
    billing,
  });
  s = create(s, { workOrderNumber: "CRIS-PRESERVE" });
  s = forward(s, "CRIS-PRESERVE", "accounts", "MD", "md2");
  s = m.reducer(s, {
    type: "userGrant",
    actorId: "md2",
    employeeId: "qc",
    capability: "reforward",
    enabled: false,
  });
  s = forward(s, "WO-1048", "operator-a", "Accounts", "accounts");
  assert.equal(get(s, "WO-1042").billing.dcDate, "2026-11-18");
  assert.equal(get(s, "WO-1042").billing.billNumber, "INV-118");
  assert(!m.completed(get(s, "WO-1042")));
});

test("saving billing metadata does not duplicate an invoice completion event or change completion", () => {
  let s = m.initialState();
  s = m.reducer(s, {
    type: "billing",
    actorId: "accounts",
    id: "WO-1042",
    billing: { ...get(s, "WO-1042").billing, invoice: "Completed" },
  });
  s = m.reducer(s, {
    type: "billing",
    actorId: "accounts",
    id: "WO-1042",
    billing: {
      ...get(s, "WO-1042").billing,
      dcDate: "2026-11-18",
      billNumber: "INV-FINAL",
    },
  });
  assert(m.completed(get(s, "WO-1042")));
  assert.equal(s.events[0].title, "Billing details saved");
  assert.equal(
    s.events.filter((e) => e.title === "Invoice completed").length,
    1,
  );
});

test("Reforward recipients come from current ERP users, including newly added Accountants", () => {
  let s = m.reducer(m.initialState(), {
    type: "createEmployee",
    actorId: "md",
    name: "Second Accountant",
    role: "Accounts",
  });
  const target = s.employees.find((e) => e.name === "Second Accountant");
  s = reforward(s, "WO-1043", "qc", "Accounts", target.id);
  assert(!s.error);
  assert(m.isAssigned(get(s, "WO-1043"), target));
  assert(m.visibleOrders(s, target).some((o) => o.id === "WO-1043"));
});

test("already-received Billing work can return from an earlier department even without seeded production history", () => {
  let s = m.initialState();
  assert(get(s, "WO-1042").billingReady);
  s = reforward(s, "WO-1042", "accounts", "Designer", "designer");
  assert(!get(s, "WO-1042").billingReady);
  s = reforward(s, "WO-1042", "designer", "Accounts", "accounts");
  assert(!s.error);
  assert(get(s, "WO-1042").billingReady);
  assert(!m.completed(get(s, "WO-1042")));
});

function runManufacturing(withQc) {
  let state = m.clientPreviewState();
  const id = "WO-1001";
  const getOrder = () => get(state, id);
  const apply = (action, expectedError = false) => {
    state = m.reducer(state, action);
    assert.equal(state.error, expectedError, state.notice);
  };
  const command = (actorId, kind, fields = {}, expectedError = false, orderId = id) =>
    apply({ type: "manufacturing", actorId, id: orderId, command: { kind, ...fields } }, expectedError);
  const forward = (actorId, to, recipientId, expectedError = false) =>
    apply({ type: "forward", actorId, id, to, recipientId }, expectedError);
  apply({ type: "create", actorId: "accounts", order: base });
  assert.equal(getOrder().id, id);
  forward("accounts", "MD", "md", true);
  forward("accounts", "Designer", "designer");
  apply({ type: "drawing", id, actorId: "designer", files: [file], note: "", recipientId: "md" });
  const revisionId = m.currentRevision(getOrder()).id;
  apply({ type: "review", id, actorId: "md", revisionId, approve: false, note: "" });
  assert.equal(m.currentRevision(getOrder()).decision, "On Hold");
  forward("md", "Production", "production", true);
  apply({ type: "review", id, actorId: "md", revisionId, approve: true, note: "" });
  forward("md", "Production", "production");
  command("production", "allocate", { employeeId: "team-a", helpers: 2 }, true);
  forward("production", "Procurement", "procurement");
  command("procurement", "procured");
  assert.equal(getOrder().ownerId, "production");
  command("production", "allocate", { employeeId: "team-a", helpers: 2 });
  assert.equal(getOrder().manufacturing.fitter.status, "Not Started");
  assert.equal(m.fitterTime(getOrder().manufacturing.fitter), 0);
  command("team-b", "start", {}, true);
  command("team-a", "start");
  const first = getOrder().manufacturing.fitter.sessions[0];
  command("team-a", "start", {}, false, "WO-1002");
  const paused = getOrder().manufacturing.fitter;
  assert.equal(paused.status, "Paused — Work Switched");
  assert.equal(paused.sessions[0].reason, "Automatic Work Order Switch");
  assert.equal(paused.sessions[0].startedAt, first.startedAt);
  assert.equal(m.fitterTime(paused, Date.now() + 100000), Date.parse(paused.sessions[0].endedAt) - Date.parse(first.startedAt));
  command("team-a", "resume");
  assert.equal(get(state, "WO-1002").manufacturing.fitter.status, "Paused — Work Switched");
  assert.equal(getOrder().manufacturing.fitter.sessions.length, 2);
  command("team-a", "requestHold");
  assert.equal(getOrder().manufacturing.fitter.status, "Hold Approval Pending");
  command("team-a", "resume", {}, true);
  command("accounts", "approveHold", {}, true);
  command("production", "rejectHold");
  assert.equal(getOrder().manufacturing.fitter.status, "Hold Rejected");
  assert.ok(getOrder().manufacturing.fitter.sessions.every((session) => session.endedAt));
  command("team-a", "resume");
  command("team-a", "requestHold");
  command("md", "approveHold");
  command("team-a", "start", {}, true);
  command("team-a", "resume");
  assert.equal(state.orders.filter((o) => o.manufacturing.fitter?.status === "Active").length, 1);
  apply({ type: "hours", id, actorId: "team-a", person: "Helper A", date: "2026-11-20", hours: 3 });
  assert.equal(m.totalHours(getOrder()), 3);
  forward("team-a", "Accounts", "accounts", true);
  command("team-a", "complete");
  assert.equal(getOrder().ownerId, "production");
  if (withQc) {
    forward("production", "QC", "qc");
    forward("qc", "Accounts", "accounts", true);
    command("qc", "qcReturn");
    assert.equal(getOrder().ownerId, "production");
  }
  forward("production", "Accounts", "accounts");
  command("accounts", "close", { invoice: "", dc: "", dcDate: "" }, true);
  command("accounts", "close", { invoice: withQc ? "" : "INV-101", dc: withQc ? "DC-201" : "", dcDate: "2026-11-20" });
  assert.equal(getOrder().manufacturing.closure.actorId, "accounts");
  assert.equal(m.completed(getOrder()), true);
  forward("accounts", "Designer", "designer", true);
  assert.ok(state.events.every((event) => event.category));
  assert.ok(state.events.some((event) => event.category === "HOLD" && event.title === "Hold resumed"));
  assert.ok(state.events.some((event) => event.category === "WORK ORDER" && event.title === "Work Order closed"));
}
test("client preview manufacturing flow closes after optional QC returns to Production", () => runManufacturing(true));
test("client preview manufacturing flow also closes directly from Production", () => runManufacturing(false));
test("client preview finance viewing is individually granted and defaults to MD", () => {
  let state = m.clientPreviewState();
  const accounts = m.employee("accounts", state.employees);
  const md = m.employee("md", state.employees);
  assert.equal(m.can(state, md, "profit"), true);
  assert.equal(m.can(state, accounts, "profit"), false);
  state = m.reducer(state, { type: "grant", actorId: "md", role: "Accounts", capability: "profit", enabled: true });
  assert.equal(state.error, true);
  state = m.reducer(state, { type: "userGrant", actorId: "md", employeeId: "accounts", capability: "profit", enabled: true });
  assert.equal(m.can(state, accounts, "profit"), true);
  assert.equal(m.can(state, accounts, "netProfit"), false);
});
