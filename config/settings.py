"""
CoRide - Django settings.

Shared by the whole team. Change this file only through a pull request to main.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Security -------------------------------------------------------------
# For production, set DJANGO_SECRET_KEY and DJANGO_DEBUG=0 in the environment.
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "django-insecure-coride-dev-key-change-me-in-production",
)
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"
ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,testserver").split(",")

# --- Applications ---------------------------------------------------------
INSTALLED_APPS = [
    "daphne",  # Sprint 2 · 5.4: runserver serves HTTP + WebSockets (must stay first)
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # CoRide modules (one per team member)
    "users.apps.UsersConfig",                  # Module 1 - Gestion des utilisateurs
    "vehicles.apps.VehiclesConfig",            # Module 2 - Gestion des vehicules
    "trips.apps.TripsConfig",                  # Module 3 - Gestion des trajets
    "reservations.apps.ReservationsConfig",    # Module 4 - Gestion des reservations
    "communication.apps.CommunicationConfig",  # Module 5 - Communication et avis
    "channels",                                # Sprint 2 · 5.4 real-time chat
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

# Sprint 2 · story 5.4 · real-time chat (Django Channels). In-memory layer: one
# server process, nothing to install. Several processes would need Redis.
ASGI_APPLICATION = "config.asgi.application"
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "config.context_processors.navigation",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# --- Database -------------------------------------------------------------
# SQLite for development: every member runs `python manage.py migrate` locally.
# Never commit db.sqlite3.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# --- Authentication -------------------------------------------------------
AUTH_USER_MODEL = "users.User"
LOGIN_URL = "users:login"
LOGIN_REDIRECT_URL = "users:profile"

# E-mails (Module 1, Sprint 2: password reset 1.5, e-mail confirmation 1.4).
# Development: e-mails are printed in the terminal that runs the server. No SMTP.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = "CoRide <no-reply@coride.tn>"
PASSWORD_RESET_TIMEOUT = 3600          # reset links are valid 1 hour
LOGOUT_REDIRECT_URL = "home"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Internationalisation -------------------------------------------------
LANGUAGE_CODE = "en"
TIME_ZONE = "Africa/Tunis"
USE_I18N = True
USE_TZ = True

# --- Static and media files ----------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# Identity documents (ID photos, selfies) are stored here, outside MEDIA_ROOT,
# and served only through a permission-checked view. Never commit this folder.
PRIVATE_MEDIA_ROOT = BASE_DIR / "private_media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- CoRide business rules (shared constants) -----------------------------
CORIDE = {
    "MIN_AGE": 18,  # Module 1: users must be adults
}

# --- Module 5 - Communication ---------------------------------------------
# Words refused in messages/reviews (comma separated), e.g. "word1,word2".
COMMUNICATION_BLOCKED_TERMS = os.environ.get("CORIDE_BLOCKED_TERMS", "")
# Story 5.5: the AI insult filter also reads messages and reviews (False: the list above only).
COMMUNICATION_AI_FILTER = True
# WebRTC servers for voice calls. Add a TURN server in production.
COMMUNICATION_ICE_SERVERS = [{"urls": "stun:stun.l.google.com:19302"}]

# Map tiles (story 3.6): OpenStreetMap blocks tile requests that carry no Referer.
# Django's default "same-origin" strips it; this sends only the site origin to other sites.
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
