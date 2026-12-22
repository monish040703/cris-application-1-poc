# Frozen OOXML document literals retain readable schema definitions.
# ruff: noqa: E501
"""CSV/Excel generation from already-authorized rows; no profit fields."""

import csv
import io
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile

HEADERS = ["Work Order", "Project", "PO", "DC", "Stage", "Invoice", "DC Date", "Bill Number"]


def report_rows(orders):
    return [
        [o[k] for k in ["id", "project", "po", "dc", "stage"]]
        + [o["billing"][k] for k in ["invoice", "dcDate", "billNumber"]]
        for o in orders
    ]


def csv_bytes(orders):
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(HEADERS)
    for row in report_rows(orders):
        writer.writerow(
            ["'" + str(v) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v for v in row]
        )
    return stream.getvalue().encode("utf-8-sig")


def xlsx_bytes(orders):
    # Inline text cells prevent formulas without adding a spreadsheet runtime dependency.
    output = io.BytesIO()
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            """<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>""",
        )
        archive.writestr(
            "_rels/.rels",
            """<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>""",
        )
        archive.writestr(
            "xl/workbook.xml",
            """<?xml version="1.0" encoding="UTF-8"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Work Orders" sheetId="1" r:id="rId1"/></sheets></workbook>""",
        )
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            """<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>""",
        )

        def clean(value):
            return escape("".join(c for c in str(value) if ord(c) >= 32 or c in "\n\r\t"))

        rows = []
        for index, row in enumerate([HEADERS, *report_rows(orders)], 1):
            cells = "".join(
                f'<c r="{chr(65 + i)}{index}" t="inlineStr"><is><t xml:space="preserve">{clean(value)}</t></is></c>'
                for i, value in enumerate(row)
            )
            rows.append(f'<row r="{index}">{cells}</row>')
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            + "".join(rows)
            + "</sheetData></worksheet>",
        )
    return output.getvalue()
