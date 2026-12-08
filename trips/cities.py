"""Cities offered as suggestions in the trip forms (free text is still accepted).

Sprint 2 · story 3.6: each suggested city also has its map position (latitude,
longitude of the town centre), so the route can be drawn without any geocoding
service or API key. A city typed by hand that is not in this list is simply
left off the map.
"""
import unicodedata

# city: (latitude, longitude)
CITY_COORDS = {
    # 24 governorate capitals
    "Ariana": (36.8625, 10.1956),
    "Béja": (36.7256, 9.1817),
    "Ben Arous": (36.7531, 10.2189),
    "Bizerte": (37.2744, 9.8739),
    "Gabès": (33.8815, 10.0982),
    "Gafsa": (34.4250, 8.7842),
    "Jendouba": (36.5011, 8.7802),
    "Kairouan": (35.6781, 10.0963),
    "Kasserine": (35.1676, 8.8365),
    "Kébili": (33.7044, 8.9690),
    "Le Kef": (36.1826, 8.7149),
    "Mahdia": (35.5047, 11.0622),
    "La Manouba": (36.8081, 10.0972),
    "Médenine": (33.3549, 10.5055),
    "Monastir": (35.7643, 10.8113),
    "Nabeul": (36.4561, 10.7376),
    "Sfax": (34.7406, 10.7603),
    "Sidi Bouzid": (35.0382, 9.4849),
    "Siliana": (36.0849, 9.3708),
    "Sousse": (35.8256, 10.6411),
    "Tataouine": (32.9297, 10.4518),
    "Tozeur": (33.9197, 8.1335),
    "Tunis": (36.8065, 10.1815),
    "Zaghouan": (36.4029, 10.1429),
    # other towns people travel to
    "Hammamet": (36.4000, 10.6167),
    "Djerba": (33.8756, 10.8575),
    "Zarzis": (33.5039, 11.1122),
    "Tabarka": (36.9544, 8.7580),
    "Kelibia": (36.8475, 11.0939),
    "Hammam Sousse": (35.8609, 10.5943),
    "Port El Kantaoui": (35.8925, 10.5961),
    "La Marsa": (36.8782, 10.3247),
    "Carthage": (36.8528, 10.3233),
    "Sidi Bou Said": (36.8687, 10.3417),
    "Ksar Hellal": (35.6429, 10.8911),
    "Moknine": (35.6333, 10.9000),
    "Msaken": (35.7333, 10.5833),
    "El Jem": (35.2964, 10.7066),
    "Kerkennah": (34.7128, 11.1934),
    "Douz": (33.4569, 9.0203),
    "Nefta": (33.8731, 7.8777),
    "Ain Draham": (36.7792, 8.6869),
    "Grombalia": (36.6000, 10.5000),
    "Enfidha": (36.1353, 10.3808),
    "Bou Argoub": (36.5300, 10.5500),
    "Mateur": (37.0400, 9.6656),
    "Menzel Bourguiba": (37.1536, 9.7856),
    "Testour": (36.5511, 9.4431),
    "Dougga": (36.4222, 9.2186),
    "Thala": (35.5728, 8.6714),
    "Sbeitla": (35.2297, 9.1297),
    "Gammarth": (36.9181, 10.2872),
}

TUNISIAN_CITIES = list(CITY_COORDS)

# Other spellings people type -> the name used above
ALIASES = {
    "El Kef": "Le Kef", "Kef": "Le Kef", "Manouba": "La Manouba", "Marsa": "La Marsa",
    "Houmt Souk": "Djerba", "Jerba": "Djerba", "Klibia": "Kelibia", "M'saken": "Msaken",
    "Sidi Bousaid": "Sidi Bou Said", "El Kantaoui": "Port El Kantaoui",
}


def _key(name):
    """'  Kébili ' -> 'kebili': no accents, no case, single spaces, - and ' ignored."""
    text = unicodedata.normalize("NFKD", str(name or ""))
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("-", " ").replace("'", "").replace("’", "")
    return " ".join(text.split()).casefold()


_LOOKUP = {_key(name): name for name in CITY_COORDS}
_LOOKUP.update({_key(alias): name for alias, name in ALIASES.items()})


def known_city(name):
    """The name of `name` in CITY_COORDS, or None when the city is not on our map."""
    return _LOOKUP.get(_key(name))


def city_point(name):
    """(latitude, longitude) of a city, or None when it is not on our map."""
    known = known_city(name)
    return CITY_COORDS[known] if known else None


def city_lookup():
    """{key: {"name", "lat", "lng"}} for the live map of the trip form (static/trips/map_preview.js
    builds the same keys as `_key`), aliases included."""
    table = {}
    for key, name in _LOOKUP.items():
        lat, lng = CITY_COORDS[name]
        table[key] = {"name": name, "lat": lat, "lng": lng}
    return table
