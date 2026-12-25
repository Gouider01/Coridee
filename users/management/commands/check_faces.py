"""Compare the selfie and the ID photo of the accounts that were never checked (story 1.8).

    python manage.py check_faces          # only the accounts not checked yet
    python manage.py check_faces --all    # every account, e.g. after changing the limits
"""
from collections import Counter

from django.core.management.base import BaseCommand

from users.ai.faces import FaceResult
from users.queries import members


class Command(BaseCommand):
    help = "Run the AI face check on the accounts that were never checked."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="check every account again")

    def handle(self, *args, **options):
        people = members().exclude(id_document_image__in=["", None]).exclude(selfie__in=["", None])
        if not options["all"]:
            people = people.filter(face_result__in=["", FaceResult.ERROR])
        results = Counter(person.check_faces() for person in people)
        for result, count in results.most_common():
            self.stdout.write(f"{FaceResult(result).label}: {count}")
        self.stdout.write(self.style.SUCCESS(f"{sum(results.values())} account(s) checked."))
