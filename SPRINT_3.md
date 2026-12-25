# CoRide · Sprint 3 · Artificial intelligence

> Team **Blackberry** · 3IA · ESPRIT
> The seven AI stories of the sprint: how to install them, how they work, how to show them.
> What each member does, step by step: [SPRINT_3_TEAM.md](SPRINT_3_TEAM.md).

## 1. Install (once)

```bash
pip install -r requirements.txt          # new: opencv, scikit-learn, onnxruntime, tokenizers, rapidocr, pypdfium2
python manage.py migrate                 # new: users 0005
python manage.py download_ai_models      # language model of the chatbot and the insult filter, 127 MB, once
```

After that, everything works without internet. No API key is needed, and no photo, document, question or message leaves our server.

## 2. Stories

| Story | Module | Owner | Points | State |
|---|---|---|---|---|
| 1.8 Selfie compared with the ID | Users | Alaaeddine | 8 | Done |
| 1.9 Fake accounts flagged with a risk score | Users | Alaaeddine | 8 | Done |
| 1.10 Help chatbot | Users | Alaaeddine | 8 | Done |
| 2.6 Documents read automatically (OCR) | Vehicles | Abdallah | 8 | Done |
| 3.7 Fair price suggested per seat | Trips | Wasim | 8 | Done |
| 4.6 Trips recommended from my habits | Reservations | Selim | 8 | Done |
| 5.5 Insults blocked in messages and reviews | Communication | Ahmed Ridha | 5 | Done |

## 3. How the stories work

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

**2.6 Document reading** (`vehicles/ai/`). When a driver chooses a document in the vehicle form, `reader.py` turns it into lines
of text (OCR, PP-OCRv6 networks) and `fields.py` finds the number, the expiry date, the plate, the brand, the model, the year and
the seats. Only empty fields are filled, and the driver checks them. It reads French, English and Arabic, with Tunisian months
and plates ("215 تونس 8901").
It was tested on drawn documents, not on real ones: try yours before the demo.

**3.7 Fair price** (`trips/ai/`). A regression gives the usual price from the road distance (real distances from OpenStreetMap),
the seats, the stops and the time. The other trips on the same route then pull the suggestion towards what drivers really ask.
It was trained on **simulated** trips: the shared cost of fuel (2.53 TND a litre) and wear (0.14 TND a km, our assumption).
Run `python manage.py train_price_model` again when CoRide has many finished trips: it learns from them too.

**4.6 Recommended trips** (`reservations/ai/`). Each open trip is compared with the passenger's own bookings: route, way back, time,
price, known driver, driver's rating. A regression turns that into a score, and the page says why each trip was chosen. A new
passenger sees the most booked routes instead. The weights come from **simulated** passengers.

**5.5 Insult filter** (`communication/ai/`). Two small models judge each message and review: one on groups of letters (it knows the
words, even badly spelled), one on the meaning of the sentence. They learned from 21,024 public comments and from our own examples in
Tunisian, written in Arabic and in Latin letters. The blocked-word list of Sprint 1 still works. If a polite message is
refused, add it to `communication/ai/examples.py` and run `python manage.py train_insult_filter`.

## 4. Demo

```bash
python manage.py seed_all --reset
python manage.py seed_users_sprint3
python manage.py seed_trips_sprint2
python manage.py seed_reservations_sprint2
python manage.py make_sample_documents      # six invented documents in media/samples, French and Arabic
python manage.py runserver
```

1. **1.8** Prepare two photos of yourself, one showing an ID with your face. Sign up with them, then open the account as
   `admin@coride.tn` (`Demo12345!`): "Faces match". Sign up again with a teammate's selfie: "Faces do not match".
2. **1.9** As admin, Users → Fake-account check. Compare Azertyui (disposable e-mail), Marwen (a suspended member who came back
   with the same ID number), Walid (medium) and Salma (low). Verify Walid's identity: his score drops.
3. **1.10** Help, bottom left. Ask "how do I add my car", "j'ai oublié mon mot de passe", then "what is the weather in Paris".

4. **2.6** As `sami@coride.tn`, My vehicles → Add. Choose three pictures of `media/samples` (the ones ending in `_arabic` are in Arabic): the fields fill in. Put the
   insurance in the license field: the form says it looks like the wrong document.
5. **3.7** As `leila@coride.tn`, Publish a trip, Tunis → Sfax: the price and its reasons appear. Add a stop, choose a Friday
   evening, then type 60 as the price.
6. **4.6** As sami, My bookings: "Recommended for you", with the reasons. A new account sees "Popular trips".
7. **5.5** In a conversation, send "la voiture est sale" (accepted), then "ya kalb" (refused). Try the same in a review.

If a page behaves as before the update, reload it with Ctrl+F5: the browser may keep the old scripts.

## 5. Reuse in your module

- `users.ai.sentences.embed(["text", …])` gives the meaning of texts in 50 languages.
- Catch the errors of your model and keep the page working without it, as `faces.compare()` does.
- Store big model files like `download_ai_models` does: GitHub refuses files over 100 MB.
