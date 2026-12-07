"""Module 1 - User management · Sprint 2 · story 1.4  ·  Owner: Alaaeddine Guouider

E-mail confirmation links: a signed token holding the user id and the address it was
sent to, valid 3 days. A link sent to an old address stops working after a change.
In development the e-mail is printed in the server terminal (console backend).
"""
from django.core import signing
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse

from .models import User

SALT = "users.confirm-email"
CONFIRM_MAX_AGE = 3 * 24 * 3600          # 3 days, in seconds


def confirmation_token(user):
    return signing.dumps({"u": user.pk, "e": user.email}, salt=SALT, compress=True)


def user_from_token(token):
    """The user the link was made for, or None if the link is tampered, expired or for an old address."""
    try:
        data = signing.loads(token, salt=SALT, max_age=CONFIRM_MAX_AGE)
    except signing.BadSignature:                       # SignatureExpired is a BadSignature too
        return None
    return User.objects.filter(pk=data.get("u"), email=data.get("e"), deleted_at__isnull=True).first()


def send_confirmation(request, user):
    link = request.build_absolute_uri(reverse("users:confirm_email", args=[confirmation_token(user)]))
    body = render_to_string("users/emails/confirm_email.txt", {"user": user, "link": link})
    send_mail("Confirm your CoRide e-mail address", body, None, [user.email])
