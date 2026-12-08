"""Module 3 - Trips · Sprint 2 · read-only queries  ·  Owner: Wasim Snoussi

search_trips   story 3.5 · the passenger search (route, dates, seats, price, sort)
filter_trips   story 6.1 · the administrators' list; the CSV / Excel / PDF exports use
               the same function, so a file always matches the screen
trip_stats     story 6.1 · the figures on top of the PDF report (same filtered trips)
"""
from datetime import datetime, time, timedelta

from django.db.models import Avg, Count, F, Q, Sum
from django.utils import timezone

from .forms import TripManageFilterForm
from .models import Trip, TripStatus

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


ADMIN_ORDER = {
    "-departure": ["-departure_datetime"],
    "departure": ["departure_datetime"],
    "newest": ["-created_at"],
    "price": ["price_per_seat", "-departure_datetime"],
    "-price": ["-price_per_seat", "-departure_datetime"],
    "booked": ["-booked", "-departure_datetime"],
}


def all_trips():
    return (Trip.objects.select_related("driver", "vehicle").prefetch_related("stops")
            .annotate(booked=F("seats") - F("remaining_seats")))


def _words(q):
    """Every search word must match one field (AND between words, OR between fields)."""
    condition = Q()
    for word in q.split():
        condition &= (
            Q(departure_city__icontains=word) | Q(arrival_city__icontains=word)
            | Q(stops__city__icontains=word) | Q(driver__first_name__icontains=word)
            | Q(driver__last_name__icontains=word) | Q(driver__email__icontains=word)
            | Q(vehicle__plate_number__icontains=word)
        )
    return condition


def filter_trips(params):
    """Story 6.1 · GET parameters -> (queryset, form) for the administrators' list.

    A value that does not validate is left out (the list is still shown, the form
    keeps the error to display it).
    """
    form = TripManageFilterForm(params or None)
    form.is_valid()   # keeps only the fields that validate in cleaned_data
    data = form.cleaned_data if form.is_bound else {}
    trips = all_trips()

    q = (data.get("q") or "").strip()
    if q:
        trips = trips.filter(_words(q))
    if data.get("status"):
        trips = trips.filter(status=data["status"])
    route = (data.get("route") or "").strip()
    if route:
        trips = trips.filter(Q(departure_city__icontains=route) | Q(arrival_city__icontains=route)
                             | Q(stops__city__icontains=route))
    for word in (data.get("driver") or "").split():
        trips = trips.filter(Q(driver__first_name__icontains=word) | Q(driver__last_name__icontains=word)
                             | Q(driver__email__icontains=word))
    if data.get("date_from"):
        trips = trips.filter(departure_datetime__gte=day_start(data["date_from"]))
    if data.get("date_to"):
        trips = trips.filter(departure_datetime__lt=day_start(data["date_to"] + timedelta(days=1)))
    if data.get("min_price") is not None:
        trips = trips.filter(price_per_seat__gte=data["min_price"])
    if data.get("max_price") is not None:
        trips = trips.filter(price_per_seat__lte=data["max_price"])

    order = ADMIN_ORDER.get(data.get("sort") or "-departure")
    return trips.distinct().order_by(*order, "-pk"), form


def trip_stats(trips):
    """Story 6.1 · figures for the PDF report, computed on the SAME filtered trips.

    The fill rate counts the seats booked on the trips that were not cancelled.
    """
    rows = Trip.objects.filter(pk__in=trips.values("pk"))   # no join duplicates from the filters
    by_status = dict(rows.values_list("status").annotate(n=Count("pk")))
    running = rows.exclude(status=TripStatus.CANCELLED).aggregate(
        seats=Sum("seats"), left=Sum("remaining_seats"))
    seats = running["seats"] or 0
    booked = seats - (running["left"] or 0)
    return {
        "total": sum(by_status.values()),
        "open": by_status.get(TripStatus.OPEN, 0),
        "full": by_status.get(TripStatus.FULL, 0),
        "completed": by_status.get(TripStatus.COMPLETED, 0),
        "cancelled": by_status.get(TripStatus.CANCELLED, 0),
        "seats": seats,
        "booked": booked,
        "fill_rate": round(100 * booked / seats) if seats else None,
        "average_price": rows.aggregate(p=Avg("price_per_seat"))["p"],
    }
