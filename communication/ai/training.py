"""Module 5 - Communication · Sprint 3 · story 5.5  ·  Owner: Ahmed Ridha Lazhari

Trains the insult filter (see insults.py). Only `python manage.py train_insult_filter` uses this.

Public comments, downloaded to communication/ai/data/ (never committed, never shown on the site):
  * English, French, Arabic: 15,000 comments of textdetox/multilingual_toxicity_dataset
    (Hugging Face, licence OpenRAIL++)
  * Tunisian dialect: the 6,024 comments of T-HSAB (Haddad, Mulki & Oueslati, ICALP 2019)
plus the sentences of examples.py, which count 20 times more because they look like our messages.
"""
import hashlib
import json
import urllib.request
from collections import Counter
from pathlib import Path

from .examples import INSULTS, POLITE
from .insults import MODEL_FILE, letter_groups

DATA = Path(__file__).resolve().parent / "data"
TOXIC = "https://huggingface.co/datasets/textdetox/multilingual_toxicity_dataset/resolve/main/data/{}-00000-of-00001.parquet"
SOURCES = {
    "en.parquet": TOXIC.format("en"), "fr.parquet": TOXIC.format("fr"), "ar.parquet": TOXIC.format("ar"),
    "tn.xlsx": "https://raw.githubusercontent.com/Hala-Mulki/T-HSAB-A-Tunisian-Hate-Speech-and-"
               "Abusive-Dataset/master/T-HSAB%20Corpus/T-HSAB.xlsx",
}
OUR_WEIGHT = 20
MIN_COUNT = 4             # a group of letters seen less often teaches nothing
SMALLEST_WEIGHT = 0.08    # weights under this are dropped: a smaller file, the same answers


def public_comments(say=print):
    """[(language, text, 1 if insulting else 0)]"""
    import openpyxl
    import pyarrow.parquet

    DATA.mkdir(exist_ok=True)
    for name, url in SOURCES.items():
        if not (DATA / name).exists():
            say(f"{name}: downloading…")
            with urllib.request.urlopen(url, timeout=60) as response:
                (DATA / name).write_bytes(response.read())
    rows = []
    for language in ("en", "fr", "ar"):
        table = pyarrow.parquet.read_table(DATA / f"{language}.parquet").to_pydict()
        rows += [(language, text, int(toxic)) for text, toxic in zip(table["text"], table["toxic"])]
    sheet = openpyxl.load_workbook(DATA / "tn.xlsx", read_only=True).active
    rows += [("tn", str(text), int(label.strip() != "normal"))
             for text, label, *_ in sheet.iter_rows(values_only=True) if text and label]
    return rows


def embed_cached(texts, say=print):
    """The meaning of every text; kept in the data folder because it takes some minutes."""
    import numpy as np

    from users.ai import sentences

    key = hashlib.sha256("\0".join(texts).encode("utf-8", "replace")).hexdigest()[:16]
    file = DATA / f"meaning_{key}.npy"
    if not file.exists():
        say(f"Reading the meaning of {len(texts)} comments (some minutes, once)…")
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        rows = np.zeros((len(texts), 384), dtype=np.float32)
        for start in range(0, len(order), 512):
            part = order[start:start + 512]
            rows[part] = sentences.embed([texts[i][:600] for i in part], batch=64)
        np.save(file, rows)
    return np.load(file)


def fit(groups, meaning, labels, weights):
    """The two small models: (letters, meaning), as plain dictionaries."""
    import warnings

    import numpy as np
    from sklearn.feature_extraction import DictVectorizer
    from sklearn.linear_model import LogisticRegression

    warnings.filterwarnings("ignore", message="'C' was deprecated", category=FutureWarning)

    seen = Counter(g for row, w in zip(groups, weights) for g in row for _ in range(1 if w == 1 else 2))
    kept = {g for g, count in seen.items() if count >= MIN_COUNT}
    table = DictVectorizer(dtype=np.float32)
    rows = table.fit_transform([{g: v for g, v in row.items() if g in kept} for row in groups])
    a = LogisticRegression(C=3.0, max_iter=200).fit(rows, labels, sample_weight=weights)
    b = LogisticRegression(C=100.0, max_iter=300).fit(meaning, labels, sample_weight=weights)
    letters = {g: round(float(w), 2) for g, w in zip(table.feature_names_, a.coef_[0])
               if abs(w) >= SMALLEST_WEIGHT}
    return ({"start": round(float(a.intercept_[0]), 3), "weights": letters},
            {"start": round(float(b.intercept_[0]), 3), "weights": [round(float(w), 3) for w in b.coef_[0]]})


def letters_scores(known, groups):
    return [known["start"] + sum(known["weights"].get(g, 0) * v for g, v in row.items()) for row in groups]


def meaning_scores(known, rows):
    import numpy as np
    return known["start"] + rows @ np.array(known["weights"])


def train(say=print, folds=4):
    """Measure on sentences the model has not seen, choose the limits, then train on everything."""
    import numpy as np
    from sklearn.model_selection import StratifiedKFold

    comments = public_comments(say)
    public = np.array([label for _, _, label in comments])
    language = np.array([name for name, _, _ in comments])
    public_meaning = embed_cached([text for _, text, _ in comments], say)
    public_groups = [letter_groups(text) for _, text, _ in comments]
    ours = POLITE + INSULTS
    our = np.array([0] * len(POLITE) + [1] * len(INSULTS))
    our_meaning = embed_cached(ours, say)
    our_groups = [letter_groups(text) for text in ours]

    def learn(p, o):
        return fit([public_groups[i] for i in p] + [our_groups[i] for i in o],
                   np.vstack([public_meaning[p], our_meaning[o]]), np.r_[public[p], our[o]],
                   np.r_[np.ones(len(p)), np.full(len(o), float(OUR_WEIGHT))])

    test = np.random.default_rng(5).random(len(public)) < 0.15
    learn_from, held_out = np.where(~test)[0], np.where(test)[0]
    our_letters, our_both, public_scores = np.zeros(len(ours)), np.zeros(len(ours)), None
    for a, b in StratifiedKFold(folds, shuffle=True, random_state=5).split(ours, our):
        letters, meaning = learn(learn_from, a)
        our_letters[b] = letters_scores(letters, [our_groups[i] for i in b])
        our_both[b] = our_letters[b] + meaning_scores(meaning, our_meaning[b])
        if public_scores is None:
            one = np.array(letters_scores(letters, [public_groups[i] for i in held_out]))
            public_scores = one, one + meaning_scores(meaning, public_meaning[held_out])

    report, limits = {}, []
    for name, mine, theirs in (("letters only", our_letters, public_scores[0]),
                               ("letters + meaning", our_both, public_scores[1])):
        # The limit lets 99% of our polite sentences and 97% of the polite French/English pass.
        calm = theirs[(public[held_out] == 0) & np.isin(language[held_out], ("en", "fr"))]
        limit = max(np.quantile(mine[our == 0], 0.99), np.quantile(calm, 0.97))
        limits.append(round(float(limit), 2))
        report[name] = {"limit": limits[-1], "our insults found": round(float((mine[our == 1] >= limit).mean()), 3),
                        "our polite sentences blocked": round(float((mine[our == 0] >= limit).mean()), 3)}
        for code in ("en", "fr", "ar", "tn"):
            rows = language[held_out] == code
            bad, good = theirs[rows & (public[held_out] == 1)], theirs[rows & (public[held_out] == 0)]
            report[name][code] = {"found": round(float((bad >= limit).mean()), 3),
                                  "wrongly blocked": round(float((good >= limit).mean()), 3)}

    letters, meaning = learn(np.arange(len(public)), np.arange(len(ours)))
    return {"limit": limits[1], "limit_letters_only": limits[0], "letters": letters, "meaning": meaning}, report


def save(known):
    MODEL_FILE.parent.mkdir(exist_ok=True)
    MODEL_FILE.write_text(json.dumps(known, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
