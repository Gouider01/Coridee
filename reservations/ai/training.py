"""Module 4 - Reservations · Sprint 3 · story 4.6 · training of the recommendations  ·  Owner: Selim Aschi

CoRide has too few real bookings to learn from, so the weights come from SIMULATED passengers. Each
one has one to three usual routes, a usual hour, a budget and sometimes a favourite driver, and
chooses among 25 trips with some chance. The regression learns which of the six numbers of
recommend.py tell the chosen trip from the others. To be repeated on real bookings later.
"""
import json
import math
import random
from datetime import datetime, timedelta

from trips.ai.price import model_price, road_km
from trips.cities import TUNISIAN_CITIES

from .recommend import FEATURES, HALF_LIFE_DAYS, MODEL_FILE, Past, Ride, closeness, features

START = datetime(2026, 3, 2)
TRIPS_SHOWN = 25


def _ride(rng, day, route=None):
    origin, destination = route or rng.sample(TUNISIAN_CITIES, 2)
    when = START + timedelta(days=day + rng.randrange(14), hours=rng.randint(5, 21), minutes=rng.choice([0, 30]))
    price = model_price(max(road_km([origin, destination]), 5)) * math.exp(rng.gauss(0, 0.18))
    return Ride((origin, destination), when, price, rng.randrange(400), min(5, max(1, rng.gauss(4, 0.7))))


def passenger(rng):
    """(past bookings, trips shown, index of the trip chosen)."""
    routes = [tuple(rng.sample(TUNISIAN_CITIES, 2)) for _ in range(rng.randint(1, 3))]
    hour, budget, loyal = rng.gauss(12, 4), rng.uniform(1, 5), rng.uniform(0, 2.5)
    past, drivers = [], [rng.randrange(400) for _ in range(3)]
    for _ in range(rng.randint(1, 12)):
        route = rng.choices(routes, [4, 2, 1][:len(routes)])[0]
        route = route[::-1] if rng.random() < 0.4 else route
        ride, age = _ride(rng, 0, route), rng.uniform(1, 200)
        when = (START - timedelta(days=age)).replace(hour=int(min(22, max(5, rng.gauss(hour, 1.5)))))
        past.append(Past(*route, when, ride.price, rng.choice(drivers), 0.5 ** (age / HALF_LIFE_DAYS)))

    shown = []
    for _ in range(TRIPS_SHOWN):
        route = rng.choice(routes) if rng.random() < 0.3 else None
        ride = _ride(rng, 1, route[::-1] if route and rng.random() < 0.5 else route)
        shown.append(ride._replace(driver=rng.choice(drivers)) if rng.random() < 0.1 else ride)

    def liking(ride):
        """What the passenger really wants; the model never sees this."""
        fit = max(share * closeness(ride.cities[0], a) * closeness(ride.cities[1], b)
                  for route, share in zip(routes, (1.0, 0.8, 0.6)) for (a, b) in (route, route[::-1]))
        late = min(abs(ride.when.hour - hour), 12)
        dear = ride.price / model_price(max(road_km(ride.cities), 5)) - 1
        return (7 * fit - 0.25 * late - budget * max(dear, 0) + loyal * (ride.driver in drivers)
                + 0.5 * (ride.rating - 4) - math.log(-math.log(rng.random())))      # chance
    return past, shown, max(range(len(shown)), key=lambda i: liking(shown[i]))


def train(count=2500, seed=11):
    """(model, report). Measured on passengers the regression has not seen."""
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    rng = random.Random(seed)
    people = []
    for _ in range(count):
        past, shown, chosen = passenger(rng)
        people.append((np.array([features(past, ride) for ride in shown]), chosen, [r.when for r in shown]))
    cut = count * 4 // 5
    rows = np.vstack([p[0] for p in people[:cut]])
    picked = np.concatenate([np.arange(TRIPS_SHOWN) == p[1] for p in people[:cut]])
    fitted = LogisticRegression(max_iter=500, class_weight="balanced").fit(rows, picked)

    def in_first_three(order):
        return sum(p[1] in order(p)[:3] for p in people[cut:]) / (count - cut)

    report = {
        "simulated passengers": count,
        "chosen trip among the 3 recommended": f"{in_first_three(lambda p: np.argsort(-fitted.decision_function(p[0]))):.1%}",
        "same, with the 3 next departures": f"{in_first_three(lambda p: np.argsort(p[2])):.1%}",
        "same, with the usual route only": f"{in_first_three(lambda p: np.argsort(-p[0][:, 0], kind='stable')):.1%}",
    }
    return {"start": round(float(fitted.intercept_[0]), 4),
            "weights": {n: round(float(w), 4) for n, w in zip(FEATURES, fitted.coef_[0])}}, report


def save(known):
    MODEL_FILE.write_text(json.dumps(known, indent=1), encoding="utf-8", newline="\n")
