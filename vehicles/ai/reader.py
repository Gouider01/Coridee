"""Module 2 - Vehicles · Sprint 3 · story 2.6  ·  Owner: Abdallah Salhi

Turns the photo or the PDF of a document, in French, English or Arabic, into lines of text (OCR).
Everything runs on this computer: no key, no internet. Two networks read each piece of text: one for
Latin letters (PP-OCRv6, inside the `rapidocr` package), one for Arabic (PP-OCRv5, in models/). The
Arabic one is believed when it sees Arabic letters. `fields.py` then finds the values.
"""
import re
import threading
from pathlib import Path

from . import arabic

ARABIC_MODEL = Path(__file__).resolve().parent / "models" / "arabic_rec.onnx"
MAX_SIDE = 1600           # pixels: enough for small print, and keeps the reading short
MAX_PIXELS = 50_000_000   # a bigger picture is refused before it is opened
MAX_PDF_PAGES = 2
WORD_GAP = 0.2            # white between two words, compared with the height of the line
NUMBER_GAP = 0.45         # and between the parts of one number
CLEAR = 0.80              # average confidence of a picture held the right way up

_lock = threading.Lock()  # one document at a time: the networks and the PDF library are shared
_engines = None


class Unreadable(Exception):
    """The file cannot be opened; str(error) can be shown to the user."""


def _load():
    """(reader of Latin letters, reader of Arabic). Both find the same pieces of text."""
    global _engines
    if _engines is None:
        from rapidocr import RapidOCR
        options = {"Global.log_level": "error", "Global.use_cls": False}
        _engines = RapidOCR(params=options), RapidOCR(params={**options, "Rec.model_path": str(ARABIC_MODEL)})
    return _engines


def _read(engine, pictures):
    """[(text, confidence)] of pieces of text, all in one go (much faster than one by one)."""
    if not pictures:
        return []
    found = engine.recognize_txt(pictures)
    return [(text, float(score)) for text, score in zip(found.txts, found.scores)]


def _cut_out(picture, corners):
    """The piece of the picture between four corners, straightened. A piece higher than wide is turned."""
    import cv2
    import numpy as np
    corners = np.asarray(corners, dtype=np.float32)
    width = int(max(np.linalg.norm(corners[0] - corners[1]), np.linalg.norm(corners[2] - corners[3]), 1))
    height = int(max(np.linalg.norm(corners[0] - corners[3]), np.linalg.norm(corners[1] - corners[2]), 1))
    flat = np.array([[0, 0], [width, 0], [width, height], [0, height]], dtype=np.float32)
    piece = cv2.warpPerspective(picture, cv2.getPerspectiveTransform(corners, flat), (width, height),
                                borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_CUBIC)
    return np.rot90(piece).copy() if height >= 1.5 * width else piece


def _words(piece):
    """[(start, end)] of the words of a piece, from left to right, cut where the paper is empty."""
    import cv2
    import numpy as np
    grey = cv2.cvtColor(np.ascontiguousarray(piece), cv2.COLOR_BGR2GRAY)
    _, ink = cv2.threshold(grey, 0, 1, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    if ink.mean() > 0.5:                                   # light letters on a dark paper
        ink = 1 - ink
    height, width = ink.shape
    inked = np.flatnonzero(ink[int(height * 0.08):int(height * 0.95)].sum(axis=0))
    if not len(inked):
        return []
    cuts = np.flatnonzero(np.diff(inked) > max(height * WORD_GAP, 3))
    starts, ends = [inked[0], *inked[cuts + 1]], [*inked[cuts], inked[-1]]
    return [(int(s), int(e)) for s, e in zip(starts, ends)]


def _part(piece, start, end):
    margin = max(int(piece.shape[0] * 0.1), 2)
    return piece[:, max(start - margin, 0):end + margin].copy()


def _read_arabic(pieces):
    """The text of Arabic pieces, word by word: read at once, the network loses spaces and numbers."""
    latin, arab = _load()
    places = [_words(piece) for piece in pieces]
    pictures = [_part(piece, *place) for piece, words in zip(pieces, places) for place in words]
    texts = _read(arab, pictures)
    # The Arabic network may take "99" for "وو": ask the other one about the very short words.
    short = [i for i, (text, _) in enumerate(texts) if arabic.letters(text) and len(text.strip()) <= 3]
    for i, (text, score) in zip(short, _read(latin, [pictures[i] for i in short])):
        if text.isascii() and text.isdigit() and len(text) >= 2 and score >= 0.9:
            texts[i] = text, score
    texts = iter(texts)
    lines, numbers = [], []                                # numbers: (line, position, picture) to read again
    for piece, words in zip(pieces, places):
        line, last = [], None
        for start, end in words:
            text = next(texts)[0]
            other = not arabic.letters(text) and any(c.isalnum() for c in text)
            # A narrow "1" leaves a white gap inside a number: put its parts together again.
            if other and last is not None and start - last[1] < piece.shape[0] * NUMBER_GAP:
                last[1], line[-1] = end, line[-1] + text
                continue
            line.append(text)
            last = [start, end] if other else None
            if other:
                numbers.append((line, len(line) - 1, piece, last))
        lines.append(line)
    pictures = [_part(piece, *place) for _, _, piece, place in numbers]
    for (line, position, _, _), one, two in zip(numbers, _read(latin, pictures), _read(arab, pictures)):
        line[position] = max(one, two, key=lambda reading: reading[1])[0]
        if arabic.EASTERN_DIGIT.search(two[0]):
            line[position] = ""                            # "٠" looks like a dot: too often lost to be trusted
    return [_in_order(line) for line in lines]


def _in_order(words):
    """Words as printed, from left to right -> the line as it is read."""
    words = [w for w in (arabic.reading_order(arabic.clean(w)).strip() for w in words) if w]
    if not arabic.is_arabic(" ".join(words)):              # a French line with a plate: left to right
        return " ".join(words)
    line, group = [], []                                   # neighbours in Latin letters ("GOLF 7") keep their order
    for word in reversed(words):
        if arabic.letters(word) or not any(c.isalnum() for c in word):
            line += [*reversed(group), word]
            group = []
        else:
            group.append(word)
    return " ".join(line + group[::-1])


def _read_pieces(picture):
    """[(text, confidence, corners)] of every piece of text."""
    latin, arab = _load()
    places = latin(picture, use_det=True, use_cls=False, use_rec=False).boxes
    places = list(places) if places is not None else []
    pieces = [_cut_out(picture, corners) for corners in places]
    found, in_arabic = _read(latin, pieces), _read(arab, pieces)
    chosen = [i for i, (text, score) in enumerate(in_arabic) if arabic.letters(text) >= 2 and score >= 0.6]
    for i, text in zip(chosen, _read_arabic([pieces[i] for i in chosen])):
        found[i] = text, in_arabic[i][1]
    return [(text, score, corners) for (text, score), corners in zip(found, places) if text.strip()]


def _boxes(image):
    """[(text, confidence, left, top, right, bottom)] of one picture."""
    import numpy as np
    pieces = _read_pieces(np.asarray(image)[:, :, ::-1].copy())
    if not pieces:
        return []
    boxes = np.asarray([box for _, _, box in pieces], dtype=float)
    # A photo is rarely straight: measure the slope of the long lines and level all the boxes.
    top = boxes[:, 1] - boxes[:, 0]
    long = np.abs(top[:, 0]) > 2 * np.abs(top[:, 1])
    slope = float(np.median(top[long, 1] / top[long, 0])) if long.any() else 0.0
    turn = np.array([[1, slope], [-slope, 1]]) / np.hypot(1, slope)
    boxes = boxes @ turn.T
    return [(text, score, *box.min(axis=0), *box.max(axis=0)) for (text, score, _), box in zip(pieces, boxes)]


def _quality(boxes):
    """How readable the picture is this way up (0 to 1). Lines must be wider than high."""
    letters = sum(len(b[0]) for b in boxes)
    if not letters:
        return 0.0
    flat = sum(len(b[0]) for b in boxes if b[4] - b[2] > b[5] - b[3] or len(b[0]) <= 2)
    return sum(b[1] * len(b[0]) for b in boxes) / letters * (flat / letters)


def _lines(boxes):
    """Boxes side by side are one line: "Valable jusqu'au" and "11/03/2029" belong together.
    A line with Arabic words is read from the right."""
    rows = []
    for box in sorted(boxes, key=lambda b: (b[3] + b[5]) / 2):
        middle, height = (box[3] + box[5]) / 2, box[5] - box[3]
        if rows and abs(middle - rows[-1]["middle"]) < 0.5 * min(height, rows[-1]["height"]):
            rows[-1]["boxes"].append(box)
        else:
            rows.append({"middle": middle, "height": height, "boxes": [box]})
    lines, other_way = [], []
    for row in rows:
        from_the_right = any(arabic.is_arabic(b[0]) for b in row["boxes"])
        order = sorted(row["boxes"], key=(lambda b: -b[4]) if from_the_right else (lambda b: b[2]))
        lines.append("  ".join(b[0].strip() for b in order))
        if from_the_right and re.search(r"[A-Za-z]", lines[-1]):       # French label at the other end of the line
            other_way.append("  ".join(b[0].strip() for b in reversed(order)))
    return lines + ([""] + other_way if other_way else [])


def _read_picture(image):
    from PIL import ImageOps
    image = ImageOps.exif_transpose(image).convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    best = _boxes(image)
    if _quality(best) < CLEAR:                      # photo taken sideways or upside down
        for angle in (90, 270, 180):
            other = _boxes(image.rotate(angle, expand=True))
            if _quality(other) > _quality(best):
                best = other
            if _quality(best) >= CLEAR:
                break
    return _lines([b for b in best if b[1] >= 0.5])


def _read_pdf(data):
    import pypdfium2
    lines = []
    document = pypdfium2.PdfDocument(data)
    try:
        for number in range(min(len(document), MAX_PDF_PAGES)):
            page = document[number]
            text = page.get_textpage().get_text_range()
            # A real PDF has the text inside; in Arabic its letters are often stored out of order.
            if sum(c.isalnum() for c in text) >= 40 and not arabic.ARABIC.search(arabic.clean(text)):
                lines += [arabic.clean(line).strip() for line in text.splitlines() if line.strip()]
            else:
                scale = MAX_SIDE / max(page.get_size())
                lines += _read_picture(page.render(scale=scale).to_pil())
    finally:
        document.close()
    return lines


def read_lines(file):
    """The lines of text of an uploaded JPG, PNG, WebP or PDF. Raises Unreadable."""
    from PIL import Image

    file.seek(0)
    data = file.read()
    file.seek(0)
    with _lock:
        try:
            if data[:1024].lstrip().startswith(b"%PDF"):
                return _read_pdf(data)
            import io
            image = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
            if image.width * image.height > MAX_PIXELS:
                raise Unreadable("This picture is too large to be read. Fill in the fields yourself.")
            return _read_picture(image)
        except Unreadable:
            raise
        except Exception as error:
            raise Unreadable("This file cannot be read. Fill in the fields yourself.") from error
