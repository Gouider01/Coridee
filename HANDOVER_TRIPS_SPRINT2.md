# Handover · Trips (Module 3) · Sprint 2 · Wasim Snoussi

Built on top of `Gestion-Reservations` (Reservations Sprint 2 + Users Sprint 2 + integrated Sprint 1). **Nothing in `users/`, `vehicles/`, `reservations/`, `communication/`, `config/` or `templates/` was changed.**
Only `trips/`, `static/trips/` and the Module 3 tick-boxes of `SPRINT_2.md` changed. No new migration.

## Stories

| Story | What it does | Pts |
|---|---|---|
| **3.5** | Passenger search `/trips/`: route (stops count, right direction), **date or date range** (`Date` + `Until`), seats, **min / max price**, **sort** (earliest, cheapest, most expensive, most seats left). Results are **paginated** (10 per page) and the filters stay on every page. The active filters are shown as chips. Every field is validated (dates not in the past, at most 180 days ahead, end ≥ start, price 0–500, max ≥ min). | 5 |
| **3.6** | **Map of the route** on the trip page: departure, every stop and arrival on an OpenStreetMap map (Leaflet, free, no API key). The road route, its distance and its duration come from the public **OSRM** server; when it does not answer, the cities are joined by a dashed straight line. A **live map** also appears on the publish / edit form while the driver types the cities. | 5 |
| **6.1** | Admin list `/trips/manage/`: search (several words: city, stop, driver, e-mail, plate), filters (status, city, driver, departure dates, price range), sort, pagination (15/page, filters kept). Export of the **same filtered list** as CSV, Excel and a PDF report (summary: trips by status, seats offered / booked, fill rate, average price). | 3 |

## How the map works (3.6)

- `trips/cities.py` holds the position of the 52 suggested cities. Lookup ignores case, accents and dashes (`kebili` → `Kébili`) and knows a few other names (`El Kef`, `Houmt Souk`…).
- A city typed by hand that is not in the list is left off the map, with a note under it ("Not on the map: …"). With fewer than 2 known cities there is no map.
- Only city positions are sent to OSRM, never anything about the users. `settings.TRIPS_ROUTING_URL` (optional) changes the server; `""` turns road routing off.
- Leaflet 1.9.4 is loaded from unpkg with an SRI hash (`trips/templates/trips/_leaflet.html`). The map needs internet (tiles); without it, the page says so and everything else works.

## Files

New: `trips/queries.py`, `trips/maps.py`, `trips/exports.py`, `trips/tests_sprint2.py`,
`trips/management/commands/seed_trips_sprint2.py`, `trips/templates/trips/_leaflet.html`,
`static/trips/map.js`, `static/trips/map_preview.js`.
Changed: `trips/cities.py`, `trips/forms.py`, `trips/views.py`, `trips/urls.py`, `static/trips/trips.css`,
templates `index.html`, `detail.html`, `form.html`, `manage.html`.

Reused from Module 1 as `SPRINT_2.md` asks: `users/manage/_pagination.html`, `users.queries.active_filters`, the filter / pager styles of `static/users/users.css`, and the export pattern of `users/exports.py`.

## No new package

Excel and PDF use `openpyxl` and `reportlab` (already in `requirements.txt` since Users Sprint 2). Leaflet is a browser library loaded from its CDN.

## Run it

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_all --reset              # demo accounts
python manage.py seed_trips_sprint2            # NEW: 16 extra open trips for the Sprint 2 demo
python manage.py runserver
python manage.py test trips                    # Module 3 only (48 new tests in tests_sprint2.py)
python manage.py test                          # whole suite: 324 tests pass
```

Demo accounts (password `Demo12345!`): `sami@coride.tn` (passenger), `leila@coride.tn` / `youssef@coride.tn` (drivers), `admin@coride.tn`.

## Demo script (5 minutes)

1. **3.5** `sami` → *Find a trip*: 3 pages of trips. Search **From** `Tunis`, **Max price** `20`, **Sort** *Cheapest first* → chips appear, change page: the filters stay. Try **Date** after **Until** → "The end date must be on or after the start date". Try **Max** below **Min** → error under the field.
2. **3.6** Open *Tunis → Douz* (4 stops): map with the road route, "About … km by road · … h … without traffic". Open *Sousse → Tunis* via Bouficha: "Not on the map: Bouficha". Then `leila` → *Publish a trip*, type `Tunis`, then `Sfax`, then a stop `Sousse`: the map draws itself as you type.
3. **6.1** `admin` → *Trips* (`/trips/manage/`): search `tunis leila`, filter status *Open* and price 10–30, sort *Cheapest first* → **CSV / Excel / PDF report**: the files contain only the filtered trips; the PDF starts with the summary figures.
