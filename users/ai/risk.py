"""Module 1 - User management · Sprint 3 · story 1.9  ·  Owner: Alaaeddine Guouider

How likely is it that an account is fake? A score from 0 to 100, with its reasons.

The model is a logistic regression trained by `python manage.py train_risk_model`. Its
weights are in models/risk_model.json. The score is computed here from these weights:

    score = 100 x sigmoid(intercept + weight_1 x signal_1 + weight_2 x signal_2 + …)

so each signal's part in the score is known exactly and can be shown to the administrator.
The score is computed when a page needs it and never stored: it is always up to date.
It only advises: no account is ever blocked by the model.
"""
import json
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

from django.db.models import Count
from django.utils import timezone

from .faces import FaceResult

MODEL_FILE = Path(__file__).resolve().parent / "models" / "risk_model.json"

HIGH_FROM, MEDIUM_FROM = 70, 35
LEVELS = [("high", "High"), ("medium", "Medium"), ("low", "Low")]
NEW_ACCOUNT_DAYS = 7

# signal -> what the administrator reads. The order is the order of the model's weights.
SIGNALS = {
    "id_reused": "The ID number is also used by another account",
    "id_suspended": "The ID number belongs to a suspended account",
    "face_mismatch": "The selfie and the ID photo show different faces",
    "face_unsure": "The selfie and the ID photo are hard to compare",
    "same_photo": "The same photo was sent as ID and as selfie",
    "no_face": "No face was found on the ID photo or on the selfie",
    "no_documents": "The ID photo or the selfie is missing",
    "email_unconfirmed": "The e-mail address is not confirmed",
    "email_disposable": "The e-mail address is a disposable one",
    "email_random": "The e-mail address looks randomly generated",
    "email_other_name": "The e-mail address does not contain the person's name",
    "odd_name": "The name does not look like a real name",
    "new_account": f"The account is less than {NEW_ACCOUNT_DAYS} days old",
    "no_profile_photo": "There is no profile photo",
    # Reassuring signals: their weight is negative.
    "face_match": "The selfie matches the ID photo",
    "verified": "An administrator verified the identity",
}

DISPOSABLE_DOMAINS = {
    "10minutemail.com", "dispostable.com", "fakeinbox.com", "getnada.com", "guerrillamail.com", "mailinator.com",
    "maildrop.cc", "mohmal.com", "moakt.com", "sharklasers.com", "temp-mail.org", "tempmail.com", "throwawaymail.com",
    "trashmail.com", "yopmail.com", "yopmail.fr",
}
KEYBOARD_RUNS = ("azerty", "qwerty", "qsdf", "asdf", "wxcv", "zxcv", "uiop", "hjkl", "abcd")
FAKE_WORDS = {"test", "testing", "fake", "admin", "user", "anonymous", "unknown", "nobody", "xxx", "aaa"}


# --------------------------------------------------------------------------- #
# Reading an account
# --------------------------------------------------------------------------- #
def _plain(text):
    """'Gabès' -> 'gabes'."""
    text = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def looks_odd(name):
    """'Azertyuiop', 'Xxxx', 'Test', 'Bcdfgh'. Names in Arabic letters are never judged."""
    for word in re.split(r"[ '\-]+", _plain(name)):
        if not word or not word.isascii():
            continue
        if (word in FAKE_WORDS or any(run in word for run in KEYBOARD_RUNS)
                or re.search(r"(.)\1\1", word) or re.search(r"[^aeiouy]{5}", word)
                or (len(word) >= 4 and not re.search(r"[aeiouy]", word))):
            return True
    return False


def email_looks_random(email):
    """'xk49qz81@…', '8374652@…'. A birth year at the end ('sami.1998@…') is normal."""
    local = _plain(email.split("@")[0])
    digits = sum(c.isdigit() for c in local)
    letters = re.sub(r"[^a-z]", "", local)
    return (digits >= 5 or bool(re.search(r"\d[a-z]+\d", local))
            or bool(re.search(r"[^aeiouy]{6}", letters)) or (len(letters) >= 5 and not re.search(r"[aeiouy]", letters)))


def email_has_name(user):
    local = re.sub(r"[^a-z]", "", _plain(user.email.split("@")[0]))
    words = [w for w in re.split(r"[ '\-]+", _plain(f"{user.first_name} {user.last_name}")) if len(w) >= 3]
    if not any(w.isascii() for w in words):
        return True                                  # an Arabic name cannot be compared with an e-mail
    return any(w[:5] in local for w in words)


def read_signals(user, id_uses=None, suspended_ids=()):
    """{signal: 0 or 1}. `id_uses` and `suspended_ids` describe the ID numbers of the other accounts."""
    number, face = user.id_document_number, user.face_result
    R = FaceResult
    signals = {
        "id_reused": bool(number) and (id_uses or {}).get(number, 0) > 1,
        "id_suspended": bool(number) and number in suspended_ids and not user.is_suspended,
        "face_mismatch": face == R.NO_MATCH,
        "face_unsure": face == R.UNSURE,
        "same_photo": face == R.SAME_PHOTO,
        "no_face": face in (R.NO_FACE_ID, R.NO_FACE_SELFIE),
        "no_documents": not (user.id_document_image and user.selfie),
        "email_unconfirmed": not user.email_confirmed,
        "email_disposable": user.email.split("@")[-1].lower() in DISPOSABLE_DOMAINS,
        "email_random": email_looks_random(user.email),
        "email_other_name": not email_has_name(user),
        "odd_name": looks_odd(user.first_name) or looks_odd(user.last_name),
        "new_account": user.date_joined > timezone.now() - timedelta(days=NEW_ACCOUNT_DAYS),
        "no_profile_photo": not user.profile_photo,
        "face_match": face == R.MATCH,
        "verified": user.identity_verified,
    }
    return {name: int(value) for name, value in signals.items()}


# --------------------------------------------------------------------------- #
# The model
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def load_model():
    model = json.loads(MODEL_FILE.read_text(encoding="utf-8"))
    if list(model["weights"]) != list(SIGNALS):
        raise RuntimeError("risk_model.json does not fit risk.py: run `python manage.py train_risk_model`.")
    return model


@dataclass
class Risk:
    score: int                 # 0 to 100
    reasons: list              # what raises the score, strongest first
    reassuring: list           # what lowers it

    @property
    def level(self):
        return "high" if self.score >= HIGH_FROM else "medium" if self.score >= MEDIUM_FROM else "low"

    @property
    def label(self):
        return dict(LEVELS)[self.level]


def score_signals(signals):
    model = load_model()
    parts = {name: model["weights"][name] * value for name, value in signals.items() if value}
    total = model["intercept"] + sum(parts.values())
    ordered = sorted(parts, key=lambda name: -abs(parts[name]))
    return Risk(
        score=round(100 / (1 + math.exp(-total))),
        reasons=[SIGNALS[n] for n in ordered if parts[n] > 0],
        reassuring=[SIGNALS[n] for n in ordered if parts[n] < 0],
    )


def assess(people):
    """[(user, Risk), …] in the same order. One extra pair of queries for the whole list."""
    from ..models import User

    people = list(people)
    numbers = {p.id_document_number for p in people if p.id_document_number}
    others = User.objects.filter(deleted_at__isnull=True, id_document_number__in=numbers).order_by()
    id_uses = dict(others.values_list("id_document_number").annotate(n=Count("pk")))
    suspended = set(others.filter(account_status=User.AccountStatus.SUSPENDED)
                    .values_list("id_document_number", flat=True))
    return [(p, score_signals(read_signals(p, id_uses, suspended))) for p in people]


def assess_one(user):
    return assess([user])[0][1]
