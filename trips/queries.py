"""Module 3 - Trips · Sprint 2 · read-only queries  ·  Owner: Wasim Snoussi

search_trips   story 3.5 · the passenger search (route, dates, seats, price, sort)
"""
from datetime import datetime, time, timedelta

from django.db.models import Q
from django.utils import timezone

from .models import Trip

SEARCH_ORDER = {
    "departure": ["departure_datetime"],
    "price": ["price_per_seat", "departure_datetime"],
    "-price": ["-price_per_seat", "departure_datetime"],
    "seats": ["-remaining_seats", "departure_datetime"],
}


def day_start(day):
    """Midnight (local time) at the start of `day`, as an aware datetime."""
    return timezone.make_aware(datetime.combine(day, time.min))


def search_trips(user, form):
    """Story 3.5 · the trips `user` can book that match the search `form`, as a list.

    An unbound form lists everything bookable; an invalid one lists nothing (the
    errors are shown under the fields). The route check (`Trip.serves`) runs in
    Python because the origin must come before the destination along the stops.
    """
    trips = Trip.objects.bookable().exclude(driver=user)
    if form.is_bound and not form.is_valid():
        return []

    data = form.cleaned_data if form.is_bound else {}
    origin, destination = data.get("from_city", ""), data.get("to_city", "")
    if origin:
        trips = trips.filter(Q(departure_city__icontains=origin) | Q(stops__city__icontains=origin))
    if destination:
        trips = trips.filter(Q(arrival_city__icontains=destination) | Q(stops__city__icontains=destination))

    start, end = data.get("date"), data.get("date_to")
    if end:      # a range: from `date` (or today) to `date_to`, both days included
        trips = trips.filter(departure_datetime__lt=day_start(end + timedelta(days=1)))
        if start:
            trips = trips.filter(departure_datetime__gte=day_start(start))
    elif start:  # one day
        trips = trips.filter(departure_datetime__gte=day_start(start),
                             departure_datetime__lt=day_start(start + timedelta(days=1)))

    if data.get("seats"):
        trips = trips.filter(remaining_seats__gte=data["seats"])
    if data.get("min_price") is not None:
        trips = trips.filter(price_per_seat__gte=data["min_price"])
    if data.get("max_price") is not None:
        trips = trips.filter(price_per_seat__lte=data["max_price"])

    order = SEARCH_ORDER.get(data.get("sort") or "departure")
    trips = (trips.select_related("driver", "vehicle").prefetch_related("stops")
             .distinct().order_by(*order, "pk"))
    if origin or destination:
        return [t for t in trips if t.serves(origin, destination)]
    return list(trips)
