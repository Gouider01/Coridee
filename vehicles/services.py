"""Module 2 - Vehicles · Cross-module safety hooks  ·  Owner: Abdallah Salhi

When an accepted vehicle becomes unsafe for upcoming rides (documents expired or
refused by an administrator), cancel any upcoming active trips using Module 3's
`cancel_trip`, post a clear notice in each open chat (Module 5) before it closes,
and notify affected passengers by e-mail.
"""
from django.apps import apps
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone


@transaction.atomic
def cancel_upcoming_trips_for_vehicle(vehicle, reason_key="expired", reason_detail="", notify_passengers=True):
    """Cancel upcoming OPEN/FULL trips for `vehicle` and notify passengers.

    Returns (cancelled_trips_count, cancelled_bookings_count).
    """
    if not apps.is_installed("trips"):
        return 0, 0

    from trips.models import OPEN_BOOKING_STATUSES, Trip, TripStatus
    from trips.services import cancel_trip

    has_reservations = apps.is_installed("reservations")
    has_communication = apps.is_installed("communication")

    now = timezone.now()
    upcoming_trips = list(
        Trip.objects.select_for_update()
        .select_related("driver")
        .filter(
            vehicle=vehicle,
            status__in=[TripStatus.OPEN, TripStatus.FULL],
            departure_datetime__gt=now,
        )
    )
    if not upcoming_trips:
        return 0, 0

    if reason_key == "expired":
        reason_text = "the vehicle's documents have expired"
        chat_notice = (
            "Notice: This trip was cancelled automatically because the vehicle's documents expired."
        )
    else:
        detail = f" ({reason_detail.strip()})" if reason_detail and reason_detail.strip() else ""
        reason_text = f"the vehicle did not pass verification{detail}"
        chat_notice = (
            f"Notice: This trip was cancelled automatically because the vehicle did not pass verification{detail}."
        )

    cancelled_trips = 0
    cancelled_bookings = 0

    for trip in upcoming_trips:
        affected_reservations = []
        if has_reservations:
            from reservations.models import Reservation

            affected_reservations = list(
                Reservation.objects.select_related("passenger").filter(
                    trip=trip,
                    status__in=OPEN_BOOKING_STATUSES,
                )
            )

        # Post explanation in each open chat before cancel_trip closes the conversation
        if has_communication and affected_reservations:
            from communication.identity import participant_for_user
            from communication.models import Conversation
            from communication.services import create_message

            driver_participant = participant_for_user(trip.driver)
            ref_list = [str(r.pk) for r in affected_reservations]
            open_chats = {
                c.reservation_reference: c
                for c in Conversation.objects.filter(
                    reservation_reference__in=ref_list,
                    closed_at__isnull=True,
                )
            }
            for res in affected_reservations:
                conv = open_chats.get(str(res.pk))
                if conv and conv.is_open and conv.includes(driver_participant):
                    create_message(
                        conversation=conv,
                        sender=driver_participant,
                        content=chat_notice,
                    )

        # Delegate trip/booking cancellation and conversation closing to Trips module
        _, count = cancel_trip(trip.pk, trip.driver)
        cancelled_trips += 1
        cancelled_bookings += count

        # Notify affected passengers by e-mail
        if notify_passengers and affected_reservations:
            for res in affected_reservations:
                passenger = res.passenger
                if not passenger.email or getattr(passenger, "deleted_at", None) is not None:
                    continue
                subject = f"[CoRide] Trip cancelled ({trip.departure_city} → {trip.arrival_city})"
                body = render_to_string(
                    "vehicles/emails/trip_cancelled_passenger.txt",
                    {
                        "passenger": passenger,
                        "trip": trip,
                        "vehicle": vehicle,
                        "reason_text": reason_text,
                    },
                )
                send_mail(subject, body, None, [passenger.email])

    return cancelled_trips, cancelled_bookings


def count_upcoming_trips_for_vehicle(vehicle):
    """Count upcoming OPEN/FULL trips on `vehicle` (used for --dry-run reporting)."""
    if not apps.is_installed("trips"):
        return 0
    from trips.models import Trip, TripStatus

    return Trip.objects.filter(
        vehicle=vehicle,
        status__in=[TripStatus.OPEN, TripStatus.FULL],
        departure_datetime__gt=timezone.now(),
    ).count()
