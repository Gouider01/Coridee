"""Module 2 - Vehicles · Sprint 3 · story 2.6 · Arabic text  ·  Owner: Abdallah Salhi

The OCR gives the letters from left to right, as they lie on the paper. Arabic is read from right
to left, but the numbers inside it from left to right: `reading_order` puts a line back in order.
"""
import re
import unicodedata

LETTER = r"\u0621-\u064a\u066e-\u06d3"
ARABIC = re.compile(rf"[{LETTER}]")
EASTERN_DIGIT = re.compile("[٠-٩۰-۹]")
ARABIC_RUN = re.compile(rf"[{LETTER}][{LETTER}\s]*[{LETTER}]|[{LETTER}]")
LEFT_TO_RIGHT = re.compile(r"[^\W_](?:[\w./\-:°'’ ]*[^\W_])?")
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
SAME = str.maketrans({"ى": "ي", "ة": "ه", "ک": "ك", "ی": "ي", "ٱ": "ا"})


def clean(text):
    """Joined letter shapes become plain letters, Arabic digits become 0-9, vowels go away."""
    text = unicodedata.normalize("NFKC", text).translate(DIGITS).replace("ـ", "")
    return "".join(c for c in text if not "\u064b" <= c <= "\u065f" and unicodedata.category(c) != "Cf")


def letters(text):
    return len(ARABIC.findall(text))


def is_arabic(text):
    """True for a text read from right to left. "تونس" alone is a plate, found in French documents too."""
    others = letters(text.replace("تونس", "").replace("سنوت", ""))
    return others >= 2 and others >= len(re.findall(r"[A-Za-z]", text)) / 2


def reading_order(seen):
    """'8901 سنوت 215' (as printed) -> '215 تونس 8901' in an Arabic line."""
    if not ARABIC.search(seen):
        return seen
    if re.search(r"[A-Za-z]{3}", seen) and not is_arabic(seen):         # a French line with an Arabic word
        return ARABIC_RUN.sub(lambda m: m.group()[::-1], seen)
    turned = seen[::-1]
    # Arabic letters end a run of numbers or Latin words, which must be turned back.
    return re.sub(rf"[^{LETTER}]+", lambda part: LEFT_TO_RIGHT.sub(lambda m: m.group()[::-1], part.group()), turned)
