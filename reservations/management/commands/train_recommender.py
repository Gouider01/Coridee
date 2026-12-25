"""python manage.py train_recommender [--dry-run]          (Sprint 3 · story 4.6)

Trains the trip recommendations again and writes reservations/ai/models/recommend_model.json.
"""
from django.core.management.base import BaseCommand

from reservations.ai import training


class Command(BaseCommand):
    help = "Train the model that recommends trips to a passenger."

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
        self.stdout.write(self.style.SUCCESS("Saved recommend_model.json."))
