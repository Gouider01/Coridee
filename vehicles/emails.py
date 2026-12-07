"""Module 2 - Vehicles · Sprint 2 · story 2.5  ·  Owner: Abdallah Salhi

Document expiry checks (30 days, 7 days, and expired) and e-mail notifications.
In development, Django's console EmailBackend prints every sent e-mail to the terminal.
"""
from datetime import date

from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import Document, Vehicle
from .services import cancel_upcoming_trips_for_vehicle, count_upcoming_trips_for_vehicle

ALERT_FIELD_BY_LEVEL = {
    "30_days": "alert_30_sent_at",
    "7_days": "alert_7_sent_at",
    "expired": "expired_alert_sent_at",
}

LEVEL_LABELS = {
    "30_days": "Expires within 30 days",
    "7_days": "Urgent: expires within 7 days",
    "expired": "Expired",
}


def classify_document_expiry(doc, today=None):
    """Classify a document into 'expired', '7_days', '30_days', or None."""
    if not doc.expiry_date:
        return None
    today = today or date.today()
    days = (doc.expiry_date - today).days
    if days < 0:
        return "expired"
    if days <= 7:
        return "7_days"
    if days <= 30:
        return "30_days"
    return None


def send_expiry_alert(vehicle, alerts, base_url=""):
    """Send a single consolidated expiry warning e-mail for a vehicle."""
    edit_path = reverse("vehicles:edit", args=[vehicle.pk])
    edit_url = f"{base_url.rstrip('/')}{edit_path}" if base_url else edit_path

    has_expired = any(item["level"] == "expired" for item in alerts)
    has_urgent = any(item["level"] == "7_days" for item in alerts)
    if has_expired:
        prefix = "Action required: expired document(s)"
    elif has_urgent:
        prefix = "Urgent reminder: document(s) expiring within 7 days"
    else:
        prefix = "Reminder: document(s) expiring within 30 days"

    subject = f"[CoRide] {prefix} · {vehicle.brand} {vehicle.model} ({vehicle.plate_number})"
    body = render_to_string(
        "vehicles/emails/expiry_alert.txt",
        {
            "owner": vehicle.owner,
            "vehicle": vehicle,
            "alerts": alerts,
            "edit_url": edit_url,
            "has_expired": has_expired,
        },
    )
    send_mail(subject, body, None, [vehicle.owner.email])


@transaction.atomic
def check_vehicle_expiries(dry_run=False, force=False, today=None, base_url=""):
    """Scan non-refused vehicles for 30-day, 7-day, and expired documents.

    - Marks expired documents as EXPIRED and their vehicle as DOCUMENTS_EXPIRED.
    - Sends at most one reminder per vehicle per threshold unless force=True.
    """
    today = today or date.today()
    now = timezone.now()

    vehicles = (
        Vehicle.objects.select_related("owner")
        .prefetch_related("documents")
        .filter(owner__deleted_at__isnull=True)
        .exclude(status=Vehicle.VehicleStatus.REFUSED)
    )

    summary = {
        "vehicles_checked": 0,
        "emails_sent": 0,
        "alerts_30": 0,
        "alerts_7": 0,
        "alerts_expired": 0,
        "vehicles_marked_expired": 0,
        "trips_cancelled": 0,
        "passengers_notified": 0,
        "events": [],
    }

    for vehicle in vehicles:
        summary["vehicles_checked"] += 1
        has_expired_doc = False
        alerts_to_send = []

        for doc in vehicle.documents.all():
            level = classify_document_expiry(doc, today=today)
            if not level:
                continue

            days = (doc.expiry_date - today).days
            if level == "expired":
                has_expired_doc = True
                if not dry_run and doc.status != Document.DocumentStatus.EXPIRED:
                    doc.status = Document.DocumentStatus.EXPIRED
                    doc.save(update_fields=["status", "updated_at"])

            sent_field = ALERT_FIELD_BY_LEVEL[level]
            already_sent = getattr(doc, sent_field) is not None
            if force or not already_sent:
                alerts_to_send.append(
                    {
                        "doc": doc,
                        "level": level,
                        "label": LEVEL_LABELS[level],
                        "days": days,
                        "days_abs": abs(days),
                    }
                )

        if has_expired_doc and vehicle.status != Vehicle.VehicleStatus.DOCUMENTS_EXPIRED:
            summary["vehicles_marked_expired"] += 1
            if dry_run:
                summary["trips_cancelled"] += count_upcoming_trips_for_vehicle(vehicle)
            else:
                vehicle.status = Vehicle.VehicleStatus.DOCUMENTS_EXPIRED
                vehicle.save(update_fields=["status", "updated_at"])
                trips_cancelled, bookings_cancelled = cancel_upcoming_trips_for_vehicle(
                    vehicle, reason_key="expired"
                )
                summary["trips_cancelled"] += trips_cancelled
                summary["passengers_notified"] += bookings_cancelled
        elif has_expired_doc and not dry_run:
            trips_cancelled, bookings_cancelled = cancel_upcoming_trips_for_vehicle(
                vehicle, reason_key="expired"
            )
            summary["trips_cancelled"] += trips_cancelled
            summary["passengers_notified"] += bookings_cancelled

        if not alerts_to_send or not vehicle.owner.email:
            continue

        if not dry_run:
            send_expiry_alert(vehicle, alerts_to_send, base_url=base_url)

        summary["emails_sent"] += 1
        for item in alerts_to_send:
            level = item["level"]
            if level == "30_days":
                summary["alerts_30"] += 1
            elif level == "7_days":
                summary["alerts_7"] += 1
            else:
                summary["alerts_expired"] += 1

            if not dry_run:
                doc = item["doc"]
                setattr(doc, ALERT_FIELD_BY_LEVEL[level], now)
                doc.save(update_fields=[ALERT_FIELD_BY_LEVEL[level], "updated_at"])

            summary["events"].append(
                {
                    "vehicle": vehicle.plate_number,
                    "owner": vehicle.owner.email,
                    "document": item["doc"].get_document_type_display(),
                    "level": level,
                    "days": item["days"],
                }
            )

    return summary
