"""Install the language model of the help chatbot (story 1.10) and of the insult filter (5.5): once per computer, 127 MB."""
from django.core.management.base import BaseCommand, CommandError

from users.ai import sentences


class Command(BaseCommand):
    help = "Download the language model of the help chatbot (once, 127 MB)."

    def handle(self, *args, **options):
        try:
            sentences.download(self.stdout.write)
        except (OSError, ValueError) as error:
            raise CommandError(f"The model could not be installed: {error}")
        self.stdout.write(self.style.SUCCESS("The help chatbot and the insult filter are ready."))
