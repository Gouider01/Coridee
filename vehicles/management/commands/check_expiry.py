"""Module 2 - Vehicles · Sprint 2 · story 2.5  ·  Owner: Abdallah Salhi

Check vehicle documents expiring in 30 days, 7 days, or already expired,
update statuses accordingly, and send reminder e-mails to vehicle owners.

Usage:
    python manage.py check_expiry
    python manage.py check_expiry --dry-run
    python manage.py check_expiry --force
"""
from django.core.management.base import BaseCommand

from vehicles.emails import check_vehicle_expiries


class Command(BaseCommand):
    help = "Send 30-day / 7-day / expired document alerts to drivers and update expired vehicle statuses."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Preview which alerts would be sent without sending e-mails or changing statuses.",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Re-send alerts even if a reminder for the current threshold was already sent.",
        )
        parser.add_argument(
            "--base-url",
            default="",
            help="Optional base URL prefix for links in the e-mail (e.g. http://127.0.0.1:8000).",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        force = options["force"]
        base_url = options["base_url"]

        summary = check_vehicle_expiries(
            dry_run=dry_run,
            force=force,
            base_url=base_url,
        )

        prefix = "[DRY RUN] " if dry_run else ""
        for event in summary["events"]:
            self.stdout.write(
                f"{prefix}{event['vehicle']} -> {event['owner']} | "
                f"{event['document']} ({event['level']}, {event['days']}d)"
            )

        self.stdout.write(
            self.style.SUCCESS(
                f"{prefix}Checked {summary['vehicles_checked']} vehicle(s): "
                f"{summary['emails_sent']} e-mail(s) sent "
                f"(30d={summary['alerts_30']}, 7d={summary['alerts_7']}, expired={summary['alerts_expired']}), "
                f"{summary['vehicles_marked_expired']} vehicle(s) marked Documents expired, "
                f"{summary['trips_cancelled']} upcoming trip(s) cancelled."
            )
        )
