"""Module 2 - Vehicles · Sprint 2 · stories 2.4 and 6.1  ·  Owner: Abdallah Salhi

Queries shared by the administrator vehicles list and the CSV / Excel / PDF exports,
so what an administrator sees on screen is always what gets exported.
"""
from datetime import date, timedelta

from django.db.models import Count, Q
from django.db.models.functions import Lower

from .forms import VehicleFilterForm
from .models import Document, Vehicle, normalize_plate

SEARCH_FIELDS = (
    "plate_number",
    "brand",
    "model",
    "color",
    "owner__first_name",
    "owner__last_name",
    "owner__email",
)

SORT_ORDER = {
    "newest": ["-created_at"],
    "oldest": ["created_at"],
    "plate": ["plate_number"],
    "brand": [Lower("brand"), Lower("model")],
    "year": ["-year", "-created_at"],
}


def all_vehicles():
    """Base queryset with owner, reviewer and documents preloaded."""
    return Vehicle.objects.select_related("owner", "verified_by").prefetch_related("documents")


def _search(vehicles, q):
    """Multi-word search: every word must match at least one vehicle or owner field."""
    words = q.split()
    if not words:
        return vehicles

    norm = normalize_plate(q)
    condition = Q()
    for word in words:
        any_field = Q()
        for field in SEARCH_FIELDS:
            any_field |= Q(**{f"{field}__icontains": word})
        condition &= any_field

    if norm:
        return vehicles.filter(condition | Q(plate_number__icontains=norm))
    return vehicles.filter(condition)


def filter_vehicles(params, queryset=None):
    """Turn GET parameters into (queryset, form). Invalid values are safely ignored."""
    form = VehicleFilterForm(params or None)
    form.is_valid()
    data = getattr(form, "cleaned_data", {}) if form.is_bound else {}
    qs = all_vehicles() if queryset is None else queryset

    q = (data.get("q") or "").strip()
    if q:
        qs = _search(qs, q)

    if data.get("status"):
        qs = qs.filter(status=data["status"])

    brand = (data.get("brand") or "").strip()
    if brand:
        qs = qs.filter(brand__icontains=brand)

    if data.get("seats"):
        qs = qs.filter(seats=data["seats"])

    expiry = data.get("expiry")
    if expiry:
        today = date.today()
        if expiry == "expiring":
            qs = qs.filter(
                documents__expiry_date__gte=today,
                documents__expiry_date__lte=today + timedelta(days=30),
            ).distinct()
        elif expiry == "urgent":
            qs = qs.filter(
                documents__expiry_date__gte=today,
                documents__expiry_date__lte=today + timedelta(days=7),
            ).distinct()
        elif expiry == "expired":
            qs = qs.filter(
                Q(status=Vehicle.VehicleStatus.DOCUMENTS_EXPIRED)
                | Q(documents__expiry_date__lt=today)
                | Q(documents__status=Document.DocumentStatus.EXPIRED)
            ).distinct()
        elif expiry == "incomplete":
            qs = qs.annotate(doc_count=Count("documents", distinct=True)).filter(doc_count__lt=3)

    order = SORT_ORDER.get(data.get("sort") or "newest", SORT_ORDER["newest"])
    return qs.order_by(*order, "-pk"), form


def active_filters(form):
    """[(label, shown_value), ...] for the active filter chips above the table."""
    if not form.is_bound or not hasattr(form, "cleaned_data"):
        return []
    chips = []
    for name, value in form.cleaned_data.items():
        if value in (None, "") or name == "sort":
            continue
        field = form.fields[name]
        if hasattr(field, "choices"):
            value = dict(field.choices).get(value, value)
        chips.append((field.label or name, value))
    return chips


def vehicle_stats(qs=None):
    """Summary counts for the dashboard cards and PDF report header."""
    rows = (Vehicle.objects.all() if qs is None else qs).order_by()
    by_status = dict(rows.values_list("status").annotate(n=Count("pk")))
    today = date.today()
    expiring_soon = (
        rows.filter(
            documents__expiry_date__gte=today,
            documents__expiry_date__lte=today + timedelta(days=30),
        )
        .distinct()
        .count()
    )
    return {
        "total": sum(by_status.values()),
        "pending": by_status.get(Vehicle.VehicleStatus.PENDING, 0),
        "accepted": by_status.get(Vehicle.VehicleStatus.ACCEPTED, 0),
        "refused": by_status.get(Vehicle.VehicleStatus.REFUSED, 0),
        "documents_expired": by_status.get(Vehicle.VehicleStatus.DOCUMENTS_EXPIRED, 0),
        "expiring_soon": expiring_soon,
    }
