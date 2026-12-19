import json
import re

import pytest

HW = '{"sensor":"MQ135","raw":350,"elapsed_ms":14000,"status":"ok"}'
VALID = {"latitude": "23.13", "longitude": "53.77", "temperature_c": "41"}


def post(client, **fields):
    return client.post("/map/survey", data={**VALID, **fields})


def saved_id(response):
    assert response.status_code == 303, response.get_data(as_text=True)[:500]
    return int(response.headers["Location"].rstrip("/").rsplit("/", 1)[1])


def row(db, table="surveys"):
    return db.execute(f"SELECT * FROM {table} ORDER BY id DESC").fetchone()


# ---------- the form page ----------

def test_form_page_has_every_field(client):
    html = client.get("/map/survey").get_data(as_text=True)
    for name in ("latitude", "longitude", "gps_accuracy_m", "location_method", "location_fetch_id", "weather_fetch_id", "weather_conditions", "location_name", "include_sensor",
                 "reading_seq", "noise_index", "temperature_c", "humidity_pct", "pressure_hpa",
                 "env_source_note", "env_observed_at", "notes"):
        assert f'name="{name}"' in html, name


def test_form_is_honest_about_what_each_value_is(client):
    html = client.get("/map/survey").get_data(as_text=True).lower()
    assert "relative" in html and "not a calibrated" in html  # gas and noise
    assert "entered manually" in html
    assert "no audio is recorded" in html


def test_form_shows_the_sensor_state(client, sensor):
    html = client.get("/map/survey").get_data(as_text=True)
    assert 'data-sensor-status="starting"' in html or 'data-sensor-status="' in html
    sensor.handle_line(HW)
    assert "350" in client.get("/map/survey").get_data(as_text=True)


def test_form_when_the_sensor_is_switched_off(tmp_path, detector):
    from nerdant import create_app
    from nerdant.sensor import SensorBridge
    app = create_app(db_path=str(tmp_path / "o.db"), detector=detector, sensor=SensorBridge(mode="off"), start_sensor=False)
    html = app.test_client().get("/map/survey").get_data(as_text=True)
    assert "switched off" in html


def test_simulated_readings_are_labelled_on_the_form(tmp_path, detector):
    from nerdant import create_app
    from nerdant.sensor import SensorBridge
    sim = SensorBridge(mode="simulated")
    sim._add({"device": "SIMULATED", "sensor": "MQ135", "raw": 321, "elapsed_ms": None, "status": "ok"}, "simulated")
    app = create_app(db_path=str(tmp_path / "s.db"), detector=detector, sensor=sim, start_sensor=False)
    html = app.test_client().get("/map/survey").get_data(as_text=True)
    assert "SIMULATED" in html and "321" in html


# ---------- saving ----------

def test_manual_survey_is_saved(client, db):
    sid = saved_id(post(client, location_name="Liwa dunes"))
    r = row(db)
    assert r["id"] == sid and (r["latitude"], r["longitude"]) == (23.13, 53.77)
    assert (r["location_method"], r["gps_accuracy_m"], r["location_name"]) == ("manual", None, "Liwa dunes")
    assert (r["temperature_c"], r["env_source"], r["noise_index"], r["sensor_status"]) == (41.0, "manual", None, "none")
    assert db.execute("SELECT COUNT(*) FROM sensor_readings").fetchone()[0] == 0  # nothing invented


def test_full_survey_stores_gps_noise_sensor_and_manual_values(client, db, sensor):
    sensor.handle_line(HW)
    sid = saved_id(post(
        client, location_method="browser", gps_accuracy_m="8.4", noise_index="37.2", include_sensor="1",
        reading_seq="1", humidity_pct="22", pressure_hpa="1008.5", env_source_note="Weather app",
        env_observed_at="2026-12-12T14:30", notes="Windy, dunes to the north",
    ))
    r = row(db)
    assert (r["location_method"], r["location_source"], r["gps_accuracy_m"], r["noise_index"]) == ("browser", "phone", 8.4, 37.2)
    assert (r["humidity_pct"], r["pressure_hpa"], r["env_source_note"], r["env_observed_at"]) == (22.0, 1008.5, "Weather app", "2026-12-12T14:30")
    assert r["notes"] == "Windy, dunes to the north" and r["sensor_status"] == "live"
    reading = row(db, "sensor_readings")
    assert (reading["survey_id"], reading["module"], reading["sensor"], reading["value"], reading["data_source"]) == (sid, "mapping", "MQ-135", 350, "hardware")
    assert reading["recorded_at"].endswith("Z")
    assert json.loads(reading["meta"])["device"] == "ARDUINO_MEGA" and json.loads(reading["meta"])["elapsed_ms"] == 14000


def test_simulated_and_warming_readings_are_stored_with_honest_labels(client, db, sensor):
    sensor._add({"device": "SIMULATED", "sensor": "MQ135", "raw": 500, "elapsed_ms": None, "status": "ok"}, "simulated")
    saved_id(post(client, include_sensor="1", reading_seq="1"))
    assert (row(db, "sensor_readings")["data_source"], row(db)["sensor_status"]) == ("simulated", "simulated")
    sensor.handle_line('{"device":"X","sensor":"MQ135","raw":99,"status":"warming_up"}')
    saved_id(post(client, include_sensor="1", reading_seq="2"))
    assert row(db)["sensor_status"] == "warming_up" and json.loads(row(db, "sensor_readings")["meta"])["warming_up"] is True


def test_the_saved_reading_is_the_one_the_user_saw_even_if_newer_ones_arrived(client, db, sensor):
    sensor.handle_line('{"device":"X","sensor":"MQ135","raw":111}')
    sensor.handle_line('{"device":"X","sensor":"MQ135","raw":222}')
    saved_id(post(client, include_sensor="1", reading_seq="1"))
    assert row(db, "sensor_readings")["value"] == 111


def test_several_surveys_can_be_saved_in_a_row(client, db):
    ids = {saved_id(post(client, latitude=str(23 + i / 10))) for i in range(3)}
    assert len(ids) == 3 and db.execute("SELECT COUNT(*) FROM surveys").fetchone()[0] == 3


def test_invalid_survey_is_not_saved_and_keeps_what_was_typed(client, db):
    r = post(client, latitude="123", notes="keep this text", humidity_pct="150")
    html = r.get_data(as_text=True)
    assert r.status_code == 400 and db.execute("SELECT COUNT(*) FROM surveys").fetchone()[0] == 0
    assert "Latitude must be between" in html and "Relative humidity must be" in html
    assert "keep this text" in html and 'value="123"' in html


def test_stale_sensor_reading_blocks_the_save_with_a_message(tmp_path, detector, db):
    from nerdant import create_app
    from nerdant.sensor import SensorBridge
    now = [100.0]
    bridge = SensorBridge(mode="serial", port="COM9", max_age=5, clock=lambda: now[0])
    bridge.handle_line(HW)
    now[0] += 60
    app = create_app(db_path=str(tmp_path / "t.db"), detector=detector, sensor=bridge, start_sensor=False)
    r = app.test_client().post("/map/survey", data={**VALID, "include_sensor": "1", "reading_seq": "1"})
    assert r.status_code == 400 and "older than" in r.get_data(as_text=True)


def test_no_audio_is_accepted_or_kept(client, db):
    import io
    saved_id(client.post("/map/survey", data={**VALID, "audio": (io.BytesIO(b"RIFFfakeaudio"), "mic.wav")}))
    columns = {c["name"] for c in db.execute("PRAGMA table_info(surveys)")}
    assert not {c for c in columns if "audio" in c or "blob" in c}


# ---------- the detail page ----------

def test_detail_page_shows_everything_with_source_labels(client, db, sensor):
    sensor.handle_line(HW)
    sid = saved_id(post(client, location_name="Dune 4", location_method="browser", gps_accuracy_m="8.4", noise_index="37.2",
                        include_sensor="1", reading_seq="1", humidity_pct="22", pressure_hpa="1008.5",
                        env_source_note="Weather app", env_observed_at="2026-12-12T14:30", notes="Windy", weather_conditions="Dusty"))
    html = client.get(f"/map/surveys/{sid}").get_data(as_text=True)
    for text in ("Dune 4", "23.13000", "53.77000", "8 m", "350", "37.2", "41", "22", "1008.5", "Weather app", "2026-12-12 14:30", "Windy", "Dusty"):
        assert text in html, text
    for label in ("Arduino USB Sensor", "Laptop Geolocation", "Laptop Microphone", "Manual Entry"):
        assert label in html, label
    assert "relative" in html.lower() and "not a calibrated" in html.lower()
    assert 'href="/map?survey=' in html and 'href="/map/survey"' in html  # see it on the map / add another


def test_detail_marks_manual_coordinates_and_missing_values(client, db):
    sid = saved_id(post(client))
    html = client.get(f"/map/surveys/{sid}").get_data(as_text=True)
    assert "entered manually" in html.lower() and "not recorded" in html.lower()


def test_unknown_survey_is_404(client):
    assert client.get("/map/surveys/999").status_code == 404


def test_user_text_is_escaped(client, db):
    sid = saved_id(post(client, location_name="<img src=x onerror=alert(1)>", notes="<script>alert(2)</script>"))
    html = client.get(f"/map/surveys/{sid}").get_data(as_text=True)
    assert "<script>alert(2)</script>" not in html and "<img src=x" not in html


def test_form_describes_laptop_capabilities_not_a_phone(client):
    html = client.get("/map/survey").get_data(as_text=True)
    import re
    assert "this computer" in html.lower()
    assert not re.search(r"\bphone\b|bluetooth|hc-05", html, re.I)  # ("microphone" is fine)
    assert "data-use-geolocation" in html and "data-mic-start" in html


def test_sensor_fault_blocks_the_save_with_a_clear_message(client, db, sensor):
    sensor.handle_line('{"sensor":"MQ135","raw":0,"status":"fault"}')
    r = post(client, include_sensor="1", reading_seq="1")
    assert r.status_code == 400 and "wiring fault" in r.get_data(as_text=True)
    assert db.execute("SELECT COUNT(*) FROM surveys").fetchone()[0] == 0


def test_detail_page_labels_online_and_ip_sources_correctly(client, db):
    db.execute("INSERT INTO surveys (id, latitude, longitude, location_method, weather_source, temperature_c, weather_conditions, env_source_note, noise_index) "
               "VALUES (1, 24.45, 54.37, 'ip', 'online', 31.2, 'Clear sky', 'Open-Meteo online weather (model data)', 20)")
    db.commit()
    html = client.get("/map/surveys/1").get_data(as_text=True)
    assert "Approximate IP Location" in html and "not GPS" in html and "Online Weather" in html and "Clear sky" in html
    assert "Open-Meteo" in html and "Manual Entry" not in html  # nothing on this survey was typed in
