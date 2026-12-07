"""Module 2 - Vehicles · Sprint 2 tests (stories 2.4, 2.5, 6.1)  ·  Owner: Abdallah Salhi

Run with:
    python manage.py test vehicles
"""
import csv
import io
from datetime import timedelta

from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from users.models import User
from .models import Document, Vehicle
from .tests import PASSWORD, BaseVehicleTestCase, future_date, make_dummy_file, past_date


_phone_seq = 22000000


def make_owner(email, first_name="Driver", last_name="Test", phone=None):
    global _phone_seq
    if phone is None:
        _phone_seq += 1
        phone = str(_phone_seq)
    return User.objects.create_user(
        email=email,
        password=PASSWORD,
        first_name=first_name,
        last_name=last_name,
        phone_number=phone,
    )


def add_doc(vehicle, doc_type, days, status=Document.DocumentStatus.VALID, number="DOC-001"):
    expiry = future_date(days) if days >= 0 else past_date(-days)
    return Document.objects.create(
        vehicle=vehicle,
        document_type=doc_type,
        number=number,
        expiry_date=expiry,
        file=make_dummy_file(f"{doc_type.lower()}.png", "image/png"),
        status=status,
    )


def add_full_docs(vehicle, lic_days=300, reg_days=300, ins_days=300, status=Document.DocumentStatus.VALID):
    return [
        add_doc(vehicle, Document.DocumentType.LICENSE, lic_days, status=status, number="SECRET-LIC-1"),
        add_doc(vehicle, Document.DocumentType.REGISTRATION, reg_days, status=status, number="SECRET-REG-2"),
        add_doc(vehicle, Document.DocumentType.INSURANCE, ins_days, status=status, number="SECRET-INS-3"),
    ]


# --------------------------------------------------------------------------- #
# Story 2.4 · Admin list, filters, search, sort & pagination
# --------------------------------------------------------------------------- #
class VehicleAdminFilterPaginationTests(BaseVehicleTestCase):
    def setUp(self):
        super().setUp()
        self.client.force_login(self.admin)
        self.leila = make_owner("leila.khemiri@coride.tn", "Leila", "Khemiri")
        self.youssef = make_owner("youssef.haddad@coride.tn", "Youssef", "Haddad")
        self.karim = make_owner("karim.jlassi@coride.tn", "Karim", "Jlassi")

        self.v_peugeot = Vehicle.objects.create(
            owner=self.leila, brand="Peugeot", model="208", color="White",
            plate_number="205 TU 1234", year=2021, seats=4, status=Vehicle.VehicleStatus.ACCEPTED,
        )
        add_full_docs(self.v_peugeot, lic_days=400, reg_days=300, ins_days=200)

        self.v_golf = Vehicle.objects.create(
            owner=self.youssef, brand="Volkswagen", model="Golf", color="Grey",
            plate_number="188 TU 9087", year=2019, seats=3, status=Vehicle.VehicleStatus.ACCEPTED,
        )
        add_full_docs(self.v_golf, lic_days=400, reg_days=300, ins_days=5)  # urgent <= 7d

        self.v_kia = Vehicle.objects.create(
            owner=self.karim, brand="Kia", model="Picanto", color="Yellow",
            plate_number="66 TU 4182", year=2018, seats=2, status=Vehicle.VehicleStatus.PENDING,
        )
        add_doc(self.v_kia, Document.DocumentType.LICENSE, -15, status=Document.DocumentStatus.EXPIRED)  # 1/3 + expired

    def get(self, **params):
        return self.client.get(reverse("vehicles:manage"), params)

    def plates(self, response):
        return [v.plate_number for v in response.context["page"].object_list]

    def test_multi_word_and_plate_search(self):
        self.assertEqual(self.plates(self.get(q="leila peugeot")), ["205 TU 1234"])
        self.assertEqual(self.plates(self.get(q="youssef golf grey")), ["188 TU 9087"])
        self.assertEqual(self.plates(self.get(q="205tu1234")), ["205 TU 1234"])
        self.assertEqual(self.plates(self.get(q="leila golf")), [])

    def test_filters_status_brand_seats_and_expiry(self):
        self.assertEqual(self.plates(self.get(status="PENDING")), ["66 TU 4182"])
        self.assertEqual(self.plates(self.get(brand="volks")), ["188 TU 9087"])
        self.assertEqual(self.plates(self.get(seats="4")), ["205 TU 1234"])
        self.assertEqual(self.plates(self.get(expiry="urgent")), ["188 TU 9087"])
        self.assertEqual(self.plates(self.get(expiry="expiring")), ["188 TU 9087"])
        self.assertEqual(self.plates(self.get(expiry="expired")), ["66 TU 4182"])
        self.assertEqual(self.plates(self.get(expiry="incomplete")), ["66 TU 4182"])

    def test_sort_options(self):
        self.assertEqual(self.plates(self.get(sort="plate")), ["188 TU 9087", "205 TU 1234", "66 TU 4182"])
        self.assertEqual(self.plates(self.get(sort="brand")), ["66 TU 4182", "205 TU 1234", "188 TU 9087"])
        self.assertEqual(self.plates(self.get(sort="year")), ["205 TU 1234", "188 TU 9087", "66 TU 4182"])

    def test_pagination_preserves_filters(self):
        for idx in range(10):
            owner = make_owner(f"owner{idx}@coride.tn", f"User{idx}", "Test")
            Vehicle.objects.create(
                owner=owner, brand="Renault", model=f"Clio {idx}", color="Blue",
                plate_number=f"{100 + idx} TU 5000", year=2020, seats=4, status=Vehicle.VehicleStatus.ACCEPTED,
            )
        first = self.get(status="ACCEPTED")
        self.assertEqual(len(first.context["page"].object_list), 10)
        self.assertEqual(first.context["page"].paginator.count, 12)
        self.assertContains(first, "status=ACCEPTED&amp;page=2")

        second = self.get(status="ACCEPTED", page=2)
        self.assertEqual(len(second.context["page"].object_list), 2)
        self.assertContains(second, "Showing 11–12 of 12")

    def test_invalid_filter_values_are_ignored(self):
        resp = self.get(status="UNKNOWN", seats="abc", expiry="bad", sort="invalid", page="999")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.context["page"].paginator.count, 3)

    def test_active_filter_chips_and_empty_state(self):
        resp = self.get(brand="Bugatti")
        self.assertContains(resp, "Clear all")
        self.assertContains(resp, "No vehicles match these filters")


# --------------------------------------------------------------------------- #
# Story 2.5 · Document expiry alerts (command + driver warnings + renewal)
# --------------------------------------------------------------------------- #
class VehicleExpiryAlertTests(BaseVehicleTestCase):
    def setUp(self):
        super().setUp()
        self.v_soon = Vehicle.objects.create(
            owner=self.passenger, brand="Renault", model="Clio", color="Red",
            plate_number="170 TU 5521", year=2020, seats=4, status=Vehicle.VehicleStatus.ACCEPTED,
        )
        self.doc_30 = add_doc(self.v_soon, Document.DocumentType.LICENSE, 20)
        self.doc_7 = add_doc(self.v_soon, Document.DocumentType.INSURANCE, 5)
        self.doc_ok = add_doc(self.v_soon, Document.DocumentType.REGISTRATION, 120)

    def test_check_expiry_sends_alerts_once_and_marks_expired(self):
        # Add another vehicle with an already-expired document
        driver2 = make_owner("karim@coride.tn", "Karim", "Jlassi")
        v_exp = Vehicle.objects.create(
            owner=driver2, brand="Kia", model="Picanto", color="Yellow",
            plate_number="66 TU 4182", year=2018, seats=3, status=Vehicle.VehicleStatus.ACCEPTED,
        )
        expired_doc = add_doc(v_exp, Document.DocumentType.INSURANCE, -4)

        out = io.StringIO()
        call_command("check_expiry", stdout=out)

        self.assertEqual(len(mail.outbox), 2)
        subjects = " | ".join(m.subject for m in mail.outbox)
        self.assertIn("170 TU 5521", subjects)
        self.assertIn("66 TU 4182", subjects)

        self.doc_30.refresh_from_db()
        self.doc_7.refresh_from_db()
        self.doc_ok.refresh_from_db()
        expired_doc.refresh_from_db()
        v_exp.refresh_from_db()

        self.assertIsNotNone(self.doc_30.alert_30_sent_at)
        self.assertIsNotNone(self.doc_7.alert_7_sent_at)
        self.assertIsNone(self.doc_ok.alert_30_sent_at)
        self.assertIsNotNone(expired_doc.expired_alert_sent_at)
        self.assertEqual(expired_doc.status, Document.DocumentStatus.EXPIRED)
        self.assertEqual(v_exp.status, Vehicle.VehicleStatus.DOCUMENTS_EXPIRED)

        # Running again without --force should not resend emails
        mail.outbox.clear()
        call_command("check_expiry", stdout=io.StringIO())
        self.assertEqual(len(mail.outbox), 0)

        # --force resends
        call_command("check_expiry", "--force", stdout=io.StringIO())
        self.assertEqual(len(mail.outbox), 2)

    def test_check_expiry_dry_run_makes_no_changes(self):
        v_exp = Vehicle.objects.create(
            owner=make_owner("dry@coride.tn", "Dry", "Run"),
            brand="Fiat", model="Punto", color="Blue",
            plate_number="91 TU 7730", year=2017, seats=4, status=Vehicle.VehicleStatus.ACCEPTED,
        )
        doc_exp = add_doc(v_exp, Document.DocumentType.INSURANCE, -2)

        out = io.StringIO()
        call_command("check_expiry", "--dry-run", stdout=out)
        self.assertIn("[DRY RUN]", out.getvalue())
        self.assertEqual(len(mail.outbox), 0)
        v_exp.refresh_from_db()
        doc_exp.refresh_from_db()
        self.assertEqual(v_exp.status, Vehicle.VehicleStatus.ACCEPTED)
        self.assertIsNone(doc_exp.expired_alert_sent_at)

    def test_driver_pages_show_expiry_warnings(self):
        self.client.force_login(self.passenger)
        list_resp = self.client.get(reverse("vehicles:index"))
        self.assertContains(list_resp, "Urgent reminder: document(s) expiring within 7 days")
        self.assertContains(list_resp, "170 TU 5521")

        detail_resp = self.client.get(reverse("vehicles:detail", args=[self.v_soon.pk]))
        self.assertContains(detail_resp, "Urgent document expiry alert")
        self.assertContains(detail_resp, "Urgent (5d left)")

    def test_renewing_expired_document_resets_alerts_and_submits_for_review(self):
        self.v_soon.status = Vehicle.VehicleStatus.DOCUMENTS_EXPIRED
        self.v_soon.save(update_fields=["status"])
        self.doc_7.expiry_date = past_date(3)
        self.doc_7.status = Document.DocumentStatus.EXPIRED
        self.doc_7.expired_alert_sent_at = timezone.now() - timedelta(days=1)
        self.doc_7.save()

        self.client.force_login(self.passenger)
        resp = self.client.post(
            reverse("vehicles:edit", args=[self.v_soon.pk]),
            {
                "brand": self.v_soon.brand,
                "model": self.v_soon.model,
                "color": self.v_soon.color,
                "plate_number": self.v_soon.plate_number,
                "year": self.v_soon.year,
                "seats": self.v_soon.seats,
                "license_number": self.doc_30.number,
                "license_expiry_date": self.doc_30.expiry_date.isoformat(),
                "registration_number": self.doc_ok.number,
                "registration_expiry_date": self.doc_ok.expiry_date.isoformat(),
                "insurance_number": "NEW-POL-999",
                "insurance_expiry_date": future_date(365).isoformat(),
            },
        )
        self.assertEqual(resp.status_code, 302)
        self.v_soon.refresh_from_db()
        self.doc_7.refresh_from_db()
        self.assertEqual(self.v_soon.status, Vehicle.VehicleStatus.PENDING)
        self.assertEqual(self.doc_7.status, Document.DocumentStatus.PENDING)
        self.assertIsNone(self.doc_7.expired_alert_sent_at)


# --------------------------------------------------------------------------- #
# Story 6.1 · CSV, Excel and PDF exports
# --------------------------------------------------------------------------- #
class VehicleExportTests(BaseVehicleTestCase):
    def setUp(self):
        super().setUp()
        self.owner = make_owner("leila@coride.tn", "=SUM(A1)", "Khemiri")
        self.v1 = Vehicle.objects.create(
            owner=self.owner, brand="Peugeot", model="208", color="White",
            plate_number="205 TU 1234", year=2021, seats=4, status=Vehicle.VehicleStatus.ACCEPTED,
        )
        add_full_docs(self.v1, lic_days=300, reg_days=300, ins_days=200)

        self.v2 = Vehicle.objects.create(
            owner=self.passenger, brand="Kia", model="Rio", color="Black",
            plate_number="220 TU 1234", year=2019, seats=4, status=Vehicle.VehicleStatus.PENDING,
        )
        add_full_docs(self.v2, lic_days=100, reg_days=100, ins_days=100)

    def test_exports_require_admin_and_validate_format(self):
        self.client.force_login(self.passenger)
        self.assertEqual(self.client.get(reverse("vehicles:manage_export", args=["csv"])).status_code, 403)

        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(reverse("vehicles:manage_export", args=["xml"])).status_code, 404)

    def test_csv_export_respects_filters_protects_formulas_and_hides_doc_numbers(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("vehicles:manage_export", args=["csv"]), {"status": "ACCEPTED"})
        self.assertEqual(resp.status_code, 200)
        text = resp.content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))

        self.assertEqual(len(rows), 2)  # header + v1 only
        self.assertIn("205 TU 1234", rows[1])
        self.assertNotIn("220 TU 1234", text)
        self.assertIn("'=SUM(A1) Khemiri", rows[1])  # formula injection neutralized
        self.assertNotIn("SECRET-LIC-1", text)  # private document numbers never exported

    def test_xlsx_export_returns_valid_workbook(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("vehicles:manage_export", args=["xlsx"]), {"brand": "Kia"})
        self.assertEqual(resp.status_code, 200)
        wb = load_workbook(io.BytesIO(resp.content))
        ws = wb["Vehicles"]
        data = list(ws.iter_rows(values_only=True))
        self.assertEqual(len(data), 2)
        self.assertEqual(data[1][1], "220 TU 1234")

    def test_pdf_export_returns_valid_pdf(self):
        self.client.force_login(self.admin)
        resp = self.client.get(reverse("vehicles:manage_export", args=["pdf"]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertTrue(resp.content.startswith(b"%PDF"))


# --------------------------------------------------------------------------- #
# Cross-module integration · Users + Vehicles + Trips + Reservations
# --------------------------------------------------------------------------- #
class VehicleCrossModuleIntegrationTests(BaseVehicleTestCase):
    def setUp(self):
        super().setUp()
        self.rider = make_owner("rider@coride.tn", "Sami", "Passenger")
        self.vehicle = Vehicle.objects.create(
            owner=self.passenger, brand="Peugeot", model="208", color="White",
            plate_number="205 TU 1234", year=2021, seats=4, status=Vehicle.VehicleStatus.PENDING,
        )
        self.docs = add_full_docs(self.vehicle, lic_days=300, reg_days=300, ins_days=300, status=Document.DocumentStatus.PENDING)

    def test_full_flow_accept_promotes_driver_trip_booking_and_delete_protection(self):
        from reservations.services import accept_request, book_seats
        from trips.models import Trip

        # 1. Admin accepts vehicle -> promotes owner to Driver (Users integration)
        self.client.force_login(self.admin)
        self.client.post(reverse("vehicles:manage_accept", args=[self.vehicle.pk]))
        self.passenger.refresh_from_db()
        self.vehicle.refresh_from_db()
        self.assertTrue(self.passenger.is_driver)
        self.assertEqual(self.vehicle.status, Vehicle.VehicleStatus.ACCEPTED)

        # 2. Driver publishes a trip using this vehicle (Trips integration) and rider books it (Reservations integration)
        trip = Trip.objects.create(
            driver=self.passenger, vehicle=self.vehicle,
            departure_city="Tunis", arrival_city="Sousse",
            departure_datetime=timezone.now() + timedelta(days=2),
            seats=3, price_per_seat="12.50",
        )
        res = book_seats(self.rider, trip.pk, 1)
        accept_request(res.pk, self.passenger)

        # 3. Reducing vehicle seats below the trip's 3 offered seats is rejected
        self.client.force_login(self.passenger)
        edit_resp = self.client.post(
            reverse("vehicles:edit", args=[self.vehicle.pk]),
            {
                "brand": "Peugeot", "model": "208", "color": "White",
                "plate_number": "205 TU 1234", "year": 2021, "seats": 2,
                "license_number": "L1", "license_expiry_date": future_date(300).isoformat(),
                "registration_number": "R1", "registration_expiry_date": future_date(300).isoformat(),
                "insurance_number": "I1", "insurance_expiry_date": future_date(300).isoformat(),
            },
        )
        self.assertEqual(edit_resp.status_code, 200)
        self.assertContains(edit_resp, "Cannot reduce seats below 3")

        # 4. Attempting to delete the linked vehicle fails gracefully and keeps its document files
        del_resp = self.client.post(reverse("vehicles:delete", args=[self.vehicle.pk]), follow=True)
        self.assertContains(del_resp, "cannot be deleted because it is linked to existing trips")
        self.assertTrue(Vehicle.objects.filter(pk=self.vehicle.pk).exists())
        self.assertEqual(self.vehicle.documents.count(), 3)

    def test_expired_vehicle_cannot_publish_new_trip(self):
        self.vehicle.accept(admin=self.admin)
        ins = self.vehicle.documents.get(document_type=Document.DocumentType.INSURANCE)
        ins.expiry_date = past_date(2)
        ins.save()

        call_command("check_expiry", stdout=io.StringIO())
        self.vehicle.refresh_from_db()
        self.assertEqual(self.vehicle.status, Vehicle.VehicleStatus.DOCUMENTS_EXPIRED)

        self.client.force_login(self.passenger)
        resp = self.client.get(reverse("trips:create"))
        self.assertRedirects(resp, reverse("vehicles:index"))

    def test_expired_vehicle_cancels_upcoming_trips_posts_chat_notice_and_emails_passenger(self):
        from communication.models import Conversation, Message
        from reservations.models import ReservationStatus
        from reservations.services import accept_request, book_seats
        from trips.models import Trip, TripStatus

        self.vehicle.accept(admin=self.admin)
        upcoming_trip = Trip.objects.create(
            driver=self.passenger, vehicle=self.vehicle,
            departure_city="Tunis", arrival_city="Sousse",
            departure_datetime=timezone.now() + timedelta(days=2),
            seats=3, price_per_seat="12.50",
        )
        # Completed past trip must stay untouched
        past_trip = Trip.objects.create(
            driver=self.passenger, vehicle=self.vehicle,
            departure_city="Tunis", arrival_city="Nabeul",
            departure_datetime=timezone.now() - timedelta(days=3),
            seats=2, price_per_seat="8.00", status=TripStatus.COMPLETED,
        )
        res = book_seats(self.rider, upcoming_trip.pk, 1)
        accept_request(res.pk, self.passenger)
        conv = Conversation.objects.get(reservation_reference=str(res.pk))
        self.assertTrue(conv.is_open)

        # Expire insurance and run check_expiry
        ins = self.vehicle.documents.get(document_type=Document.DocumentType.INSURANCE)
        ins.expiry_date = past_date(2)
        ins.save()
        mail.outbox.clear()
        call_command("check_expiry", stdout=io.StringIO())

        upcoming_trip.refresh_from_db()
        past_trip.refresh_from_db()
        res.refresh_from_db()
        conv.refresh_from_db()

        self.assertEqual(upcoming_trip.status, TripStatus.CANCELLED)
        self.assertEqual(past_trip.status, TripStatus.COMPLETED)
        self.assertEqual(res.status, ReservationStatus.CANCELLED)
        self.assertFalse(conv.is_open)
        self.assertEqual(conv.close_reason, "CANCELLED")
        last_msg = Message.objects.filter(conversation=conv).order_by("-sent_at", "-pk").first()
        self.assertIsNotNone(last_msg)
        self.assertIn("documents expired", last_msg.content)

        recipients = [addr for msg in mail.outbox for addr in msg.to]
        self.assertIn(self.passenger.email, recipients)
        self.assertIn(self.rider.email, recipients)

    def test_refusing_vehicle_cancels_upcoming_trips_posts_chat_notice_and_emails_passenger(self):
        from communication.models import Conversation, Message
        from reservations.models import ReservationStatus
        from reservations.services import accept_request, book_seats
        from trips.models import Trip, TripStatus

        self.vehicle.accept(admin=self.admin)
        upcoming_trip = Trip.objects.create(
            driver=self.passenger, vehicle=self.vehicle,
            departure_city="Sfax", arrival_city="Tunis",
            departure_datetime=timezone.now() + timedelta(days=3),
            seats=3, price_per_seat="20.00",
        )
        res = book_seats(self.rider, upcoming_trip.pk, 2)
        accept_request(res.pk, self.passenger)

        mail.outbox.clear()
        self.client.force_login(self.admin)
        resp = self.client.post(
            reverse("vehicles:manage_refuse", args=[self.vehicle.pk]),
            {"reason": "Insurance scan is forged."},
            follow=True,
        )
        self.assertContains(resp, "1 upcoming trip(s) were cancelled")

        upcoming_trip.refresh_from_db()
        res.refresh_from_db()
        conv = Conversation.objects.get(reservation_reference=str(res.pk))

        self.assertEqual(upcoming_trip.status, TripStatus.CANCELLED)
        self.assertEqual(res.status, ReservationStatus.CANCELLED)
        self.assertEqual(conv.close_reason, "CANCELLED")
        last_msg = Message.objects.filter(conversation=conv).order_by("-sent_at", "-pk").first()
        self.assertIn("did not pass verification (Insurance scan is forged.)", last_msg.content)
        self.assertIn(self.rider.email, [addr for msg in mail.outbox for addr in msg.to])

