"""Accounts for the Sprint 3 demo of the Users module (story 1.9). Run it after seed_all:

    python manage.py seed_users_sprint3

Four accounts to compare on /users/manage/risk/, password Demo12345!. Their scores are really
computed by the model: nothing is written here. For the face check (1.8), sign up during the
demo with your own photos: no real person's photo belongs in the repository.
"""
from datetime import date, timedelta

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from communication.management.commands.seed_vehicles import png_bytes
from users.ai.risk import assess
from users.models import User

PASSWORD = "Demo12345!"
# e-mail, first name, last name, phone, city, days since sign-up, e-mail confirmed, ID number
ACCOUNTS = [
    ("xk49qz81@yopmail.com", "Azertyui", "Test", "90100200", "", 0, False, "09876501"),            # throwaway
    ("marwen.new@coride.tn", "Marwen", "Trabelsi", "90100201", "Gabès", 1, True, None),             # suspended, comes back
    ("walid.gharbi@coride.tn", "Walid", "Gharbi", "90100202", "Tunis", 2, False, "09876503"),          # to look at
    ("salma.feki@coride.tn", "Salma", "Feki", "90100203", "Sfax", 40, True, "09876504"),            # honest
]


class Command(BaseCommand):
    help = "Create the demo accounts of the fake-account check (Sprint 3)."

    @transaction.atomic
    def handle(self, *args, **options):
        marwen = User.objects.filter(email="marwen@coride.tn", account_status=User.AccountStatus.SUSPENDED).first()
        if marwen is None or not marwen.id_document_number:
            raise CommandError("Run `python manage.py seed_all --reset` first.")
        people = []
        for email, first, last, phone, city, days, confirmed, number in ACCOUNTS:
            user = User.objects.filter(email=email).first()
            if user is None:
                user = User.objects.create_user(email, PASSWORD, first_name=first, last_name=last, phone_number=phone,
                                                city=city, date_of_birth=date(1996, 3, 9), id_document_type="CIN")
                user.id_document_image.save("id.png", ContentFile(png_bytes((200, 200, 215))), save=False)
                user.selfie.save("selfie.png", ContentFile(png_bytes((150, 120, 100))), save=False)
            user.id_document_number = number or marwen.id_document_number      # the same ID number: he comes back
            user.email_confirmed = confirmed
            user.date_joined = timezone.now() - timedelta(days=days)
            user.save()
            people.append(user)
        for user, risk in assess(people):
            self.stdout.write(f"{risk.score:3} {risk.label:6} {user.email}")
        self.stdout.write(self.style.SUCCESS("Open /users/manage/risk/ as admin@coride.tn"))
