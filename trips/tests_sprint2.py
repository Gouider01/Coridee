"""Module 3 - Sprint 2 tests.  Run:  uv run manage.py test trips

3.5  passenger search: date range, price range, sort, pagination
"""
from datetime import timedelta
from decimal import Decimal

from django.urls import reverse
from django.utils import timezone

from .forms import TripSearchForm
from .models import Stop
from .tests import Base, future, make_trip
from .views import TRIPS_PER_PAGE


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
