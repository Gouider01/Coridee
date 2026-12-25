"""Module 5 - Communication · Sprint 3 · story 5.5  ·  Owner: Ahmed Ridha Lazhari

Decides whether a message or a review contains an insult (French, English, Tunisian dialect in
Arabic or Latin letters). Two opinions are added:

  letters   a small model on groups of 2 to 5 letters: it knows the insulting words and also
            recognises them badly spelled ("connnard", "c0nnard", "k a l b"). Always available.
  meaning   a second small model on the sentence network installed by `download_ai_models`
            (users/ai/sentences.py): it follows the sense of the sentence. Used when installed.

A long text is judged piece by piece, so one insult cannot hide in a long polite message.
Everything runs on this computer: no message ever leaves the site.
"""
import json
import logging
import math
import re
import threading
import unicodedata
from functools import lru_cache
from pathlib import Path

logger = logging.getLogger(__name__)

MODEL_FILE = Path(__file__).resolve().parent / "models" / "insult_model.json"
GROUP_SIZES = (2, 3, 4, 5)
WORDS_PER_PIECE = 12
_warm = False
DISGUISES = str.maketrans({"0": "o", "1": "i", "@": "a", "$": "s", "!": "i"})


# --------------------------------------------------------------------------- #
# Text -> pieces -> groups of letters (the same code trains and uses the model)
# --------------------------------------------------------------------------- #
def _undisguise(word):
    """'c0nnard' -> 'connard'. 3, 5, 7 and 9 stay: they are Tunisian letters ('7mar', '9a7ba')."""
    inside = word.rstrip("!")
    if sum(c.isalpha() for c in inside) >= 3 and re.search(r"[01@$!]", inside):
        return inside.translate(DISGUISES)
    return word


def normalize(text):
    """Small letters, no accents, no disguise, at most two equal letters in a row."""
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    text = text.replace("ـ", "")                                       # Arabic stretching line
    text = " ".join(_undisguise(word) for word in text.split())
    words = ["#" if w.isdigit() else re.sub(r"(.)\1{2,}", r"\1\1", w)
             for w in re.findall(r"[^\W_]+", text)]
    joined, letters = [], []
    for word in words + [""]:                                          # "k a l b" -> "kalb"
        if len(word) == 1 and word.isalpha():
            letters.append(word)
            continue
        joined += ["".join(letters)] if len(letters) >= 3 else letters
        letters = []
        joined.append(word)
    return " ".join(filter(None, joined))


def pieces(text):
    """The sentences of `text`, the long ones cut into overlapping parts of 12 words."""
    found = []
    for sentence in re.split(r"[.!?؟;\n]+(?=\s|$)", text):
        words = sentence.split()
        step = WORDS_PER_PIECE // 2
        for start in range(0, max(len(words) - step, 1), step):
            piece = " ".join(words[start:start + WORDS_PER_PIECE])
            if normalize(piece):
                found.append(piece)
    return found


def letter_groups(text):
    """{group: weight}: every group of 2 to 5 letters of the words, spaces marking their ends."""
    groups = set()
    for word in normalize(text).split():
        word = f" {word} "
        for size in GROUP_SIZES:
            groups.update(word[i:i + size] for i in range(len(word) - size + 1))
        groups.add(word)                                               # the whole word
    share = 1 / math.sqrt(len(groups)) if groups else 0
    return dict.fromkeys(groups, share)


# --------------------------------------------------------------------------- #
# Judging
# --------------------------------------------------------------------------- #
@lru_cache(maxsize=1)
def model():
    return json.loads(MODEL_FILE.read_text(encoding="utf-8"))


def letters_score(text):
    known = model()["letters"]
    return known["start"] + sum(known["weights"].get(g, 0) * share
                                for g, share in letter_groups(text).items())


def _meaning_scores(parts):
    """One score per part, or None when the sentence network is missing or fails."""
    from users.ai import sentences
    if not sentences.installed():
        return None
    try:
        known = model()["meaning"]
        return [known["start"] + sum(w * float(v) for w, v in zip(known["weights"], row))
                for row in sentences.embed(parts)]
    except Exception:
        logger.exception("The sentence network failed: insults are judged on letters only.")
        return None


def scores(parts):
    """One score per part and the limit from which a part is an insult."""
    letters = [letters_score(p) for p in parts]
    meaning = _meaning_scores(parts)
    if meaning is None:
        return letters, model()["limit_letters_only"]
    return [a + b for a, b in zip(letters, meaning)], model()["limit"]


def warm_up():
    """Load the models in the background, so that the first message is not slow to send."""
    global _warm
    if not _warm:
        _warm = True
        threading.Thread(target=is_insult, args=("bonjour",), daemon=True).start()


@lru_cache(maxsize=512)            # the form and the service both ask about the same message
def is_insult(text):
    """True when a part of `text` is judged insulting. Never raises: a fault lets the text pass."""
    try:
        parts = pieces(text)
        if not parts:
            return False
        found, limit = scores(parts)
        return max(found) >= limit
    except Exception:
        logger.exception("The insult filter failed: only the list of blocked words was used.")
        return False
