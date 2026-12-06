# Handover · Reservations (Module 4) · Sprint 2 · Selim Aschi

Built on top of `Gestion-Utilisateurs` (Users Sprint 2 + integrated Sprint 1). **Nothing in `users/`, `trips/`, `vehicles/`, `communication/`, `config/` or `templates/` was changed.**
Only `reservations/`, `static/reservations/` and the Module 4 tick-boxes of `SPRINT_2.md` changed.

## Stories

| Story | What it does | Pts |
|---|---|---|
| **4.4** | QR ticket for an accepted booking (`/reservations/<id>/ticket/`, printable). The driver scans it (phone camera, in-page camera on Chrome/Android, or types the 8-character code) at `/reservations/scan/`: a scan only *shows* the ticket, the driver confirms with a button → `BOARDED` + `boarded_at`. Boarding window: 2 h before → 6 h after departure. Only the driver of the trip can use a ticket. | 5 |
| **4.5** | The driver marks an `ACCEPTED` passenger as `NO_SHOW` once the departure time has passed (seats go back to the trip). No-shows are counted over 90 days: the driver sees a badge next to the passenger, the passenger sees a warning at **2** and booking is **suspended at 3** until the oldest of the 3 leaves the 90-day window. | 3 |
| **6.1** | Admin list `/reservations/manage/`: search (several words), filters (status, route, driver, departure dates, seats), sort, pagination (15/page, filters kept). Export of the **same filtered list** as CSV, Excel and PDF report. | 3 |

Also: pagination on the driver's "Requests received" page.

## Files

New: `qr.py`, `queries.py`, `exports.py`, `tests_sprint2.py`, `migrations/0002_sprint2_boarding_and_no_show.py`,
`management/commands/seed_reservations_sprint2.py`, `static/reservations/reservations.css`, `static/reservations/scan.js`,
templates `ticket.html`, `scan.html`, `scan_result.html`.
Changed: `models.py` (2 fields + index), `services.py`, `forms.py`, `views.py`, `urls.py`, templates `manage.html`, `requests.html`, `detail.html`, `index.html`.

## Rules that can be tuned (top of `reservations/services.py`)

`BOARDING_OPENS_HOURS` (2), `BOARDING_CLOSES_HOURS` (6), `NO_SHOW_WINDOW_DAYS` (90), `NO_SHOW_WARNING` (2), `NO_SHOW_LIMIT` (3).
Boarding hours can be overridden in `config/settings.py` with `RESERVATION_BOARDING_OPENS_HOURS` / `RESERVATION_BOARDING_CLOSES_HOURS`.

## No new package

The QR code is computed by `reportlab` (already in `requirements.txt` since Users Sprint 2) and drawn as an inline SVG.

## Run it

```bash
pip install -r requirements.txt
python manage.py migrate                       # NEW: reservations 0002
python manage.py seed_all --reset              # or just: seed_reservations_sprint2
python manage.py seed_reservations_sprint2     # extra demo bookings for the Sprint 2 demo
python manage.py runserver
python manage.py test                          # whole suite
python manage.py test reservations             # Module 4 only
```

Demo accounts (password `Demo12345!`): `sami@coride.tn` (passenger), `leila@coride.tn` / `youssef@coride.tn` (drivers), `nour@coride.tn` (2 old no-shows), `admin@coride.tn`.

## Demo script (5 minutes)

1. **4.4** `sami` → My bookings → *Ticket* (Tunis → Nabeul): QR + code. `leila` → *Scan a ticket* → type the code (or open the QR link) → *Valid ticket* → *Confirm boarding* → status `Boarded`. Try again: "already boarded". Try a ticket 2 days away: "Boarding opens 2 hours before departure".
2. **4.5** `youssef` → Requests received → *No-show* on sami (Sfax → Gabès). Then `nour` → My bookings: warning (2 no-shows). Mark one more for nour → "Booking suspended".
3. **6.1** `admin` → `/reservations/manage/` → filter (status, route, dates) → CSV / Excel / PDF: the file contains only the filtered rows.

## Git (at least one commit per story, on `Gestion-Reservations`)

```bash
git checkout Gestion-Reservations
git pull origin Gestion-Utilisateurs
# copy the files of this handover, then:
git add reservations/qr.py reservations/models.py reservations/migrations reservations/services.py \
        reservations/forms.py reservations/views.py reservations/urls.py \
        reservations/templates/reservations/ticket.html reservations/templates/reservations/scan.html \
        reservations/templates/reservations/scan_result.html reservations/templates/reservations/detail.html \
        reservations/templates/reservations/index.html static/reservations
git commit -m "4.4: QR ticket and boarding scan for the driver"
git add reservations/templates/reservations/requests.html reservations/management
git commit -m "4.5: no-shows: driver marks them, passengers are warned then suspended"
git add reservations/queries.py reservations/exports.py reservations/templates/reservations/manage.html reservations/tests_sprint2.py SPRINT_2.md HANDOVER_RESERVATIONS_SPRINT2.md
git commit -m "6.1: reservations filters, pagination and CSV / Excel / PDF export"
git push origin Gestion-Reservations
```
