"""Demo data for the Sprint 2 validation:  python manage.py seed_reservations_sprint2

Works after `seed_all --reset` (accounts @coride.tn, password Demo12345!); missing accounts are
created. Adds what the Sprint 2 demo needs, so nothing has to be waited for:
  * 4.4  a trip leaving in ~1 hour with an ACCEPTED booking  -> log in as sami, open the QR ticket,
         then log in as leila and scan / confirm it
  * 4.5  a trip that left 3 hours ago with an ACCEPTED booking -> leila can mark a no-show
         and nour already has 2 old no-shows (one more = booking suspended)
  * 6.1  bookings in every status, so the filters, pagination and exports have something to show
Safe to run twice.
"""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone

from reservations.models import Reservation, ReservationStatus
from trips.models import Trip

S = ReservationStatus


class Command(BaseCommand):
    help = "Create the demo bookings used to show QR tickets, no-shows and exports."

    def handle(self, *args, **options):
        User = get_user_model()

        def person(first, last, kind, phone):
            user, created = User.objects.get_or_create(
                email=f"{first.lower()}@coride.tn",
                defaults=dict(first_name=first, last_name=last, user_type=kind, phone_number=phone,
                              identity_verified=True, is_staff=(kind == "ADMINISTRATOR")),
            )
            if created:
                user.set_password("Demo12345!")
                user.save()
            return user

        person("Admin", "CoRide", "ADMINISTRATOR", None)
        leila = person("Leila", "Khemiri", "DRIVER", "22111222")
        youssef = person("Youssef", "Haddad", "DRIVER", "23222333")
        sami = person("Sami", "Ben Salah", "PASSENGER", "24333444")
        nour = person("Nour", "Bouzid", "PASSENGER", "25444555")
        now = timezone.now().replace(second=0, microsecond=0)

        def trip(key, driver, dep, arr, when, seats, price):
            """One demo trip per key (found by its note), moved to `when` each time the seed runs."""
            mark = f"sprint2-demo:{key}"
            found = Trip.objects.filter(notes=mark).first()
            if found is None:
                return Trip.objects.create(driver=driver, departure_city=dep, arrival_city=arr,
                                           departure_datetime=when, seats=seats, price_per_seat=price, notes=mark)
            Trip.objects.filter(pk=found.pk).update(departure_datetime=when)
            found.refresh_from_db()
            return found

        def booking(t, passenger, seats, status, **times):
            r, created = Reservation.objects.get_or_create(
                trip=t, passenger=passenger, status=status,
                defaults=dict(seats=seats, ticket_code=_code(t, passenger) if status in _WITH_TICKET else "", **times),
            )
            if created and status in _HOLDING:
                t.remaining_seats = max(t.remaining_seats - seats, 0)
                t.status = "FULL" if t.remaining_seats == 0 else t.status
                t.save(update_fields=["remaining_seats", "status"])
            return r

        # 4.4 · leaves in ~1 hour: the boarding window (2 h before departure) is already open.
        soon = trip("soon", leila, "Tunis", "Nabeul", now + timedelta(hours=1), 3, "9.00")
        booking(soon, sami, 1, S.ACCEPTED)

        # 4.5 · left 3 hours ago: the driver can mark the no-show of an accepted passenger.
        left = trip("left", youssef, "Sfax", "Gabès", now - timedelta(hours=3), 3, "15.00")
        booking(left, sami, 1, S.ACCEPTED)
        booking(left, nour, 1, S.BOARDED, boarded_at=now - timedelta(hours=3))

        # 4.5 · history: nour already missed two trips (a third one suspends her bookings).
        for days_ago in (12, 30):
            old = trip(f"old{days_ago}", leila, "Tunis", "Hammamet", now - timedelta(days=days_ago), 3, "8.00")
            booking(old, nour, 1, S.NO_SHOW, no_show_at=now - timedelta(days=days_ago) + timedelta(hours=1))

        # 6.1 · variety for filters / pagination / exports
        for k, (dep, arr) in enumerate([("Tunis", "Bizerte"), ("Sousse", "Monastir"), ("Tunis", "Kairouan"),
                                        ("Sfax", "Sousse"), ("Nabeul", "Tunis"), ("Gafsa", "Tozeur")]):
            t = trip(f"mix{k}", leila if k % 2 == 0 else youssef, dep, arr, now + timedelta(days=4 + k), 4, f"{6 + k}.50")
            passenger = sami if k % 2 == 0 else nour
            status = (S.PENDING, S.ACCEPTED, S.REFUSED, S.CANCELLED, S.PENDING, S.ACCEPTED)[k]
            booking(t, passenger, 1 + k % 2, status)

        self.stdout.write(self.style.SUCCESS(
            "Sprint 2 demo ready (password Demo12345!).\n"
            "  QR ticket : log in as sami@coride.tn -> My bookings -> Ticket (Tunis -> Nabeul)\n"
            "  Scan      : log in as leila@coride.tn -> Scan a ticket -> type the code or open the QR link\n"
            "  No-show   : log in as youssef@coride.tn -> Requests received -> No-show (Sfax -> Gabès, sami)\n"
            "  Penalty   : nour@coride.tn has 2 no-shows; mark one more and her bookings are suspended\n"
            "  Exports   : log in as admin@coride.tn -> /reservations/manage/ -> CSV / Excel / PDF"))


_WITH_TICKET = (S.ACCEPTED, S.BOARDED, S.COMPLETED)
_HOLDING = (S.PENDING, S.ACCEPTED, S.BOARDED)


def _code(trip, passenger):
    """Stable fake ticket code (8 hex characters) so running the seed twice gives the same code."""
    return f"{(trip.pk * 7919 + passenger.pk * 104729) % 0xFFFFFFFF:08X}"
