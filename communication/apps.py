"""Module 5 - Communication et avis  ·  Owner: Ahmed Ridha Lazhari  ·  Branch: Gestion-Communication"""
from django.apps import AppConfig


class CommunicationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "communication"
    verbose_name = "Communication et avis"

    def ready(self):
        from . import signals  # noqa: F401  (Sprint 2 · 5.4 real-time events)
