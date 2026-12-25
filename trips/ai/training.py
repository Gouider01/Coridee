"""Module 3 - Trips · Sprint 3 · story 3.7 · training of the price model  ·  Owner: Wasim Snoussi

CoRide is new and has few real trips, so the model starts from SIMULATED ones: real road
distances between our cities, and the cost of the car shared by the people in it. Finished trips of
the site are added and count more, so the model follows real prices as CoRide grows.
"""
import json
import math
import random
from datetime import datetime, timedelta

from django.utils import timezone

from ..models import Trip, TripStatus
from .price import FEATURES, MODELS, _road, features, road_km

FUEL_PRICE = 2.53          # TND for a litre of petrol, October 2026
LITRES_PER_100_KM = 7.0
WEAR_PER_KM = 0.14         # TND: tyres, oil, repairs, tolls (our assumption)
REAL_TRIP_WEIGHT = 5


def simulated_trip(rng):
    """(features, price) of one invented trip between two real cities."""
    index, table = _road()
    while True:
        i, j = rng.sample(range(len(index)), 2)
        km = table[max(i, j)][min(i, j)]
        if km >= 8 and rng.random() < 60 / (60 + km) + 0.15:        # short routes are more frequent
            break
    seats = rng.choices([1, 2, 3, 4], [1, 3, 5, 4])[0]
    stops = rng.choices([0, 1, 2, 3], [6, 3, 1, 1])[0]
    when = datetime(2026, 1, 1) + timedelta(days=rng.randrange(365), hours=min(23, max(0, round(rng.gauss(13, 5)))))
    x = features(km, when, seats, stops)
    _, night, weekend, _, _ = x
    car = km * (FUEL_PRICE * LITRES_PER_100_KM / 100 + WEAR_PER_KM)
    price = (1.5 + car / (1 + seats * 0.9)) * (1 + 0.10 * night) * (1 + 0.07 * weekend) * (1 - 0.01 * stops)
    return x, max(price * math.exp(rng.gauss(0, 0.14)), 1)


def real_trips():
    """(features, price) of the finished trips of the site whose cities are all known."""
    found = []
    for trip in Trip.objects.filter(status=TripStatus.COMPLETED).prefetch_related("stops"):
        km = road_km(trip.route_cities())
        if km:
            found.append((features(km, timezone.localtime(trip.departure_datetime), trip.seats, trip.stops.count()),
                          float(trip.price_per_seat)))
    return found


def train(count=6000, seed=7):
    """(model, report): four fifths of the simulated trips teach, the last fifth measures."""
    import numpy as np
    from sklearn.linear_model import Ridge

    rng = random.Random(seed)
    trips = [simulated_trip(rng) for _ in range(count)]
    cut = count * 4 // 5
    real = real_trips()
    learn = trips[:cut] + real
    weights = np.r_[np.ones(cut), np.full(len(real), float(REAL_TRIP_WEIGHT))]
    fitted = Ridge(alpha=1.0).fit([x for x, _ in learn], [math.log(p) for _, p in learn], sample_weight=weights)

    def errors(rows):
        guess = np.exp(fitted.predict([x for x, _ in rows]))
        truth = np.array([p for _, p in rows])
        return np.abs(guess - truth), np.abs(guess - truth) / guess

    dinars, share = errors(trips[cut:])
    known = {"start": round(float(fitted.intercept_), 4),
             "weights": {name: round(float(w), 4) for name, w in zip(FEATURES, fitted.coef_)},
             "spread": round(float(np.quantile(share, 0.6)), 3)}      # the range shown to the driver
    report = {"simulated trips": count, "real trips": len(real),
              "average error": f"{dinars.mean():.2f} TND ({share.mean():.1%})", "spread": known["spread"]}
    if real:
        report["average error on the real trips"] = f"{errors(real)[0].mean():.2f} TND"
    return known, report


def save(known):
    (MODELS / "price_model.json").write_text(json.dumps(known, indent=1), encoding="utf-8", newline="\n")
