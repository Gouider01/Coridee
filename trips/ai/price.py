"""Module 3 - Trips · Sprint 3 · story 3.7  ·  Owner: Wasim Snoussi

Suggests a fair price per seat while a driver publishes a trip, and says why.

  1. A regression (weights in models/price_model.json, made by `train_price_model`) gives the
     usual price from the road distance, the seats offered, the stops and the time of departure.
  2. When other drivers already offer the same route on CoRide, the suggestion moves towards the
     price they ask: the more trips there are, the more they count.

It is only advice: the driver stays free to ask another price. No suggestion is better than a
wrong one, so a city that is not in our list gives none.
"""
import json
import math
from datetime import timedelta
from functools import lru_cache
from pathlib import Path
from statistics import median

from django.utils import timezone

from ..cities import city_point, known_city
from ..maps import distance_km
from ..models import MAX_PRICE, Trip, TripStatus

MODELS = Path(__file__).resolve().parent / "models"
FEATURES = ["distance", "night", "weekend", "seats", "stops"]
ROAD_PER_STRAIGHT_KM = 1.27     # only for a city missing from the road table
SAME_ROUTE_DAYS = 120           # older prices do not count any more
HALF_TRUST = 4                  # with 4 trips on the route, they count as much as the model


@lru_cache(maxsize=1)
def model():
    return json.loads((MODELS / "price_model.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _road():
    table = json.loads((MODELS / "road_km.json").read_text(encoding="utf-8"))
    return {name: i for i, name in enumerate(table["cities"])}, table["km"]


def road_km(cities):
    """Length by road of the route through `cities`, or None when one of them is unknown."""
    names = [known_city(c) for c in cities]
    if len(names) < 2 or None in names:
        return None
    index, table = _road()
    total = 0
    for a, b in zip(names, names[1:]):
        if a in index and b in index:
            i, j = sorted((index[a], index[b]), reverse=True)
            total += table[i][j] if i != j else 0
        else:
            total += distance_km(city_point(a), city_point(b)) * ROAD_PER_STRAIGHT_KM
    return round(total)


def features(km, when, seats, stops):
    """The numbers the regression works on. `when` is a local date and time, or None."""
    night = weekend = 0
    if when is not None:
        night = int(when.hour >= 21 or when.hour < 5)
        weekend = int(when.weekday() in (5, 6) or (when.weekday() == 4 and when.hour >= 15))
    return [math.log(km + 15), night, weekend, (seats or 3) - 3, min(stops, 5)]


def model_price(km, when=None, seats=None, stops=0):
    known = model()
    return math.exp(known["start"] + sum(known["weights"][name] * x for name, x in
                                         zip(FEATURES, features(km, when, seats, stops))))


def _asked_prices(departure, arrival, ignore):
    """What drivers ask per seat for these two cities, in both directions, one price per driver."""
    ends = {known_city(departure), known_city(arrival)}
    trips = (Trip.objects.exclude(status=TripStatus.CANCELLED)
             .filter(departure_datetime__gte=timezone.now() - timedelta(days=SAME_ROUTE_DAYS))
             .order_by("-departure_datetime"))
    if ignore is not None:
        trips = trips.exclude(driver=ignore)       # a driver does not set their own reference
    prices = {}
    for driver, dep, arr, price in trips.values_list("driver_id", "departure_city", "arrival_city",
                                                     "price_per_seat")[:2000]:
        if {known_city(dep), known_city(arr)} == ends:
            prices.setdefault(driver, []).append(float(price))
    return [median(p) for p in prices.values()], sum(map(len, prices.values()))


def _half(value):
    """Prices go by half dinars."""
    return min(max(round(value * 2) / 2, 1.0), float(MAX_PRICE))


def suggest(cities, when=None, seats=None, driver=None):
    """{"price", "low", "high", "km", "reasons"} for a route (departure, stops…, arrival), or None."""
    km = road_km(cities)
    if not km:
        return None
    if when is not None and timezone.is_aware(when):
        when = timezone.localtime(when)
    stops = len(cities) - 2
    base = model_price(km, when, seats, stops)
    reasons = [f"About {km} km by road, with the cost of fuel and wear shared between the people in the car."]

    known = model()["weights"]
    _, night, weekend, _, _ = features(km, when, seats, stops)
    if night:
        reasons.append(f"Night departure: {_percent(known['night'])}.")
    if weekend:
        reasons.append(f"Weekend, when more people travel: {_percent(known['weekend'])}.")

    asked, count = _asked_prices(cities[0], cities[-1], driver)
    if asked:
        # A price far from the model (a mistake, a joke) must not pull the suggestion with it.
        usual = min(max(median(asked), base * 0.6), base * 1.6)
        share = len(asked) / (len(asked) + HALF_TRUST)
        base = base * (1 - share) + usual * share
        reasons.append(f"{count} other trip{'s' if count != 1 else ''} on this route: "
                       f"about {_half(median(asked)):g} TND per seat.")
    spread = model()["spread"]
    price = _half(base)
    return {"price": price, "low": min(_half(base * (1 - spread)), price),
            "high": max(_half(base * (1 + spread)), price), "km": km, "reasons": reasons}


def _percent(weight):
    change = round((math.exp(weight) - 1) * 100)
    return f"{'+' if change >= 0 else '−'}{abs(change)}%"
