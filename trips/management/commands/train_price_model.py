"""python manage.py train_price_model [--dry-run]          (Sprint 3 · story 3.7)

Trains the price suggestion again and writes trips/ai/models/price_model.json. Worth running from
time to time: the finished trips of the site are part of what it learns from.
"""
from django.core.management.base import BaseCommand

from trips.ai import training


class Command(BaseCommand):
    help = "Train the model that suggests a fair price per seat."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Measure only, keep the current model.")

    def handle(self, *args, **options):
        known, report = training.train()
        for name, value in report.items():
            self.stdout.write(f"{name}: {value}")
        self.stdout.write(f"weights: {known['weights']}")
        if options["dry_run"]:
            self.stdout.write("Dry run: the model was not changed.")
            return
        training.save(known)
        self.stdout.write(self.style.SUCCESS("Saved price_model.json."))
