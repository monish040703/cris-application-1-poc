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
const sampleFile = {
  id: "test-file",
  name: "drawing.pdf",
  size: 123,
  type: "application/pdf",
};
const order = (state, id) => state.orders.find((o) => o.id === id);
function submit(s, id = "WO-1046") {
  return m.reducer(s, {
    type: "drawing",
    actorId: "designer",
    id,
    files: [sampleFile],
    note: "Revision for review",
  });
}
function review(s, id, approve = true, note = "Approved") {
  return m.reducer(s, {
    type: "review",
    actorId: "md",
    id,
    revisionId: m.currentRevision(order(s, id)).id,
    approve,
    note,
  });
}
const create = (s, po = "", dc = "") =>
  m.reducer(s, {
    type: "create",
    actorId: "accounts",
    order: {
      project: "New project",
      po,
      dc,
      start: "2026-10-31",
      due: "2026-11-07",
      priority: "Urgent",
    },
  });
test("PO-only, DC-only, both and unspecified references remain independent", () => {
  for (const [po, dc] of [
    ["PO-1", ""],
    ["", "DC-1"],
    ["PO-1", "DC-1"],
    ["", ""],
  ]) {
    const s = create(m.initialState(), po, dc);
    assert.equal(s.error, false);
    assert.equal(s.orders[0].po, po);
    assert.equal(s.orders[0].dc, dc);
    assert.equal(s.orders[0].billing.invoice, "Not recorded");
  }
});
test("new projects enter dropdown and unauthorized creation leaves records unchanged", () => {
  const initial = m.initialState(),
    s = create(initial);
  assert(s.projects.includes("New project"));
  const denied = m.reducer(initial, {
    type: "create",
    actorId: "operator-a",
    order: s.orders[0],
  });
  assert(denied.error);
  assert.deepEqual(denied.orders, initial.orders);
});
test("drawing approval gates Operator assignment", () => {
  const s = m.reducer(m.initialState(), {
    type: "assign",
    actorId: "supervisor",
    id: "WO-1047",
    employeeId: "operator-a",
  });
  assert(s.error);
  assert.equal(order(s, "WO-1047").stage, "MD");
});
test("rejected drawing, note and files survive revision and approval", () => {
  let s = submit(m.initialState());
  assert.equal(order(s, "WO-1046").stage, "MD");
  s = review(s, "WO-1046", false, "Change hole spacing");
  assert.equal(order(s, "WO-1046").stage, "Designer");
  s = submit(s);
  s = review(s, "WO-1046");
  const o = order(s, "WO-1046");
  assert.equal(o.revisions.length, 2);
  assert.equal(o.revisions[0].reviewNote, "Change hole spacing");
  assert.equal(o.revisions[0].files[0].name, "drawing.pdf");
  assert.equal(o.revisions[1].decision, "Approved");
  assert.equal(o.stage, "Supervisor");
});
test("empty changes-request note and stale revision approval are denied", () => {
  let s = submit(m.initialState());
  const rev = m.currentRevision(order(s, "WO-1046"));
  assert(review(s, "WO-1046", false, " ").error);
  s = review(s, "WO-1046", false, "Revise");
  s = submit(s);
  const stale = m.reducer(s, {
    type: "review",
    actorId: "md",
    id: "WO-1046",
    revisionId: rev.id,
    approve: true,
    note: "",
  });
  assert(stale.error);
  assert.equal(order(stale, "WO-1046").stage, "MD");
});
test("Operator queues and forwarding isolate individual employees", () => {
  const s = m.initialState();
  assert(
    !m
      .visibleOrders(s, m.employee("operator-b"))
      .some((o) => o.id === "WO-1048"),
  );
  const wrong = m.reducer(s, {
    type: "forward",
    actorId: "operator-b",
    id: "WO-1048",
    to: "Fabricator",
    recipientId: "fabricator",
  });
  assert(wrong.error);
  const right = m.reducer(s, {
    type: "forward",
    actorId: "operator-a",
    id: "WO-1048",
    to: "Fabricator",
    recipientId: "fabricator",
  });
  assert.equal(order(right, "WO-1048").ownerId, "fabricator");
  assert.equal(order(right, "WO-1048").transfers[0].actorId, "operator-a");
  assert(order(right, "WO-1048").assignments[0].endedAt);
});
test("Supervisor assigns approved work to a specific Operator", () => {
  const s = m.reducer(m.initialState(), {
    type: "assign",
    actorId: "supervisor",
    id: "WO-1045",
    employeeId: "operator-b",
  });
  assert.equal(s.error, false);
  assert.equal(order(s, "WO-1045").stage, "Operator");
  assert.equal(order(s, "WO-1045").ownerId, "operator-b");
});
test("Fabricator can route through QC or directly to Accounts", () => {
  for (const [to, recipientId] of [
    ["QC", "qc"],
    ["Accounts", "accounts"],
  ]) {
    let s = m.reducer(m.initialState(), {
      type: "forward",
      actorId: "fabricator",
      id: "WO-1044",
      to,
      recipientId,
    });
    assert.equal(s.error, false);
    assert.equal(order(s, "WO-1044").stage, to);
    if (to === "QC") {
      s = m.reducer(s, {
        type: "forward",
        actorId: "qc",
        id: "WO-1044",
        to: "Accounts",
        recipientId: "accounts",
      });
      assert.equal(order(s, "WO-1044").stage, "Accounts");
    }
  }
});
test("incorrect-stage route and mismatched recipient are denied", () => {
  const s = m.initialState();
  for (const [to, recipientId] of [
    ["Accounts", "accounts"],
    ["Fabricator", "qc"],
  ]) {
    assert(
      m.reducer(s, {
        type: "forward",
        actorId: "operator-a",
        id: "WO-1048",
        to,
        recipientId,
      }).error,
    );
  }
});
test("daily hours record person/date/actor without creating an ERP user", () => {
  const initial = m.initialState();
  const s = m.reducer(initial, {
    type: "hours",
    actorId: "operator-a",
    id: "WO-1048",
    person: "External labour person",
    date: "2026-10-31",
    hours: 7.25,
  });
  assert(!s.error);
  const h = order(s, "WO-1048").hours.at(-1);
  assert.equal(h.person, "External labour person");
  assert.equal(h.actorId, "operator-a");
  assert.equal(h.hours, 7.25);
  assert.equal(m.employees.length, 8);
});
test("negative, zero, infinite hours and another Operator work are denied", () => {
  for (const hours of [0, -1, Infinity, NaN])
    assert(
      m.reducer(m.initialState(), {
        type: "hours",
        actorId: "operator-a",
        id: "WO-1048",
        person: "Mani",
        date: "2026-10-31",
        hours,
      }).error,
    );
  assert(
    m.reducer(m.initialState(), {
      type: "hours",
      actorId: "operator-b",
      id: "WO-1048",
      person: "Mani",
      date: "2026-10-31",
      hours: 1,
    }).error,
  );
});
test("DC reference never automatically marks billed or invoice completed", () => {
  const s = create(m.initialState(), "", "DC-100");
  assert.equal(s.orders[0].billing.billed, "Not checked");
  assert.equal(s.orders[0].billing.invoice, "Not recorded");
});
test("Accounts independently records billed and DC invoice status", () => {
  const s = m.reducer(m.initialState(), {
    type: "billing",
    actorId: "accounts",
    id: "WO-1042",
    billing: { billing: true, dc: true, billed: "No", invoice: "Pending" },
  });
  assert.equal(s.error, false);
  assert.equal(order(s, "WO-1042").billing.billed, "No");
  assert.equal(order(s, "WO-1042").billing.invoice, "Pending");
  assert(
    m.reducer(s, {
      type: "billing",
      actorId: "accounts",
      id: "WO-1048",
      billing: order(s, "WO-1042").billing,
    }).error,
  );
});
test("permission edits require MD and revocation removes capability", () => {
  const s = m.reducer(m.initialState(), {
    type: "grant",
    actorId: "md",
    role: "Accounts",
    capability: "allWork",
    enabled: false,
  });
  assert(!m.can(s, m.employee("accounts"), "allWork"));
  assert(
    m.reducer(s, {
      type: "grant",
      actorId: "accounts",
      role: "Accounts",
      capability: "approve",
      enabled: true,
    }).error,
  );
  assert(
    m.reducer(s, {
      type: "grant",
      actorId: "md",
      role: "MD",
      capability: "access",
      enabled: false,
    }).error,
  );
});
test("existing file formats preserved; unsupported executable rejected", () => {
  for (const ext of ["pdf", "png", "jpg", "jpeg", "dwg", "dxf"])
    assert(m.validFile(`drawing.${ext}`));
  assert(!m.validFile("drawing.exe"));
});
test("CSV quotes fields and neutralizes spreadsheet formulas", () => {
  const s = m.initialState();
  s.orders[0].project = '=HYPERLINK("bad")';
  const csv = ex.csv(s.orders);
  assert(csv.includes('"\'=HYPERLINK(""bad"")"'));
  assert.equal(csv.split("\r\n").length, 9);
});
test("XLSX is an OOXML ZIP with inline text and no formula elements", () => {
  const s = m.initialState();
  s.orders[0].project = "=1+1";
  const bytes = ex.xlsx(s.orders),
    body = new TextDecoder().decode(bytes);
  assert.equal(new DataView(bytes.buffer).getUint32(0, true), 0x04034b50);
  assert(body.includes("[Content_Types].xml"));
  assert(body.includes("xl/worksheets/sheet1.xml"));
  assert(body.includes('<t xml:space="preserve">=1+1</t>'));
  assert(!body.includes("<f>"));
  assert.equal(
    new DataView(bytes.buffer).getUint32(bytes.length - 22, true),
    0x06054b50,
  );
});
test("suggested Work Order number is editable and manual numbers are preserved", () => {
  const initial = m.initialState();
  assert.equal(m.suggestWorkOrderNumber(initial.orders), "WO-1049");
  const s = m.reducer(initial, {
    type: "create",
    actorId: "accounts",
    order: {
      workOrderNumber: "CRIS/2026/001",
      project: "Custom numbering",
      po: "",
      dc: "",
      start: "2026-10-31",
      due: "2026-11-07",
      priority: "Regular",
    },
  });
  assert(!s.error);
  assert.equal(s.orders[0].id, "CRIS/2026/001");
  assert.equal(m.suggestWorkOrderNumber(s.orders), "WO-1049");
});
test("manual duplicates are rejected case-insensitively without creating a record", () => {
  const initial = m.initialState();
  const s = m.reducer(initial, {
    type: "create",
    actorId: "accounts",
    order: {
      workOrderNumber: " wo-1048 ",
      project: "Custom numbering",
      po: "",
      dc: "",
      start: "2026-10-31",
      due: "2026-11-07",
      priority: "Regular",
    },
  });
  assert(s.error);
  assert.equal(s.orders.length, initial.orders.length);
});
test("reference repository CAD formats STEP, STP and STF preserve their original names", () => {
  for (const extension of ["STEP", "STP", "STF"]) {
    const name = `assembly.${extension}`;
    assert(m.validFile(name));
    const s = m.reducer(m.initialState(), {
      type: "drawing",
      actorId: "designer",
      id: "WO-1046",
      files: [{ ...sampleFile, name }],
      note: "CAD format test",
    });
    assert(!s.error);
    assert.equal(m.currentRevision(order(s, "WO-1046")).files[0].name, name);
  }
});
test("saved drawing drafts survive workspace reopening without bypassing MD review", () => {
  let s = m.reducer(m.initialState(), {
    type: "saveDrawingDraft",
    actorId: "designer",
    id: "WO-1046",
    files: [sampleFile],
    note: "Draft drawing",
  });
  assert(!s.error);
  assert.equal(order(s, "WO-1046").stage, "Designer");
  assert.equal(order(s, "WO-1046").revisions.length, 0);
  assert.equal(order(s, "WO-1046").drawingDraft.files[0].name, "drawing.pdf");
  s = submit(s);
  assert.equal(order(s, "WO-1046").drawingDraft, undefined);
  assert.equal(order(s, "WO-1046").stage, "MD");
});
test("forwarding preserves optional remarks and selected recipient", () => {
  const s = m.reducer(m.initialState(), {
    type: "forward",
    actorId: "operator-a",
    id: "WO-1048",
    to: "Fabricator",
    recipientId: "fabricator",
    remarks: "Use approved drawing revision 1.",
  });
  assert(!s.error);
  assert.equal(
    order(s, "WO-1048").transfers[0].remarks,
    "Use approved drawing revision 1.",
  );
  assert.equal(order(s, "WO-1048").transfers[0].recipientId, "fabricator");
});
