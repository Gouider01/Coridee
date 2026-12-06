"""Module 4 - Sprint 2 · stories 6.1 (reservations part) and the admin list.

One place builds the filtered queryset, so the screen (list + pagination) and the
CSV / Excel / PDF exports always show exactly the same reservations.
"""
from django.db.models import Count, Q, Sum
from django.db.models.functions import Lower

from .forms import ReservationAdvancedFilterForm
from .models import Reservation, ReservationStatus

SORT_ORDER = {
    "newest": ["-reservation_date"],
    "oldest": ["reservation_date"],
    "departure": ["trip__departure_datetime"],
    "-departure": ["-trip__departure_datetime"],
    "seats": ["-seats", "-reservation_date"],
}


def all_reservations():
    return Reservation.objects.select_related("trip", "trip__driver", "passenger")


def _words(q):
    """Every search word must match one field (AND between words, OR between fields)."""
    condition = Q()
    for word in q.split():
        condition &= (
            Q(passenger__first_name__icontains=word) | Q(passenger__last_name__icontains=word)
            | Q(passenger__email__icontains=word) | Q(trip__driver__first_name__icontains=word)
            | Q(trip__driver__last_name__icontains=word) | Q(trip__departure_city__icontains=word)
            | Q(trip__arrival_city__icontains=word) | Q(ticket_code__iexact=word)
        )
    return condition


def filter_reservations(params, queryset=None):
    """GET parameters -> (queryset, form). Values that do not validate are simply ignored."""
    form = ReservationAdvancedFilterForm(params or None)
    form.is_valid()
    data = getattr(form, "cleaned_data", {}) if form.is_bound else {}
    rows = all_reservations() if queryset is None else queryset

    q = (data.get("q") or "").strip()
    if q:
        rows = rows.filter(_words(q))
    if data.get("status"):
        rows = rows.filter(status=data["status"])
    route = (data.get("route") or "").strip()
    if route:
        rows = rows.filter(Q(trip__departure_city__icontains=route) | Q(trip__arrival_city__icontains=route))
    driver = (data.get("driver") or "").strip()
    if driver:
        rows = rows.filter(_driver_words(driver))
    if data.get("date_from"):
        rows = rows.filter(trip__departure_datetime__date__gte=data["date_from"])
    if data.get("date_to"):
        rows = rows.filter(trip__departure_datetime__date__lte=data["date_to"])
    if data.get("seats"):
        rows = rows.filter(seats=data["seats"])
    order = SORT_ORDER.get(data.get("sort") or "newest", SORT_ORDER["newest"])
    return rows.order_by(*order, "-pk"), form


def _driver_words(text):
    condition = Q()
    for word in text.split():
        condition &= Q(trip__driver__first_name__icontains=word) | Q(trip__driver__last_name__icontains=word)
    return condition


def active_filters(form):
    """[(label, shown value), ...] for the chips above the list."""
    if not form.is_bound or not hasattr(form, "cleaned_data"):
        return []
    labels = {"q": "Search", "status": "Status", "route": "Route", "driver": "Driver",
              "date_from": "Departure from", "date_to": "Departure to", "seats": "Seats", "sort": "Sort"}
    chips = []
    for name, value in form.cleaned_data.items():
        if value in (None, "") or name == "sort":
            continue
        if name == "status":
            value = dict(ReservationStatus.choices).get(value, value)
        elif hasattr(value, "strftime"):
            value = value.strftime("%d/%m/%Y")
        chips.append((labels.get(name, name), value))
    return chips


def reservation_stats(rows):
    """Figures on top of the PDF report, computed on the SAME filtered rows."""
    rows = rows.order_by()
    by_status = dict(rows.values_list("status").annotate(n=Count("pk")))
    total_seats = rows.aggregate(n=Sum("seats"))["n"] or 0
    closed = by_status.get(ReservationStatus.NO_SHOW, 0) + by_status.get(ReservationStatus.BOARDED, 0)
    show_rate = round(100 * by_status.get(ReservationStatus.BOARDED, 0) / closed) if closed else None
    return {
        "total": sum(by_status.values()),
        "pending": by_status.get(ReservationStatus.PENDING, 0),
        "accepted": by_status.get(ReservationStatus.ACCEPTED, 0),
        "boarded": by_status.get(ReservationStatus.BOARDED, 0),
        "no_show": by_status.get(ReservationStatus.NO_SHOW, 0),
        "closed": sum(by_status.get(s, 0) for s in (
            ReservationStatus.CANCELLED, ReservationStatus.REFUSED, ReservationStatus.EXPIRED)),
        "seats": total_seats,
        "show_rate": show_rate,
    }
