import io
import json

from nerdant.detector import Detection


def add_survey(db, name="Dune A", lat=23.13, lon=53.77, gas=None, gas_source="hardware", **cols):
    cols = {"location_name": name, "latitude": lat, "longitude": lon, **cols}
    sid = db.execute(f"INSERT INTO surveys ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", list(cols.values())).lastrowid
    if gas is not None:
        db.execute("INSERT INTO sensor_readings (survey_id, module, sensor, value, data_source, meta) VALUES (?, 'mapping', 'MQ-135', ?, ?, ?)",
                   (sid, gas, gas_source, json.dumps({"warming_up": False})))
    db.commit()
    return sid


def full_survey(db, name="Liwa Oasis"):
    return add_survey(db, name, gas=350, noise_index=52.5, temperature_c=41, humidity_pct=20, pressure_hpa=1009,
                      location_method="browser", gps_accuracy_m=12, env_source_note="Weather app", sensor_status="live")


def test_ranger_home_lists_environmental_surveys_with_latest_measurements(client, db):
    sid = full_survey(db)
    html = client.get("/ranger").get_data(as_text=True)
    for text in ("Liwa Oasis", "23.13000", "53.77000", "12 m", "350", "52.5", "41", "20", "1009"):
        assert text in html, text
    for label in ("Arduino USB Sensor", "Laptop Microphone", "Manual Entry"):
        assert label in html, label
    assert f'href="/ranger/surveys/{sid}"' in html and f'href="/map?survey={sid}"' in html


def test_ranger_labels_simulated_sensor_data(client, db):
    add_survey(db, "Fake", gas=222, gas_source="simulated", sensor_status="simulated")
    html = client.get("/ranger").get_data(as_text=True)
    assert "Simulated Data" in html and "222" in html


def test_ranger_marks_manual_coordinates_and_missing_values(client, db):
    add_survey(db, "Typed spot", temperature_c=38)
    html = client.get("/ranger").get_data(as_text=True)
    assert "entered manually" in html.lower() and "not recorded" in html.lower()


def test_ranger_home_shows_only_the_latest_five_and_links_to_all(client, db):
    for i in range(7):
        add_survey(db, f"Spot {i}", temperature_c=30 + i)
    html = client.get("/ranger").get_data(as_text=True)
    assert "Spot 6" in html and "Spot 2" in html and "Spot 1" not in html
    assert 'href="/ranger/surveys"' in html and "7" in html


def test_ranger_empty_survey_state(client):
    assert "No survey records" in client.get("/ranger").get_data(as_text=True)
    assert "No survey records" in client.get("/ranger/surveys").get_data(as_text=True)


def test_all_surveys_page_lists_everything_newest_first(client, db):
    for i in range(7):
        add_survey(db, f"Spot {i}", temperature_c=30 + i, created_at=f"2026-12-0{i + 1}T10:00:00Z")
    html = client.get("/ranger/surveys").get_data(as_text=True)
    assert all(f"Spot {i}" in html for i in range(7))
    assert html.index("Spot 6") < html.index("Spot 0")
    assert "7 surveys" in html


def test_survey_detail_in_ranger_mode(client, db):
    sid = full_survey(db)
    html = client.get(f"/ranger/surveys/{sid}").get_data(as_text=True)
    assert "Liwa Oasis" in html and "350" in html and "Weather app" in html and "relative" in html.lower()
    assert f'href="/map?survey={sid}"' in html and 'href="/ranger/surveys"' in html
    assert client.get("/ranger/surveys/999").status_code == 404


def test_ranger_survey_text_is_escaped(client, db):
    add_survey(db, "<script>alert(1)</script>", temperature_c=30, notes="<img src=x onerror=alert(2)>")
    for path in ("/ranger", "/ranger/surveys", "/ranger/surveys/1"):
        html = client.get(path).get_data(as_text=True)
        assert "<script>alert(1)</script>" not in html and "<img src=x" not in html


def test_clean_camp_ranger_features_still_work_alongside_surveys(client, db, detector, jpeg):
    full_survey(db)
    db.execute("INSERT INTO campsites (id, name) VALUES (1, 'Camp A')")
    db.execute("INSERT INTO cleaner_requests (campsite_id, note) VALUES (1, 'Bags left')")
    db.commit()
    sid = int(client.post("/clean-camp/sessions", data={"campsite_id": 1}).headers["Location"].rsplit("/", 1)[1])
    client.post(f"/clean-camp/session/{sid}/photos", data={"photos": [(io.BytesIO(jpeg), "a.jpg")]})
    html = client.get("/ranger").get_data(as_text=True)
    assert "Bags left" in html and "Recent campsite reports" in html and "Liwa Oasis" in html
    assert 'href="/ranger/requests/1"' in html and f'href="/ranger/sessions/{sid}"' in html
    assert client.get("/ranger/requests/1").status_code == 200 and client.get(f"/ranger/sessions/{sid}").status_code == 200


def test_surveys_made_through_the_form_appear_in_ranger_mode(client, sensor):
    sensor.handle_line('{"sensor":"MQ135","raw":333,"elapsed_ms":2000}')
    client.post("/map/survey", data={"latitude": "23.1", "longitude": "53.7", "location_method": "browser", "gps_accuracy_m": "9",
                                      "include_sensor": "1", "reading_seq": "1", "noise_index": "44", "temperature_c": "40",
                                      "location_name": "Form survey"})
    html = client.get("/ranger").get_data(as_text=True)
    assert "Form survey" in html and "333" in html and "44" in html and "Arduino USB Sensor" in html
