"""Module 4 - Sprint 2 · story 6.1 (reservations part)  ·  Owner: Selim Aschi

CSV, Excel and PDF exports of the administrators' reservations list. They receive
the queryset already filtered by queries.filter_reservations, so the file matches
the screen. Same pattern as users/exports.py: ONE column list feeds the 3 formats,
and `_safe()` stops Excel formula injection.
Never exported: phone numbers, e-mail of drivers, identity documents.
"""
import csv
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone


def _local(value, fmt="%d/%m/%Y %H:%M"):
    return timezone.localtime(value).strftime(fmt) if value else ""


# (header, value of one reservation) · the only columns that ever leave the app
EXPORT_COLUMNS = [
    ("ID", lambda r: r.pk),
    ("Passenger", lambda r: r.passenger.get_full_name()),
    ("Passenger e-mail", lambda r: r.passenger.email),
    ("Driver", lambda r: r.trip.driver.get_full_name()),
    ("From", lambda r: r.trip.departure_city),
    ("To", lambda r: r.trip.arrival_city),
    ("Departure", lambda r: _local(r.trip.departure_datetime)),
    ("Seats", lambda r: r.seats),
    ("Price per seat (TND)", lambda r: r.trip.price_per_seat),
    ("Total (TND)", lambda r: r.total_price),
    ("Status", lambda r: r.get_status_display()),
    ("Ticket code", lambda r: r.ticket_code),
    ("Requested on", lambda r: _local(r.reservation_date)),
    ("Boarded at", lambda r: _local(r.boarded_at)),
    ("No-show at", lambda r: _local(r.no_show_at)),
]

CONTENT_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


def _response(fmt, content):
    name = f"coride-reservations-{timezone.localdate():%Y-%m-%d}.{fmt}"
    response = HttpResponse(content, content_type=CONTENT_TYPES[fmt])
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def _safe(value):
    """A text starting with = + - @ would run as a formula in Excel: keep it as plain text."""
    value = "" if value is None else str(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@", chr(9), chr(13)) else value


def _rows(reservations):
    return [[_safe(get(r)) for _, get in EXPORT_COLUMNS] for r in reservations]


def export_csv(reservations):
    response = _response("csv", "")
    response.write("\ufeff")                              # BOM: Excel then reads the accents correctly
    writer = csv.writer(response)
    writer.writerow([h for h, _ in EXPORT_COLUMNS])
    writer.writerows(_rows(reservations))
    return response


def export_xlsx(reservations):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = "Reservations"
    sheet.append([h for h, _ in EXPORT_COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D3F8F")
    rows = _rows(reservations)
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


# The PDF is narrower than the spreadsheet: the columns that fit a landscape A4 page.
PDF_COLUMNS = ["ID", "Passenger", "Driver", "From", "To", "Departure", "Seats", "Total (TND)", "Status", "Ticket code"]


def export_pdf(reservations, stats, filters, admin):
    """PDF report: header, who / when, active filters, summary figures, reservations table."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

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
        canvas.drawString(1.5 * cm, 1 * cm, f"CoRide · reservations report · {now:%d/%m/%Y %H:%M}")
        canvas.drawRightString(landscape(A4)[0] - 1.5 * cm, 1 * cm, f"Page {doc.page}")
        canvas.restoreState()

    who = escape(admin.get_full_name() or admin.email)
    filter_text = escape(", ".join(f"{label}: {value}" for label, value in filters) or "none (every reservation)")
    story = [
        Paragraph("CoRide · Reservations report", styles["Title"]),
        Paragraph(f"Generated on {now:%d/%m/%Y at %H:%M} by {who}.", styles["BodyText"]),
        Paragraph(f"Filters: {filter_text}", styles["BodyText"]),
        Spacer(1, 0.4 * cm),
    ]
    show_rate = "—" if stats["show_rate"] is None else f"{stats['show_rate']} %"
    summary = [
        ["Reservations", "Pending", "Accepted", "Boarded", "No-shows", "Cancelled / refused / expired", "Seats booked", "Show-up rate"],
        [stats["total"], stats["pending"], stats["accepted"], stats["boarded"], stats["no_show"],
         stats["closed"], stats["seats"], show_rate],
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
    rows = _rows(reservations)
    story += [box, Spacer(1, 0.5 * cm),
              Paragraph(f"{len(rows)} reservation{'s' if len(rows) != 1 else ''} in this report", styles["Heading3"])]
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
    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                      topMargin=1.5 * cm, bottomMargin=1.8 * cm, title="CoRide reservations report").build(
        story, onFirstPage=page_frame, onLaterPages=page_frame)
    return _response("pdf", out.getvalue())
