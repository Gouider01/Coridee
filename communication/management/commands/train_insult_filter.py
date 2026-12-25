"""python manage.py train_insult_filter          (Sprint 3 · story 5.5 · for the developers only)

Trains the insult filter again after a change in communication/ai/examples.py and writes
communication/ai/models/insult_model.json. The site itself never needs this command.
Needs once: pip install pyarrow, python manage.py download_ai_models, and internet for the data.
"""
from django.core.management.base import BaseCommand, CommandError

from communication.ai import training
from users.ai import sentences


class Command(BaseCommand):
    help = "Train the insult filter for messages and reviews."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Measure only, keep the current model.")

    def handle(self, *args, **options):
        if not sentences.installed():
            raise CommandError("Run `python manage.py download_ai_models` first.")
        try:
            import pyarrow  # noqa: F401
        except ImportError:
            raise CommandError("Training reads .parquet files: pip install pyarrow")
        known, report = training.train(self.stdout.write)
        for name, figures in report.items():
            self.stdout.write(f"\n{name}")
            for key, value in figures.items():
                self.stdout.write(f"  {key}: {value}")
        if options["dry_run"]:
            self.stdout.write("Dry run: the model was not changed.")
            return
        training.save(known)
        self.stdout.write(self.style.SUCCESS(f"Saved {training.MODEL_FILE.name}."))
