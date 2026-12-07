"""Module 2 - Vehicles · Sprint 2 · story 6.1 (vehicles part)  ·  Owner: Abdallah Salhi

CSV, Excel and PDF exports of the administrators' vehicles list. They receive the
queryset already filtered by queries.filter_vehicles, so the exported file always
matches the screen. Private document files and document numbers are never exported.
"""
import csv
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone


def _earliest_expiry(vehicle):
    dates = [d.expiry_date for d in vehicle.documents.all() if d.expiry_date]
    return min(dates).strftime("%d/%m/%Y") if dates else ""


def _doc_count(vehicle):
    return f"{vehicle.documents.count()} / 3"


# (header, value of one vehicle) · private document numbers and files never leave the app
EXPORT_COLUMNS = [
    ("ID", lambda v: v.pk),
    ("Plate", lambda v: v.plate_number),
    ("Brand", lambda v: v.brand),
    ("Model", lambda v: v.model),
    ("Color", lambda v: v.color),
    ("Year", lambda v: v.year),
    ("Seats", lambda v: v.seats),
    ("Owner", lambda v: v.owner.get_full_name() or v.owner.email),
    ("Owner e-mail", lambda v: v.owner.email),
    ("Status", lambda v: v.get_status_display()),
    ("Documents", _doc_count),
    ("Earliest expiry", _earliest_expiry),
    ("Reviewed by", lambda v: v.verified_by.get_full_name() if v.verified_by else ""),
    ("Submitted on", lambda v: timezone.localtime(v.created_at).strftime("%d/%m/%Y")),
]

CONTENT_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


def _response(fmt, content):
    name = f"coride-vehicles-{timezone.localdate():%Y-%m-%d}.{fmt}"
    response = HttpResponse(content, content_type=CONTENT_TYPES[fmt])
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def _safe(value):
    """Prefix leading formula characters so Excel treats every cell as plain text."""
    value = "" if value is None else str(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@", chr(9), chr(13)) else value


def _rows(vehicles):
    return [[_safe(get(v)) for _, get in EXPORT_COLUMNS] for v in vehicles]


def export_csv(vehicles):
    response = _response("csv", "")
    response.write("\ufeff")  # UTF-8 BOM for Excel compatibility
    writer = csv.writer(response)
    writer.writerow([h for h, _ in EXPORT_COLUMNS])
    writer.writerows(_rows(vehicles))
    return response


def export_xlsx(vehicles):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = "Vehicles"
    sheet.append([h for h, _ in EXPORT_COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D3F8F")

    rows = _rows(vehicles)
    for row in rows:
        sheet.append(row)

    for k, (header, _) in enumerate(EXPORT_COLUMNS, start=1):
        width = max([len(header)] + [len(str(r[k - 1])) for r in rows])
        sheet.column_dimensions[get_column_letter(k)].width = min(width + 2, 40)

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(EXPORT_COLUMNS))}{max(len(rows) + 1, 1)}"
    out = BytesIO()
    book.save(out)
    return _response("xlsx", out.getvalue())


PDF_COLUMNS = ["Plate", "Brand", "Model", "Year", "Seats", "Owner", "Status", "Documents", "Earliest expiry"]


def export_pdf(vehicles, stats, filters, admin):
    """PDF report: header, who/when, active filters, summary metrics, and vehicles table."""
    from xml.sax.saxutils import escape

    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    cobalt, deep, mist = colors.HexColor("#1D3F8F"), colors.HexColor("#0D1C54"), colors.HexColor("#EEF3FD")
    styles = getSampleStyleSheet()
    styles["Title"].textColor = deep
    styles["Title"].alignment = 0
    small = styles["BodyText"].clone("small", fontSize=8, leading=10)
    now = timezone.localtime()

    def page_frame(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#5F6A84"))
        canvas.drawString(1.5 * cm, 1 * cm, f"CoRide · vehicles report · {now:%d/%m/%Y %H:%M}")
        canvas.drawRightString(landscape(A4)[0] - 1.5 * cm, 1 * cm, f"Page {doc.page}")
        canvas.restoreState()

    who = escape(admin.get_full_name() or admin.email)
    filter_text = escape(", ".join(f"{label}: {value}" for label, value in filters) or "none (every vehicle)")
    story = [
        Paragraph("CoRide · Vehicles report", styles["Title"]),
        Paragraph(f"Generated on {now:%d/%m/%Y at %H:%M} by {who}.", styles["BodyText"]),
        Paragraph(f"Filters: {filter_text}", styles["BodyText"]),
        Spacer(1, 0.4 * cm),
    ]

    summary = [
        ["Total vehicles", "Pending", "Accepted", "Refused", "Docs expired", "Expiring ≤ 30d"],
        [
            stats["total"],
            stats["pending"],
            stats["accepted"],
            stats["refused"],
            stats["documents_expired"],
            stats["expiring_soon"],
        ],
    ]
    box = Table(summary, hAlign="LEFT")
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), mist), ("TEXTCOLOR", (0, 0), (-1, 0), deep),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTSIZE", (0, 1), (-1, 1), 13), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("BOX", (0, 0), (-1, -1), 0.5, cobalt), ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D8DFEE")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))

    keep = [k for k, (h, _) in enumerate(EXPORT_COLUMNS) if h in PDF_COLUMNS]
    rows = _rows(vehicles)
    story += [
        box,
        Spacer(1, 0.5 * cm),
        Paragraph(f"{len(rows)} vehicle{'s' if len(rows) != 1 else ''} in this report", styles["Heading3"]),
    ]
    data = [[EXPORT_COLUMNS[k][0] for k in keep]] + [[Paragraph(escape(str(r[k])), small) for k in keep] for r in rows]
    table = Table(data, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cobalt), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, mist]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D8DFEE")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(table)

    out = BytesIO()
    SimpleDocTemplate(
        out,
        pagesize=landscape(A4),
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.8 * cm,
        title="CoRide vehicles report",
    ).build(story, onFirstPage=page_frame, onLaterPages=page_frame)
    return _response("pdf", out.getvalue())
