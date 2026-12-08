"""Module 3 - Trips · Sprint 2 · story 6.1 (trips part)  ·  Owner: Wasim Snoussi

CSV, Excel and PDF exports of the administrators' trips list. They receive the
queryset already filtered by queries.filter_trips, so the file matches the screen.
Same pattern as users/exports.py: one EXPORT_COLUMNS list feeds the 3 formats and
`_safe()` stops Excel formula injection. Numbers stay numbers in Excel.
"""
import csv
from decimal import Decimal
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone


def _when(dt, fmt="%d/%m/%Y %H:%M"):
    return timezone.localtime(dt).strftime(fmt) if dt else ""


def _stops(trip):
    return ", ".join(s.city for s in trip.stops.all())


def _vehicle(trip):
    return f"{trip.vehicle.brand} {trip.vehicle.model}" if trip.vehicle_id else ""


# (header, value of one trip) · the only columns that ever leave the app
EXPORT_COLUMNS = [
    ("#", lambda t: t.pk),
    ("From", lambda t: t.departure_city),
    ("To", lambda t: t.arrival_city),
    ("Stops", _stops),
    ("Departure", lambda t: _when(t.departure_datetime)),
    ("Driver", lambda t: t.driver.get_full_name()),
    ("Driver e-mail", lambda t: t.driver.email),
    ("Vehicle", _vehicle),
    ("Plate", lambda t: t.vehicle.plate_number if t.vehicle_id else ""),
    ("Seats offered", lambda t: t.seats),
    ("Seats booked", lambda t: t.seats - t.remaining_seats),
    ("Price per seat (TND)", lambda t: t.price_per_seat),
    ("Status", lambda t: t.get_status_display()),
    ("Published on", lambda t: _when(t.created_at, "%d/%m/%Y")),
]

# The PDF is a report to read: fewer, shorter columns (widths in cm, 26.7 cm fit in landscape A4)
PDF_WIDTHS = [1.2, 2.8, 2.8, 4.0, 3.2, 3.6, 3.4, 1.6, 1.9, 2.2]
PDF_COLUMNS = [
    ("#", lambda t: t.pk),
    ("From", lambda t: t.departure_city),
    ("To", lambda t: t.arrival_city),
    ("Stops", _stops),
    ("Departure", lambda t: _when(t.departure_datetime)),
    ("Driver", lambda t: t.driver.get_full_name()),
    ("Vehicle", _vehicle),
    ("Booked", lambda t: f"{t.seats - t.remaining_seats} / {t.seats}"),
    ("Price (TND)", lambda t: t.price_per_seat),
    ("Status", lambda t: t.get_status_display()),
]

CONTENT_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


def _response(fmt, content):
    name = f"coride-trips-{timezone.localdate():%Y-%m-%d}.{fmt}"
    response = HttpResponse(content, content_type=CONTENT_TYPES[fmt])
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def _safe(value):
    """A text starting with = + - @ would run as a formula in Excel: keep it as plain text.
    Numbers are left as they are (a negative number cannot come from a trip)."""
    if isinstance(value, (int, float, Decimal)):
        return value
    value = "" if value is None else str(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@", chr(9), chr(13)) else value


def _rows(trips, columns=EXPORT_COLUMNS):
    return [[_safe(get(t)) for _, get in columns] for t in trips]


def export_csv(trips):
    response = _response("csv", "")
    response.write("﻿")                          # BOM: Excel then reads the accents correctly
    writer = csv.writer(response)
    writer.writerow([h for h, _ in EXPORT_COLUMNS])
    writer.writerows(_rows(trips))
    return response


def export_xlsx(trips):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = "Trips"
    sheet.append([h for h, _ in EXPORT_COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D3F8F")
    rows = _rows(trips)
    for row in rows:
        sheet.append([float(v) if isinstance(v, Decimal) else v for v in row])
    price_column = [h for h, _ in EXPORT_COLUMNS].index("Price per seat (TND)") + 1
    for (cell,) in sheet.iter_rows(min_row=2, min_col=price_column, max_col=price_column):
        cell.number_format = "0.00"
    for k, (header, _) in enumerate(EXPORT_COLUMNS, start=1):
        width = max([len(header)] + [len(str(r[k - 1])) for r in rows])
        sheet.column_dimensions[get_column_letter(k)].width = min(width + 2, 40)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(EXPORT_COLUMNS))}{max(len(rows) + 1, 1)}"
    out = BytesIO()
    book.save(out)
    return _response("xlsx", out.getvalue())


def export_pdf(trips, stats, filters, admin):
    """PDF report: header, who / when, active filters, summary figures, trips table."""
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
        canvas.drawString(1.5 * cm, 1 * cm, f"CoRide · trips report · {now:%d/%m/%Y %H:%M}")
        canvas.drawRightString(landscape(A4)[0] - 1.5 * cm, 1 * cm, f"Page {doc.page}")
        canvas.restoreState()

    filters_text = ", ".join(f"{label}: {value}" for label, value in filters) or "none (every trip)"
    story = [
        Paragraph("CoRide · Trips report", styles["Title"]),
        Paragraph(escape(f"Generated on {now:%d/%m/%Y at %H:%M} by {admin.get_full_name() or admin.email}."),
                  styles["BodyText"]),
        Paragraph(escape(f"Filters: {filters_text}"), styles["BodyText"]),
        Spacer(1, 0.4 * cm),
    ]
    fill = f"{stats['fill_rate']} %" if stats["fill_rate"] is not None else "-"
    average = f"{stats['average_price']:.2f} TND" if stats["average_price"] is not None else "-"
    summary = [
        ["Trips", "Open", "Full", "Completed", "Cancelled", "Seats offered", "Seats booked", "Fill rate",
         "Average price"],
        [stats["total"], stats["open"], stats["full"], stats["completed"], stats["cancelled"],
         stats["seats"], stats["booked"], fill, average],
    ]
    box = Table(summary, hAlign="LEFT")
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), mist), ("TEXTCOLOR", (0, 0), (-1, 0), deep),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTSIZE", (0, 1), (-1, 1), 13), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("BOX", (0, 0), (-1, -1), 0.5, cobalt), ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D8DFEE")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    rows = _rows(trips, PDF_COLUMNS)
    story += [box, Spacer(1, 0.5 * cm),
              Paragraph(f"{len(rows)} trip{'s' if len(rows) != 1 else ''} in this report", styles["Heading3"])]
    data = [[h for h, _ in PDF_COLUMNS]] + [[Paragraph(escape(str(v)), small) for v in r] for r in rows]
    table = Table(data, repeatRows=1, hAlign="LEFT", colWidths=[w * cm for w in PDF_WIDTHS])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cobalt), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, mist]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D8DFEE")), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(table)
    out = BytesIO()
    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                      topMargin=1.5 * cm, bottomMargin=1.8 * cm, title="CoRide trips report").build(
        story, onFirstPage=page_frame, onLaterPages=page_frame)
    return _response("pdf", out.getvalue())
