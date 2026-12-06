"""Module 4 - Sprint 2 tests (stories 4.4, 4.5, 6.1).  Run:  python manage.py test reservations"""
import csv
import io
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from trips.models import Trip

from . import qr
from .forms import TicketCodeForm
from .models import Reservation, ReservationStatus
from .queries import filter_reservations
from .services import (
    NO_SHOW_LIMIT,
    ReservationError,
    accept_request,
    board_passenger,
    book_seats,
    booking_blocked_until,
    can_board,
    find_by_ticket,
    mark_no_show,
    no_show_count,
)

User = get_user_model()
S = ReservationStatus


def make_user(email, user_type="PASSENGER", **extra):
    return User.objects.create_user(
        email=email, password="Pass12345!", first_name=email.split("@")[0].capitalize(),
        last_name="Test", user_type=user_type, **extra,
    )


class Base(TestCase):
    def setUp(self):
        self.driver = make_user("driver@test.tn", "DRIVER")
        self.other_driver = make_user("other@test.tn", "DRIVER")
        self.sami = make_user("sami@test.tn")
        self.leila = make_user("leila@test.tn")
        self.admin = make_user("admin@test.tn", "ADMINISTRATOR", is_staff=True)
        self.trip = self.make_trip(timedelta(days=2))

    def make_trip(self, delta, driver=None, seats=3, dep="Tunis", arr="Sousse"):
        return Trip.objects.create(
            driver=driver or self.driver, departure_city=dep, arrival_city=arr,
            departure_datetime=timezone.now() + delta, seats=seats, price_per_seat="12.50",
        )

    def accepted(self, passenger=None, trip=None, seats=1):
        """An ACCEPTED booking (with its ticket code) on `trip`."""
        trip = trip or self.trip
        r = book_seats(passenger or self.sami, trip.pk, seats)
        return accept_request(r.pk, trip.driver)

    def move_trip(self, delta, trip=None):
        trip = trip or self.trip
        Trip.objects.filter(pk=trip.pk).update(departure_datetime=timezone.now() + delta)

    def no_show_in_past(self, passenger, days_ago):
        """A NO_SHOW recorded `days_ago` days ago (written directly: the service needs a past trip)."""
        t = self.make_trip(timedelta(days=2), seats=3)
        r = Reservation.objects.create(trip=t, passenger=passenger, seats=1, status=S.NO_SHOW,
                                       no_show_at=timezone.now() - timedelta(days=days_ago))
        return r


# --------------------------------------------------------------------------- #
# 4.4 QR ticket
# --------------------------------------------------------------------------- #
class QrCode(TestCase):
    def test_matrix_is_square_and_has_dark_modules(self):
        matrix = qr.qr_matrix("http://testserver/reservations/scan/AB12CD34/")
        self.assertGreaterEqual(len(matrix), 21)
        self.assertTrue(all(len(row) == len(matrix) for row in matrix))
        self.assertTrue(any(any(row) for row in matrix))

    def test_finder_pattern_top_left(self):
        """Every QR code starts with the 7x7 finder pattern: a dark outer ring."""
        matrix = qr.qr_matrix("CORIDE")
        self.assertTrue(all(matrix[0][c] for c in range(7)))
        self.assertTrue(all(matrix[r][0] for r in range(7)))

    def test_svg_is_inline_and_labelled(self):
        svg = str(qr.qr_svg("ABCD1234", "my label"))
        self.assertTrue(svg.startswith("<svg"))
        self.assertIn('aria-label="my label"', svg)
        self.assertIn("<path", svg)

    def test_same_text_same_code(self):
        self.assertEqual(qr.qr_matrix("X1"), qr.qr_matrix("X1"))


class TicketPage(Base):
    def test_ticket_shows_qr_and_code_after_acceptance(self):
        r = self.accepted()
        self.client.force_login(self.sami)
        resp = self.client.get(reverse("reservations:ticket", args=[r.pk]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "<svg")
        self.assertContains(resp, r.ticket_code)

    def test_no_ticket_while_pending(self):
        r = book_seats(self.sami, self.trip.pk, 1)
        self.client.force_login(self.sami)
        resp = self.client.get(reverse("reservations:ticket", args=[r.pk]), follow=True)
        self.assertContains(resp, "once the driver accepts")

    def test_ticket_is_private(self):
        r = self.accepted()
        self.client.force_login(self.leila)
        self.assertEqual(self.client.get(reverse("reservations:ticket", args=[r.pk])).status_code, 404)
        self.client.force_login(self.driver)   # the driver has no passenger ticket
        self.assertEqual(self.client.get(reverse("reservations:ticket", args=[r.pk])).status_code, 404)

    def test_detail_links_to_the_ticket_for_the_passenger(self):
        r = self.accepted()
        self.client.force_login(self.sami)
        self.assertContains(self.client.get(reverse("reservations:detail", args=[r.pk])),
                            reverse("reservations:ticket", args=[r.pk]))


class Boarding(Base):
    def test_driver_boards_passenger_inside_the_window(self):
        r = self.accepted()
        self.move_trip(timedelta(minutes=30))
        r = board_passenger(r.ticket_code, self.driver)
        self.assertEqual(r.status, S.BOARDED)
        self.assertIsNotNone(r.boarded_at)

    def test_code_is_accepted_in_lower_case_with_spaces(self):
        r = self.accepted()
        self.move_trip(timedelta(minutes=30))
        code = r.ticket_code.lower()
        board_passenger(f" {code[:4]} {code[4:]} ", self.driver)
        r.refresh_from_db()
        self.assertEqual(r.status, S.BOARDED)

    def test_too_early(self):
        r = self.accepted()   # trip is 2 days away
        with self.assertRaisesMessage(ReservationError, "Boarding opens"):
            board_passenger(r.ticket_code, self.driver)
        r.refresh_from_db()
        self.assertEqual(r.status, S.ACCEPTED)

    def test_too_late(self):
        r = self.accepted()
        self.move_trip(-timedelta(hours=10))
        with self.assertRaisesMessage(ReservationError, "expired"):
            board_passenger(r.ticket_code, self.driver)

    def test_cannot_board_twice(self):
        r = self.accepted()
        self.move_trip(timedelta(minutes=10))
        board_passenger(r.ticket_code, self.driver)
        with self.assertRaisesMessage(ReservationError, "already boarded"):
            board_passenger(r.ticket_code, self.driver)

    def test_another_driver_cannot_scan_it(self):
        r = self.accepted()
        self.move_trip(timedelta(minutes=10))
        self.assertIsNone(find_by_ticket(r.ticket_code, self.other_driver))
        with self.assertRaisesMessage(ReservationError, "No ticket"):
            board_passenger(r.ticket_code, self.other_driver)

    def test_passenger_cannot_scan_their_own_ticket(self):
        r = self.accepted()
        self.move_trip(timedelta(minutes=10))
        with self.assertRaises(ReservationError):
            board_passenger(r.ticket_code, self.sami)

    def test_cancelled_booking_ticket_is_invalid(self):
        r = self.accepted()
        r.status = S.CANCELLED
        r.save()
        self.move_trip(timedelta(minutes=10))
        r.refresh_from_db()
        self.assertFalse(can_board(r)[0])

    def test_unknown_code(self):
        with self.assertRaises(ReservationError):
            board_passenger("ZZZZZZZZ", self.driver)

    def test_boarded_passenger_keeps_their_seats(self):
        r = self.accepted(seats=2)
        self.move_trip(timedelta(minutes=10))
        board_passenger(r.ticket_code, self.driver)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.remaining_seats, 1)


class ScanPages(Base):
    def test_scan_form_rejects_a_bad_code(self):
        self.client.force_login(self.driver)
        resp = self.client.post(reverse("reservations:scan"), {"code": "12"})
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "8 characters")
        resp = self.client.post(reverse("reservations:scan"), {"code": ""})
        self.assertContains(resp, "Enter the ticket code")

    def test_scan_form_redirects_to_the_check_page(self):
        r = self.accepted()
        self.client.force_login(self.driver)
        resp = self.client.post(reverse("reservations:scan"), {"code": r.ticket_code.lower()})
        self.assertRedirects(resp, reverse("reservations:scan_ticket", args=[r.ticket_code]))

    def test_scanning_never_changes_the_booking_by_itself(self):
        """GET (what the phone camera does) only shows the ticket: boarding needs a POST."""
        r = self.accepted()
        self.move_trip(timedelta(minutes=10))
        self.client.force_login(self.driver)
        resp = self.client.get(reverse("reservations:scan_ticket", args=[r.ticket_code]))
        self.assertContains(resp, "Valid ticket")
        self.assertContains(resp, "Confirm boarding")
        r.refresh_from_db()
        self.assertEqual(r.status, S.ACCEPTED)

    def test_full_scan_flow(self):
        r = self.accepted()
        self.move_trip(timedelta(minutes=10))
        self.client.force_login(self.driver)
        resp = self.client.post(reverse("reservations:scan_ticket", args=[r.ticket_code]), follow=True)
        self.assertContains(resp, "is on board")
        r.refresh_from_db()
        self.assertEqual(r.status, S.BOARDED)
        self.assertContains(self.client.get(reverse("reservations:scan_ticket", args=[r.ticket_code])),
                            "Already on board")

    def test_too_early_message_on_the_page(self):
        r = self.accepted()
        self.client.force_login(self.driver)
        resp = self.client.get(reverse("reservations:scan_ticket", args=[r.ticket_code]))
        self.assertContains(resp, "Boarding opens")
        self.assertNotContains(resp, "Confirm boarding")

    def test_other_driver_gets_sent_back(self):
        r = self.accepted()
        self.client.force_login(self.other_driver)
        resp = self.client.get(reverse("reservations:scan_ticket", args=[r.ticket_code]), follow=True)
        self.assertContains(resp, "No ticket with this code")

    def test_passengers_and_anonymous_cannot_use_the_scan_pages(self):
        r = self.accepted()
        url = reverse("reservations:scan_ticket", args=[r.ticket_code])
        self.assertEqual(self.client.get(url).status_code, 302)           # anonymous -> login
        self.client.force_login(self.sami)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.get(reverse("reservations:scan")).status_code, 403)

    def test_ticket_form_validation(self):
        self.assertTrue(TicketCodeForm({"code": "9f3a 1c7b"}).is_valid())
        self.assertFalse(TicketCodeForm({"code": "9F3A1C7"}).is_valid())
        self.assertFalse(TicketCodeForm({"code": "GGGGGGGG"}).is_valid())


# --------------------------------------------------------------------------- #
# 4.5 No-shows
# --------------------------------------------------------------------------- #
class NoShows(Base):
    def left_trip(self):
        """A trip that left 2 hours ago with an accepted booking."""
        t = self.make_trip(timedelta(days=2))
        r = self.accepted(trip=t)
        self.move_trip(-timedelta(hours=2), trip=t)
        r.refresh_from_db()
        return t, r

    def test_driver_marks_a_no_show(self):
        t, r = self.left_trip()
        r = mark_no_show(r.pk, self.driver)
        self.assertEqual(r.status, S.NO_SHOW)
        self.assertIsNotNone(r.no_show_at)
        self.assertEqual(no_show_count(self.sami), 1)

    def test_seats_go_back_to_the_trip(self):
        t, r = self.left_trip()
        t.refresh_from_db()
        before = t.remaining_seats
        mark_no_show(r.pk, self.driver)
        t.refresh_from_db()
        self.assertEqual(t.remaining_seats, before + r.seats)

    def test_not_before_departure(self):
        r = self.accepted()
        with self.assertRaisesMessage(ReservationError, "departure time has passed"):
            mark_no_show(r.pk, self.driver)

    def test_only_the_trip_driver(self):
        t, r = self.left_trip()
        with self.assertRaises(ReservationError):
            mark_no_show(r.pk, self.other_driver)
        with self.assertRaises(ReservationError):
            mark_no_show(r.pk, self.sami)

    def test_only_accepted_bookings(self):
        t, r = self.left_trip()
        Reservation.objects.filter(pk=r.pk).update(status=S.BOARDED)
        with self.assertRaises(ReservationError):
            mark_no_show(r.pk, self.driver)
        Reservation.objects.filter(pk=r.pk).update(status=S.PENDING)
        with self.assertRaises(ReservationError):
            mark_no_show(r.pk, self.driver)

    def test_cannot_mark_twice(self):
        t, r = self.left_trip()
        mark_no_show(r.pk, self.driver)
        with self.assertRaises(ReservationError):
            mark_no_show(r.pk, self.driver)
        self.assertEqual(no_show_count(self.sami), 1)

    def test_old_no_shows_are_forgotten(self):
        self.no_show_in_past(self.sami, days_ago=200)
        self.no_show_in_past(self.sami, days_ago=10)
        self.assertEqual(no_show_count(self.sami), 1)

    def test_two_no_shows_do_not_block(self):
        self.no_show_in_past(self.sami, 5)
        self.no_show_in_past(self.sami, 6)
        self.assertIsNone(booking_blocked_until(self.sami))
        self.assertEqual(book_seats(self.sami, self.trip.pk, 1).status, S.PENDING)

    def test_three_no_shows_block_new_bookings(self):
        for days in (3, 10, 20):
            self.no_show_in_past(self.sami, days)
        blocked_until = booking_blocked_until(self.sami)
        self.assertIsNotNone(blocked_until)
        # unblocked 90 days after the OLDEST of the 3 counted no-shows
        expected = timezone.now() - timedelta(days=20) + timedelta(days=90)
        self.assertLess(abs((blocked_until - expected).total_seconds()), 60)
        with self.assertRaisesMessage(ReservationError, "suspended"):
            book_seats(self.sami, self.trip.pk, 1)
        self.assertEqual(Reservation.objects.filter(status=S.PENDING).count(), 0)

    def test_block_ends_when_the_oldest_no_show_leaves_the_window(self):
        for days in (3, 10, 89):
            self.no_show_in_past(self.sami, days)
        self.assertIsNotNone(booking_blocked_until(self.sami))
        Reservation.objects.filter(status=S.NO_SHOW).update(no_show_at=timezone.now() - timedelta(days=95))
        self.assertIsNone(booking_blocked_until(self.sami))

    def test_other_passengers_are_not_affected(self):
        for days in (1, 2, 3):
            self.no_show_in_past(self.sami, days)
        self.assertEqual(book_seats(self.leila, self.trip.pk, 1).status, S.PENDING)

    def test_limit_constant(self):
        self.assertEqual(NO_SHOW_LIMIT, 3)

    def test_driver_page_flow(self):
        t, r = self.left_trip()
        self.client.force_login(self.driver)
        page = self.client.get(reverse("reservations:requests"))
        self.assertContains(page, "No-show")
        resp = self.client.post(reverse("reservations:no_show", args=[r.pk]), follow=True)
        self.assertContains(resp, "marked as a no-show")
        r.refresh_from_db()
        self.assertEqual(r.status, S.NO_SHOW)

    def test_no_show_needs_post_and_the_right_driver(self):
        t, r = self.left_trip()
        self.client.force_login(self.driver)
        self.assertEqual(self.client.get(reverse("reservations:no_show", args=[r.pk])).status_code, 405)
        self.client.force_login(self.other_driver)
        self.assertEqual(self.client.post(reverse("reservations:no_show", args=[r.pk])).status_code, 404)
        self.client.force_login(self.sami)
        self.assertEqual(self.client.post(reverse("reservations:no_show", args=[r.pk])).status_code, 403)

    def test_driver_sees_the_passenger_history(self):
        self.no_show_in_past(self.sami, 4)
        self.no_show_in_past(self.sami, 8)
        Reservation.objects.create(trip=self.trip, passenger=self.sami, seats=1, status=S.PENDING)
        self.client.force_login(self.driver)
        self.assertContains(self.client.get(reverse("reservations:requests")), "2 no-shows")

    def test_passenger_sees_warning_and_block(self):
        self.client.force_login(self.sami)
        self.no_show_in_past(self.sami, 3)
        self.no_show_in_past(self.sami, 4)
        self.assertContains(self.client.get(reverse("reservations:index")), "Warning")
        self.no_show_in_past(self.sami, 5)
        self.assertContains(self.client.get(reverse("reservations:index")), "Booking suspended")


# --------------------------------------------------------------------------- #
# 6.1 Admin filters, pagination, exports
# --------------------------------------------------------------------------- #
class AdminList(Base):
    def setUp(self):
        super().setUp()
        self.t_bizerte = self.make_trip(timedelta(days=5), dep="Bizerte", arr="Tunis")
        self.t_sfax = self.make_trip(timedelta(days=9), driver=self.other_driver, dep="Sfax", arr="Gabès")
        self.r1 = book_seats(self.sami, self.trip.pk, 2)            # Tunis -> Sousse, pending
        self.r2 = book_seats(self.leila, self.t_bizerte.pk, 1)
        self.r2 = accept_request(self.r2.pk, self.driver)            # accepted (now has a ticket code)
        self.r3 = book_seats(self.sami, self.t_sfax.pk, 1)
        self.client.force_login(self.admin)

    def ids(self, **params):
        rows, _ = filter_reservations(params)
        return set(rows.values_list("pk", flat=True))

    def test_filter_by_status(self):
        self.assertEqual(self.ids(status="ACCEPTED"), {self.r2.pk})
        self.assertEqual(self.ids(status="PENDING"), {self.r1.pk, self.r3.pk})

    def test_filter_by_route_and_driver(self):
        self.assertEqual(self.ids(route="gabès"), {self.r3.pk})
        self.assertEqual(self.ids(route="tunis"), {self.r1.pk, self.r2.pk})
        self.assertEqual(self.ids(driver="other"), {self.r3.pk})

    def test_filter_by_seats_and_dates(self):
        self.assertEqual(self.ids(seats="2"), {self.r1.pk})
        day = (timezone.localtime(timezone.now() + timedelta(days=5))).date()
        self.assertEqual(self.ids(date_from=day.isoformat(), date_to=day.isoformat()), {self.r2.pk})
        self.assertEqual(self.ids(date_from=day.isoformat()), {self.r2.pk, self.r3.pk})

    def test_search_words_all_have_to_match(self):
        self.assertEqual(self.ids(q="sami sousse"), {self.r1.pk})
        self.assertEqual(self.ids(q="sami bizerte"), set())
        self.assertEqual(self.ids(q=self.r2.ticket_code.lower()), {self.r2.pk})

    def test_bad_values_are_ignored_not_an_error(self):
        self.assertEqual(len(self.ids(status="NOPE", seats="abc", date_from="31/02/2026")), 3)
        resp = self.client.get(reverse("reservations:manage") + "?status=NOPE&seats=abc&date_from=zzz")
        self.assertEqual(resp.status_code, 200)

    def test_sorting(self):
        rows, _ = filter_reservations({"sort": "departure"})
        self.assertEqual([r.pk for r in rows], [self.r1.pk, self.r2.pk, self.r3.pk])
        rows, _ = filter_reservations({"sort": "-departure"})
        self.assertEqual([r.pk for r in rows], [self.r3.pk, self.r2.pk, self.r1.pk])

    def test_page_shows_chips_and_keeps_filters_in_export_links(self):
        resp = self.client.get(reverse("reservations:manage") + "?status=ACCEPTED&route=tunis")
        self.assertContains(resp, "Status:")
        self.assertContains(resp, "status=ACCEPTED")
        self.assertContains(resp, reverse("reservations:manage_export", args=["csv"]))
        self.assertNotContains(resp, "Sami Test")      # the pending one is filtered out

    def test_pagination(self):
        extra_trip = self.make_trip(timedelta(days=3), seats=8)
        for i in range(14):    # 3 + 14 = 17 reservations > 15 per page
            Reservation.objects.create(trip=extra_trip, passenger=make_user(f"q{i}@test.tn"), seats=1)
        resp = self.client.get(reverse("reservations:manage"))
        self.assertContains(resp, "Page 1 of")
        resp2 = self.client.get(reverse("reservations:manage") + "?page=2&status=PENDING")
        self.assertEqual(resp2.status_code, 200)
        self.assertContains(resp2, "status=PENDING")           # the filter survives the page change

    def test_page_is_for_admins_only(self):
        self.client.force_login(self.sami)
        self.assertEqual(self.client.get(reverse("reservations:manage")).status_code, 403)
        self.assertEqual(self.client.get(reverse("reservations:manage_export", args=["csv"])).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("reservations:manage_export", args=["csv"])).status_code, 302)


class Exports(Base):
    def setUp(self):
        super().setUp()
        self.r1 = book_seats(self.sami, self.trip.pk, 2)
        self.t2 = self.make_trip(timedelta(days=4), dep="Sfax", arr="Gabès")
        self.r2 = book_seats(self.leila, self.t2.pk, 1)
        self.r2 = accept_request(self.r2.pk, self.driver)
        self.client.force_login(self.admin)

    def get(self, fmt, query=""):
        return self.client.get(reverse("reservations:manage_export", args=[fmt]) + query)

    def csv_rows(self, query=""):
        resp = self.get("csv", query)
        text = resp.content.decode("utf-8-sig")
        return list(csv.reader(io.StringIO(text)))

    def test_csv(self):
        resp = self.get("csv")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/csv", resp["Content-Type"])
        self.assertIn("coride-reservations-", resp["Content-Disposition"])
        rows = self.csv_rows()
        self.assertEqual(rows[0][:3], ["ID", "Passenger", "Passenger e-mail"])
        self.assertEqual(len(rows), 3)                              # header + 2 reservations

    def test_csv_matches_the_filter_on_screen(self):
        rows = self.csv_rows("?status=ACCEPTED")
        self.assertEqual(len(rows), 2)
        self.assertIn("Leila Test", rows[1])
        self.assertEqual(len(self.csv_rows("?route=sfax")), 2)
        self.assertEqual(len(self.csv_rows("?route=nowhere")), 1)    # header only

    def test_csv_has_no_phone_or_private_data(self):
        header = self.csv_rows()[0]
        for forbidden in ("Phone", "phone", "ID card", "Selfie"):
            self.assertFalse(any(forbidden in h for h in header), forbidden)

    def test_excel_formula_injection_is_neutralised(self):
        self.sami.first_name = "=HYPERLINK(1)"
        self.sami.save()
        rows = self.csv_rows()
        self.assertTrue(any(cell.startswith("'=HYPERLINK") for row in rows for cell in row))

    def test_xlsx(self):
        from openpyxl import load_workbook
        resp = self.get("xlsx")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("spreadsheetml", resp["Content-Type"])
        sheet = load_workbook(io.BytesIO(resp.content)).active
        self.assertEqual(sheet.title, "Reservations")
        self.assertEqual(sheet.max_row, 3)
        self.assertEqual(sheet["A1"].value, "ID")

    def test_pdf(self):
        resp = self.get("pdf", "?status=ACCEPTED")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertTrue(resp.content.startswith(b"%PDF"))

    def test_pdf_with_no_rows_and_special_characters(self):
        self.sami.last_name = "<b>& Co"
        self.sami.save()
        self.assertTrue(self.get("pdf").content.startswith(b"%PDF"))
        self.assertTrue(self.get("pdf", "?route=nowhere").content.startswith(b"%PDF"))

    def test_unknown_format(self):
        self.assertEqual(self.get("docx").status_code, 404)

    def test_export_contains_boarding_and_no_show_dates(self):
        Trip.objects.filter(pk=self.t2.pk).update(departure_datetime=timezone.now() + timedelta(minutes=10))
        board_passenger(self.r2.ticket_code, self.driver)
        rows = self.csv_rows("?status=BOARDED")
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[1][rows[0].index("Boarded at")], "")
