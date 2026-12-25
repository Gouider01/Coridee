"""Module 4 - Reservations · Sprint 3 · story 4.6  ·  Owner: Selim Aschi

Recommends the open trips closest to a passenger's habits, and says why.

Each trip gets six numbers between 0 and 1 (FEATURES) that compare it with the passenger's own
bookings: same route, same time, usual price, known driver… A regression (weights in
models/recommend_model.json, made by `train_recommender`) turns them into one score. Old bookings
count less, and cancelled ones hardly count. Only the passenger's own bookings and reviews are
used, and only that passenger sees the result.

A new passenger has no habits yet: the most booked routes are proposed instead.
"""
import json
import math
from collections import Counter, namedtuple
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from django.db.models import Avg, Q
from django.utils import timezone

from communication.models import Review
from trips.cities import city_point
from trips.maps import distance_km
from trips.models import Trip

from ..models import Reservation, ReservationStatus

MODEL_FILE = Path(__file__).resolve().parent / "models" / "recommend_model.json"
FEATURES = ["route", "return", "time", "price", "known_driver", "driver_rating"]
HALF_LIFE_DAYS = 90        # a booking of 3 months ago counts half
NEAR_KM = 25               # Ariana and Tunis are "the same place" for a passenger
LOOK_AT = 300              # the next trips to compare
LEAST = 0.5                # under this a trip is not close enough to the habits
KEPT = {ReservationStatus.CANCELLED: 0.2, ReservationStatus.REFUSED: 0.6, ReservationStatus.EXPIRED: 0.6}

# Plain descriptions, so that the training can use the same code on invented trips.
Past = namedtuple("Past", "origin destination when price driver weight")
Ride = namedtuple("Ride", "cities when price driver rating")


@lru_cache(maxsize=1)
def model():
    return json.loads(MODEL_FILE.read_text(encoding="utf-8"))


@lru_cache(maxsize=4096)
def closeness(a, b):
    """1 for the same city, less for a neighbour, 0 from NEAR_KM on."""
    if a.casefold() == b.casefold():
        return 1.0
    here, there = city_point(a), city_point(b)
    if here is None or there is None:
        return 0.0
    return max(0.0, 1 - distance_km(here, there) / NEAR_KM)


def _serves(cities, origin, destination):
    """How well a trip through `cities` takes someone from `origin` to `destination` (0 to 1)."""
    best = boarding = 0.0
    for city in cities:
        best = max(best, boarding * closeness(city, destination))
        boarding = max(boarding, closeness(city, origin))
    return best


def _same_time(a, b):
    """Closeness of two departures: the hour of the day first, then the kind of day."""
    gap = abs((a.hour + a.minute / 60) - (b.hour + b.minute / 60))
    hour = max(0.0, 1 - min(gap, 24 - gap) / 5)
    day = 1.0 if a.weekday() == b.weekday() else 0.6 if (a.weekday() >= 5) == (b.weekday() >= 5) else 0.2
    return hour * day


def features(past, ride):
    """The six numbers of one trip for a passenger with the bookings `past`."""
    total = sum(p.weight for p in past)
    if not total:
        return [0.0] * len(FEATURES)
    forward = [(p, _serves(ride.cities, p.origin, p.destination)) for p in past]
    back = [(p, _serves(ride.cities, p.destination, p.origin)) for p in past]
    share = sum(p.weight * s for p, s in forward) / total
    share_back = sum(p.weight * s for p, s in back) / total
    # The time and the price are compared with the bookings on this route, in one way or the other.
    alike = [(p, p.weight * max(s, r)) for (p, s), (_, r) in zip(forward, back) if max(s, r) > 0]
    weight = sum(w for _, w in alike)
    time = sum(w * _same_time(p.when, ride.when) for p, w in alike) / weight if weight else 0.0
    usual = sum(w * p.price for p, w in alike) / weight if weight else 0.0
    price = max(0.0, 1 - max(0.0, ride.price / usual - 1) / 0.5) if usual else 0.0
    return [math.sqrt(share), math.sqrt(share_back), time, price,
            float(any(p.driver == ride.driver for p in past)), max(0.0, (ride.rating - 3) / 2)]


def score(row):
    known = model()
    z = known["start"] + sum(known["weights"][name] * x for name, x in zip(FEATURES, row))
    return 1 / (1 + math.exp(-z))


# --------------------------------------------------------------------------- #
# From the database
# --------------------------------------------------------------------------- #
def habits(user, now=None):
    now = now or timezone.now()
    found = []
    for r in Reservation.objects.filter(passenger=user).select_related("trip").order_by("-reservation_date")[:200]:
        age = max((now - r.reservation_date) / timedelta(days=1), 0)
        weight = KEPT.get(r.status, 1.0) * 0.5 ** (age / HALF_LIFE_DAYS)
        found.append(Past(r.trip.departure_city, r.trip.arrival_city, timezone.localtime(r.trip.departure_datetime),
                          float(r.trip.price_per_seat), r.trip.driver_id, weight))
    return found


def _candidates(user):
    """The next trips this user could book: not a trip they already booked (even if the request was
    refused or cancelled), never a driver they gave a bad review."""
    avoid = Review.objects.filter(reviewer=user, rating__lte=2, target__isnull=False).values("target_id")
    mine = Reservation.objects.filter(passenger=user).values("trip_id")
    return list(Trip.objects.bookable().exclude(driver=user).exclude(driver__in=avoid).exclude(pk__in=mine)
                .select_related("driver").prefetch_related("stops").order_by("departure_datetime")[:LOOK_AT])


def _why(past, trip, row):
    """At most three short reasons, the strongest facts first."""
    route, back, time, price, known, rating = row
    reasons = []
    if route >= 0.3 or back >= 0.3:
        straight = route >= back
        count = sum(1 for p in past if _serves(trip.route_cities(), *((p.origin, p.destination) if straight
                                                                     else (p.destination, p.origin))) > 0)
        times = f"{count} time{'s' if count != 1 else ''}"
        reasons.append(f"You booked this route {times}" if straight else f"The way back of a route you booked {times}")
    if known:
        reasons.append(f"You already travelled with {trip.driver.first_name}"
                       if any(p.driver == trip.driver_id and p.when < timezone.now() for p in past)
                       else f"You already booked with {trip.driver.first_name}")
    if time >= 0.6:
        reasons.append("Leaves around the time you usually travel" if len(past) > 1 else "Leaves around the same time")
    if price >= 0.99 and len(reasons) < 3:
        reasons.append("No dearer than what you paid before")
    if rating >= 0.7 and len(reasons) < 3:
        reasons.append("Well rated driver")
    return reasons[:3]


def recommend(user, limit=3):
    """{"personal": bool, "trips": [Trip with .reasons]}, the best first. Empty when booking is
    suspended (story 4.5) or when nothing fits."""
    from ..services import booking_blocked_until
    if not user.is_passenger or booking_blocked_until(user):
        return {"personal": False, "trips": []}
    trips, past = _candidates(user), habits(user)
    if not trips:
        return {"personal": False, "trips": []}

    if past:
        ratings = dict(Review.objects.filter(target__in={t.driver_id for t in trips})
                       .values_list("target").annotate(Avg("rating")))
        ranked = []
        for trip in trips:
            ride = Ride(tuple(trip.route_cities()), timezone.localtime(trip.departure_datetime),
                        float(trip.price_per_seat), trip.driver_id, float(ratings.get(trip.driver_id) or 3.5))
            row = features(past, ride)
            value = score(row)
            if value >= LEAST and (row[0] or row[1]):          # always on a route they know
                trip.reasons = _why(past, trip, row)
                ranked.append((-value, trip.departure_datetime, trip.pk, trip))
        if ranked:
            return {"personal": True, "trips": [r[-1] for r in sorted(ranked)[:limit]]}

    # No habit fits: the routes most booked on CoRide in the last 90 days.
    popular = Counter(Reservation.objects.filter(reservation_date__gte=timezone.now() - timedelta(days=90))
                      .filter(~Q(status__in=[ReservationStatus.CANCELLED, ReservationStatus.REFUSED]))
                      .values_list("trip__departure_city", "trip__arrival_city"))
    chosen = {}
    for trip in sorted(trips, key=lambda t: (-popular[(t.departure_city, t.arrival_city)], t.departure_datetime)):
        count = popular[(trip.departure_city, trip.arrival_city)]
        if count and (trip.departure_city, trip.arrival_city) not in chosen:
            trip.reasons = [f"Booked {count} time{'s' if count != 1 else ''} in the last 90 days"]
            chosen[(trip.departure_city, trip.arrival_city)] = trip
    return {"personal": False, "trips": list(chosen.values())[:limit]}
