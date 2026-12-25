"""Module 2 - Sprint 3 · story 2.6 (documents read automatically).  python manage.py test vehicles"""
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from users.models import User

from .ai import arabic, fields, reader
from .ai.samples import ARABIC_FOLDER, draw, sample_lines
from .models import Document

TODAY = date(2026, 12, 25)


def picture(kind, today=None, turn=0, fmt="PNG"):
    data = BytesIO()
    draw(sample_lines(today)[kind]).rotate(turn, expand=True, fillcolor="grey").save(data, fmt)
    data.seek(0)
    return data


class FieldTests(SimpleTestCase):
    """Text -> values, without the neural networks."""

    def test_license(self):
        lines = ["PERMIS DE CONDUIRE", "Né le : 14/05/1996", "N° du permis : 19/045872",
                 "Délivré le : 12/03/2020", "Valable jusqu'au : 11/03/2030"]
        self.assertEqual(fields.find_fields("LICENSE", lines, TODAY),
                         {"number": "19/045872", "expiry_date": "2030-03-11"})

    def test_european_license_codes(self):
        lines = ["1. TRABELSI", "3. 02.09.1988 Sfax", "4a. 17.01.2024  4b. 16.01.2034", "5. 08/123456"]
        self.assertEqual(fields.find_fields("LICENSE", lines, TODAY),
                         {"number": "08/123456", "expiry_date": "2034-01-16"})

    def test_registration(self):
        lines = ["CARTE GRISE", "N°Immatriculation:98 4410", "Constructeur : PEUGEOT", "Type commercial : 208 ACTIVE",
                 "N° série du type : VF3CCHMZ6JT012345", "DPMC:05-11-2018", "Nbre de places : 5", "Carte N° 1204478"]
        self.assertEqual(fields.find_fields("REGISTRATION", lines, TODAY), {
            "number": "1204478", "plate_number": "98 TU 4410", "brand": "Peugeot", "model": "208 Active",
            "year": 2018, "seats": 4})                      # 5 places, one is the driver's

    def test_insurance_with_the_values_under_the_labels(self):
        lines = ["Attestation d'assurance", "N° Police  Immatriculation  Echéance", "2026/0045871  98 TU 4410  30-06-2027"]
        self.assertEqual(fields.find_fields("INSURANCE", lines, TODAY),
                         {"number": "2026/0045871", "expiry_date": "2027-06-30", "plate_number": "98 TU 4410"})

    def test_insurance_period(self):
        found = fields.find_fields("INSURANCE", ["Police N° POL-7714520", "Du 01/01/2027 au 31/12/2027"], TODAY)
        self.assertEqual(found, {"number": "POL-7714520", "expiry_date": "2027-12-31"})

    def test_a_missing_value_is_not_invented(self):
        lines = ["PERMIS DE CONDUIRE", "CIN 09876543", "Né le 01/01/1990", "Délivré le 01/02/2015"]
        self.assertEqual(fields.find_fields("LICENSE", lines, TODAY), {})
        for kind in Document.DocumentType.values:
            self.assertEqual(fields.find_fields(kind, []), {})
            self.assertEqual(fields.find_fields(kind, ["Bonjour", "31/02/2030", "123"], TODAY), {})

    def test_rs_plate(self):
        self.assertEqual(fields.plate_in("Immatriculation RS 12345"), "12345 RS")

    def test_wrong_document(self):
        lines = ["ATTESTATION D'ASSURANCE", "Police N° 1234567"]
        self.assertEqual(fields.looks_like("LICENSE", lines), "an insurance certificate")
        self.assertIsNone(fields.looks_like("INSURANCE", lines))
        self.assertIsNone(fields.looks_like("LICENSE", ["12345"]))


class ArabicFieldTests(SimpleTestCase):
    """Arabic text -> values, without the neural networks."""

    def test_reading_order(self):
        self.assertEqual(arabic.reading_order("ةصخرلا مقر"), "رقم الرخصة")
        self.assertEqual(arabic.reading_order("8901 سنوت 215"), "215 تونس 8901")
        self.assertEqual(arabic.reading_order("Permis de conduire"), "Permis de conduire")
        self.assertEqual(arabic.clean("٣٠/٠٩/٢٠٢٧"), "30/09/2027")

    def test_license(self):
        lines = ["رخصة سياقة", "بطاقة التعريف الوطنية : 07654321", "ولد في : 02 فيفري 1991", "رخصة عدد : 21/334455",
                 "سلمت بتونس في : 09 أفريل 2022", "تنتهي صلوحيتها في : 08 أفريل 2032"]
        self.assertEqual(fields.find_fields("LICENSE", lines, TODAY), {"number": "21/334455", "expiry_date": "2032-04-08"})

    def test_registration(self):
        lines = ["البطاقة الرمادية", "لوحة التسجيل : 203 تونس 7781", "نوع السيارة : هيونداي", "الاسم التجاري : i20",
                 "سنة الصنع : 2018", "المقاعد : 5", "عدد الشهادة : 3300127"]
        self.assertEqual(fields.find_fields("REGISTRATION", lines, TODAY), {
            "number": "3300127", "plate_number": "203 TU 7781", "brand": "Hyundai", "model": "i20", "year": 2018, "seats": 4})

    def test_insurance(self):
        lines = ["شهادة تأمين", "رقم البوليصة : MG-2027-3141", "الماركة : فيات",
                 "مدة الصلاحية : من 15 أوت 2026 إلى 14 أوت 2027"]
        self.assertEqual(fields.find_fields("INSURANCE", lines, TODAY),
                         {"number": "MG-2027-3141", "expiry_date": "2027-08-14", "brand": "Fiat"})      # not an MG

    def test_plates(self):
        self.assertEqual(fields.plate_in("8901 تونس 215"), "215 TU 8901")      # printed in either order
        self.assertEqual(fields.plate_in("45678 ن ت"), "45678 RS")
        self.assertIsNone(fields.plate_in("98 تونس 441"))                      # which one comes first?

    def test_nothing_is_invented(self):
        lines = ["رخصة سياقة", "رقم بطاقة التعريف : 09876543", "الهاتف : 98765432", "تاريخ التسليم : 01/02/2015"]
        self.assertEqual(fields.find_fields("LICENSE", lines, TODAY), {})

    def test_wrong_document(self):
        self.assertEqual(fields.looks_like("LICENSE", ["شهادة تأمين", "رقم العقد : 7714520"]), "an insurance certificate")


class ReaderTests(SimpleTestCase):
    """The real networks on drawn documents."""

    def read(self, kind, file):
        return fields.find_fields(kind, reader.read_lines(file), TODAY)

    def test_license_in_every_direction(self):
        for turn in (0, 5, 90, 180, 270):
            with self.subTest(turn=turn):
                self.assertEqual(self.read("LICENSE", picture("LICENSE", TODAY, turn)),
                                 {"number": "19/045872", "expiry_date": "2030-03-11"})

    def test_registration_photo_and_scanned_pdf(self):
        for fmt in ("JPEG", "PDF"):
            with self.subTest(fmt=fmt):
                found = self.read("REGISTRATION", picture("REGISTRATION", TODAY, fmt=fmt))
                self.assertEqual((found["plate_number"], found["brand"], found["year"], found["seats"]),
                                 ("215 TU 8901", "Volkswagen", 2019, 4))

    def test_arabic_documents(self):
        expected = {
            "license": {"number": "19/045872", "expiry_date": "2035-03-11"},
            "registration": {"number": "2087451", "plate_number": "215 TU 8901", "brand": "Volkswagen",
                             "model": "GOLF 7".title(), "year": 2019, "seats": 4},
            "insurance": {"number": "POL-7714520", "expiry_date": "2035-12-31", "plate_number": "215 TU 8901",
                          "brand": "Volkswagen"},                              # French and Arabic side by side
        }
        for name, values in expected.items():
            with self.subTest(name), open(ARABIC_FOLDER / f"{name}.png", "rb") as file:
                self.assertEqual(self.read(name.upper(), file), values)

    def test_arabic_photo_taken_sideways(self):
        from PIL import Image
        data = BytesIO()
        Image.open(ARABIC_FOLDER / "license.png").rotate(90, expand=True).save(data, "PNG")
        self.assertEqual(self.read("LICENSE", data)["number"], "19/045872")

    def test_pdf_with_text(self):
        from reportlab.pdfgen import canvas
        data = BytesIO()
        page = canvas.Canvas(data)
        for i, (label, value) in enumerate(sample_lines(TODAY)["INSURANCE"]):
            page.drawString(50, 800 - 20 * i, f"{label} : {value}")
        page.save()
        found = self.read("INSURANCE", data)
        self.assertEqual((found["number"], found["expiry_date"]), ("POL-7714520", "2027-12-31"))

    def test_files_that_cannot_be_read(self):
        for data in (b"", b"hello", b"%PDF-1.4 broken"):
            with self.subTest(data=data), self.assertRaises(reader.Unreadable):
                reader.read_lines(BytesIO(data))
        with patch.object(reader, "MAX_PIXELS", 1000), self.assertRaisesMessage(reader.Unreadable, "too large"):
            reader.read_lines(picture("LICENSE"))


class PageTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="amine@test.tn", password="Pass12345!", first_name="Amine", last_name="T")
        self.url = reverse("vehicles:read_document")

    def post(self, kind="LICENSE", name="license.png", data=None):
        file = SimpleUploadedFile(name, data if data is not None else picture("LICENSE").read())
        return self.client.post(self.url, {"kind": kind, "file": file})

    def test_reads_and_saves_nothing(self):
        self.client.force_login(self.user)
        answer = self.post()
        self.assertEqual(answer.status_code, 200)
        self.assertEqual(answer.json()["fields"]["number"], "19/045872")
        self.assertIsNone(answer.json()["looks_like"])
        self.assertEqual(Document.objects.count(), 0)

    def test_refusals(self):
        self.assertEqual(self.post().status_code, 302)                  # login first
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 405)
        self.assertEqual(self.post(kind="PASSPORT").status_code, 400)
        self.assertEqual(self.client.post(self.url, {"kind": "LICENSE"}).status_code, 400)
        self.assertEqual(self.post(name="virus.exe").status_code, 400)
        self.assertContains(self.post(data=b"0" * (5 * 1024 * 1024 + 1)), "too large", status_code=400)
        self.assertContains(self.post(data=b"not a picture"), "Fill in the fields yourself", status_code=422)

    def test_the_form_still_works_if_the_networks_fail(self):
        self.client.force_login(self.user)
        with patch.object(reader, "_load", side_effect=RuntimeError):
            self.assertEqual(self.post().status_code, 422)
        self.assertContains(self.client.get(reverse("vehicles:add")), self.url)

    def test_sample_documents(self):
        with TemporaryDirectory() as folder:
            call_command("make_sample_documents", folder, stdout=StringIO())
            self.assertEqual(len(list(Path(folder).glob("*.png"))), 6)
