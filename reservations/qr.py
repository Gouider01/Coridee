"""Module 4 - Sprint 2 · story 4.4 · QR code of the ticket (no extra package).

The QR matrix is computed by `reportlab` (already in requirements.txt for the PDF
exports) and drawn as an inline SVG, so the page needs no image file and no
JavaScript. The SVG uses `currentColor`-free fixed colours: a QR code must stay
black on white to be read by every phone, even in dark mode.
"""
from django.utils.html import format_html
from reportlab.graphics.barcode import qrencoder

QUIET_ZONE = 4  # modules of white margin required by the QR standard


def qr_matrix(text):
    """The QR code of `text` as a list of rows of booleans (True = dark module)."""
    code = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)  # None = smallest version that fits
    code.addData(text)
    code.make()
    size = code.getModuleCount()
    return [[bool(code.isDark(r, c)) for c in range(size)] for r in range(size)]


def qr_svg(text, label="QR code of your ticket"):
    """Safe-to-render inline SVG for `text` (merge dark modules into horizontal runs)."""
    matrix = qr_matrix(text)
    size = len(matrix)
    total = size + 2 * QUIET_ZONE
    path = []
    for y, row in enumerate(matrix):
        x = 0
        while x < size:
            if row[x]:
                start = x
                while x < size and row[x]:
                    x += 1
                path.append(f"M{start + QUIET_ZONE} {y + QUIET_ZONE}h{x - start}v1h-{x - start}z")
            else:
                x += 1
    return format_html(
        '<svg class="qr" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {t} {t}" role="img" '
        'aria-label="{label}" shape-rendering="crispEdges">'
        '<rect width="{t}" height="{t}" fill="#ffffff"/><path d="{d}" fill="#000000"/></svg>',
        t=total, label=label, d="".join(path),
    )
