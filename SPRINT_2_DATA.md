# CoRide · Sprint 2 demo data

> Team **Blackberry** · 3IA · ESPRIT · branch **`sprint-2`**
> The data you need to try and present the Sprint 2 stories. Nothing to download: it is created by 4 commands that are already in the branch.

---

## 1. Load it (about 1 minute)

```bash
git fetch origin
git checkout sprint-2
git pull origin sprint-2
.venv\Scripts\activate                       # Linux / macOS: source .venv/bin/activate
pip install -r requirements.txt              # NEW in Sprint 2: channels, daphne (chat), openpyxl, reportlab (exports)
python manage.py migrate

python manage.py seed_all --reset            # 1. Sprint 1 base: 13 accounts, vehicles, trips, bookings, chats, reviews
python manage.py seed_trips_sprint2          # 2. Trips 3.5 / 3.6 / 6.1
python manage.py seed_reservations_sprint2   # 3. Reservations 4.4 / 4.5 / 6.1
python manage.py seed_communication_sprint2  # 4. Communication 5.4 / 6.1

python manage.py runserver                   # http://127.0.0.1:8000/
```

Run the 4 seeds **in this order**: each one builds on `seed_all`.

> ⚠️ **Run the seeds right before the demo, not the day before.** Sami's QR ticket is for a trip that leaves **1 hour after** the seed runs, and a ticket can only be scanned **in the 2 hours before departure**.
> If you already scanned it while practising, run the 4 seeds again (`seed_all --reset` wipes the demo data first).

**Password of every account: `Demo12345!`** · all e-mails end in `@coride.tn`.

---

## 2. Accounts

| Account | Role | Use it for |
|---|---|---|
| `admin` | Administrator | Every admin list: filters, sort, pages, **CSV / Excel / PDF**; users statistics; unlock an account; review moderation |
| `nadia`, `omar` | Administrators | Colleague admins (admin inbox chats) |
| `leila` | Driver | Scans Sami's QR ticket, publishes a trip (live map), **4 reviews → average ★ 4.5** on her profile, chats with Sami |
| `youssef` | Driver | Marks Sami as **no-show** (Sfax → Gabès, left 3 hours ago) |
| `amine` | Driver | 2 vehicles; a finished trip **not reviewed yet** by Nour |
| `rania` | Driver | Identity check still pending |
| `sami` | Passenger | Trip search (2 pages), **QR ticket** (Tunis → Nabeul), real-time chat with Leila |
| `nour` | Passenger | **2 old no-shows** (warning shown; one more = bookings suspended); can review Amine; her vehicle is pending |
| `ines` | Passenger | Show the **lock after 5 wrong passwords** |
| `karim`, `hedi` | Passengers | More data (Hedi: ID pending) |
| `marwen` | Passenger | Suspended account |

---

## 3. What each command adds

### `seed_all --reset` · Sprint 1 base (Ahmed / Wasim)
Users in every state (verified, waiting for identity check, suspended, 3 admins) · vehicles in every status (accepted, pending, refused, documents expired, expiring soon) · trips open, full, cancelled, completed, left-but-not-completed · bookings in every status · chats with messages, reactions, a closed chat, a group chat · reviews on finished trips.

### `seed_trips_sprint2` · Module 3 (Wasim)
| Story | Data |
|---|---|
| 3.5 | 16 more open trips (29 in all): prices 6 → 48 TND, departures over the next 6 weeks → **2 pages** of results for Sami |
| 3.6 | Long routes with stops for the map; one stop not in the city list (**Bouficha**) shows the "Not on the map" note |
| 6.1 | Enough trips for 2 pages in the admin list and full exports |

### `seed_reservations_sprint2` · Module 4 (Selim)
| Story | Data |
|---|---|
| 4.4 | Leila's **Tunis → Nabeul leaves in 1 hour**, Sami has an accepted booking → his QR ticket can be scanned now |
| 4.5 | Youssef's **Sfax → Gabès left 3 hours ago**: Sami accepted (mark him no-show), Nour boarded · Nour has **2 old no-shows** |
| 6.1 | Bookings in every status on 6 more trips, for the filters and exports |

### `seed_communication_sprint2` · Module 5 (Ahmed)
| Story | Data |
|---|---|
| 5.4 | Leila gets a finished Tunis → Hammamet trip reviewed by Ines (5) and Karim (4) → **4 reviews, average 4.5** (the average shows from 3 reviews) |
| 6.1 | More reviews for the Review moderation page and its exports |

Users (Module 1) and Vehicles (Module 2) need no extra seed: `seed_all` already has every state their Sprint 2 stories use.

---

## 4. Where each story's data is

| Story | Log in as | Where |
|---|---|---|
| 1.11 · 6.1 | admin | **Users** list → search, filters, sort, pages → CSV / Excel / PDF |
| 1.7 | admin | **Users → Statistics** |
| 1.6 | ines | 5 wrong passwords → locked 15 min · admin → Ines → **Unlock** |
| 1.5 | visitor | Login → **Forgot password** → link printed in the terminal |
| 1.4 | visitor | **Sign up** → "confirm your e-mail" banner → link printed in the terminal |
| 2.4 · 6.1 | admin | **Vehicles** list → filters, sort, pages → exports |
| 2.5 | terminal | `python manage.py check_expiry` → e-mails at 30 / 7 days and expired · driver sees the warning on **My vehicles** |
| 3.5 | sami | **Find a trip** → From Tunis, max price 20, sort, page 2 |
| 3.6 | sami / leila | A trip with stops → map · **Publish a trip** → map draws as you type |
| 6.1 (trips) | admin | **Trips** admin list → exports |
| 4.4 | sami → leila | **My bookings → Ticket** (Tunis → Nabeul) → Leila: **Scan a ticket** |
| 4.5 | youssef / nour | **Requests received → No-show** (Sfax → Gabès) · Nour: **My bookings** warning |
| 6.1 (bookings) | admin | **Bookings** admin list → exports |
| 5.4 (chat) | sami + leila | Their chat in **two browsers** (or one private window): messages, "typing…", "Seen" appear at once |
| 5.4 (rating) | leila / nour | Leila: **My profile** → ★ 4.5 · Nour: review Amine (rating 0 → error, then 4 → saved) |
| 6.1 (reviews) | admin | **Review moderation** → CSV / Excel / PDF |

Step-by-step demo script: `DEMO_ACCOUNTS_SPRINT2.txt`.

---

## 5. Good to know

- **E-mails are not really sent**: reset links, confirmation links and expiry alerts are printed in the terminal that runs `runserver`.
- **Totals after the 4 seeds**: 13 accounts · 9 vehicles · 40 trips · 32 bookings · 8 reviews.
- **Something looks wrong?** Run the 4 seeds again, in order. `seed_all --reset` only wipes the `@coride.tn` demo accounts' data.
- **"No module named channels / openpyxl"** → you skipped `pip install -r requirements.txt` (or the `.venv` is not active).
- **The chat does not update live** → check that `runserver` prints `Starting ASGI/Daphne` (it needs `daphne`, from `requirements.txt`).
- All tests: `python manage.py test` → 361 tests pass on `sprint-2`.
