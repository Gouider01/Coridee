"""python manage.py make_sample_documents [folder]        (Sprint 3 · story 2.6 · for the demo)

Makes an invented license, registration document and insurance certificate (marked SPECIMEN), in
French and in Arabic, to show how the vehicle form is filled in. Default folder: media/samples (never committed).
"""
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from vehicles.ai.samples import ARABIC_FOLDER, draw, sample_lines


class Command(BaseCommand):
    help = "Make six invented documents to try the automatic reading."

    def add_arguments(self, parser):
        parser.add_argument("folder", nargs="?", default=str(Path(settings.MEDIA_ROOT) / "samples"))

    def handle(self, *args, **options):
        folder = Path(options["folder"])
        folder.mkdir(parents=True, exist_ok=True)
        for kind, rows in sample_lines().items():
            draw(rows).save(folder / f"{kind.lower()}.png")
        for picture in ARABIC_FOLDER.glob("*.png"):
            shutil.copy(picture, folder / f"{picture.stem}_arabic.png")
        self.stdout.write(self.style.SUCCESS(f"6 documents ready in {folder}"))
