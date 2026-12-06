"""Module 1 - User management · Sprint 2 · story 6.1 (users part)  ·  Owner: Alaaeddine Guouider

CSV, Excel and PDF exports of the administrators' users list. They receive the
queryset already filtered by queries.filter_users, so the file matches the screen.
Identity documents (number, ID photo, selfie) are never exported.
"""
import csv
from io import BytesIO

from django.http import HttpResponse
from django.utils import timezone

from .models import User


def _yes(value):
    return "Yes" if value else "No"


# (header, value of one user) · the only columns that ever leave the app
EXPORT_COLUMNS = [
    ("First name", lambda u: u.first_name),
    ("Last name", lambda u: u.last_name),
    ("E-mail", lambda u: u.email),
    ("Phone", lambda u: u.formatted_phone or ""),
    ("City", lambda u: u.city),
    ("Type", lambda u: u.get_user_type_display()),
    ("Status", lambda u: u.get_account_status_display()),
    ("Identity verified", lambda u: "Staff" if u.user_type == User.UserType.ADMINISTRATOR else _yes(u.identity_verified)),
    ("Signed up on", lambda u: timezone.localtime(u.date_joined).strftime("%d/%m/%Y")),
]
if hasattr(User, "email_confirmed"):
    EXPORT_COLUMNS.insert(8, ("E-mail confirmed", lambda u: _yes(u.email_confirmed)))

CONTENT_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pdf": "application/pdf",
}


def _response(fmt, content):
    name = f"coride-users-{timezone.localdate():%Y-%m-%d}.{fmt}"
    response = HttpResponse(content, content_type=CONTENT_TYPES[fmt])
    response["Content-Disposition"] = f'attachment; filename="{name}"'
    return response


def _safe(value):
    """A text starting with = + - @ would run as a formula in Excel: keep it as plain text."""
    value = "" if value is None else str(value)
    return "'" + value if value[:1] in ("=", "+", "-", "@", chr(9), chr(13)) else value


def _rows(people):
    return [[_safe(get(u)) for _, get in EXPORT_COLUMNS] for u in people]


def export_csv(people):
    response = _response("csv", "")
    response.write("﻿")                              # BOM: Excel then reads the accents correctly
    writer = csv.writer(response)
    writer.writerow([h for h, _ in EXPORT_COLUMNS])
    writer.writerows(_rows(people))
    return response


def export_xlsx(people):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    book = Workbook()
    sheet = book.active
    sheet.title = "Users"
    sheet.append([h for h, _ in EXPORT_COLUMNS])
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1D3F8F")
    rows = _rows(people)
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


def export_pdf(people, stats, filters, admin):
    """PDF report: header, who / when, active filters, statistics summary, users table."""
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
        canvas.drawString(1.5 * cm, 1 * cm, f"CoRide · users report · {now:%d/%m/%Y %H:%M}")
        canvas.drawRightString(landscape(A4)[0] - 1.5 * cm, 1 * cm, f"Page {doc.page}")
        canvas.restoreState()

    story = [
        Paragraph("CoRide · Users report", styles["Title"]),
        Paragraph(f"Generated on {now:%d/%m/%Y at %H:%M} by {admin.get_full_name() or admin.email}.", styles["BodyText"]),
        Paragraph("Filters: " + (", ".join(f"{label}: {value}" for label, value in filters) or "none (every user)"),
                  styles["BodyText"]),
        Spacer(1, 0.4 * cm),
    ]
    summary = [
        ["Members", "Passengers", "Drivers", "Administrators", "Identities verified", "Suspended", "Sign-ups this month"],
        [stats["total"], stats["passengers"], stats["drivers"], stats["administrators"],
         f"{stats['verified_pct']} %", stats["suspended"], stats["this_month"]],
    ]
    box = Table(summary, hAlign="LEFT")
    box.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), mist), ("TEXTCOLOR", (0, 0), (-1, 0), deep),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("FONTSIZE", (0, 1), (-1, 1), 13), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("BOX", (0, 0), (-1, -1), 0.5, cobalt), ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D8DFEE")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    rows = _rows(people)
    story += [box, Spacer(1, 0.5 * cm),
              Paragraph(f"{len(rows)} user{'s' if len(rows) != 1 else ''} in this report", styles["Heading3"])]
    data = [[h for h, _ in EXPORT_COLUMNS]] + [[Paragraph(str(v), small) for v in r] for r in rows]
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
                      topMargin=1.5 * cm, bottomMargin=1.8 * cm, title="CoRide users report").build(
        story, onFirstPage=page_frame, onLaterPages=page_frame)
    return _response("pdf", out.getvalue())
