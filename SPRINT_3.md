# CoRide · Sprint 3 · Artificial intelligence

> Team **Blackberry** · 3IA · ESPRIT
> The Users module (Module 1) is done. This file explains how to run it and what is left for the other modules.

## 1. Install (once)

```bash
pip install -r requirements.txt          # new: opencv, scikit-learn, onnxruntime, tokenizers
python manage.py migrate                 # new: users 0005
python manage.py download_ai_models      # chatbot language model, 127 MB, once
```

After that, everything works without internet. No API key is needed, and no photo or question leaves our server.

## 2. Stories

| Story | Module | Owner | Points | State |
|---|---|---|---|---|
| 1.8 Selfie compared with the ID | Users | Alaaeddine | 8 | Done |
| 1.9 Fake accounts flagged with a risk score | Users | Alaaeddine | 8 | Done |
| 1.10 Help chatbot | Users | Alaaeddine | 8 | Done |
| 2.6 Documents read automatically (OCR) | Vehicles | Abdallah | 8 | To do |
| 3.7 Fair price suggested per seat | Trips | Wasim | 8 | To do |
| 4.6 Trips recommended from my habits | Reservations | Selim | 8 | To do |
| 5.5 Insults blocked in messages and reviews | Communication | Ahmed Ridha | 5 | To do |

## 3. How the Users stories work

**1.8 Face check** (`users/ai/faces.py`). At sign-up, or when a photo changes, one network finds the face on both photos and
a second one compares them. The administrator sees the result and the similarity on the account page, then verifies or not:
the AI never verifies anybody. If it fails, the sign-up still works. Accounts created before Sprint 3: `python manage.py check_faces`.

**1.9 Fake-account risk** (`users/ai/risk.py`). A logistic regression adds up 16 signals (ID number already used, disposable
e-mail, faces that do not match…) into a score from 0 to 100, always shown with its reasons. Page: Users → Fake-account check.
It was trained on **simulated** accounts, because CoRide has no real fakes yet. Say so if the professor asks.

**1.10 Help chatbot** (`users/ai/chatbot.py`). A language model turns the question into numbers that describe its meaning, and
a classifier finds the topic among 22. The answers are written by us, so the bot cannot invent anything. When it is not sure, it
offers the closest topics. To add a topic about your module, edit `users/ai/help_topics.py` and restart the server.

Models, sources, licences and measured quality: `users/ai/models/README.md`.

## 4. Demo

```bash
python manage.py seed_all --reset
python manage.py seed_users_sprint3
python manage.py runserver
```

1. **1.8** Prepare two photos of yourself, one showing an ID with your face. Sign up with them, then open the account as
   `admin@coride.tn` (`Demo12345!`): "Faces match". Sign up again with a teammate's selfie: "Faces do not match".
2. **1.9** As admin, Users → Fake-account check. Compare Azertyui (disposable e-mail), Marwen (a suspended member who came back
   with the same ID number), Walid (medium) and Salma (low). Verify Walid's identity: his score drops.
3. **1.10** Help, bottom left. Ask "how do I add my car", "j'ai oublié mon mot de passe", then "what is the weather in Paris".

## 5. Reuse in your module

- `users.ai.sentences.embed(["text", …])` gives the meaning of texts in English or French: useful for 5.5.
- Catch the errors of your model and keep the page working without it, as `faces.compare()` does.
- Store big model files like `download_ai_models` does: GitHub refuses files over 100 MB.
