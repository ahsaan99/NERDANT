"""Optional online helpers: current weather and an approximate location from the internet connection.

Both are strictly opt-in (a button the user presses) and can be switched off with
NERDANT_ONLINE_SERVICES=off. Everything they return is labelled with where it came
from. A result is only ever saved as "Online Weather" or "Approximate IP Location" if
the saved values still match what the service returned: the server remembers each
fetch for a short time and checks, so the label cannot be added by editing a form.
"""
import json
import math
import secrets
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict
from datetime import datetime

from .survey import MEASUREMENT_LIMITS

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
IP_LOCATION_URL = "https://ipwho.is/"
WEATHER_PROVIDER = "Open-Meteo online weather (model data for this location, times in UTC), not measured on site"
IP_NOTE = "Approximate: usually city level and can be many kilometres off. Not GPS."

# WMO weather interpretation codes, as used by Open-Meteo.
WEATHER_CODES = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Freezing fog",
    51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle", 56: "Freezing drizzle", 57: "Dense freezing drizzle",
    61: "Light rain", 63: "Rain", 65: "Heavy rain", 66: "Freezing rain", 67: "Heavy freezing rain",
    71: "Light snow", 73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Light rain showers",
    81: "Rain showers", 82: "Heavy rain showers", 85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Thunderstorm with heavy hail",
}


class OnlineError(Exception):
    """A problem that can be shown to the user as it is."""


def _urllib_get(url, timeout):
    request = urllib.request.Request(url, headers={"User-Agent": "NERDANT/1.0 (environmental survey prototype)",
                                                   "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(200_000)


def _number(value, low=None, high=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    if (low is not None and value < low) or (high is not None and value > high):
        return None
    return value


class OnlineServices:
    def __init__(self, enabled=True, http_get=None, ip_url=IP_LOCATION_URL, clock=time.time, ttl=900, timeout=6, keep=50):
        self.enabled, self.ip_url, self.timeout, self.ttl, self.keep = enabled, ip_url, timeout, ttl, keep
        self._http_get = http_get or _urllib_get
        self._clock = clock
        self._store = OrderedDict()
        self._lock = threading.Lock()

    # ----- remembering what was fetched -----

    def remember(self, kind, data):
        fetch_id = secrets.token_urlsafe(9)
        with self._lock:
            self._store[fetch_id] = (kind, dict(data), self._clock())
            while len(self._store) > self.keep:
                self._store.popitem(last=False)
        return fetch_id

    def recall(self, kind, fetch_id):
        if not isinstance(fetch_id, str) or not fetch_id:
            return None
        with self._lock:
            item = self._store.get(fetch_id)
        if item is None or item[0] != kind or self._clock() - item[2] > self.ttl:
            return None
        return dict(item[1])

    # ----- fetching -----

    def _get_json(self, url, what, fallback):
        if not self.enabled:
            raise OnlineError(f"Online services are switched off (NERDANT_ONLINE_SERVICES=off). {fallback}")
        try:
            raw = self._http_get(url, self.timeout)
        except Exception:
            raise OnlineError(f"Could not reach the {what} service (is the laptop online?). {fallback}") from None
        try:
            return json.loads(raw)
        except (ValueError, TypeError):
            raise OnlineError(f"The {what} service sent an unexpected answer. {fallback}") from None

    def fetch_weather(self, latitude, longitude):
        fallback = "Enter the values manually."
        query = urllib.parse.urlencode({
            "latitude": f"{latitude:.6f}".rstrip("0").rstrip("."), "longitude": f"{longitude:.6f}".rstrip("0").rstrip("."),
            "current": "temperature_2m,relative_humidity_2m,surface_pressure,weather_code",
        }, safe=",")
        data = self._get_json(f"{WEATHER_URL}?{query}", "weather", fallback)
        current = data.get("current") if isinstance(data, dict) else None
        if not isinstance(current, dict):
            raise OnlineError(f"The weather service sent an unexpected answer. {fallback}")
        limits = {k: v for k, v in MEASUREMENT_LIMITS.items()}
        values = {}
        for key, field in (("temperature_c", "temperature_2m"), ("humidity_pct", "relative_humidity_2m"), ("pressure_hpa", "surface_pressure")):
            _label, low, high, _unit = limits[key]
            number = _number(current.get(field), low, high)
            values[key] = None if number is None else round(number, 1)
        code = current.get("weather_code")
        conditions = WEATHER_CODES.get(int(code)) if _number(code) is not None and float(code).is_integer() else None
        if all(v is None for v in values.values()) and conditions is None:
            raise OnlineError(f"The weather service sent no usable values. {fallback}")
        observed = None
        try:
            observed = datetime.fromisoformat(str(current.get("time"))).isoformat(timespec="minutes")
        except ValueError:
            pass
        result = {**values, "conditions": conditions, "observed_at": observed, "provider": WEATHER_PROVIDER}
        result["fetch_id"] = self.remember("weather", result)
        return result

    def fetch_ip_location(self):
        fallback = "Enter the coordinates manually."
        data = self._get_json(self.ip_url, "location", fallback)
        if not isinstance(data, dict) or data.get("success") is False:
            raise OnlineError(f"The location service could not place this connection. {fallback}")
        lat = _number(data.get("latitude", data.get("lat")), -90, 90)
        lon = _number(data.get("longitude", data.get("lon")), -180, 180)
        if lat is None or lon is None:
            raise OnlineError(f"The location service sent no usable position. {fallback}")
        parts = []
        for key in ("city", "region", "country"):
            part = data.get(key)
            if isinstance(part, str) and part.strip() and (not parts or parts[-1] != part.strip()):
                parts.append(part.strip())
        result = {"latitude": round(lat, 4), "longitude": round(lon, 4), "place": ", ".join(parts), "note": IP_NOTE}
        result["fetch_id"] = self.remember("location", result)
        return result
