"""Module 3 - Sprint 2 tests.  Run:  uv run manage.py test trips

3.5  passenger search: date range, price range, sort, pagination
3.6  route map: city positions, map data, map on the trip page and on the form
6.1  admin trips list (filters, sort, pagination) and CSV / Excel / PDF exports
"""
import csv
from datetime import timedelta
from decimal import Decimal
from io import BytesIO, StringIO

from django.core.management import CommandError, call_command
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import exports
from .cities import CITY_COORDS, TUNISIAN_CITIES, city_lookup, city_point, known_city
from .forms import TripSearchForm
from .maps import OSRM_URL, distance_km, route_map
from .models import Stop, Trip, TripStatus
from .queries import filter_trips, trip_stats
from .tests import Base, future, make_trip, make_user, make_vehicle
from .views import ADMIN_TRIPS_PER_PAGE, TRIPS_PER_PAGE


def day(trip, plus=0):
    return (timezone.localtime(trip.departure_datetime).date() + timedelta(days=plus)).isoformat()


class SearchFilterTests(Base):
    """Story 3.5 · filter by date, route and price."""

    def setUp(self):
        super().setUp()
        self.cheap = make_trip(self.driver, self.vehicle, departure_city="Tunis", arrival_city="Sousse",
                               departure_datetime=future(2, 1), price_per_seat="8.00")
        Stop.objects.create(trip=self.cheap, city="Hammamet", order=1)
        self.middle = make_trip(self.driver, self.vehicle, departure_city="Tunis", arrival_city="Sfax",
                                departure_datetime=future(4, 2), price_per_seat="20.00", seats=4)
        self.dear = make_trip(self.other_driver, self.other_vehicle, departure_city="Sousse",
                              arrival_city="Tunis", departure_datetime=future(9), price_per_seat="35.50")
        self.login(self.sami)

    def get(self, **params):
        response = self.client.get(reverse("trips:index"), params)
        self.assertEqual(response.status_code, 200)
        return response

    def found(self, **params):
        return list(self.get(**params).context["trips"])

    # ----- price ----------------------------------------------------------
    def test_min_and_max_price(self):
        self.assertEqual(set(self.found(min_price="10")), {self.middle, self.dear})
        self.assertEqual(set(self.found(max_price="20")), {self.cheap, self.middle})
        self.assertEqual(self.found(min_price="10", max_price="30"), [self.middle])
        self.assertEqual(self.found(min_price="8", max_price="8"), [self.cheap])   # bounds included

    def test_price_combined_with_route(self):
        self.assertEqual(self.found(from_city="Tunis", max_price="10"), [self.cheap])
        self.assertEqual(self.found(from_city="Tunis", to_city="Hammamet", min_price="10"), [])

    def test_price_validation(self):
        self.assertContains(self.get(min_price="-1"), "The price cannot be negative.")
        self.assertContains(self.get(max_price="501"), "At most 500 TND.")
        self.assertContains(self.get(max_price="abc"), "Enter a valid price.")
        response = self.get(min_price="30", max_price="10")
        self.assertContains(response, "The max price must be at least the min price.")
        self.assertEqual(list(response.context["trips"]), [])

    # ----- dates ----------------------------------------------------------
    def test_single_day_still_works(self):
        self.assertEqual(self.found(date=day(self.middle)), [self.middle])

    def test_date_range(self):
        self.assertEqual(self.found(date=day(self.cheap), date_to=day(self.middle)), [self.cheap, self.middle])
        self.assertEqual(self.found(date=day(self.middle), date_to=day(self.dear)), [self.middle, self.dear])
        self.assertEqual(self.found(date=day(self.cheap, 1), date_to=day(self.middle, -1)), [])

    def test_until_alone_means_from_today(self):
        self.assertEqual(self.found(date_to=day(self.middle)), [self.cheap, self.middle])

    def test_date_validation(self):
        today = timezone.localdate()
        response = self.get(date=(today + timedelta(days=5)).isoformat(),
                            date_to=(today + timedelta(days=2)).isoformat())
        self.assertContains(response, "The end date must be on or after the start date.")
        self.assertContains(self.get(date_to="2020-01-01"), "Choose today or a later date.")
        self.assertContains(self.get(date_to=(today + timedelta(days=400)).isoformat()),
                            "at most 180 days ahead")
        self.assertContains(self.get(date_to="31/31/2026"), "Enter a valid date.")

    # ----- sort -----------------------------------------------------------
    def test_default_sort_is_earliest_departure(self):
        self.assertEqual(self.found(), [self.cheap, self.middle, self.dear])

    def test_sort_by_price_and_seats(self):
        self.assertEqual(self.found(sort="price"), [self.cheap, self.middle, self.dear])
        self.assertEqual(self.found(sort="-price"), [self.dear, self.middle, self.cheap])
        self.assertEqual(self.found(sort="seats")[0], self.middle)   # 4 seats left, the others 3

    def test_unknown_sort_is_refused(self):
        self.assertContains(self.get(sort="driver"), "Choose a sort order from the list.")

    # ----- page -----------------------------------------------------------
    def test_filters_shown_as_chips(self):
        response = self.get(from_city="tunis", max_price="25")
        self.assertContains(response, "Active filters")
        self.assertContains(response, "Max price (TND): <b>25")
        self.assertContains(response, "From: <b>Tunis")
        self.assertNotContains(self.get(), "Active filters")

    def test_form_cleans_values(self):
        form = TripSearchForm({"from_city": "  sidi bou  said", "min_price": "12.5", "sort": "price"})
        self.assertTrue(form.is_valid())
        self.assertEqual(form.cleaned_data["from_city"], "Sidi Bou Said")
        self.assertEqual(form.cleaned_data["min_price"], Decimal("12.5"))


class SearchPaginationTests(Base):
    """Story 3.5 · pagination of the results, the filters stay on every page."""

    def setUp(self):
        super().setUp()
        self.total = TRIPS_PER_PAGE * 2 + 3
        self.trips = [
            make_trip(self.driver, self.vehicle, departure_datetime=future(2, hours=i),
                      price_per_seat=str(10 + i))
            for i in range(self.total)
        ]
        self.login(self.sami)

    def get(self, **params):
        return self.client.get(reverse("trips:index"), params)

    def test_first_page(self):
        response = self.get()
        page = response.context["page"]
        self.assertEqual(page.paginator.count, self.total)
        self.assertEqual(page.paginator.num_pages, 3)
        self.assertEqual(list(response.context["trips"]), self.trips[:TRIPS_PER_PAGE])
        self.assertContains(response, f"Showing 1–{TRIPS_PER_PAGE} of {self.total} trips")
        self.assertContains(response, 'rel="next"')

    def test_last_page_and_bad_page_numbers(self):
        last = list(self.get(page=3).context["trips"])
        self.assertEqual(last, self.trips[TRIPS_PER_PAGE * 2:])
        self.assertEqual(list(self.get(page=99).context["trips"]), last)   # past the end: last page
        self.assertEqual(list(self.get(page="abc").context["trips"]), self.trips[:TRIPS_PER_PAGE])

    def test_filters_kept_in_page_links(self):
        response = self.get(min_price="12", sort="-price")
        self.assertEqual(response.context["page"].paginator.count, self.total - 2)
        self.assertContains(response, "?min_price=12&amp;sort=-price&amp;page=2")
        second = self.get(min_price="12", sort="-price", page=2)
        self.assertNotIn("page=", second.context["querystring"])
        prices = [t.price_per_seat for t in second.context["trips"]]
        self.assertEqual(prices, sorted(prices, reverse=True))

    def test_no_pager_for_one_page(self):
        response = self.get(max_price="12")
        self.assertNotContains(response, 'class="pager"')
        self.assertContains(response, "3 trips match your search")


class CityPositionTests(SimpleTestCase):
    """Story 3.6 · every suggested city can be placed on the map."""

    def test_every_suggested_city_has_a_position_in_tunisia(self):
        self.assertEqual(TUNISIAN_CITIES, list(CITY_COORDS))
        for city, (lat, lng) in CITY_COORDS.items():
            with self.subTest(city=city):
                self.assertTrue(30.2 <= lat <= 37.6 and 7.5 <= lng <= 11.6)

    def test_lookup_ignores_case_accents_and_dashes(self):
        self.assertEqual(known_city("kebili"), "Kébili")
        self.assertEqual(known_city("  GABES "), "Gabès")
        self.assertEqual(known_city("hammam-sousse"), "Hammam Sousse")
        self.assertEqual(known_city("sidi  bou said"), "Sidi Bou Said")

    def test_aliases(self):
        self.assertEqual(known_city("El Kef"), "Le Kef")
        self.assertEqual(known_city("Houmt Souk"), "Djerba")
        self.assertEqual(known_city("M'saken"), "Msaken")

    def test_unknown_city(self):
        self.assertIsNone(city_point("Paris"))
        self.assertIsNone(city_point(""))
        self.assertEqual(city_point("Tunis"), CITY_COORDS["Tunis"])

    def test_lookup_table_for_the_form(self):
        table = city_lookup()
        self.assertEqual(table["gabes"], {"name": "Gabès", "lat": 33.8815, "lng": 10.0982})
        self.assertEqual(table["el kef"]["name"], "Le Kef")


class RouteMapDataTests(SimpleTestCase):
    """Story 3.6 · what the page receives to draw the map."""

    def test_points_in_route_order_with_their_kind(self):
        data = route_map(["Tunis", "Hammamet", "Sousse"])
        self.assertTrue(data["show"])
        self.assertEqual([(p["name"], p["kind"]) for p in data["points"]],
                         [("Tunis", "start"), ("Hammamet", "stop"), ("Sousse", "end")])
        self.assertEqual(data["missing"], [])

    def test_city_typed_by_hand_is_left_off(self):
        data = route_map(["Tunis", "Bir Bou Regba", "Sousse"])
        self.assertEqual([p["name"] for p in data["points"]], ["Tunis", "Sousse"])
        self.assertEqual(data["missing"], ["Bir Bou Regba"])
        self.assertTrue(data["show"])

    def test_no_map_with_less_than_two_cities(self):
        data = route_map(["Tunis", "Nowhere Town"])
        self.assertFalse(data["show"])
        self.assertEqual(data["missing"], ["Nowhere Town"])

    def test_straight_line_distance(self):
        self.assertAlmostEqual(distance_km(CITY_COORDS["Tunis"], CITY_COORDS["Sousse"]), 117, delta=5)
        self.assertEqual(distance_km(CITY_COORDS["Tunis"], CITY_COORDS["Tunis"]), 0)
        via = route_map(["Tunis", "Hammamet", "Sousse"])["km"]
        direct = route_map(["Tunis", "Sousse"])["km"]
        self.assertGreater(via, direct)   # the stop makes the way longer

    def test_routing_server_can_be_changed_or_turned_off(self):
        self.assertEqual(route_map(["Tunis", "Sousse"])["routing"], OSRM_URL)
        with override_settings(TRIPS_ROUTING_URL=""):
            self.assertEqual(route_map(["Tunis", "Sousse"])["routing"], "")


class RouteMapPageTests(Base):
    """Story 3.6 · the map on the trip page and the live map on the form."""

    def setUp(self):
        super().setUp()
        self.trip = make_trip(self.driver, self.vehicle, departure_city="Tunis", arrival_city="Sousse")
        Stop.objects.create(trip=self.trip, city="Hammamet", order=1)

    def test_trip_page_shows_the_map(self):
        self.login(self.sami)
        response = self.client.get(reverse("trips:detail", args=[self.trip.pk]))
        self.assertContains(response, 'id="trip-map"')
        self.assertContains(response, 'id="trip-map-data"')
        self.assertContains(response, "leaflet@1.9.4/dist/leaflet.js")
        self.assertContains(response, 'integrity="sha256-')
        self.assertContains(response, "trips/map.js")
        self.assertContains(response, "km as the crow flies")
        self.assertEqual([p["name"] for p in response.context["route_map"]["points"]],
                         ["Tunis", "Hammamet", "Sousse"])

    def test_no_map_when_the_cities_are_unknown(self):
        trip = make_trip(self.driver, self.vehicle, departure_city="Bir Bou Regba",
                         arrival_city="Ain Zaghouan", departure_datetime=future(5))
        self.login(self.sami)
        response = self.client.get(reverse("trips:detail", args=[trip.pk]))
        self.assertNotContains(response, 'id="trip-map"')
        self.assertNotContains(response, "leaflet.js")
        self.assertContains(response, "Not on the map: Bir Bou Regba, Ain Zaghouan")

    def test_owner_and_admin_see_the_map_too(self):
        for user in (self.driver, self.admin):
            self.login(user)
            self.assertContains(self.client.get(reverse("trips:detail", args=[self.trip.pk])), 'id="trip-map"')

    def test_form_has_the_live_map(self):
        self.login(self.driver)
        for url in (reverse("trips:create"), reverse("trips:edit", args=[self.trip.pk])):
            response = self.client.get(url)
            self.assertContains(response, 'id="trip-map-preview"')
            self.assertContains(response, 'id="trip-city-lookup"')
            self.assertContains(response, "trips/map_preview.js")
            self.assertContains(response, f'data-routing="{OSRM_URL}"')


class AdminListBase(Base):
    def setUp(self):
        super().setUp()
        self.tunis = make_trip(self.driver, self.vehicle, departure_city="Tunis", arrival_city="Sousse",
                               departure_datetime=future(2), price_per_seat="10.00", seats=4)
        Stop.objects.create(trip=self.tunis, city="Hammamet", order=1)
        self.tunis.remaining_seats = 1           # 3 seats booked
        self.tunis.save()
        self.sfax = make_trip(self.other_driver, self.other_vehicle, departure_city="Sfax",
                              arrival_city="Gabès", departure_datetime=future(5), price_per_seat="25.00")
        self.cancelled = make_trip(self.driver, self.vehicle, departure_city="Bizerte", arrival_city="Tunis",
                                   departure_datetime=future(8), price_per_seat="40.00",
                                   status=TripStatus.CANCELLED)
        self.login(self.admin)

    def listed(self, **params):
        response = self.client.get(reverse("trips:manage"), params)
        self.assertEqual(response.status_code, 200)
        return response, list(response.context["trips"])


class AdminListTests(AdminListBase):
    """Story 6.1 · the administrators' list: search, filters, sort, pagination."""

    def test_default_order_latest_departure_first(self):
        self.assertEqual(self.listed()[1], [self.cancelled, self.sfax, self.tunis])

    def test_search_several_words(self):
        self.assertEqual(self.listed(q="tunis driver")[1], [self.cancelled, self.tunis])
        self.assertEqual(self.listed(q="hammamet")[1], [self.tunis])                 # a stop
        self.assertEqual(self.listed(q="7890")[1], [self.sfax])                       # the plate
        self.assertEqual(self.listed(q="other@test.tn")[1], [self.sfax])             # the e-mail
        self.assertEqual(self.listed(q="tunis gabès")[1], [])

    def test_filters(self):
        self.assertEqual(self.listed(status="CANCELLED")[1], [self.cancelled])
        self.assertEqual(self.listed(route="tunis")[1], [self.cancelled, self.tunis])
        self.assertEqual(self.listed(route="hammamet")[1], [self.tunis])
        self.assertEqual(self.listed(driver="Other")[1], [self.sfax])
        self.assertEqual(self.listed(min_price="20", max_price="30")[1], [self.sfax])
        start = timezone.localtime(self.sfax.departure_datetime).date()
        self.assertEqual(self.listed(date_from=start.isoformat(), date_to=start.isoformat())[1], [self.sfax])
        self.assertEqual(self.listed(date_from=start.isoformat())[1], [self.cancelled, self.sfax])

    def test_sorts(self):
        self.assertEqual(self.listed(sort="departure")[1], [self.tunis, self.sfax, self.cancelled])
        self.assertEqual(self.listed(sort="price")[1], [self.tunis, self.sfax, self.cancelled])
        self.assertEqual(self.listed(sort="-price")[1], [self.cancelled, self.sfax, self.tunis])
        self.assertEqual(self.listed(sort="booked")[1][0], self.tunis)

    def test_bad_values_are_ignored_and_explained(self):
        response, trips = self.listed(min_price="30", max_price="5", status="NOPE", date_from="31/31/2026")
        self.assertEqual(set(trips), {self.cancelled})                              # min price 30 kept
        self.assertContains(response, "The max price must be at least the min price.")
        self.assertContains(response, "This filter was not applied.")
        self.assertContains(response, "Enter a valid start date.")

    def test_chips_and_counts(self):
        response, _ = self.listed(route="tunis", status="OPEN")
        self.assertContains(response, "Status: <b>Open")
        self.assertContains(response, "City: <b>tunis")
        self.assertContains(response, "Showing 1–1 of 1 trip (of 3)")

    def test_pagination_keeps_the_filters(self):
        for i in range(ADMIN_TRIPS_PER_PAGE + 2):
            make_trip(self.driver, self.vehicle, departure_datetime=future(10, hours=i), price_per_seat="15")
        response, trips = self.listed(max_price="15")
        self.assertEqual(len(trips), ADMIN_TRIPS_PER_PAGE)
        self.assertEqual(response.context["page"].paginator.count, ADMIN_TRIPS_PER_PAGE + 3)
        self.assertContains(response, "?max_price=15&amp;page=2")
        self.assertEqual(len(self.listed(max_price="15", page=2)[1]), 3)

    def test_export_links_carry_the_filters(self):
        response, _ = self.listed(route="sfax")
        for fmt in ("csv", "xlsx", "pdf"):
            self.assertContains(response, reverse("trips:manage_export", args=[fmt]) + "?route=sfax")

    def test_admin_only(self):
        for user in (self.sami, self.driver):
            self.login(user)
            self.assertEqual(self.client.get(reverse("trips:manage")).status_code, 403)


class ExportTests(AdminListBase):
    """Story 6.1 · CSV, Excel and PDF hold the same trips as the filtered screen."""

    def export(self, fmt, **params):
        response = self.client.get(reverse("trips:manage_export", args=[fmt]), params)
        self.assertEqual(response.status_code, 200)
        self.assertIn(f".{fmt}", response["Content-Disposition"])
        return response

    def test_csv_matches_the_filters(self):
        response = self.export("csv", route="tunis", sort="price")
        text = response.content.decode("utf-8")
        self.assertTrue(text.startswith("\ufeff"))                                  # Excel reads the accents
        rows = list(csv.reader(StringIO(text.lstrip("\ufeff"))))
        self.assertEqual(rows[0][:4], ["#", "From", "To", "Stops"])
        self.assertEqual([r[0] for r in rows[1:]], [str(self.tunis.pk), str(self.cancelled.pk)])
        first = dict(zip(rows[0], rows[1]))
        self.assertEqual(first["Stops"], "Hammamet")
        self.assertEqual(first["Seats booked"], "3")
        self.assertEqual(first["Plate"], "123 TU 4567")
        self.assertEqual(first["Driver e-mail"], "driver@test.tn")

    def test_excel_keeps_numbers(self):
        from openpyxl import load_workbook
        sheet = load_workbook(BytesIO(self.export("xlsx").content)).active
        self.assertEqual(sheet.title, "Trips")
        self.assertEqual(sheet.max_row, 4)                                            # header + 3 trips
        headers = [c.value for c in sheet[1]]
        price = sheet.cell(row=2, column=headers.index("Price per seat (TND)") + 1).value
        self.assertEqual(price, 40)                                                   # latest departure first
        self.assertIsInstance(sheet.cell(row=2, column=headers.index("Seats offered") + 1).value, int)

    def test_pdf_report(self):
        response = self.export("pdf", status="OPEN")
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF"))

    def test_formula_injection_is_neutralised(self):
        self.assertEqual(exports._safe("=HYPERLINK(1)"), "'=HYPERLINK(1)")
        self.assertEqual(exports._safe("@cmd"), "'@cmd")
        self.assertEqual(exports._safe("Tunis"), "Tunis")
        self.assertEqual(exports._safe(Decimal("12.50")), Decimal("12.50"))

    def test_unknown_format_and_access(self):
        self.assertEqual(self.client.get(reverse("trips:manage_export", args=["doc"])).status_code, 404)
        self.login(self.sami)
        self.assertEqual(self.client.get(reverse("trips:manage_export", args=["csv"])).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("trips:manage_export", args=["csv"])).status_code, 302)

    def test_stats_for_the_report(self):
        stats = trip_stats(filter_trips({})[0])
        self.assertEqual((stats["total"], stats["open"], stats["cancelled"]), (3, 2, 1))
        self.assertEqual(stats["seats"], 7)              # the cancelled trip is not counted
        self.assertEqual(stats["booked"], 3)
        self.assertEqual(stats["fill_rate"], 43)
        self.assertEqual(stats["average_price"], Decimal("25"))
        empty = trip_stats(Trip.objects.none())
        self.assertEqual((empty["total"], empty["fill_rate"], empty["average_price"]), (0, None, None))

    def test_stats_not_doubled_by_stop_joins(self):
        Stop.objects.create(trip=self.sfax, city="Tunis Nord", order=1)
        Stop.objects.create(trip=self.sfax, city="Tunis Sud", order=2)
        trips, _ = filter_trips({"q": "tunis"})
        self.assertEqual(trips.count(), 3)
        self.assertEqual(trip_stats(trips)["total"], 3)


class SeedSprint2Tests(TestCase):
    """The demo data used at the Sprint 2 validation."""

    def test_needs_the_demo_drivers(self):
        with self.assertRaisesMessage(CommandError, "seed_all --reset"):
            call_command("seed_trips_sprint2", stdout=StringIO())

    def test_creates_bookable_trips_once(self):
        for i, name in enumerate(("leila", "youssef", "amine", "rania")):
            make_vehicle(make_user(f"{name}@coride.tn", "DRIVER"), plate=f"{100 + i} TU 1000")
        call_command("seed_trips_sprint2", stdout=StringIO())
        count = Trip.objects.count()
        self.assertGreater(Trip.objects.bookable().count(), TRIPS_PER_PAGE)   # 2 pages in the search
        self.assertTrue(Stop.objects.filter(city="Bouficha").exists())       # the "not on the map" case
        call_command("seed_trips_sprint2", stdout=StringIO())
        self.assertEqual(Trip.objects.count(), count)
