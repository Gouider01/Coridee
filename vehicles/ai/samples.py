"""Module 2 - Vehicles · Sprint 3 · story 2.6 · invented documents for the tests and the demo.

They carry the word SPECIMEN and do not copy the look of official documents.
"""
from datetime import date
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


# Ready-made pictures: Pillow cannot join Arabic letters on every computer.
ARABIC_FOLDER = Path(__file__).resolve().parent / "samples_arabic"


def sample_lines(today=None):
    """{document type: [(label, value)]}, with dates that are always in the future."""
    year = (today or date.today()).year
    return {
        "LICENSE": [("PERMIS DE CONDUIRE", ""), ("Nom", "BEN SALAH"), ("Prénom", "Amine"),
                    ("Date de naissance", "14/05/1996"), ("N° du permis", "19/045872"),
                    ("Délivré le", f"12/03/{year - 6}"), ("Valable jusqu'au", f"11/03/{year + 4}"), ("Catégorie", "B")],
        "REGISTRATION": [("CARTE GRISE", ""), ("N° carte grise", "CG-2087451"), ("Immatriculation", "215 TU 8901"),
                         ("Marque", "Volkswagen"), ("Modèle", "Golf 7"), ("N° de série", "WVWZZZ1KZ8W123456"),
                         ("1ère mise en circulation", "22/06/2019"), ("Places assises", "5")],
        "INSURANCE": [("ATTESTATION D'ASSURANCE", ""), ("Assuré", "Amine Ben Salah"), ("Police N°", "POL-7714520"),
                      ("Immatriculation", "215 TU 8901"), ("Marque", "Volkswagen Golf 7"),
                      ("Valable du", f"01/01/{year} au 31/12/{year + 1}")],
    }


def draw(rows, size=(1000, 640), font_size=30, background=(238, 234, 222)):
    """One document as a picture: a title, then "label : value" lines."""
    image = Image.new("RGB", size, background)
    pen = ImageDraw.Draw(image)
    title, text = ImageFont.load_default(font_size + 8), ImageFont.load_default(font_size)
    pen.text((40, 30), rows[0][0], font=title, fill=(20, 30, 70))
    pen.text((size[0] - 230, 34), "SPECIMEN", font=text, fill=(170, 60, 60))
    for i, (label, value) in enumerate(rows[1:]):
        y = 110 + i * int(font_size * 2.2)
        pen.text((40, y), f"{label} :", font=text, fill=(70, 70, 70))
        pen.text((460, y), value, font=text, fill=(10, 10, 10))
    return image
