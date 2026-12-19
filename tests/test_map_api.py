import json
from datetime import datetime, timedelta, timezone

import pytest

from nerdant.survey import LAYERS, MIN_HEAT_POINTS, list_surveys


def iso(delta=timedelta(0)):
    return (datetime.now(timezone.utc) - delta).strftime("%Y-%m-%dT%H:%M:%SZ")


def add_survey(db, lat=23.13, lon=53.77, created=None, gas=None, gas_source="hardware", warming=False, **cols):
    cols = {"latitude": lat, "longitude": lon, **cols}
    if created:
        cols["created_at"] = created
    names = ", ".join(cols)
    sid = db.execute(f"INSERT INTO surveys ({names}) VALUES ({', '.join('?' * len(cols))})", list(cols.values())).lastrowid
    if gas is not None:
        db.execute(
            "INSERT INTO sensor_readings (survey_id, module, sensor, value, recorded_at, data_source, meta) "
            "VALUES (?, 'mapping', 'MQ-135', ?, ?, ?, ?)",
            (sid, gas, created or iso(), gas_source, json.dumps({"warming_up": warming, "device": "NERDANT_MEGA"})),
        )
    db.commit()
    return sid


def api(client, **params):
    response = client.get("/api/surveys", query_string=params)
    return response


# ---------- /api/surveys ----------

def test_empty_database(client):
    body = api(client).get_json()
    assert body["count"] == 0 and body["total"] == 0 and body["surveys"] == []
    assert body["min_heat_points"] == MIN_HEAT_POINTS == 5


def test_every_survey_is_returned_even_without_measurements(client, db):
    add_survey(db)  # location only
    add_survey(db, lat=23.2, lon=53.8, gas=412, noise_index=44.0, temperature_c=39.5, humidity_pct=20,
               pressure_hpa=1009, env_source_note="Weather app", env_observed_at="2026-12-12T10:00",
               location_method="browser", gps_accuracy_m=9.5, sensor_status="live", location_name="Dune 2", notes="Windy",
               weather_source="online", weather_conditions="Clear sky")
    surveys = api(client).get_json()["surveys"]
    assert len(surveys) == 2
    full = next(s for s in surveys if s["location_name"] == "Dune 2")
    assert full["gas"] == {"raw": 412, "source": "hardware", "recorded_at": full["gas"]["recorded_at"], "warming_up": False, "device": "NERDANT_MEGA"}
    assert (full["noise_index"], full["temperature_c"], full["humidity_pct"], full["pressure_hpa"]) == (44.0, 39.5, 20, 1009)
    assert (full["gps_accuracy_m"], full["location_method"], full["env_source_note"], full["notes"]) == (9.5, "browser", "Weather app", "Windy")
    assert (full["weather_source"], full["weather_conditions"]) == ("online", "Clear sky") and "location_source" not in full
    assert full["created_at"] and full["id"] and (full["latitude"], full["longitude"]) == (23.2, 53.8)
    empty = next(s for s in surveys if s["location_name"] is None)
    assert empty["gas"] is None and empty["noise_index"] is None and empty["temperature_c"] is None


def test_simulated_and_warming_readings_are_flagged(client, db):
    add_survey(db, gas=300, gas_source="simulated")
    add_survey(db, gas=310, warming=True)
    gas = [s["gas"] for s in api(client).get_json()["surveys"]]
    assert {g["source"] for g in gas} == {"simulated", "hardware"} and any(g["warming_up"] for g in gas)


def test_newest_survey_comes_first(client, db):
    add_survey(db, location_name="old", created=iso(timedelta(days=3)))
    add_survey(db, location_name="new", created=iso())
    assert [s["location_name"] for s in api(client).get_json()["surveys"]] == ["new", "old"]


def test_response_is_not_cached(client):
    assert api(client).headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("range_key,expected", [("all", 4), ("30d", 3), ("7d", 2), ("24h", 1)])
def test_time_range_filter(client, db, range_key, expected):
    for days in (0.1, 3, 20, 90):
        add_survey(db, created=iso(timedelta(days=days)))
    body = api(client, range=range_key).get_json()
    assert body["count"] == expected and body["total"] == 4


@pytest.mark.parametrize("which,expected", [("any", 4), ("real", 1), ("simulated", 1), ("none", 2)])
def test_sensor_source_filter(client, db, which, expected):
    add_survey(db, gas=300)
    add_survey(db, gas=310, gas_source="simulated")
    add_survey(db)
    add_survey(db, temperature_c=30)
    assert api(client, sensor=which).get_json()["count"] == expected


def test_filters_combine(client, db):
    add_survey(db, gas=300, created=iso(timedelta(days=20)))
    add_survey(db, gas=300, created=iso(timedelta(hours=1)))
    assert api(client, range="24h", sensor="real").get_json()["count"] == 1


@pytest.mark.parametrize("params", [{"range": "forever"}, {"sensor": "magic"}])
def test_unknown_filter_values_are_rejected(client, params):
    assert api(client, **params).status_code == 400


def test_the_number_of_returned_surveys_can_be_capped(db, app):
    for _ in range(5):
        add_survey(db)
    with app.app_context():
        from nerdant.db import get_db
        assert len(list_surveys(get_db(), limit=2)) == 2


def test_layer_descriptions_are_served_with_the_data(client):
    layers = api(client).get_json()["layers"]
    assert [l["key"] for l in layers] == ["gas", "noise", "temperature", "humidity", "pressure"] == [l["key"] for l in LAYERS]
    for layer in layers:
        assert layer["label"] and layer["unit"] and layer["unit_short"] and layer["min"] < layer["max"] and layer["note"]
    gas = layers[0]
    assert "relative" in gas["label"].lower() and "Not a gas concentration" in gas["note"] and "air-quality" in gas["note"]
    assert "Not decibels" in layers[1]["note"]


# ---------- /map ----------

def test_map_page_structure(client):
    html = client.get("/map").get_data(as_text=True)
    assert 'id="map"' in html and 'id="map-root"' in html
    for asset in ("vendor/leaflet/leaflet.css", "vendor/leaflet/leaflet.js", "vendor/leaflet-heat/leaflet-heat.js",
                  "js/charts.js", "js/dashboard.js", "js/map.js"):
        assert asset in html
    assert "OpenStreetMap" in html and 'data-min-heat="5"' in html
    assert 'href="/map/survey"' in html


def test_dashboard_shows_the_arduino_usb_status_before_any_script_runs(client, sensor):
    html = client.get("/map").get_data(as_text=True)
    for hook in ("data-sensor-dashboard", "data-dash-conn", "data-dash-port", "data-dash-raw", "data-dash-warm",
                 "data-dash-last", "data-dash-warning", "data-live-chart", "data-history-chart", "data-history-table",
                 "data-port-select", "data-port-apply"):
        assert hook in html, hook
    assert "COM9 @ 115200 baud" in html and "Disconnected" in html or "Starting" in html
    sensor.handle_line('{"sensor":"MQ135","raw":351,"elapsed_ms":2000,"status":"warming_up"}')
    html = client.get("/map").get_data(as_text=True)
    assert "351" in html and "Arduino USB Sensor" in html and "Warming up" in html and sensor.snapshot()["last_received_at"] in html


def test_dashboard_labels_simulated_readings(tmp_path, detector):
    from nerdant import create_app
    from nerdant.sensor import SensorBridge
    sim = SensorBridge(mode="simulated")
    sim._add({"device": "SIMULATED", "sensor": "MQ135", "raw": 333, "elapsed_ms": None, "status": "ok"}, "simulated")
    app = create_app(db_path=str(tmp_path / "d.db"), detector=detector, sensor=sim, start_sensor=False)
    html = app.test_client().get("/map").get_data(as_text=True)
    assert "Simulated Data" in html and "333" in html and "Arduino USB Sensor" not in html


def test_the_latest_endpoint_carries_the_display_description(client, sensor):
    body = client.get("/api/sensor/latest").get_json()
    assert set(body["display"]) == {"label", "kind", "port_text", "warmup_text"}


def test_map_page_offers_every_layer_and_filter(client):
    html = client.get("/map").get_data(as_text=True)
    for layer in LAYERS:
        assert f'value="{layer["key"]}"' in html
    for name in ("data-layer-select", "data-filter-range", "data-filter-sensor", "data-heat-toggle", "data-legend", "data-count"):
        assert name in html


def test_map_page_does_not_overclaim(client):
    text = client.get("/map").get_data(as_text=True).lower()
    assert "relative" in text and "not an official" in text and "air-quality" in text
    assert "not measured" in text  # areas between survey points


@pytest.mark.parametrize("path", ["vendor/leaflet/leaflet.js", "vendor/leaflet/leaflet.css", "vendor/leaflet/images/layers.png",
                                  "vendor/leaflet-heat/leaflet-heat.js", "js/map.js", "js/survey.js"])
def test_map_assets_are_served_locally(client, path):
    assert client.get(f"/static/{path}").status_code == 200


def test_map_page_accepts_a_survey_to_focus(client, db):
    sid = add_survey(db)
    assert client.get(f"/map?survey={sid}").status_code == 200
