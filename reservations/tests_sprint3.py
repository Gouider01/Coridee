"""Module 4 - Sprint 3 · story 4.6 (trips recommended from my habits).  python manage.py test reservations"""
from datetime import datetime, timedelta
from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase
from django.urls import reverse
from django.utils import timezone

from communication.identity import participant_for_user
from communication.models import Review
from communication.services import open_conversation
from trips.models import Stop, Trip

from .ai.recommend import FEATURES, Past, Ride, features, recommend, score
from .models import Reservation, ReservationStatus
from .tests import BaseCase, make_user

MONDAY_8H = datetime(2027, 1, 4, 8)


class ScoreTests(SimpleTestCase):
    past = [Past("Tunis", "Sousse", MONDAY_8H, 12.0, 1, 1.0)] * 3

    def ride(self, **over):
        return Ride(**{"cities": ("Tunis", "Sousse"), "when": MONDAY_8H + timedelta(days=7), "price": 12.0,
                       "driver": 9, "rating": 3.5, **over})

    def value(self, **over):
        return score(features(self.past, self.ride(**over)))

    def test_each_habit_counts(self):
        best = self.value()
        self.assertGreater(best, self.value(cities=("Tunis", "Tozeur")))
        self.assertGreater(best, self.value(when=MONDAY_8H.replace(hour=20)))
        self.assertGreater(best, self.value(price=25.0))
        self.assertGreater(self.value(driver=1), best)
        self.assertGreater(self.value(rating=5), best)

    def test_neighbour_cities_stops_and_way_back(self):
        def row(*cities):
            return dict(zip(FEATURES, features(self.past, self.ride(cities=cities))))
        self.assertTrue(0 < row("Ariana", "Sousse")["route"] < 1)
        self.assertEqual(row("Bizerte", "Tunis", "Sousse", "Sfax")["route"], 1)
        self.assertEqual(row("Sousse", "Tunis")["return"], 1)
        self.assertEqual(row("Sousse", "Tunis")["route"], 0)

    def test_no_bookings(self):
        self.assertEqual(features([], self.ride()), [0.0] * len(FEATURES))


class RecommendTests(BaseCase):
    def booking(self, trip, user=None, status=ReservationStatus.COMPLETED):
        return Reservation.objects.create(trip=trip, passenger=user or self.sami, seats=1, status=status)

    def trip_at(self, days, dep="Tunis", arr="Sousse", **kw):
        return Trip.objects.create(**{"driver": self.driver, "departure_city": dep, "arrival_city": arr, "seats": 3,
                                      "price_per_seat": "12.50",
                                      "departure_datetime": timezone.now() + timedelta(days=days), **kw})

    def habit(self):
        for days in (-7, -14, -21):
            self.booking(self.trip_at(days, status="COMPLETED"))

    def found(self, user=None):
        return recommend(user or self.sami)["trips"]

    def test_usual_route_first_with_reasons(self):
        self.habit()
        self.trip_at(1, "Sfax", "Gafsa")
        result = recommend(self.sami)
        self.assertTrue(result["personal"])
        self.assertEqual(result["trips"], [self.trip])              # Tunis → Sousse, from BaseCase
        self.assertIn("You booked this route 3 times", self.trip_reasons(result))
        self.assertIn("You already travelled with Driver", self.trip_reasons(result))

    @staticmethod
    def trip_reasons(result):
        return result["trips"][0].reasons

    def test_trips_that_cannot_be_booked_are_left_out(self):
        self.habit()
        self.booking(self.trip, status=ReservationStatus.PENDING)   # already booked
        self.trip_at(3, status="CANCELLED")
        self.trip_at(3, driver=make_user("gone@test.tn", "DRIVER", is_active=False))
        full = self.trip_at(3)
        Trip.objects.filter(pk=full.pk).update(remaining_seats=0, status="FULL")
        self.assertEqual(self.found(), [])

    def test_a_refused_trip_does_not_come_back(self):
        self.habit()
        self.booking(self.trip, status=ReservationStatus.REFUSED)
        self.assertEqual(self.found(), [])

    def test_a_driver_rated_badly_is_not_recommended(self):
        self.habit()
        conversation = open_conversation(reservation_reference="R1", trip_reference="1", passenger=self.sami,
                                         driver=self.driver, departure_at=timezone.now())
        Review.objects.create(conversation=conversation, trip_reference="1", reviewer=self.sami, target=self.driver,
                              reviewer_participant=participant_for_user(self.sami),
                              target_participant=participant_for_user(self.driver), rating=1)
        self.assertEqual(self.found(), [])

    def test_new_passenger_gets_popular_routes(self):
        self.assertEqual(self.found(self.leila), [])                # nobody booked anything yet
        self.habit()
        result = recommend(self.leila)
        self.assertFalse(result["personal"])
        self.assertEqual(result["trips"][0].reasons, ["Booked 3 times in the last 90 days"])

    def test_not_for_administrators_nor_suspended_passengers(self):
        self.habit()
        self.assertEqual(self.found(self.admin), [])
        Reservation.objects.filter(passenger=self.sami).update(status=ReservationStatus.NO_SHOW, no_show_at=timezone.now())
        self.assertEqual(self.found(), [])

    def test_at_most_three(self):
        self.habit()
        for days in range(3, 9):
            self.trip_at(days)
        self.assertEqual(len(self.found()), 3)

    def test_the_number_of_queries_does_not_grow(self):
        self.habit()
        with self.assertNumQueries(5):
            self.found()
        for days in range(3, 9):
            Stop.objects.create(trip=self.trip_at(days), city="Hammamet", order=1)
        with self.assertNumQueries(5):
            self.found()

    def test_pages(self):
        self.habit()
        self.client.force_login(self.sami)
        for name in ("index", "available"):
            page = self.client.get(reverse(f"reservations:{name}"))
            self.assertContains(page, "Recommended for you")
            self.assertContains(page, reverse("reservations:book", args=[self.trip.pk]))
        self.assertNotContains(self.client.get(reverse("reservations:available"), {"q": "Sfax"}), "Recommended for you")
        self.client.force_login(self.leila)
        self.assertContains(self.client.get(reverse("reservations:index")), "Popular trips")

    def test_training(self):
        out = StringIO()
        call_command("train_recommender", "--dry-run", stdout=out)
        self.assertIn("not changed", out.getvalue())
