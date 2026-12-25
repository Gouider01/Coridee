# CoRide · Sprint 3 · What each member does

> Team **Blackberry** · 3IA · ESPRIT
> The final version of Sprint 3 is on the branch `sprint3`: the 7 AI stories work and the tests pass.
> This guide: get it on your computer, learn your story, then finish the work **on your own branch**.
> How the stories work in general: [SPRINT_3.md](SPRINT_3.md).

| Member | Module | Story | Branch | Your part |
|---|---|---|---|---|
| Alaaeddine | Users | 1.8, 1.9, 1.10 | `Gestion-Utilisateurs` | [Users](#users--alaaeddine) |
| Abdallah | Vehicles | 2.6 Documents read automatically | `Gestion-vehicules` | [Vehicles](#vehicles--abdallah) |
| Wasim | Trips | 3.7 Fair price | `Gestion-Trajets` | [Trips](#trips--wasim) |
| Selim | Reservations | 4.6 Recommended trips | `Gestion-Reservations` | [Reservations](#reservations--selim) |
| Ahmed Ridha | Communication | 5.5 Insult filter | `Gestion-Communication` | [Communication](#communication--ahmed-ridha) |

---

# Part A · Everyone, in this order

In the commands, replace `MY-BRANCH` with your branch from the table.

## Step 1 · Save your current work

```bash
git status
```

If files are listed, commit them on your branch before you continue.

## Step 2 · Bring Sprint 3 into your branch

```bash
git fetch origin
git switch MY-BRANCH
git pull
git merge origin/sprint3
```

If you pushed nothing after Sprint 2, Git says "Fast-forward" and there is no conflict. If there is a conflict, ask the person who
wrote the other version before you choose.

## Step 3 · Install (once)

You need Python 3.11 or newer, and about 1 GB free on the disk. Activate your virtual environment first.

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py download_ai_models      # 127 MB, needs internet this one time
```

## Step 4 · Create the demo data and start

`--reset` starts the demo accounts over again. Do this again on the morning of the demo: the trip dates depend on today.

```bash
python manage.py seed_all --reset
python manage.py seed_users_sprint3
python manage.py seed_trips_sprint2
python manage.py seed_reservations_sprint2
python manage.py make_sample_documents
python manage.py runserver
```

Open http://127.0.0.1:8000. Every demo password is `Demo12345!`. If a page looks old, press Ctrl+F5.

## Step 5 · Do your own part (Part B)

Read your files, try your story, then make your changes.

## Step 6 · Test, commit and push on your branch

```bash
python manage.py test MY-MODULE          # users, vehicles, trips, reservations or communication
git config user.name                     # must show your name
git config user.email                    # must show your e-mail
git status                               # check what will be committed
git add MY-FILES
git commit -m "2.6: what you changed"    # the number of your story, then the change
git push origin MY-BRANCH
```

## Step 7 · Put your changes in `sprint3`

One person at a time: write in the group chat before you start and when you finish.

```bash
git switch sprint3
git pull
git merge MY-BRANCH
python manage.py test                    # all the modules, a few minutes
git push origin sprint3
git switch MY-BRANCH
```

If a test fails, do not push: correct it on your branch first.

---

# Part B · Each member

## Users · Alaaeddine

**Try it:** steps 1 to 3 of the demo in [SPRINT_3.md](SPRINT_3.md).

**On your branch**
1. Try the face check (1.8) with real selfies of the team.
2. Ask the chatbot (1.10) ten questions of your own. When an answer is wrong, add the question to `users/ai/help_topics.py`.
3. When everybody has finished step 7, run all the tests on `sprint3` and do the whole demo once.

## Vehicles · Abdallah

**What it does:** the driver chooses a document, and the form fills itself in. It reads French, English and Arabic.

**Read, in this order**

| File | Role |
|---|---|
| `vehicles/ai/README.md` | the networks used, the measured quality, the limits |
| `vehicles/views.py`, `read_document` | receives the file and answers in JSON; the file is not saved here |
| `vehicles/ai/reader.py`, `read_lines` | picture or PDF → lines of text |
| `vehicles/ai/arabic.py` | puts Arabic text back in reading order |
| `vehicles/ai/fields.py`, `find_fields` | lines → number, expiry date, plate, brand, model, year, seats |
| `static/vehicles/ocr.js` | fills only the empty fields of the form |
| `vehicles/tests_sprint3.py` | what must keep working |

**Try it:** as `sami@coride.tn`, My vehicles → Add. Choose the pictures of `media/samples`, in French then in Arabic. Then put the
insurance in the license field: the form says it looks like the wrong document.

**On your branch**
1. **Most important:** try real documents (license, carte grise, insurance). Only drawn ones were tested. **Never commit a real document.**
2. Write down which values are found, empty or wrong, and add the result to `vehicles/ai/README.md`.
3. When a label is not recognised, add it to `NUMBERS` or `EXPIRY` in `fields.py`. When a brand is missing, add it to `BRANDS` or
   `ARABIC_BRANDS`. Add a test with invented values each time.

**Be ready to answer**
- *What if the reading is wrong?* The driver checks the values, then the administrator accepts the vehicle or not.
- *Does the document leave the server?* No, the networks run on our server.
- *What are the limits?* Stamps, reflections, handwriting, and digits written ٠١٢٣.

## Trips · Wasim

**What it does:** suggests a fair price per seat when a driver publishes a trip, with the reasons.

**Read, in this order**

| File | Role |
|---|---|
| `trips/ai/README.md` | data, average error, assumptions |
| `trips/views.py`, `suggest_price` | answers the form in JSON |
| `trips/ai/price.py`, `suggest` | price of the model, then corrected by the other trips on the same route |
| `trips/ai/training.py` | the simulated trips and the training |
| `static/trips/price.js` | shows the suggestion in the form |
| `trips/tests_sprint3.py` | what must keep working |

**Try it:** as `leila@coride.tn`, Publish a trip, Tunis → Sfax. Add a stop, choose a Friday evening, then type 60 as the price.

**On your branch**
1. Compare the suggestion with real prices you know, on five routes. Write the table in `trips/ai/README.md`.
2. Check `FUEL_PRICE` and `WEAR_PER_KM` in `training.py`. To see the effect of a change without saving it:
   `python manage.py train_price_model --dry-run`. To keep it, run the command without `--dry-run`, then the tests.
   Do that on a new, empty database: with the demo data, the model also learns from the invented demo trips.
3. Add a test for one of your five routes.

**Be ready to answer**
- *Where does the data come from?* Simulated trips, built from the cost of fuel and wear. Say it clearly: they are not real trips.
- *Is the price imposed?* No, the driver decides.
- *How does it improve?* The training also uses the finished trips of CoRide.

## Reservations · Selim

**What it does:** recommends up to 3 trips to a passenger from their own bookings, and says why.

**Read, in this order**

| File | Role |
|---|---|
| `reservations/ai/README.md` | measured quality and privacy |
| `reservations/ai/recommend.py`, `habits` then `features` | the past bookings, compared with one open trip |
| `reservations/ai/recommend.py`, `recommend` | the best trips and their reasons; popular trips for a new passenger |
| `reservations/ai/training.py` | the simulated passengers and the training |
| `reservations/templates/reservations/_suggested.html` | the block on the page |
| `reservations/tests_sprint3.py` | what must keep working |

The training uses the prices and distances of `trips/ai/price.py`. If Wasim changes them, run your tests again.

**Try it:** as `sami@coride.tn`, My bookings: "Recommended for you". Then use a new account: "Popular trips".

**On your branch**
1. Use a new account: book two trips on the same route and look at how the recommendations change.
2. Read the reasons as a passenger would. Change the ones that are not clear.
3. Add a test for one case you tried.

**Be ready to answer**
- *Where does the data come from?* The weights come from simulated passengers; the recommendations use the passenger's real bookings.
- *How good is it?* On simulated passengers, the chosen trip is among the 3 recommended 67% of the time, against 13% for the next 3
  departures.
- *And privacy?* Only the passenger's own bookings and reviews are used, and only they see the result.

## Communication · Ahmed Ridha

**What it does:** refuses insults in messages and reviews, in French, English, Arabic and Tunisian (also in Latin letters).

**Read, in this order**

| File | Role |
|---|---|
| `communication/ai/README.md` | data, licences, measured quality |
| `communication/moderation.py`, `is_blocked` | the word list of Sprint 1 first, then the AI filter |
| `communication/ai/insults.py`, `is_insult` | two models: groups of letters, and meaning of the sentence |
| `communication/ai/examples.py` | our own polite sentences and insults |
| `communication/ai/training.py` | the training |
| `communication/tests_sprint3.py` | what must keep working |

**Try it:** in a conversation, send "la voiture est sale" (accepted), then "ya kalb" (refused). Try the same in a review.

**On your branch**
1. Send 20 polite messages and 20 insults of your own, in Tunisian. Write down the mistakes.
2. Add sentences like the mistakes to `POLITE` or `INSULTS` in `examples.py`, then train again:
   `python manage.py train_insult_filter`. It downloads the public comments, so you need internet. Do not commit `communication/ai/data/`.
3. Run the tests: no polite message of the tests may be blocked. Never copy the sentences of `tests_sprint3.py` into
   `examples.py`: the test would no longer prove anything.

**Be ready to answer**
- *Why does it miss some insults?* The limit is set to block few polite messages. Refusing an ordinary message is worse.
- *What if it is wrong?* The user rephrases, and an administrator can still delete a review.
- *Can it be turned off?* Yes, `COMMUNICATION_AI_FILTER = False` in `config/settings.py`. The word list keeps working.

---

# Part C · Before the validation

- [ ] Everybody: Part B done, pushed on your branch, then merged into `sprint3`.
- [ ] Everybody: your Trello card for Sprint 3 is up to date (tasks ticked, date).
- [ ] Everybody: you can show your story live in 2 minutes and explain your `ai/` folder.
- [ ] The demo computer: steps 3 and 4 done that morning, a few GB free on the disk, other programs closed. The document reading needs
      memory.
- [ ] The whole demo done once in a row on that computer, with the internet turned off (the trip maps need internet; the AI does not).

# If something goes wrong

| Problem | What to do |
|---|---|
| `ModuleNotFoundError` | Activate the virtual environment, then `pip install -r requirements.txt` |
| The chatbot or the insult filter misses a lot | `python manage.py download_ai_models` |
| `bad allocation` in a test or when reading a document | The memory is full: close other programs and try again |
| The page behaves as before | Ctrl+F5 |
| `git push` is refused | Somebody pushed before you: `git pull`, run the tests, push again |
| You committed on the wrong branch | Do not use `--force`: ask in the group chat |

**Never:** `git push --force` · commit a real identity document · commit `db.sqlite3` or `media/`.
