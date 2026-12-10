"""Demo data for the Sprint 2 validation:  python manage.py seed_communication_sprint2

Works after `seed_all --reset` (accounts @coride.tn, password Demo12345!). Adds what the
Communication part of the Sprint 2 demo needs:
  * 5.4  Leila gets a finished trip with two more reviews (Ines, Karim), so she has 4 reviews
         and her average rating shows on "My profile" (it shows from 3 reviews)
  * 5.4  the chat of that trip is a normal conversation: open it as sami / leila in two
         browsers to show the real-time messages
  * 6.1  more reviews for the Review moderation page and its CSV / Excel / PDF exports
Nour -> Amine is still left unreviewed by seed_all, to show the review form live.
Safe to run twice.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from communication.identity import participant_for_user
from communication.models import Conversation, Review
from reservations.services import accept_request, book_seats
from trips.models import Stop, Trip
from trips.services import complete_trip
from vehicles.models import Vehicle

MARK = "Sprint 2 demo · reviews"


class Command(BaseCommand):
    help = "Create a finished, reviewed trip for Leila so her average rating shows (Sprint 2 demo)."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()
        try:
            leila, ines, karim = (User.objects.get(email=f"{n}@coride.tn") for n in ("leila", "ines", "karim"))
        except User.DoesNotExist as error:
            raise CommandError("Run `python manage.py seed_all --reset` first.") from error

        trip = Trip.objects.filter(driver=leila, notes=MARK).first()
        if trip is None:
            vehicle = Vehicle.objects.filter(owner=leila, status=Vehicle.VehicleStatus.ACCEPTED).first()
            if vehicle is None:
                raise CommandError("Leila has no accepted vehicle: run `seed_all --reset` first.")
            trip = Trip.objects.create(
                driver=leila, vehicle=vehicle, departure_city="Tunis", arrival_city="Hammamet",
                departure_datetime=timezone.now() + timedelta(days=2), seats=3,
                price_per_seat="7.50", notes=MARK)
            Stop.objects.create(trip=trip, city="Grombalia", order=1)
            bookings = []
            for passenger in (ines, karim):
                reservation = book_seats(passenger, trip.pk, 1)
                accept_request(reservation.pk, leila)
                bookings.append(reservation)
            # the trip left yesterday, then the driver marked it completed (reviews unlock)
            left = timezone.now() - timedelta(hours=26)
            Trip.objects.filter(pk=trip.pk).update(departure_datetime=left)
            Conversation.objects.filter(trip_reference=str(trip.pk)).update(departure_at=left)
            complete_trip(trip.pk, leila)

        reviews = (
            (ines, leila, 5, "Very smooth drive and a clean car."),
            (karim, leila, 4, "Friendly and on time, good conversation."),
            (leila, ines, 5, "Great passenger, ready on time."),
        )
        for reviewer, target, rating, comment in reviews:
            conversation = Conversation.objects.filter(
                trip_reference=str(trip.pk), passenger=reviewer if reviewer != leila else target).first()
            if conversation is None:
                continue
            Review.objects.get_or_create(
                trip_reference=str(trip.pk), reviewer=reviewer, target=target,
                defaults=dict(conversation=conversation, rating=rating, comment=comment,
                              reviewer_participant=participant_for_user(reviewer),
                              target_participant=participant_for_user(target)))

        count = Review.objects.filter(target=leila).count()
        self.stdout.write(self.style.SUCCESS(
            f"Communication Sprint 2 demo ready: Leila has {count} reviews (average shows on her profile). "
            "Log in as leila@coride.tn -> My profile; admin@coride.tn -> Review moderation -> exports. "
            "Password: Demo12345!"))
