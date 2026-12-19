import json

import pytest

from nerdant.online import OnlineError, OnlineServices

WEATHER_JSON = {
    "current": {"time": "2026-12-12T12:00", "temperature_c": None, "temperature_2m": 31.24, "relative_humidity_2m": 41,
                "surface_pressure": 1002.46, "weather_code": 1},
}
IP_JSON = {"success": True, "ip": "203.0.113.5", "city": "Abu Dhabi", "region": "Abu Dhabi", "country": "United Arab Emirates",
           "latitude": 24.4539, "longitude": 54.3773}


class FakeHttp:
    def __init__(self, payload=None, error=None):
        self.payload, self.error, self.calls = payload, error, []

    def __call__(self, url, timeout):
        self.calls.append((url, timeout))
        if self.error:
            raise self.error
        return payload_bytes(self.payload)


def payload_bytes(payload):
    return payload if isinstance(payload, bytes) else json.dumps(payload).encode()


class Clock:
    now = 1000.0

    def __call__(self):
        return self.now


def service(payload=None, error=None, **kw):
    http = FakeHttp(payload, error)
    return OnlineServices(http_get=http, **kw), http


# ---------- weather ----------

def test_weather_is_parsed_into_labelled_values():
    svc, http = service(WEATHER_JSON)
    result = svc.fetch_weather(23.13, 53.77)
    assert (result["temperature_c"], result["humidity_pct"], result["pressure_hpa"]) == (31.2, 41, 1002.5)
    assert result["conditions"] == "Mainly clear" and result["observed_at"] == "2026-12-12T12:00"
    assert "Open-Meteo" in result["provider"] and "not measured on site" in result["provider"] and result["fetch_id"]


def test_the_weather_request_uses_the_coordinates_and_a_timeout():
    svc, http = service(WEATHER_JSON)
    svc.fetch_weather(23.13, 53.77)
    url, timeout = http.calls[0]
    assert url.startswith("https://api.open-meteo.com/") and "latitude=23.13" in url and "longitude=53.77" in url
    assert "temperature_2m" in url and "relative_humidity_2m" in url and "surface_pressure" in url and 0 < timeout <= 10


def test_missing_weather_fields_stay_missing():
    svc, _ = service({"current": {"time": "2026-12-12T12:00", "temperature_2m": 30.0}})
    result = svc.fetch_weather(23, 53)
    assert result["temperature_c"] == 30.0 and result["humidity_pct"] is None and result["pressure_hpa"] is None
    assert result["conditions"] is None


def test_out_of_range_weather_values_are_dropped_not_stored():
    svc, _ = service({"current": {"time": "2026-12-12T12:00", "temperature_2m": 400, "relative_humidity_2m": 55}})
    result = svc.fetch_weather(23, 53)
    assert result["temperature_c"] is None and result["humidity_pct"] == 55


@pytest.mark.parametrize("payload", [{}, {"current": {}}, {"current": []}, [], {"current": {"temperature_2m": "hot"}}, b"not json", b""])
def test_unusable_weather_answers_are_refused(payload):
    svc, _ = service(payload)
    with pytest.raises(OnlineError) as caught:
        svc.fetch_weather(23, 53)
    assert "manually" in str(caught.value)


@pytest.mark.parametrize("error", [OSError("no route"), TimeoutError("timed out"), ValueError("boom")])
def test_no_internet_is_a_friendly_error(error):
    svc, _ = service(error=error)
    with pytest.raises(OnlineError) as caught:
        svc.fetch_weather(23, 53)
    assert "could not reach" in str(caught.value).lower() and "manually" in str(caught.value)


def test_nothing_is_fetched_when_online_services_are_off():
    svc, http = service(WEATHER_JSON, enabled=False)
    with pytest.raises(OnlineError) as caught:
        svc.fetch_weather(23, 53)
    assert "switched off" in str(caught.value) and http.calls == []
    with pytest.raises(OnlineError):
        svc.fetch_ip_location()
    assert http.calls == []


@pytest.mark.parametrize("code,text", [(0, "Clear sky"), (3, "Overcast"), (45, "Fog"), (63, "Rain"), (95, "Thunderstorm")])
def test_weather_codes_become_plain_words(code, text):
    svc, _ = service({"current": {"time": "2026-12-12T12:00", "temperature_2m": 20, "weather_code": code}})
    assert svc.fetch_weather(23, 53)["conditions"] == text


def test_an_unknown_weather_code_gives_no_conditions_rather_than_a_guess():
    svc, _ = service({"current": {"time": "2026-12-12T12:00", "temperature_2m": 20, "weather_code": 12345}})
    assert svc.fetch_weather(23, 53)["conditions"] is None


# ---------- approximate IP location ----------

def test_ip_location_is_parsed_and_marked_approximate():
    svc, http = service(IP_JSON)
    result = svc.fetch_ip_location()
    assert (result["latitude"], result["longitude"]) == (24.4539, 54.3773)
    assert result["place"] == "Abu Dhabi, United Arab Emirates"  # city and region are not repeated
    assert "approximate" in result["note"].lower() and "not gps" in result["note"].lower() and result["fetch_id"]
    assert http.calls[0][0].startswith("https://")


def test_the_ip_service_address_can_be_changed():
    svc, http = service(IP_JSON, ip_url="https://example.test/where")
    svc.fetch_ip_location()
    assert http.calls[0][0] == "https://example.test/where"


@pytest.mark.parametrize(
    "payload",
    [{"success": False, "message": "limit"}, {}, {"latitude": 95, "longitude": 10}, {"latitude": 10, "longitude": 190},
     {"latitude": "x", "longitude": 1}, [], b"<html>", {"latitude": float("nan"), "longitude": 1}],
)
def test_unusable_ip_answers_are_refused(payload):
    svc, _ = service(payload)  # (json.dumps writes NaN as a bare NaN, which json.loads reads back)
    with pytest.raises(OnlineError):
        svc.fetch_ip_location()


def test_an_ip_service_that_uses_lat_lon_keys_is_understood():
    svc, _ = service({"lat": 25.2, "lon": 55.27, "city": "Dubai", "country": "United Arab Emirates"})
    assert svc.fetch_ip_location()["latitude"] == 25.2


# ---------- remembering what was fetched ----------

def test_fetched_results_can_be_recalled_by_id_for_a_while():
    clock = Clock()
    svc, _ = service(WEATHER_JSON, clock=clock, ttl=900)
    fetch_id = svc.fetch_weather(23, 53)["fetch_id"]
    assert svc.recall("weather", fetch_id)["temperature_c"] == 31.2
    clock.now += 901
    assert svc.recall("weather", fetch_id) is None


def test_an_id_only_works_for_the_kind_it_was_issued_for():
    svc, _ = service(WEATHER_JSON)
    fetch_id = svc.fetch_weather(23, 53)["fetch_id"]
    assert svc.recall("location", fetch_id) is None
    assert svc.recall("weather", "nonsense") is None and svc.recall("weather", None) is None and svc.recall("weather", "") is None


def test_only_the_most_recent_results_are_remembered():
    svc, _ = service(WEATHER_JSON)
    ids = [svc.fetch_weather(23, 53)["fetch_id"] for _ in range(60)]
    assert svc.recall("weather", ids[0]) is None and svc.recall("weather", ids[-1]) is not None


def test_ids_are_not_guessable():
    svc, _ = service(WEATHER_JSON)
    ids = {svc.fetch_weather(23, 53)["fetch_id"] for _ in range(10)}
    assert len(ids) == 10 and all(len(i) >= 8 for i in ids)
