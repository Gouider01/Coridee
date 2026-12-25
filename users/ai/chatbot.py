"""Module 1 - User management · Sprint 3 · story 1.10  ·  Owner: Alaaeddine Guouider

Help chatbot: it recognises what a question is about, then gives the answer the team wrote.

1. A language model turns the question into 384 numbers that describe its meaning (sentences.py).
2. A logistic regression, trained on the examples of help_topics.py, gives the probability
   of each topic.
   A question that means the same as one of the examples takes the topic of that example.
3. Sure enough: the topic's answer. Not sure: the closest topics, for the user to choose.

It cannot invent an answer, sends nothing to another company and stores no question.
"""
import logging
import threading

from django.conf import settings
from django.urls import reverse

from . import sentences
from .help_topics import FIRST_SUGGESTIONS, OFF_TOPIC, TOPICS

logger = logging.getLogger(__name__)

MAX_QUESTION = 300
SURE_FROM = 0.40       # probability of the best topic: under this, the bot offers a choice instead
VERY_SURE_FROM = 0.60  # under this, the answer comes with the next closest topics
SAME_MEANING_FROM = 0.85  # similarity (0 to 1) with an example that is enough to trust it
OTHER = "off_topic"
NOT_SUGGESTED = ("greeting", "thanks", OTHER)
BY_TITLE = {topic["title"].lower(): key for key, topic in TOPICS.items()}

_model = None
_lock = threading.Lock()


def _get_model():
    """(classifier, numbers of the examples, their topics). Trained once, at the first question."""
    global _model
    with _lock:
        if _model is None:
            import warnings

            from sklearn.linear_model import LogisticRegression

            pairs = [(text, key) for key, topic in TOPICS.items() for text in topic["examples"] + [topic["title"]]]
            pairs += [(text, OTHER) for text in OFF_TOPIC]
            texts, keys = zip(*pairs)
            with warnings.catch_warnings():
                # scikit-learn 1.10 renames C; the versions for Python 3.11 only know C.
                warnings.simplefilter("ignore", FutureWarning)
                examples = sentences.embed(list(texts))
                classifier = LogisticRegression(C=3, max_iter=3000, class_weight="balanced").fit(examples, keys)
            _model = classifier, examples, keys
    return _model


def warm_up():
    """Get the model ready in the background while the user types a first question."""
    if _model is None and sentences.installed() and not _lock.locked():
        threading.Thread(target=_get_model, daemon=True).start()


def classify(question):
    """[(topic key, probability), …], most likely first."""
    key = BY_TITLE.get(question.strip().lower())
    if key:                                          # a suggestion was clicked: nothing to guess
        return [(key, 1.0)]
    classifier, examples, keys = _get_model()
    numbers = sentences.embed([question])
    chances = dict(zip(map(str, classifier.classes_), map(float, classifier.predict_proba(numbers)[0])))
    similar = examples @ numbers[0]
    closest = int(similar.argmax())
    if similar[closest] >= SAME_MEANING_FROM:
        chances[keys[closest]] = float(similar[closest])
    return sorted(chances.items(), key=lambda pair: -pair[1])


def _limits():
    """The numbers quoted in the answers, read from the code that applies them."""
    from reservations import services as booking
    from reservations.models import MAX_SEATS_PER_BOOKING
    from trips.forms import MAX_DAYS_AHEAD
    from trips.models import MAX_STOPS

    from ..emails import CONFIRM_MAX_AGE
    from ..models import User
    return {
        "min_age": settings.CORIDE["MIN_AGE"],
        "confirm_days": int(CONFIRM_MAX_AGE // 86400), "reset_hours": settings.PASSWORD_RESET_TIMEOUT // 3600,
        "max_logins": User.MAX_FAILED_LOGINS, "lock_minutes": User.LOCK_MINUTES,
        "max_seats": MAX_SEATS_PER_BOOKING, "cancel_hours": booking.CANCEL_LIMIT_HOURS,
        "boarding_hours": booking.BOARDING_OPENS_HOURS,
        "no_show_limit": booking.NO_SHOW_LIMIT, "no_show_days": booking.NO_SHOW_WINDOW_DAYS,
        "max_stops": MAX_STOPS, "days_ahead": MAX_DAYS_AHEAD,
    }


def _about_me(key, user):
    """(sentence about the user's own account, is it a complete answer?)"""
    if user.is_authenticated and key == "verification" and not user.is_administrator:
        if user.identity_verified:
            return "Your identity is verified: your seal is on your profile.", True
        if not (user.id_document_image and user.selfie):
            return "Your ID photo or your selfie is missing: add it in My profile, Edit. ", False
        return "Your photos are waiting for an administrator. ", False
    if user.is_authenticated and key == "email_confirm":
        if user.email_confirmed:
            return f"Your address {user.email} is already confirmed.", True
        return f"Your address {user.email} is not confirmed yet. ", False
    return "", False


def suggestions(keys):
    return [TOPICS[key]["title"] for key in keys]


def first_suggestions():
    return suggestions(FIRST_SUGGESTIONS)


def answer(question, user):
    """{"answer", "link": {"text", "url"} or None, "suggestions": [questions]}"""
    try:
        ranked = classify(question)
    except Exception:
        # Usually the model is not installed. The topics still work: a click needs no model.
        logger.exception("The help chatbot could not read a question (run: python manage.py download_ai_models)")
        return {"answer": "I cannot read free questions right now. Choose a topic:", "link": None,
                "suggestions": suggestions(k for k in TOPICS if k not in NOT_SUGGESTED)}
    key, chance = ranked[0]
    close = [k for k, _ in ranked if k not in NOT_SUGGESTED]
    if key == OTHER or chance < SURE_FROM:
        return {
            "answer": "I am not sure I understood. I can only answer questions about CoRide. Did you mean one of these?",
            "link": None, "suggestions": suggestions(close[:3]),
        }
    topic = TOPICS[key]
    text, complete = _about_me(key, user)
    if not complete:
        text += topic["answer"].format(**_limits())
    link = topic["link"]
    if key == "greeting":
        others = FIRST_SUGGESTIONS
    else:
        others = [] if chance >= VERY_SURE_FROM else [k for k in close if k != key][:2]
    return {
        "answer": text,
        "link": {"text": link[0], "url": reverse(link[1])} if link else None,
        "suggestions": suggestions(others),
    }
