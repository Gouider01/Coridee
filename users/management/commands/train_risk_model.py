"""Train the fake-account model (Sprint 3, story 1.9) and write users/ai/models/risk_model.json.

    python manage.py train_risk_model

CoRide is new: there are no real fake accounts to learn from yet. The training accounts are
SIMULATED: each kind of account below shows each signal with a probability that the team chose.
The measured quality is therefore only the quality on simulated accounts. Once administrators
have suspended enough real fake accounts, replace `simulate()` with the real ones.
"""
import json

from django.core.management.base import BaseCommand

from users.ai.risk import HIGH_FROM, MEDIUM_FROM, MODEL_FILE, SIGNALS

# Probability of each independent signal, per kind of account. The face signals are drawn
# together in simulate(), because a photo gives exactly one result.
COMMON = ["id_reused", "id_suspended", "no_documents", "email_unconfirmed", "email_disposable", "email_random",
          "email_other_name", "odd_name", "new_account", "no_profile_photo", "verified"]
# (the sign-up form makes both photos mandatory, so an honest account almost never misses one)
KINDS = {
    #                share   id2   idS   noDoc conf  disp  rand  other odd   new   noPho verified
    "honest":        (0.80, [.005, .001, .02,  .15,  .005, .06,  .25,  .01,  .25,  .55,  .62]),
    "throwaway":     (0.08, [.10,  .03,  .35,  .85,  .50,  .60,  .80,  .45,  .75,  .92,  .01]),
    "stolen_id":     (0.07, [.40,  .10,  .02,  .45,  .15,  .30,  .60,  .04,  .60,  .75,  .04]),
    "comes_back":    (0.05, [.85,  .75,  .05,  .40,  .20,  .30,  .45,  .08,  .70,  .75,  .02]),
}
FACES = ["face_match", "face_unsure", "face_mismatch", "same_photo", "no_face"]
FACE_CHANCES = {
    "honest": [.90, .05, .01, .005, .035],
    "throwaway": [.08, .07, .30, .15, .40],
    "stolen_id": [.05, .13, .65, .12, .05],
    "comes_back": [.65, .10, .12, .08, .05],
}


# Accounts older than Sprint 3 were not compared yet: "not checked" is the neutral case, so that
# each face weight says how much the result changes the risk compared with knowing nothing.
NOT_CHECKED = 0.25


def simulate(count, rng):
    """(signals, is_fake) of `count` simulated accounts."""
    import numpy as np

    columns = {name: i for i, name in enumerate(SIGNALS)}
    x = np.zeros((count, len(SIGNALS)), dtype=int)
    names = list(KINDS)
    kinds = rng.choice(len(names), size=count, p=[KINDS[n][0] for n in names])
    for k, name in enumerate(names):
        rows = np.flatnonzero(kinds == k)
        for signal, chance in zip(COMMON, KINDS[name][1]):
            x[rows, columns[signal]] = rng.random(len(rows)) < chance
        with_photos = rows[x[rows, columns["no_documents"]] == 0]
        with_photos = with_photos[rng.random(len(with_photos)) >= NOT_CHECKED]
        faces = rng.choice(len(FACES), size=len(with_photos), p=FACE_CHANCES[name])
        x[with_photos, [columns[FACES[f]] for f in faces]] = 1
    # The app's own rules: no verification without photos, a suspended ID is always a reused one.
    x[x[:, columns["no_documents"]] == 1, columns["verified"]] = 0
    x[x[:, columns["id_suspended"]] == 1, columns["id_reused"]] = 1
    return x, (kinds != names.index("honest")).astype(int)


class Command(BaseCommand):
    help = "Train the fake-account risk model on simulated accounts."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="show the figures, keep the current model")

    def handle(self, *args, dry_run=False, **options):
        import numpy as np
        from sklearn.linear_model import LogisticRegression
        from sklearn.metrics import precision_score, recall_score, roc_auc_score

        rng = np.random.default_rng(2026)
        x, y = simulate(40_000, rng)
        x_test, y_test = simulate(10_000, rng)              # new accounts the model has never seen
        model = LogisticRegression(max_iter=1000).fit(x, y)
        chance = model.predict_proba(x_test)[:, 1]

        figures = {"auc": round(float(roc_auc_score(y_test, chance)), 3)}
        for level, limit in (("high", HIGH_FROM), ("medium_or_high", MEDIUM_FROM)):
            flagged = chance >= limit / 100
            figures[level] = {"precision": round(float(precision_score(y_test, flagged)), 3),
                              "recall": round(float(recall_score(y_test, flagged)), 3)}
        result = {
            "model": "logistic regression",
            "training_data": "40000 SIMULATED accounts (see users/management/commands/train_risk_model.py)",
            "figures_on_10000_other_simulated_accounts": figures,
            "intercept": round(float(model.intercept_[0]), 3),
            "weights": {name: round(float(w), 3) for name, w in zip(SIGNALS, model.coef_[0])},
        }
        self.stdout.write(json.dumps(result, indent=2))
        if not dry_run:
            MODEL_FILE.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
            self.stdout.write(self.style.SUCCESS(f"Saved in {MODEL_FILE}"))
