"""Module 3 - Sprint 3 · story 3.7 (fair price suggested per seat).  python manage.py test trips"""
from datetime import datetime
from io import StringIO

from django.core.management import call_command
from django.test import SimpleTestCase
from django.urls import reverse

from .ai import price
from .models import Stop
from .tests import Base, future, local, make_trip, make_user, make_vehicle

WEDNESDAY_9H = datetime(2027, 1, 6, 9)


class ModelTests(SimpleTestCase):
    def test_road_distance(self):
        self.assertAlmostEqual(price.road_km(["Tunis", "Sousse"]), 150, delta=10)
        self.assertEqual(price.road_km(["Tunis", "Sousse"]), price.road_km(["sousse", "TUNIS"]))
        self.assertGreater(price.road_km(["Tunis", "Kairouan", "Sousse"]), price.road_km(["Tunis", "Sousse"]))
        self.assertIsNone(price.road_km(["Tunis", "Paris"]))
        self.assertIsNone(price.road_km(["Tunis"]))

    def test_the_price_follows_the_trip(self):
        usual = price.model_price(150, WEDNESDAY_9H, 3)
        self.assertGreater(price.model_price(300, WEDNESDAY_9H, 3), usual * 1.6)
        self.assertGreater(price.model_price(150, WEDNESDAY_9H.replace(hour=23), 3), usual)
        self.assertGreater(price.model_price(150, datetime(2027, 1, 9, 9), 3), usual)     # Saturday
        self.assertLess(price.model_price(150, WEDNESDAY_9H, 4), usual)                   # cost shared by more
        self.assertTrue(10 <= usual <= 18, usual)


class SuggestionTests(Base):
    def suggest(self, **over):
        return price.suggest(**{"cities": ["Tunis", "Sousse"], "when": WEDNESDAY_9H, "seats": 3,
                                "driver": self.driver, **over})

    def test_price_range_and_reasons(self):
        advice = self.suggest()
        self.assertLess(advice["low"], advice["price"])
        self.assertLess(advice["price"], advice["high"])
        self.assertEqual(advice["price"] * 2 % 1, 0)                       # half dinars
        self.assertIn("by road", advice["reasons"][0])

    def test_other_trips_on_the_route_pull_the_price(self):
        alone = self.suggest()["price"]
        for i in range(8):
            driver = make_user(f"d{i}@test.tn", "DRIVER")
            make_trip(driver, make_vehicle(driver, plate=f"{i + 1} TU 1"), departure_datetime=future(3 + i), price_per_seat="10")
        advice = self.suggest()
        self.assertTrue(10 <= advice["price"] < alone)
        self.assertIn("8 other trips on this route: about 10 TND per seat.", advice["reasons"])

    def test_what_does_not_count(self):
        alone = self.suggest()["price"]
        make_trip(self.driver, self.vehicle, price_per_seat="40")                                  # the driver's own
        make_trip(self.other_driver, self.other_vehicle, price_per_seat="40", status="CANCELLED")
        make_trip(self.other_driver, self.other_vehicle, price_per_seat="40", arrival_city="Sfax")
        self.assertEqual(self.suggest()["price"], alone)
        make_trip(self.other_driver, self.other_vehicle, price_per_seat="500")                     # an absurd price
        self.assertLess(self.suggest()["price"], alone * 1.2)

    def test_no_suggestion(self):
        self.assertIsNone(self.suggest(cities=["Tunis", "Atlantis"]))
        self.assertIsNone(self.suggest(cities=["Tunis", "Tunis"]))
        self.assertIsNone(self.suggest(cities=["", ""]))

    def test_page(self):
        url = reverse("trips:suggest_price")
        self.login(self.sami)
        self.assertEqual(self.client.get(url).status_code, 302)            # drivers only
        self.login(self.driver)
        self.assertContains(self.client.get(reverse("trips:create")), url)
        answer = self.client.get(url, {"from": "tunis", "to": "Sfax", "stop": ["Sousse"], "seats": "3",
                                       "when": local(future(3))}).json()
        self.assertGreater(answer["price"], 15)
        self.assertIsNone(self.client.get(url).json()["price"])
        for bad in ({"when": "2027-02-31T10:00"}, {"when": "soon"}, {"seats": "many"}, {"seats": "²"}):
            answer = self.client.get(url, {"from": "Tunis", "to": "Sfax", **bad})
            self.assertGreater(answer.json()["price"], 0, bad)

    def test_training(self):
        trip = make_trip(self.driver, self.vehicle, status="COMPLETED")
        Stop.objects.create(trip=trip, city="Hammamet", order=1)
        out = StringIO()
        call_command("train_price_model", "--dry-run", stdout=out)
        self.assertIn("real trips: 1", out.getvalue())
        self.assertIn("not changed", out.getvalue())
