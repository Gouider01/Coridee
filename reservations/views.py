"""Module 4 - Gestion des rÃ©servations  Â·  Owner: Selim Aschi  Â·  Branch: Gestion-Reservations

Pages
  /reservations/                 passenger  Â· my bookings (filter by status)
  /reservations/trips/           passenger  Â· trips open for booking
  /reservations/book/<trip>/     passenger  Â· book seats
  /reservations/<id>/            passenger, driver of the trip, admin Â· detail
  /reservations/<id>/edit/       passenger  Â· change seats of a pending request
  /reservations/<id>/cancel/     passenger  Â· cancel (2 h rule)
  /reservations/requests/        driver     Â· requests received, accept or refuse
  /reservations/manage/          admin      Â· all reservations, search, delete
"""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from trips.models import Trip
from users.views import admin_required

from . import exports
from .ai.recommend import recommend
from .forms import ReservationFilterForm, SeatsForm, TicketCodeForm
from .models import Reservation, ReservationStatus
from .qr import qr_svg
from .queries import active_filters, all_reservations, filter_reservations, reservation_stats
from .services import (
    BOARDING_OPENS_HOURS,
    NO_SHOW_LIMIT,
    NO_SHOW_WINDOW_DAYS,
    ReservationError,
    accept_request,
    board_passenger,
    book_seats,
    booking_blocked_until,
    can_board,
    can_cancel,
    can_mark_no_show,
    cancel_booking,
    delete_reservation,
    find_by_ticket,
    mark_no_show,
    no_show_count,
    no_show_counts,
    no_show_level,
    refuse_request,
    update_seats,
)

RESERVATIONS_PER_PAGE = 15


def _passenger_required(view):
    """Logged-in passengers (drivers are passengers too). Admins get a 403."""

    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_passenger:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    wrapper.__name__ = view.__name__
    wrapper.__doc__ = view.__doc__
    return wrapper


def _driver_required(view):
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_driver:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    wrapper.__name__ = view.__name__
    wrapper.__doc__ = view.__doc__
    return wrapper


def _filtered(request, queryset):
    """Apply the q / status filter of the list pages."""
    form = ReservationFilterForm(request.GET or None)
    q = status = ""
    if form.is_valid():
        q = form.cleaned_data["q"].strip()
        status = form.cleaned_data["status"]
    if status:
        queryset = queryset.filter(status=status)
    if q:
        queryset = queryset.filter(
            Q(trip__departure_city__icontains=q)
            | Q(trip__arrival_city__icontains=q)
            | Q(passenger__first_name__icontains=q)
            | Q(passenger__last_name__icontains=q)
            | Q(passenger__email__icontains=q)
            | Q(ticket_code__iexact=q)
        )
    return queryset, q, status


def _page_context(request, page):
    """`querystring` (the GET without `page`) keeps the filters when the page changes."""
    querystring = request.GET.copy()
    querystring.pop("page", None)
    return {
        "querystring": querystring.urlencode(),
        "page_range": page.paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1),
    }


# --------------------------------------------------------------------------- #
# Passenger
# --------------------------------------------------------------------------- #
@login_required
def index(request):
    """My bookings. Administrators go to the full list."""
    if request.user.is_administrator:
        return redirect("reservations:manage")
    Reservation.objects.expire_overdue()
    mine = Reservation.objects.filter(passenger=request.user).select_related("trip", "trip__driver")
    reservations, q, status = _filtered(request, mine)
    for r in reservations:
        r.cancel_allowed, r.cancel_reason = can_cancel(r)
    misses = no_show_count(request.user)
    return render(request, "reservations/index.html", {
        "reservations": reservations, "q": q, "status": status,
        "statuses": ReservationStatus.choices, "total": mine.count(),
        "pending_count": mine.filter(status=ReservationStatus.PENDING).count(),
        "accepted_count": mine.filter(status=ReservationStatus.ACCEPTED).count(),
        # Sprint 2 · 4.5: the passenger sees their own no-shows and the penalty rule.
        "no_shows": misses, "no_show_level": no_show_level(misses),
        "blocked_until": booking_blocked_until(request.user),
        "no_show_limit": NO_SHOW_LIMIT, "no_show_days": NO_SHOW_WINDOW_DAYS,
        "suggested": recommend(request.user),   # Sprint 3 · 4.6
    })


@_passenger_required
def available_trips(request):
    """Trips that can still be booked (until the trips module offers its own search)."""
    trips = (Trip.objects.filter(status="OPEN", remaining_seats__gt=0,
                                 departure_datetime__gt=timezone.now())
             .exclude(driver=request.user).select_related("driver"))
    q = request.GET.get("q", "").strip()
    if q:
        trips = trips.filter(Q(departure_city__icontains=q) | Q(arrival_city__icontains=q))
    return render(request, "reservations/available.html", {
        "trips": trips, "q": q,
        "suggested": None if q else recommend(request.user)})   # Sprint 3 · 4.6


@_passenger_required
def book(request, trip_id):
    trip = get_object_or_404(Trip.objects.select_related("driver"), pk=trip_id)
    form = SeatsForm(request.POST or None, trip=trip, user=request.user)
    if request.method == "POST" and form.is_valid():
        try:
            reservation = book_seats(request.user, trip.pk, form.cleaned_data["seats"])
        except ReservationError as error:   # someone else took the seats a moment ago
            form.add_error("seats", str(error))
        else:
            messages.success(request, "Request sent. The driver will accept or refuse it soon.")
            return redirect("reservations:detail", pk=reservation.pk)
    return render(request, "reservations/book.html", {"form": form, "trip": trip})


@login_required
def detail(request, pk):
    reservation = get_object_or_404(
        Reservation.objects.select_related("trip", "trip__driver", "passenger"), pk=pk
    )
    user = request.user
    is_owner = reservation.passenger_id == user.pk
    is_driver = reservation.trip.driver_id == user.pk
    if not (is_owner or is_driver or user.is_administrator):
        raise PermissionDenied
    cancel_allowed, cancel_reason = can_cancel(reservation)
    no_show_allowed, no_show_reason = can_mark_no_show(reservation)
    return render(request, "reservations/detail.html", {
        "r": reservation, "is_owner": is_owner, "is_driver": is_driver,
        "no_show_allowed": no_show_allowed and is_driver, "no_show_reason": no_show_reason,
        "passenger_no_shows": no_show_count(reservation.passenger) if (is_driver or user.is_administrator) else None,
        "cancel_allowed": cancel_allowed and is_owner, "cancel_reason": cancel_reason,
        # The phone number is shown only once the driver accepted (privacy rule).
        "show_phones": reservation.status in (ReservationStatus.ACCEPTED, ReservationStatus.BOARDED,
                                              ReservationStatus.COMPLETED) or user.is_administrator,
    })


@_passenger_required
def edit(request, pk):
    reservation = get_object_or_404(Reservation.objects.select_related("trip"), pk=pk,
                                    passenger=request.user)
    if not reservation.is_pending:
        messages.error(request, "Only a pending request can be changed.")
        return redirect("reservations:detail", pk=pk)
    form = SeatsForm(request.POST or None, trip=reservation.trip, user=request.user,
                     reservation=reservation)
    if request.method == "POST" and form.is_valid():
        try:
            update_seats(pk, request.user, form.cleaned_data["seats"])
        except ReservationError as error:
            form.add_error("seats", str(error))
        else:
            messages.success(request, "Your request has been updated.")
            return redirect("reservations:detail", pk=pk)
    return render(request, "reservations/edit.html", {"form": form, "r": reservation, "trip": reservation.trip})


@_passenger_required
def cancel(request, pk):
    reservation = get_object_or_404(Reservation.objects.select_related("trip", "trip__driver"),
                                    pk=pk, passenger=request.user)
    allowed, reason = can_cancel(reservation)
    if request.method == "POST":
        try:
            cancel_booking(pk, request.user)
        except ReservationError as error:
            messages.error(request, str(error))
            return redirect("reservations:detail", pk=pk)
        messages.success(request, "Your booking is cancelled and the seats are free again.")
        return redirect("reservations:index")
    return render(request, "reservations/cancel.html", {"r": reservation, "allowed": allowed, "reason": reason})


# --------------------------------------------------------------------------- #
# Driver
# --------------------------------------------------------------------------- #
@_driver_required
def driver_requests(request):
    """Requests received on my trips."""
    Reservation.objects.expire_overdue()
    received = Reservation.objects.filter(trip__driver=request.user).select_related("trip", "passenger")
    reservations, q, status = _filtered(request, received)
    page = Paginator(reservations, RESERVATIONS_PER_PAGE).get_page(request.GET.get("page"))
    rows = list(page.object_list)
    counts = no_show_counts({r.passenger_id for r in rows})
    for r in rows:
        r.passenger_no_shows = counts.get(r.passenger_id, 0)
        r.no_show_level = no_show_level(r.passenger_no_shows)
        r.can_no_show, _ = can_mark_no_show(r)
    return render(request, "reservations/requests.html", {
        "reservations": rows, "q": q, "status": status, "page": page, **_page_context(request, page),
        "statuses": ReservationStatus.choices, "total": received.count(),
        "pending_count": received.filter(status=ReservationStatus.PENDING).count(),
        "accepted_count": received.filter(status=ReservationStatus.ACCEPTED).count(),
        "no_show_warning_limit": NO_SHOW_LIMIT,
    })


def _decide(request, pk, action, success):
    try:
        action(pk, request.user)
    except Reservation.DoesNotExist:
        raise PermissionDenied
    except ReservationError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, success)
    return redirect("reservations:requests")


@_driver_required
@require_POST
def accept(request, pk):
    return _decide(request, pk, accept_request, "Request accepted. The passenger can now see the ticket code.")


@_driver_required
@require_POST
def refuse(request, pk):
    return _decide(request, pk, refuse_request, "Request refused. The seats are free again.")


# --------------------------------------------------------------------------- #
# Administrator
# --------------------------------------------------------------------------- #
@admin_required
def manage(request):
    """All reservations on the platform · Sprint 2: advanced filters, sort, pagination, exports."""
    Reservation.objects.expire_overdue()
    rows, form = filter_reservations(request.GET)
    page = Paginator(rows, RESERVATIONS_PER_PAGE).get_page(request.GET.get("page"))
    everything = all_reservations()
    return render(request, "reservations/manage.html", {
        "page": page, "reservations": page.object_list, "form": form, "chips": active_filters(form),
        **_page_context(request, page),
        "total": everything.count(),
        "pending_count": everything.filter(status=ReservationStatus.PENDING).count(),
        "accepted_count": everything.filter(status=ReservationStatus.ACCEPTED).count(),
        "closed_count": everything.filter(status__in=[
            ReservationStatus.CANCELLED, ReservationStatus.REFUSED, ReservationStatus.EXPIRED]).count(),
        "no_show_total": everything.filter(status=ReservationStatus.NO_SHOW).count(),
    })


@admin_required
def manage_export(request, fmt):
    """Story 6.1 · the filtered list (every page) as CSV, Excel or a PDF report."""
    if fmt not in ("csv", "xlsx", "pdf"):
        raise Http404("Unknown export format.")
    rows, form = filter_reservations(request.GET)
    if fmt == "csv":
        return exports.export_csv(rows)
    if fmt == "xlsx":
        return exports.export_xlsx(rows)
    return exports.export_pdf(rows, reservation_stats(rows), active_filters(form), request.user)


@admin_required
def manage_delete(request, pk):
    reservation = get_object_or_404(Reservation.objects.select_related("trip", "passenger"), pk=pk)
    if request.method == "POST":
        delete_reservation(pk)
        messages.success(request, "The reservation has been deleted.")
        return redirect("reservations:manage")
    return render(request, "reservations/manage_delete.html", {"r": reservation})



# --------------------------------------------------------------------------- #
# Sprint 2 · 4.4 QR ticket
# --------------------------------------------------------------------------- #
@_passenger_required
def ticket(request, pk):
    """The passenger's ticket: big QR code (it opens the driver's scan page) + the code to read out."""
    reservation = get_object_or_404(Reservation.objects.select_related("trip", "trip__driver"),
                                    pk=pk, passenger=request.user)
    if not reservation.has_ticket:
        messages.error(request, "The ticket is available once the driver accepts your request.")
        return redirect("reservations:detail", pk=pk)
    scan_url = request.build_absolute_uri(reverse("reservations:scan_ticket", args=[reservation.ticket_code]))
    return render(request, "reservations/ticket.html", {
        "r": reservation, "qr": qr_svg(scan_url, f"QR code of ticket {reservation.ticket_code}"),
        "boarding_opens": BOARDING_OPENS_HOURS,
    })


@_driver_required
def scan(request):
    """Manual entry of a ticket code (when the phone camera is not used)."""
    form = TicketCodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        return redirect("reservations:scan_ticket", code=form.cleaned_data["code"])
    expected = (Reservation.objects.filter(trip__driver=request.user, status=ReservationStatus.ACCEPTED,
                                           trip__departure_datetime__gte=timezone.now() - timedelta(hours=6))
                .select_related("trip", "passenger").order_by("trip__departure_datetime")[:8])
    boarded = (Reservation.objects.filter(trip__driver=request.user, status=ReservationStatus.BOARDED)
               .select_related("trip", "passenger").order_by("-boarded_at")[:5])
    return render(request, "reservations/scan.html", {"form": form, "expected": expected, "boarded": boarded})


@_driver_required
def scan_ticket(request, code):
    """GET: show who this ticket belongs to (a scan never changes anything by itself).
    POST: the driver confirms and the passenger becomes BOARDED."""
    reservation = find_by_ticket(code, request.user)
    if reservation is None:
        messages.error(request, "No ticket with this code on your trips.")
        return redirect("reservations:scan")
    if request.method == "POST":
        try:
            board_passenger(code, request.user)
        except ReservationError as error:
            messages.error(request, str(error))
        else:
            messages.success(request, f"{reservation.passenger.get_full_name()} is on board. Have a good trip!")
        return redirect("reservations:scan_ticket", code=reservation.ticket_code)
    allowed, reason = can_board(reservation)
    return render(request, "reservations/scan_result.html", {
        "r": reservation, "allowed": allowed, "reason": reason,
        "passenger_no_shows": no_show_count(reservation.passenger),
    })


# --------------------------------------------------------------------------- #
# Sprint 2 · 4.5 no-shows
# --------------------------------------------------------------------------- #
@_driver_required
@require_POST
def no_show(request, pk):
    reservation = get_object_or_404(Reservation, pk=pk, trip__driver=request.user)
    try:
        mark_no_show(pk, request.user)
    except ReservationError as error:
        messages.error(request, str(error))
    else:
        messages.success(request, f"{reservation.passenger.get_full_name()} is marked as a no-show. The seats are free again.")
    return redirect("reservations:requests")
