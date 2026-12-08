"""Demo data for the Sprint 2 validation:  python manage.py seed_trips_sprint2

Run it after `seed_all --reset` (accounts @coride.tn, password Demo12345!). Adds open
trips from the demo drivers, so the Module 3 Sprint 2 stories have something to show:
  * 3.5  more than 10 bookable trips (2 pages for sami), prices from 6 to 48 TND,
         departures spread over the next 6 weeks, several with stops
  * 3.6  long routes with stops for the map, and one stop that is not in our list of
         cities (Bouficha) to show the "Not on the map" note
  * 6.1  enough trips for the admin list to have 2 pages and full exports
Safe to run twice (a trip that already exists is not created again).
"""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from trips.models import Stop, Trip
from vehicles.models import Vehicle

# driver, from, to, in (days, hour), seats, price, stops
TRIPS = [
    ("leila@coride.tn", "Tunis", "Hammamet", (1, 8), 3, "7.00", []),
    ("youssef@coride.tn", "Sousse", "Monastir", (1, 17), 3, "6.00", []),
    ("amine@coride.tn", "Tunis", "Bizerte", (2, 7), 4, "8.50", []),
    ("rania@coride.tn", "Ariana", "Nabeul", (2, 18), 3, "9.00", ["Grombalia"]),
    ("leila@coride.tn", "Tunis", "Kairouan", (3, 9), 4, "15.00", ["Enfidha"]),
    ("youssef@coride.tn", "Sfax", "Djerba", (4, 8), 3, "24.00", ["Gabès", "Médenine"]),
    ("amine@coride.tn", "Tunis", "Tabarka", (5, 10), 4, "20.00", ["Béja", "Ain Draham"]),
    ("rania@coride.tn", "Sousse", "Tunis", (6, 16), 3, "13.00", ["Bouficha"]),
    ("leila@coride.tn", "Tunis", "Tozeur", (8, 6), 4, "45.00", ["Kairouan", "Gafsa"]),
    ("youssef@coride.tn", "Monastir", "Sfax", (9, 14), 4, "14.50", ["Mahdia", "El Jem"]),
    ("amine@coride.tn", "La Marsa", "Kelibia", (11, 9), 4, "12.00", ["Nabeul"]),
    ("rania@coride.tn", "Gabès", "Tunis", (13, 7), 3, "35.00", ["Sfax", "Sousse"]),
    ("leila@coride.tn", "Tunis", "Le Kef", (16, 8), 4, "18.00", ["Testour"]),
    ("youssef@coride.tn", "Tunis", "Douz", (20, 5), 4, "48.00", ["Sousse", "Sfax", "Gabès", "Kébili"]),
    ("amine@coride.tn", "Bizerte", "Sousse", (27, 9), 4, "19.50", ["Tunis", "Hammamet"]),
    ("rania@coride.tn", "Sfax", "Kerkennah", (40, 10), 3, "10.00", []),
]


class Command(BaseCommand):
    help = "Create the open trips used to show the Sprint 2 filters, pagination, map and exports."

    def handle(self, *args, **options):
        vehicles = {}
        for v in Vehicle.objects.filter(status=Vehicle.VehicleStatus.ACCEPTED).select_related("owner"):
            vehicles.setdefault(v.owner.email, v)
        missing = sorted({email for email, *_ in TRIPS} - set(vehicles))
        if missing:
            raise CommandError(f"No validated vehicle for {', '.join(missing)}. "
                               "Run `python manage.py seed_all --reset` first.")

        today = timezone.localtime().replace(minute=0, second=0, microsecond=0)
        created = 0
        for email, dep, arr, (days, hour), seats, price, stops in TRIPS:
            vehicle = vehicles[email]
            trip, new = Trip.objects.get_or_create(
                driver=vehicle.owner, departure_city=dep, arrival_city=arr, price_per_seat=price,
                defaults=dict(vehicle=vehicle, departure_datetime=(today + timedelta(days=days)).replace(hour=hour),
                              seats=min(seats, vehicle.seats)))
            if new:
                created += 1
                for position, city in enumerate(stops, start=1):
                    Stop.objects.create(trip=trip, city=city, order=position)

        self.stdout.write(self.style.SUCCESS(
            f"Sprint 2 trips demo ready: {created} new trips ({Trip.objects.count()} in all). "
            "Log in as sami@coride.tn (search: filters, 2 pages, map) or admin@coride.tn "
            "(/trips/manage/: filters, exports). Password: Demo12345!"))
