"""Module 3 - Trips · Sprint 2 · story 3.6 · data for the route map  ·  Owner: Wasim Snoussi

The page draws the map with Leaflet + OpenStreetMap tiles (free, no API key).
The road route is asked to an OSRM server from the browser; when it does not
answer, the cities are joined by straight lines. Only city positions are sent,
never anything about the users.

settings.TRIPS_ROUTING_URL (optional) changes the OSRM server; "" turns road
routing off (straight lines only).
"""
from math import asin, cos, radians, sin, sqrt

from django.conf import settings

from .cities import city_point

OSRM_URL = "https://router.project-osrm.org/route/v1/driving/"
EARTH_RADIUS_KM = 6371


def routing_url():
    return getattr(settings, "TRIPS_ROUTING_URL", OSRM_URL)


def distance_km(a, b):
    """Straight-line (great-circle) distance between two (lat, lng) points."""
    lat1, lng1, lat2, lng2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * asin(sqrt(h))


def route_map(cities):
    """Map data for an ordered list of cities (departure, stops…, arrival).

    points   [{"name", "kind": start|stop|end, "lat", "lng"}] for the cities we can place
    missing  the cities typed by hand that are not in our list (left off the map)
    km       straight-line length of the route through the placed cities
    show     True when at least 2 cities can be placed (otherwise no map)
    """
    points, missing = [], []
    last = len(cities) - 1
    for i, city in enumerate(cities):
        point = city_point(city)
        if point is None:
            missing.append(city)
            continue
        kind = "start" if i == 0 else "end" if i == last else "stop"
        points.append({"name": city, "kind": kind, "lat": point[0], "lng": point[1]})

    km = sum(distance_km((a["lat"], a["lng"]), (b["lat"], b["lng"]))
             for a, b in zip(points, points[1:]))
    return {"points": points, "missing": missing, "km": round(km),
            "show": len(points) >= 2, "routing": routing_url()}
