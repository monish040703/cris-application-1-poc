import type { Employee, WorkOrder } from "./model";
import {
  employee,
  employees,
  totalHours,
  activeAssignments,
  workStatus,
} from "./model";
export const headers = [
  "Work order",
  "Project",
  "Project type",
  "Required quantity",
  "Unit",
  "PO number",
  "DC number",
  "Start date",
  "Due date",
  "Priority",
  "Stage",
  "Status",
  "Assigned employee",
  "Labour hours",
  "Billed",
  "DC invoice",
];
export const rows = (orders: WorkOrder[], people: Employee[] = employees) =>
  orders.map((o) => [
    o.id,
    o.project,
    o.projectType,
    o.quantity,
    o.unit,
    o.po,
    o.dc,
    o.start,
    o.due,
    o.priority,
    o.stage,
    workStatus(o),
    activeAssignments(o)
      .map((a) => employee(a.employeeId, people).name)
      .join("; "),
    totalHours(o),
    o.billing.billed,
    o.billing.invoice,
  ]);
export const safeCell = (value: unknown) =>
  /^[\s]*[=+\-@\t\r]/.test(String(value)) ? `'${value}` : String(value);
export const csv = (orders: WorkOrder[], people: Employee[] = employees) =>
  "\uFEFF" +
  [headers, ...rows(orders, people)]
    .map((row) =>
      row.map((cell) => `"${safeCell(cell).replaceAll('"', '""')}"`).join(","),
    )
    .join("\r\n");
const xml = (s: unknown) =>
  String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .split("")
    .filter((c) => c.charCodeAt(0) >= 32 || ["\t", "\n", "\r"].includes(c))
    .join("");
function crc32(bytes: Uint8Array) {
  let crc = -1;
  for (const b of bytes) {
    crc ^= b;
    for (let i = 0; i < 8; i++) crc = (crc >>> 1) ^ (crc & 1 ? 0xedb88320 : 0);
  }
  return (crc ^ -1) >>> 0;
}
// Minimal uncompressed ZIP/OOXML workbook. All text is an inline string, never a formula.
export function xlsx(
  orders: WorkOrder[],
  people: Employee[] = employees,
): Uint8Array {
  const sheet = [headers, ...rows(orders, people)]
    .map(
      (row, i) =>
        `<row r="${i + 1}">${row.map((v, j) => `<c r="${String.fromCharCode(65 + j)}${i + 1}" ${typeof v === "number" ? 't="n"' : 't="inlineStr"'}>${typeof v === "number" ? `<v>${v}</v>` : `<is><t xml:space="preserve">${xml(v)}</t></is>`}</c>`).join("")}</row>`,
    )
    .join("");
  const files: Record<string, string> = {
    "[Content_Types].xml":
      '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
    "_rels/.rels":
      '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
    "xl/workbook.xml":
      '<?xml version="1.0"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Work Orders" sheetId="1" r:id="rId1"/></sheets></workbook>',
    "xl/_rels/workbook.xml.rels":
      '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
    "xl/worksheets/sheet1.xml": `<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="16" width="24" customWidth="1"/></cols><sheetData>${sheet}</sheetData><autoFilter ref="A1:P${orders.length + 1}"/></worksheet>`,
  };
  const enc = new TextEncoder(),
    chunks: Uint8Array[] = [],
    directory: Uint8Array[] = [];
  let offset = 0;
  for (const [name, body] of Object.entries(files)) {
    const n = enc.encode(name),
      data = enc.encode(body),
      crc = crc32(data),
      local = new Uint8Array(30 + n.length),
      h = new DataView(local.buffer);
    h.setUint32(0, 0x04034b50, true);
    h.setUint16(4, 20, true);
    h.setUint32(14, crc, true);
    h.setUint32(18, data.length, true);
    h.setUint32(22, data.length, true);
    h.setUint16(26, n.length, true);
    local.set(n, 30);
    const central = new Uint8Array(46 + n.length),
      d = new DataView(central.buffer);
    d.setUint32(0, 0x02014b50, true);
    d.setUint16(4, 20, true);
    d.setUint16(6, 20, true);
    d.setUint32(16, crc, true);
    d.setUint32(20, data.length, true);
    d.setUint32(24, data.length, true);
    d.setUint16(28, n.length, true);
    d.setUint32(42, offset, true);
    central.set(n, 46);
    chunks.push(local, data);
    directory.push(central);
    offset += local.length + data.length;
  }
  const directorySize = directory.reduce((s, b) => s + b.length, 0),
    end = new Uint8Array(22),
    e = new DataView(end.buffer);
  e.setUint32(0, 0x06054b50, true);
  e.setUint16(8, directory.length, true);
  e.setUint16(10, directory.length, true);
  e.setUint32(12, directorySize, true);
  e.setUint32(16, offset, true);
  const result = new Uint8Array(offset + directorySize + 22);
  let cursor = 0;
  for (const b of [...chunks, ...directory, end]) {
    result.set(b, cursor);
    cursor += b.length;
  }
  return result;
}
export function download(
  orders: WorkOrder[],
  format: "csv" | "xlsx",
  people: Employee[] = employees,
) {
  const body =
    format === "csv"
      ? csv(orders, people)
      : (xlsx(orders, people).buffer as ArrayBuffer);
  const blob = new Blob([body], {
      type:
        format === "csv"
          ? "text/csv;charset=utf-8"
          : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }),
    url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `CRIS-Work-Orders.${format}`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
