# CoRide · Sprint 2

> Software Engineering project · 3IA · ESPRIT · 2026-2027 · Team **Blackberry**
> Sprint 2 = **business features**: filters, pagination, advanced search, exports (PDF, CSV, Excel), QR tickets, real-time chat, alerts.

This guide tells each member what to build for Sprint 2, and what is already there in Module 1 (Users) that you can reuse.

---

## 1. What the professor checks at the Sprint 2 validation

1. **Sprint 2 backlog**: the stories of this sprint, with owner and points.
2. **Whiteboard (Trello)**: one card per story in your column, moved as you work.
3. **Demo**: what you show must match your user stories, with input validation.
4. **Git**: commits by **you**, on **your** branch. Your commits are your proof of work.

---

## 2. Get the latest code

Module 1 Sprint 2 is on **`Gestion-Utilisateurs`**. It is built on top of the integrated Sprint 1 version (`sprint-1`), so it has all 5 modules.

```bash
git checkout <your-branch>            # e.g. Gestion-Trajets
git pull origin Gestion-Utilisateurs  # get Users Sprint 2 + the integrated Sprint 1
.venv\Scripts\activate                # Linux / macOS: source .venv/bin/activate
pip install -r requirements.txt       # NEW packages: openpyxl (Excel) and reportlab (PDF)
python manage.py migrate              # NEW migrations: users 0003 and 0004
python manage.py seed_all --reset     # demo data (13 accounts @coride.tn, password Demo12345!)
python manage.py runserver
```

> Always run Python from the `.venv`. Without `openpyxl` and `reportlab`, the export pages and their tests fail.

---

## 3. Module 1 · Users · ✅ Done (Alaaeddine Guouider)

| Story | What it does | Points |
|---|---|---|
| **1.11** | Admin users list: search (name, e-mail, phone, city), filters (type, status, identity, e-mail), sort, pagination | 5 |
| **1.7** | Admin statistics page: users by type, by status, sign-ups per month | 3 |
| **6.1** (users part) | Export the filtered users list as CSV, Excel and PDF report | 3 |
| **1.6** | Account locked 15 minutes after 5 wrong passwords in a row; an admin can unlock it | 2 |
| **1.5** | Forgot password: reset link by e-mail, valid 1 hour | 3 |
| **1.4** | E-mail confirmation link at sign-up, with a "Resend the link" banner | 3 |

**Total: 19 points.** 41 new tests (`users/tests_sprint2.py`). Full suite: 216 tests pass.

Where to see it: `/users/manage/` (filters, export buttons), `/users/manage/stats/`, `/users/password-reset/`, and the login page.

### What changed that affects everyone

- **E-mails are printed in the terminal** that runs `runserver` (no real SMTP). Look there for the reset and confirmation links. Set in `config/settings.py`.
- **`User` has 4 new fields**: `email_confirmed`, `email_confirmed_at`, `failed_login_count`, `locked_until`. Run `migrate`.
- `templates/base.html` now shows a yellow banner to users who have not confirmed their e-mail. Nothing is blocked: unconfirmed users can still use your module.
- Accounts made by the system (`createsuperuser`, `seed_all`) start **confirmed**. Only the public sign-up starts unconfirmed.

---

## 4. Code you can reuse (copy the pattern, don't rewrite it)

| You need | Look at | How |
|---|---|---|
| **Pagination** with page numbers | `users/views.py` → `manage_list` + `users/templates/users/manage/_pagination.html` | `Paginator(qs, 20).get_page(request.GET.get("page"))`, pass `page`, `page_range` and `querystring` (the GET without `page`) so filters stay when you change page. Include the template as is. |
| **Filters + search form** | `users/forms.py` → `UserFilterForm`, `users/queries.py` → `filter_users` | A plain `forms.Form` read from `request.GET`. Bad values are ignored, never an error. Each search word must match one field. |
| **CSV / Excel / PDF export** | `users/exports.py` | One `EXPORT_COLUMNS` list (header, value) feeds all 3 formats. Export the **same filtered queryset** as the screen. `_safe()` stops Excel formula injection. Never export private documents. |
| **Statistics** | `users/queries.py` → `user_stats`, `users/templates/users/manage/stats.html` | `values(...).annotate(Count(...))` + `TruncMonth` for the per-month chart. |
| **Send an e-mail** | `users/emails.py` | `send_mail(...)` with a `.txt` template. It appears in the terminal. |
| **Styles** | `static/users/users.css` | Filter bar, chips, pager, stat cards. Same Cobalt Night design for all modules. |

---

## 5. What YOU must do for Sprint 2

Same rules as Sprint 1: **validation on every form**, English UI, Cobalt Night design, tests for each story.

**Module 2 · Vehicles** · Abdallah Salhi · `Gestion-vehicules` · `vehicles/`
- [x] **2.4** Admin: list and search vehicles (plate, brand, owner, status) with filters and pagination · 2 pts
- [x] **2.5** Driver alerts 30 days and 7 days before a document expires (licence, registration, insurance) · 3 pts
  - a management command (e.g. `python manage.py check_expiry`) that sends the e-mail, plus a warning on the driver's vehicles page
- [x] **6.1** (vehicles part) Export the vehicles list as CSV / Excel / PDF

**Module 3 · Trips** · Wasim Snoussi · `Gestion-Trajets` · `trips/`
- [x] **3.5** Passengers filter trips by date, route and price, with pagination · 5 pts
- [x] **3.6** Show the route and its stops on a map (e.g. Leaflet + OpenStreetMap, free, no API key) · 5 pts
- [x] **6.1** (trips part) Admin export of trips as CSV / Excel / PDF
- Details, demo script and demo data (`seed_trips_sprint2`): `HANDOVER_TRIPS_SPRINT2.md`

**Module 4 · Reservations** · Selim Aschi · `Gestion-Reservations` · `reservations/`
- [x] **4.4** QR ticket: the accepted booking's `ticket_code` shown as a QR code; the driver scans it at pickup → status `BOARDED` · 5 pts
- [x] **4.5** No-shows: the driver marks a passenger who did not come; count them and penalise repeat no-shows · 3 pts
- [x] **6.1** (reservations part) Admin export of reservations as CSV / Excel / PDF

**Module 5 · Communication & reviews** · Ahmed Ridha Lazhari · `Gestion-Communication` · `communication/`
- [x] **5.4** Real-time messages (replace polling with WebSockets, e.g. Django Channels) and the average rating shown on profiles · 5 pts
  - WebSocket `/ws/chat/<id>/` (members only); every change (message, edit, reaction, read, typing) pushes an event and the page syncs at once. Without the socket the page falls back to polling.
  - `runserver` now runs Daphne: run `pip install -r requirements.txt` (adds `channels`, `daphne`).
  - Average rating (from 3 reviews) on *My profile* and on the admin user page.
  - Demo data: `python manage.py seed_communication_sprint2` (after `seed_all --reset`): Leila gets 4 reviews, so her average shows.
- [x] **6.1** (reviews part) Admin export of reviews as CSV / Excel / PDF (Review moderation page)

> Points for the 6.1 parts: agree in the team. The users part counts 3.
> Need something from the Users module (a new field, a helper)? Ask Alaaeddine, don't edit `users/` yourself.

---

## 6. Git rules

- Work **only on your branch**. Never push to `main` or to someone else's branch.
- **At least one commit per story**, message starting with the story id:
  `3.5: filter trips by date, route and price`
- Commit often, small commits. Push your branch at the end of each day.
- Add new packages to `requirements.txt`. Create migrations only in **your** app.
- Before the validation: pull `Gestion-Utilisateurs` again, run `migrate`, run all tests:
  ```bash
  python manage.py test
  ```

---

## 7. Trello

For each of your stories, one card in your column: `S2 · <id> – <title> · N pts`, a checklist of tasks, due date. Move it to **✅ Terminé** when the story is done and tested.
