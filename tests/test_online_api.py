import pytest

from nerdant import create_app
from nerdant.online import OnlineServices
from tests.test_online import IP_JSON, WEATHER_JSON, FakeHttp, payload_bytes  # noqa: F401

VALID = {"latitude": "23.13", "longitude": "53.77"}


def make_client(tmp_path, detector, sensor, payload=None, error=None, enabled=True):
    http = FakeHttp(payload, error)
    app = create_app(db_path=str(tmp_path / "o.db"), detector=detector, sensor=sensor, start_sensor=False,
                     online=OnlineServices(http_get=http, enabled=enabled))
    return app.test_client(), http


def saved(client, **fields):
    response = client.post("/map/survey", data={**VALID, **fields})
    assert response.status_code == 303, response.get_data(as_text=True)[:600]
    return client.get("/api/surveys").get_json()["surveys"][0]


# ---------- /api/weather ----------

def test_weather_endpoint_returns_values_with_their_source(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, WEATHER_JSON)
    body = client.post("/api/weather", data=VALID).get_json()
    assert body["ok"] is True and body["label"] == "Online Weather" and body["fetch_id"]
    assert body["values"] == {"temperature_c": 31.2, "humidity_pct": 41, "pressure_hpa": 1002.5, "conditions": "Mainly clear"}
    assert "Open-Meteo" in body["provider"] and body["observed_at"] == "2026-12-12T12:00"


@pytest.mark.parametrize("data", [{}, {"latitude": "abc", "longitude": "1"}, {"latitude": "95", "longitude": "1"}, {"latitude": "1", "longitude": "200"}])
def test_weather_needs_valid_coordinates(tmp_path, detector, sensor, data):
    client, http = make_client(tmp_path, detector, sensor, WEATHER_JSON)
    assert client.post("/api/weather", data=data).status_code == 400 and http.calls == []


def test_weather_failure_tells_the_user_to_type_values_instead(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, error=OSError("offline"))
    response = client.post("/api/weather", data=VALID)
    assert response.status_code == 502 and response.get_json()["ok"] is False and "manually" in response.get_json()["error"]


def test_weather_when_online_services_are_off(tmp_path, detector, sensor):
    client, http = make_client(tmp_path, detector, sensor, WEATHER_JSON, enabled=False)
    response = client.post("/api/weather", data=VALID)
    assert response.status_code == 503 and "switched off" in response.get_json()["error"] and http.calls == []


def test_weather_is_never_fetched_by_a_plain_get(tmp_path, detector, sensor):
    client, http = make_client(tmp_path, detector, sensor, WEATHER_JSON)
    assert client.get("/api/weather").status_code == 405 and http.calls == []


# ---------- /api/location/ip ----------

def test_ip_location_endpoint_is_labelled_approximate(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, IP_JSON)
    body = client.post("/api/location/ip").get_json()
    assert body["ok"] is True and body["label"] == "Approximate IP Location" and body["fetch_id"]
    assert (body["latitude"], body["longitude"]) == (24.4539, 54.3773) and "not gps" in body["note"].lower()


def test_ip_location_failure_and_off_switch(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, error=OSError("offline"))
    assert client.post("/api/location/ip").status_code == 502
    client, http = make_client(tmp_path, detector, sensor, IP_JSON, enabled=False)
    assert client.post("/api/location/ip").status_code == 503 and http.calls == []


# ---------- labels stay truthful when the survey is saved ----------

def fetch_weather(client):
    return client.post("/api/weather", data=VALID).get_json()


def test_unedited_online_weather_is_saved_as_online_weather(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, WEATHER_JSON)
    w = fetch_weather(client)
    s = saved(client, temperature_c="31.2", humidity_pct="41", pressure_hpa="1002.5", weather_conditions="Mainly clear", weather_fetch_id=w["fetch_id"])
    assert s["weather_source"] == "online" and "Open-Meteo" in s["env_source_note"] and s["env_observed_at"] == "2026-12-12T12:00"
    assert (s["temperature_c"], s["weather_conditions"]) == (31.2, "Mainly clear")


def test_online_weather_that_the_user_edited_is_saved_as_manual(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, WEATHER_JSON)
    w = fetch_weather(client)
    s = saved(client, temperature_c="35", humidity_pct="41", weather_fetch_id=w["fetch_id"], env_source_note="Handheld thermometer")
    assert s["weather_source"] == "manual" and s["env_source_note"] == "Handheld thermometer"


def test_a_forged_or_expired_weather_id_cannot_make_values_look_online(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, WEATHER_JSON)
    s = saved(client, temperature_c="31.2", weather_fetch_id="made-up-id-123")
    assert s["weather_source"] == "manual"


def test_weather_values_typed_without_any_fetch_are_manual(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, WEATHER_JSON)
    assert saved(client, temperature_c="31.2", weather_conditions="Dusty")["weather_source"] == "manual"


def test_unedited_ip_location_is_saved_as_approximate_ip_location(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, IP_JSON)
    loc = client.post("/api/location/ip").get_json()
    s = saved(client, latitude="24.4539", longitude="54.3773", location_method="ip", location_fetch_id=loc["fetch_id"], temperature_c="30")
    assert s["location_method"] == "ip" and s["gps_accuracy_m"] is None


def test_ip_location_that_was_edited_or_forged_is_saved_as_manual(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, IP_JSON)
    loc = client.post("/api/location/ip").get_json()
    edited = saved(client, latitude="24.5", longitude="54.3773", location_method="ip", location_fetch_id=loc["fetch_id"], temperature_c="30")
    forged = saved(client, latitude="24.4539", longitude="54.3773", location_method="ip", location_fetch_id="nope", temperature_c="30")
    assert edited["location_method"] == "manual" and forged["location_method"] == "manual"


def test_a_manual_location_can_not_borrow_an_ip_or_gps_label(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor)
    s = saved(client, location_method="manual", gps_accuracy_m="5", temperature_c="30")
    assert s["location_method"] == "manual" and s["gps_accuracy_m"] is None


def test_the_form_works_with_online_services_off(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, enabled=False)
    html = client.get("/map/survey").get_data(as_text=True)
    assert 'name="temperature_c"' in html and 'name="latitude"' in html
    assert "data-fetch-weather" not in html and "data-ip-location" not in html and "switched off" in html.lower()
    assert saved(client, temperature_c="30")["weather_source"] == "manual"


def test_the_form_offers_the_online_buttons_with_a_privacy_note(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor)
    html = client.get("/map/survey").get_data(as_text=True)
    assert "data-fetch-weather" in html and "data-ip-location" in html
    assert "public IP address" in html and "approximate" in html.lower()


def test_changing_only_the_conditions_text_makes_the_weather_manual(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, WEATHER_JSON)
    w = fetch_weather(client)
    s = saved(client, temperature_c="31.2", humidity_pct="41", pressure_hpa="1002.5", weather_conditions="Dusty", weather_fetch_id=w["fetch_id"])
    assert s["weather_source"] == "manual" and s["weather_conditions"] == "Dusty"


def test_adding_a_value_the_service_did_not_return_makes_the_weather_manual(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, {"current": {"time": "2026-12-12T12:00", "temperature_2m": 30.0}})
    w = fetch_weather(client)
    assert saved(client, temperature_c="30", weather_fetch_id=w["fetch_id"])["weather_source"] == "online"
    assert saved(client, temperature_c="30", humidity_pct="20", weather_fetch_id=w["fetch_id"])["weather_source"] == "manual"


def test_conditions_alone_that_match_are_still_online(tmp_path, detector, sensor):
    client, _ = make_client(tmp_path, detector, sensor, WEATHER_JSON)
    w = fetch_weather(client)
    assert saved(client, weather_conditions="Mainly clear", weather_fetch_id=w["fetch_id"])["weather_source"] == "online"
