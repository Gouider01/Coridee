"""Module 5 - Sprint 2 · story 6.1 (reviews part) · Excel and PDF exports of reviews.

Same pattern as users/exports.py and reservations/exports.py: ONE column list
feeds the formats, `_safe()` stops Excel formula injection. The CSV export
already existed (views.admin_review_export_csv). No e-mail or phone leaves the app.
"""
from io import BytesIO

from django.db.models import Avg
from django.http import HttpResponse
from django.utils import timezone

EXPORT_COLUMNS = [
    ("Trip", lambda r: r.trip_reference),
    ("Reviewer", lambda r: r.reviewer_participant.display_label),
    ("Reviewed user", lambda r: r.target_participant.display_label),
    ("Rating", lambda r: r.rating),
    ("Comment", lambda r: r.comment),
    ("Date", lambda r: timezone.localtime(r.review_date).strftime("%d/%m/%Y %H:%M")),
]

CONTENT_TYPES = {
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


def _response(fmt, content):
    name = f"coride-reviews-{timezone.localdate():%Y-%m-%d}.{fmt}"
    response = HttpResponse(content, content_type=CONTENT_TYPES[fmt])
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def _safe(value):
    """A text starting with = + - @ would run as a formula in Excel: keep it as plain text."""
    value = "" if value is None else str(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@", chr(9), chr(13)) else value


def _rows(reviews):
    return [[_safe(get(r)) for _, get in EXPORT_COLUMNS] for r in reviews]


def export_xlsx(reviews):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = "Reviews"
    sheet.append([h for h, _ in EXPORT_COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D3F8F")
    rows = _rows(reviews)
    for row in rows:
        sheet.append(row)
    for k, (header, _) in enumerate(EXPORT_COLUMNS, start=1):
        width = max([len(header)] + [len(str(r[k - 1])) for r in rows])
        sheet.column_dimensions[get_column_letter(k)].width = min(width + 2, 60)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:{get_column_letter(len(EXPORT_COLUMNS))}{max(len(rows) + 1, 1)}"
    out = BytesIO()
    book.save(out)
    return _response("xlsx", out.getvalue())


def export_pdf(reviews, admin):
    """PDF report: header, who / when, summary (count, average, per star), reviews table."""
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
        canvas.drawString(1.5 * cm, 1 * cm, f"CoRide · reviews report · {now:%d/%m/%Y %H:%M}")
        canvas.drawRightString(landscape(A4)[0] - 1.5 * cm, 1 * cm, f"Page {doc.page}")
        canvas.restoreState()

    average = reviews.aggregate(avg=Avg("rating"))["avg"]
    per_star = [reviews.filter(rating=star).count() for star in (5, 4, 3, 2, 1)]
    summary = [
        ["Reviews", "Average", "★5", "★4", "★3", "★2", "★1"],
        [reviews.count(), "—" if average is None else f"{average:.1f} / 5", *per_star],
    ]
    box = Table(summary, hAlign="LEFT")
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), mist), ("TEXTCOLOR", (0, 0), (-1, 0), deep),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTSIZE", (0, 1), (-1, 1), 13), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("BOX", (0, 0), (-1, -1), 0.5, cobalt), ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D8DFEE")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    who = escape(admin.get_full_name() or admin.email)
    rows = _rows(reviews)
    story = [
        Paragraph("CoRide · Reviews report", styles["Title"]),
        Paragraph(f"Generated on {now:%d/%m/%Y at %H:%M} by {who}.", styles["BodyText"]),
        Spacer(1, 0.4 * cm), box, Spacer(1, 0.5 * cm),
        Paragraph(f"{len(rows)} review{'s' if len(rows) != 1 else ''} in this report", styles["Heading3"]),
    ]
    data = [[h for h, _ in EXPORT_COLUMNS]] + [[Paragraph(escape(str(v)), small) for v in r] for r in rows]
    table = Table(data, repeatRows=1, hAlign="LEFT",
                  colWidths=[2 * cm, 4 * cm, 4 * cm, 1.6 * cm, 11.5 * cm, 3.4 * cm])
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), cobalt), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, 0), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, mist]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D8DFEE")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    story.append(table)
    out = BytesIO()
    SimpleDocTemplate(out, pagesize=landscape(A4), leftMargin=1.5 * cm, rightMargin=1.5 * cm,
                      topMargin=1.5 * cm, bottomMargin=1.8 * cm, title="CoRide reviews report").build(
        story, onFirstPage=page_frame, onLaterPages=page_frame)
    return _response("pdf", out.getvalue())
