"""Module 3 - Gestion des trajets  ·  Owner: Wasim Snoussi  ·  Branch: Gestion-Trajets

Pages
  /trips/                  everyone logged in · search trips: route, dates, seats, price, sort (admins -> manage)
  /trips/<id>/             everyone logged in · trip detail, route map (book button for passengers)
  /trips/mine/             driver             · my published trips
  /trips/new/              driver             · publish a trip (route, stops, date, seats, price)
  /trips/<id>/edit/        driver             · edit my trip
  /trips/<id>/cancel/      driver             · cancel my trip (open bookings are cancelled)
  /trips/<id>/complete/    driver             · confirm the trip took place (unlocks reviews)
  /trips/manage/           admin              · all trips: search, filters, sort, pages, delete
  /trips/manage/export/<fmt>/  admin          · the filtered list as csv, xlsx or pdf (6.1)
  /trips/manage/<id>/delete/
"""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_GET, require_POST

from communication.models import Review
from users.queries import active_filters
from users.views import admin_required
from vehicles.models import Vehicle

from .ai import price
from .cities import TUNISIAN_CITIES, city_lookup
from .forms import TripForm, TripSearchForm, stop_formset
from .maps import route_map, routing_url
from .models import MAX_STOPS, Trip, TripStatus
from . import exports
from .queries import filter_trips, search_trips, trip_stats
from .services import TripError, cancel_trip, complete_trip, delete_trip

TRIPS_PER_PAGE = 10
ADMIN_TRIPS_PER_PAGE = 15
SEARCH_FIELDS = ("from_city", "to_city", "date", "date_to", "seats", "min_price", "max_price")


def _driver_required(view):
    """Logged-in drivers only. A passenger is sent to the vehicles page to become one."""

    @login_required
    def wrapper(request, *args, **kwargs):
        user = request.user
        if user.is_administrator:
            raise PermissionDenied
        has_vehicle = Vehicle.objects.filter(
            owner=user, status=Vehicle.VehicleStatus.ACCEPTED).exists()
        if not user.is_driver or not has_vehicle:
            messages.info(request, "To publish trips you need a vehicle validated by our team. "
                                   "Register yours here.")
            return redirect("vehicles:index")
        return view(request, *args, **kwargs)

    wrapper.__name__ = view.__name__
    wrapper.__doc__ = view.__doc__
    return wrapper


@login_required
def index(request):
    """Story 3.5 · search the trips that can still be booked: route, dates, seats, price, sort."""
    if request.user.is_administrator:
        return redirect("trips:manage")

    form = TripSearchForm(request.GET or None)
    searched = any(request.GET.get(k) for k in SEARCH_FIELDS)
    page, paging = _page(request, search_trips(request.user, form), TRIPS_PER_PAGE)
    return render(request, "trips/index.html", {
        "form": form, "trips": page.object_list, "searched": searched, **paging,
        "cities": TUNISIAN_CITIES, "is_driver": request.user.is_driver,
        "chips": active_filters(form) if form.is_bound and form.is_valid() else [],
    })


@login_required
def detail(request, pk):
    trip = get_object_or_404(
        Trip.objects.select_related("driver", "vehicle").prefetch_related("stops"), pk=pk)
    user = request.user
    is_owner = trip.driver_id == user.pk
    my_booking = None
    if user.is_passenger and not is_owner:
        my_booking = trip.reservations.filter(passenger=user).order_by("-reservation_date").first()
    if trip.is_cancelled and not (is_owner or user.is_administrator or my_booking):
        raise Http404

    pending = trip.reservations.filter(status="PENDING").count() if is_owner else 0

    # Module 5: after a completed trip, the driver and each passenger review each other.
    reviewed, review_passengers = set(), []
    if trip.is_completed:
        reviewed = set(Review.objects.filter(trip_reference=str(trip.pk), reviewer=user)
                       .values_list("target_id", flat=True))
        if is_owner:
            review_passengers = [
                (r.passenger, r.passenger_id in reviewed)
                for r in trip.reservations.select_related("passenger").filter(status="COMPLETED")
            ]
    return render(request, "trips/detail.html", {
        "trip": trip, "stops": list(trip.stops.all()), "is_owner": is_owner,
        "route_map": route_map(trip.route_cities()),   # story 3.6
        "can_book": user.is_passenger and not is_owner and trip.is_bookable,
        "my_booking": my_booking, "pending_count": pending,
        "show_plate": is_owner or user.is_administrator,
        "can_review_driver": bool(my_booking and my_booking.status == "COMPLETED"),
        "reviewed_driver": trip.driver_id in reviewed,
        "review_passengers": review_passengers,
    })


def _validate_together(form, stops):
    """Validate the trip form and its stops; the stops need the validated cities."""
    form_ok = form.is_valid()
    data = getattr(form, "cleaned_data", {})
    stops.route = (data["departure_city"], data["arrival_city"]) \
        if data.get("departure_city") and data.get("arrival_city") else None
    stops_ok = stops.is_valid()
    return form_ok and stops_ok


def _map_preview():
    """Story 3.6 · what the live route map of the trip form needs."""
    return {"city_lookup": city_lookup(), "routing_url": routing_url()}


@_driver_required
def create(request):
    form = TripForm(request.POST or None, driver=request.user)
    stops = stop_formset(data=request.POST or None)
    if request.method == "POST" and _validate_together(form, stops):
        with transaction.atomic():
            trip = form.save()
            stops.instance = trip
            stops.save()
        messages.success(request, "Your trip is published. Passengers can now book it.")
        return redirect("trips:detail", pk=trip.pk)
    return render(request, "trips/form.html", {
        "form": form, "stops": stops, "is_edit": False, "cities": TUNISIAN_CITIES,
        **_map_preview()})


@_driver_required
@require_GET
def suggest_price(request):
    """Sprint 3 · story 3.7 · a fair price per seat for the route being typed (JSON)."""
    ask = request.GET
    cities = [ask.get("from", ""), *ask.getlist("stop")[:MAX_STOPS], ask.get("to", "")]
    try:
        when = parse_datetime(ask.get("when", ""))
    except ValueError:                      # well written but impossible, such as 31 February
        when = None
    seats = int(ask["seats"]) if ask.get("seats", "") in set("12345678") else None
    advice = price.suggest(cities, when=when, seats=seats, driver=request.user)
    if advice is None:
        return JsonResponse({"price": None, "message": "No price suggestion for this route: "
                             "choose two different cities from the list."})
    return JsonResponse(advice)


@_driver_required
def mine(request):
    """The trips I published."""
    qs = (Trip.objects.filter(driver=request.user)
          .annotate(pending=Count("reservations", filter=Q(reservations__status="PENDING")))
          .select_related("vehicle").order_by("-departure_datetime"))
    status = request.GET.get("status", "")
    trips = qs.filter(status=status) if status in TripStatus.values else qs
    return render(request, "trips/mine.html", {
        "trips": trips, "status": status, "statuses": TripStatus.choices, "total": qs.count(),
        "upcoming_count": Trip.objects.filter(driver=request.user).upcoming().count(),
        "pending_total": sum(t.pending for t in qs),
    })


@_driver_required
def edit(request, pk):
    trip = get_object_or_404(Trip, pk=pk, driver=request.user)
    if not trip.can_edit:
        messages.error(request, "Only a trip that has not left yet can be edited.")
        return redirect("trips:detail", pk=pk)

    if request.method == "POST":
        with transaction.atomic():   # booking and editing cannot cross each other's seats
            locked = Trip.objects.select_for_update().get(pk=pk)
            if not locked.can_edit:
                messages.error(request, "This trip can no longer be edited.")
                return redirect("trips:detail", pk=pk)
            form = TripForm(request.POST, instance=locked, driver=request.user)
            stops = stop_formset(instance=locked, data=request.POST)
            if _validate_together(form, stops):
                form.save()
                stops.save()
                messages.success(request, "Your trip has been updated.")
                return redirect("trips:detail", pk=pk)
        trip = Trip.objects.get(pk=pk)   # the invalid form changed the in-memory copy
    else:
        form = TripForm(instance=trip, driver=request.user)
        stops = stop_formset(instance=trip)
    return render(request, "trips/form.html", {
        "form": form, "stops": stops, "trip": trip, "is_edit": True, "cities": TUNISIAN_CITIES,
        **_map_preview()})


@_driver_required
def cancel(request, pk):
    trip = get_object_or_404(Trip, pk=pk, driver=request.user)
    if request.method == "POST":
        try:
            _, count = cancel_trip(pk, request.user)
        except TripError as error:
            messages.error(request, str(error))
            return redirect("trips:detail", pk=pk)
        messages.success(request, "Your trip is cancelled." + (
            f" {count} booking{'s were' if count != 1 else ' was'} cancelled and the passengers "
            "can no longer ride." if count else ""))
        return redirect("trips:mine")
    return render(request, "trips/cancel.html", {
        "trip": trip, "open_bookings": trip.open_booking_count})


@_driver_required
@require_POST
def complete(request, pk):
    get_object_or_404(Trip, pk=pk, driver=request.user)
    try:
        complete_trip(pk, request.user)
    except TripError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, "Trip completed. Passengers can now leave their review.")
    return redirect("trips:detail", pk=pk)


def _page(request, items, per_page):
    """One page of `items` + what users/manage/_pagination.html needs (filters kept)."""
    page = Paginator(items, per_page).get_page(request.GET.get("page"))
    querystring = request.GET.copy()
    querystring.pop("page", None)
    return page, {
        "page": page, "querystring": querystring.urlencode(),
        "page_range": page.paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1),
    }


@admin_required
def manage(request):
    """All trips of the platform · story 6.1: search, filters, sort, pagination, exports."""
    trips, form = filter_trips(request.GET)
    page, paging = _page(request, trips, ADMIN_TRIPS_PER_PAGE)
    everything = Trip.objects.all()
    return render(request, "trips/manage.html", {
        "trips": page.object_list, "form": form, "chips": active_filters(form), **paging,
        "cities": TUNISIAN_CITIES, "total": everything.count(),
        "open_count": everything.filter(status=TripStatus.OPEN).count(),
        "full_count": everything.filter(status=TripStatus.FULL).count(),
        "cancelled_count": everything.filter(status=TripStatus.CANCELLED).count(),
    })


@admin_required
def manage_export(request, fmt):
    """Story 6.1 · the filtered list (every page) as CSV, Excel or a PDF report."""
    if fmt not in ("csv", "xlsx", "pdf"):
        raise Http404("Unknown export format.")
    trips, form = filter_trips(request.GET)
    if fmt == "csv":
        return exports.export_csv(trips)
    if fmt == "xlsx":
        return exports.export_xlsx(trips)
    return exports.export_pdf(trips, trip_stats(trips), active_filters(form), request.user)


@admin_required
def manage_delete(request, pk):
    trip = get_object_or_404(Trip.objects.select_related("driver"), pk=pk)
    if request.method == "POST":
        try:
            delete_trip(pk)
        except TripError as error:
            messages.error(request, str(error))
            return redirect("trips:manage")
        messages.success(request, "The trip has been deleted.")
        return redirect("trips:manage")
    return render(request, "trips/manage_delete.html", {
        "trip": trip, "booking_count": trip.reservations.count()})
