"""Module 2 - Vehicles · Sprint 3 · story 2.6  ·  Owner: Abdallah Salhi

Finds the values of the vehicle form in the text of a document (the lines given by reader.py):

    find_fields("LICENSE", lines)       -> {"number": "19/045872", "expiry_date": "2029-03-11"}
    find_fields("REGISTRATION", lines)  -> number, plate_number, brand, model, year, seats
    find_fields("INSURANCE", lines)     -> number, expiry_date, plate_number, brand

Only what is found is returned: a missing value is better than a wrong one.
"""
import re
import unicodedata
from datetime import date

from .arabic import SAME, letters

BRANDS = ["Alfa Romeo", "Audi", "BMW", "BYD", "Chery", "Chevrolet", "Citroen", "Cupra", "Dacia",
          "Fiat", "Ford", "Geely", "Haval", "Honda", "Hyundai", "Isuzu", "Jeep", "Kia", "Land Rover",
          "Mahindra", "Mazda", "Mercedes", "MG", "Mini", "Mitsubishi", "Nissan", "Opel", "Peugeot",
          "Renault", "Seat", "Skoda", "Ssangyong", "Suzuki", "Toyota", "Volkswagen", "Volvo", "Wallyscar"]

ARABIC_BRANDS = {
    "بيجو": "Peugeot", "رينو": "Renault", "فولكس": "Volkswagen", "فولكسفاغن": "Volkswagen", "فولكسفاجن": "Volkswagen",
    "سيتروان": "Citroen", "فيات": "Fiat", "فورد": "Ford", "كيا": "Kia", "هيونداي": "Hyundai", "هيونداى": "Hyundai",
    "تويوتا": "Toyota", "داسيا": "Dacia", "اوبل": "Opel", "نيسان": "Nissan", "سوزوكي": "Suzuki", "مرسيدس": "Mercedes",
    "سكودا": "Skoda", "سيات": "Seat", "شيري": "Chery", "هوندا": "Honda", "مازدا": "Mazda", "ميتسوبيشي": "Mitsubishi",
    "ايسوزو": "Isuzu", "اودي": "Audi", "شيفروليه": "Chevrolet", "فولفو": "Volvo", "والي": "Wallyscar",
}
MONTHS = [                      # Tunisian names, then the ones of the Middle East, French and English
    "جانفي|يناير|janvier|january", "فيفري|فبراير|fevrier|february", "مارس|mars|march", "افريل|ابريل|avril|april",
    "ماي|مايو|mai|may", "جوان|يونيو|juin|june", "جويليه|يوليو|juillet|july", "اوت|اغسطس|aout|august",
    "سبتمبر|septembre|september", "اكتوبر|octobre|october", "نوفمبر|novembre|november", "ديسمبر|decembre|december"]

# Arabic is compared after `_plain`: ا for أ إ آ, ه for ة, ي for ى.
# A dot stands for an accented letter: the OCR sometimes misreads "é".
EXPIRY = r"valable jusqu|valid until|valide jusqu|expir|ech.ance|date de fin|validit.\b|jusqu|^4 ?b\b|صالح|صلاحي|انتهاء|لغايه|الي غايه"
ISSUED = r"d.livr|issued|naissance|birth|\bn.\(?e?\)? le|circulation|^3\b|^4 ?a\b|.dit. le|.mis le|ولاده|تسليم|سلمت|اصدار|جولان|استعمال"
NUMBERS = {
    "LICENSE": r"(?:permis|licen[cs]e|^5)[^\d\n]{0,12}|n(?:o|umero|°)[^\d\n]{0,14}(?:permis|licen[cs]e)|رقم (?:ال)?(?:رخصه|سياقه)|^رقم\s*(?:numero)?\s*(?=:|\d|$)|عدد الرخصه|رخصه عدد|^العدد|^عدد(?= *:| +\d)",
    "REGISTRATION": r"carte grise|certificat|n(?:o|umero|°) ?(?:de )?(?:la )?carte|\bcarte\b[^\d\n]{0,6}n(?:o|°)|registration (?:card )?(?:no|number)|(?:رقم|عدد) (?:الشهاده|البطاقه)",
    "INSURANCE": r"police|policy|contrat|attestation|contract|(?:رقم|عدد) (?:ال)?(?:عقد|بوليصه|وثيقه|شهاده)|(?:وثيقه|عقد|بوليصه) عدد",
}
KEYWORDS = {
    "LICENSE": r"permis de conduire|driving licen[cs]e|cat.gorie|سياقه",
    "REGISTRATION": r"carte grise|certificat d.immatriculation|places? assises|de s.rie|genre|شهاده تسجيل|البطاقه الرماديه|عدد المقاعد|التسلسلي",
    "INSURANCE": r"assuranc|assur.\b|police|insurance|prime|تامين|المومن|بوليصه",
}
NAMES = {"LICENSE": "a driving license", "REGISTRATION": "a registration document", "INSURANCE": "an insurance certificate"}

DATE = re.compile(r"(?<!\d)(?:(\d{1,2})\s?[/.\-]\s?(\d{1,2})\s?[/.\-]\s?(\d{4})|(\d{4})[/.\-](\d{1,2})[/.\-](\d{1,2}))(?!\d)")
CODE = re.compile(r"(?=[A-Z0-9/\-.]*\d)[A-Z0-9][A-Z0-9/\-.]{3,24}[A-Z0-9]", re.IGNORECASE)
PLATE_TU = re.compile(r"(?<![\d/.\-])(\d{1,4})\s*(?:TU|TUN|TUNIS|TUNISIE|تونس)\s*(\d{1,4})(?![\d/.\-])", re.IGNORECASE)
PLATE_RS = re.compile(r"\bRS\s*(\d{3,6})(?!\d)|(?<!\d)(\d{3,6})\s*(?:RS\b|ن\s*\.?\s*ت(?!\w))", re.IGNORECASE)
PLATE_GAP = re.compile(r"(?<![\d/.\-])(\d{1,3})\s*[^\d\s/.\-]{0,6}\s+(\d{2,4})(?![\d/.\-])")   # Arabic word not read


def _plain(text):
    """Small letters without accents, same length as `text` (positions stay valid)."""
    return "".join((unicodedata.normalize("NFD", c)[0] if c != "º" else "°") for c in text).lower().translate(SAME)


def _only_values(line):
    """True for a line without words: the row of values under a row of labels."""
    return not any(len(w) >= 3 and w.isalpha() and w != "تونس" for w in re.split(r"[^\w]+", _plain(line)))


def _after(lines, pattern, value, words=False):
    """The first `value` written after the label `pattern`: same line first, then the line below.

    The line below may only hold values, otherwise it belongs to another label (`words`: the
    value is itself a word, such as a car model).
    """
    plain = [_plain(line) for line in lines]
    for below in (0, 1):
        for i, line in enumerate(plain):
            for label in re.finditer(pattern, line):
                if below == 0:
                    found = value(lines[i][label.end():])
                elif i + 1 < len(lines) and (_only_values(lines[i + 1]) or words and ":" not in lines[i + 1]):
                    found = value(lines[i + 1])
                else:
                    found = None
                if found:
                    return found
    return None


def dates_in(text):
    """Every date of `text` (day first, as in Tunisia), in the order written."""
    text = _plain(text)
    for number, names in enumerate(MONTHS, start=1):                # "30 جوان 2027" -> "30/6/2027"
        text = re.sub(rf"(?<!\d)(\d{{1,2}})(?:er)?\s*(?:{names})\s*(\d{{4}})(?!\d)", rf" \1/{number}/\2 ", text)
    found = []
    for d, m, y, y2, m2, d2 in DATE.findall(text):
        try:
            day = date(int(y or y2), int(m or m2), int(d or d2))
        except ValueError:
            continue
        if 1930 <= day.year <= 2070:
            found.append(day)
    return found


def _expiry(lines, today):
    """The end of validity: the date after its label; without a label, the last future date."""
    def last_date(text):
        dates = dates_in(text)
        return max(dates) if dates else None

    end = _after(lines, EXPIRY, last_date)
    if end is None:                                             # "Du 01/01/2027 au 31/12/2027"
        end = next((max(d) for d in map(dates_in, lines) if len(d) == 2), None)
    if end is None:
        labelled = [d for line in lines if not re.search(ISSUED, _plain(line)) for d in dates_in(line)]
        future = [d for d in labelled if d > today]
        end = max(future) if future else None
    return end


def _code(text):
    """The first document number of `text`: at least 5 signs with a digit, not a date or a plate."""
    text = PLATE_RS.sub(" ", PLATE_TU.sub(" ", DATE.sub(" ", text)))
    for match in CODE.finditer(text):
        code = match.group().strip("-./").upper()
        if sum(c.isdigit() for c in code) >= 3:
            return code
    return None


def _tunis(first, second, sure):
    """"215 TU 8901". Around the Arabic word, the two numbers are printed in either order: the one with
    four digits is the second. When both are short nobody can tell, so nothing is suggested."""
    if len(first) == 4 and len(second) < 4:
        first, second = second, first
    return f"{first} TU {second}" if len(first) < 4 and (sure or len(second) == 4) else None


def plate_in(text, loose=False):
    match = PLATE_TU.search(text)
    if match:
        return _tunis(match[1], match[2], sure=not letters(match.group()))
    match = PLATE_RS.search(text)
    if match:
        return f"{match[1] or match[2]} RS"
    match = PLATE_GAP.search(DATE.sub(" ", text)) if loose else None
    return f"{match[1]} TU {match[2]}" if match else None


def _plate(lines):
    return (next(filter(None, map(plate_in, lines)), None)
            or _after(lines, r"immatriculation|registration (?:no|number)|matricule|(?:رقم|لوحه) (?:ال)?(?:تسجيل|عربه|سياره)",
                      lambda text: plate_in(text, loose=True)))


def _brand_in(text):
    # "MG-2027-3141" is a policy number, not an MG.
    words = re.findall(r"\w+", " ".join(w for w in _plain(text).split() if not re.search(r"\d.*[-/]|[-/].*\d", w)))
    line = f" {' '.join(words)} "
    for brand in BRANDS:
        if f" {brand.lower()} " in line:
            return brand
    for word in words:
        brand = ARABIC_BRANDS.get(word) or ARABIC_BRANDS.get(word.removeprefix("ال"))
        if brand:
            return brand
    return "Volkswagen" if " vw " in line else None


def _brand(lines):
    """Next to its label if there is one, otherwise anywhere in the document."""
    return (_after(lines, r"marque|constructeur|\bmake\b|brand|الصانع|العلامه|علامه|الماركه", _brand_in, words=True)
            or next(filter(None, map(_brand_in, lines)), None))


def _model(lines, brand):
    def name(text):
        text = re.sub(r"^[\s:.\-]+", "", text)
        if brand:
            text = re.sub(rf"^{re.escape(brand)}\s+", "", text, flags=re.IGNORECASE)
        words = re.split(r"\s{2,}|:", text.strip())[0].split()
        words = " ".join(w if any(c.isdigit() for c in w) else w.title() for w in words[:3])     # "i20", "Clio 4"
        return words if words and len(words) <= 25 else None
    return _after(lines, r"mod.le|model\b|(?:nom|type) commercial(?:e)?|d.nomination(?: commerciale)?|الطراز|(?:النوع|الاسم) التجاري", name, words=True)


def _whole(lowest, highest):
    def value(text):
        for number in re.findall(r"(?<!\d)\d+(?!\d)", DATE.sub(" ", text)):
            if lowest <= int(number) <= highest:
                return int(number)
        return None
    return value


def find_fields(kind, lines, today=None):
    """{field: value} for a document of type `kind` (LICENSE, REGISTRATION, INSURANCE)."""
    today = today or date.today()
    found = {"number": _after(lines, NUMBERS[kind], _code)}
    if kind != "REGISTRATION" or any(re.search(EXPIRY, _plain(line)) for line in lines):
        end = _expiry(lines, today)
        found["expiry_date"] = end.isoformat() if end else None
    if kind != "LICENSE":
        found["plate_number"] = _plate(lines)
        found["brand"] = _brand(lines)
    if kind == "REGISTRATION":
        found["model"] = _model(lines, found["brand"])
        first = _after(lines, r"circulation|\bdpmc\b|first registration|جولان|اول استعمال", lambda t: (dates_in(t) or [None])[0])
        found["year"] = first.year if first else _after(lines, r"ann.e|\byear\b|سنه", _whole(1980, today.year + 1))
        places = _after(lines, r"places?(?: assises?)?|\bseats?\b|مقاعد|عدد الاماكن", _whole(2, 9))
        found["seats"] = min(places - 1, 8) if places else None      # the driver's seat is not offered
    return {key: value for key, value in found.items() if value}


def looks_like(kind, lines):
    """The other type of document this text belongs to, or None when nothing is wrong."""
    text = _plain("\n".join(lines))
    hits = {k: len(re.findall(p, text)) for k, p in KEYWORDS.items()}
    best = max(hits, key=hits.get)
    return NAMES[best] if best != kind and not hits[kind] and hits[best] else None
