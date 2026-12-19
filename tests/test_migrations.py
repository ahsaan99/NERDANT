import os
import re
import sqlite3

import pytest

from nerdant import create_app
from nerdant.db import SCHEMA_VERSION

HERE = os.path.dirname(__file__)
SCHEMA = os.path.join(HERE, "..", "nerdant", "schema.sql")
MIGRATIONS = os.path.join(HERE, "..", "nerdant", "migrations")


def version(path):
    conn = sqlite3.connect(path)
    try:
        return conn.execute("PRAGMA user_version").fetchone()[0]
    finally:
        conn.close()


def test_schema_version_matches_the_newest_migration_file():
    numbers = [int(re.match(r"(\d+)_", f).group(1)) for f in os.listdir(MIGRATIONS) if f.endswith(".sql")]
    assert max(numbers) == SCHEMA_VERSION


def test_upgrade_from_stage1_database_keeps_all_data(tmp_path, detector):
    path = str(tmp_path / "stage1.db")
    old = sqlite3.connect(path)
    old.executescript(open(SCHEMA, encoding="utf-8").read())  # the frozen version-1 schema
    old.execute("INSERT INTO campsites (id, name) VALUES (1, 'Old Camp')")
    old.execute("INSERT INTO scans (id, campsite_id, kind) VALUES (1, 1, 'initial')")
    old.execute("INSERT INTO detections (scan_id, category) VALUES (1, 'can')")
    old.commit()
    old.close()
    assert version(path) == 1

    create_app(db_path=path, detector=detector)
    assert version(path) == SCHEMA_VERSION

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    assert conn.execute("SELECT name FROM campsites").fetchone()["name"] == "Old Camp"
    det = conn.execute("SELECT * FROM detections").fetchone()
    assert (det["category"], det["image_index"], det["is_rejected"]) == ("can", 0, 0)
    assert conn.execute("SELECT session_id FROM scans").fetchone()["session_id"] is None
    conn.execute("SELECT * FROM clean_sessions")  # table exists
    conn.close()


def test_upgrade_runs_only_once(tmp_path, detector):
    path = str(tmp_path / "twice.db")
    create_app(db_path=path, detector=detector)
    create_app(db_path=path, detector=detector)  # second start must not fail or re-apply
    assert version(path) == SCHEMA_VERSION


def test_session_stage_is_limited(db):
    db.execute("INSERT INTO campsites (id, name) VALUES (1, 'A')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO clean_sessions (campsite_id, stage) VALUES (1, 'bogus')")


def test_certificate_codes_are_unique(db):
    db.execute("INSERT INTO campsites (id, name) VALUES (1, 'A')")
    db.execute("INSERT INTO clean_sessions (campsite_id, certificate_code) VALUES (1, 'CC-1')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO clean_sessions (campsite_id, certificate_code) VALUES (1, 'CC-1')")


def test_rejected_flag_is_boolean(db):
    db.execute("INSERT INTO campsites (id, name) VALUES (1, 'A')")
    db.execute("INSERT INTO scans (id, campsite_id, kind) VALUES (1, 1, 'initial')")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO detections (scan_id, category, is_rejected) VALUES (1, 'can', 2)")


def build_db(path, upto):
    """A database as an older version of the app would have left it."""
    conn = sqlite3.connect(path)
    conn.executescript(open(SCHEMA, encoding="utf-8").read())
    for name in sorted(os.listdir(MIGRATIONS)):
        number = int(name.split("_")[0])
        if name.endswith(".sql") and number <= upto:
            conn.executescript(f"BEGIN;\n{open(os.path.join(MIGRATIONS, name), encoding='utf-8').read()}\nPRAGMA user_version = {number};\nCOMMIT;")
    return conn


def test_stage2_database_upgrades_to_stage3_without_losing_clean_camp_data(tmp_path, detector, sensor):
    path = str(tmp_path / "stage2.db")
    old = build_db(path, upto=2)
    old.execute("INSERT INTO campsites (id, name) VALUES (1, 'Camp A')")
    old.execute("INSERT INTO clean_sessions (id, campsite_id, stage, cleanup_pct, certificate_code) VALUES (1, 1, 'passed', 100, 'CC-ABCDEF12')")
    old.execute("INSERT INTO scans (id, campsite_id, session_id, kind, image_count) VALUES (1, 1, 1, 'initial', 2)")
    old.execute("INSERT INTO detections (scan_id, category, image_index, is_rejected) VALUES (1, 'can', 1, 1)")
    old.execute("INSERT INTO cleaner_requests (campsite_id, initial_scan_id, status, note) VALUES (1, 1, 'accepted', 'Bags')")
    old.execute("INSERT INTO surveys (id, latitude, longitude, temperature_c) VALUES (1, 23.1, 53.7, 40)")
    old.commit()
    old.close()
    assert version(path) == 2

    create_app(db_path=path, detector=detector, sensor=sensor, start_sensor=False)
    assert version(path) == SCHEMA_VERSION == 4

    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    assert conn.execute("SELECT certificate_code, stage FROM clean_sessions").fetchone()[:] == ("CC-ABCDEF12", "passed")
    assert conn.execute("SELECT status, note FROM cleaner_requests").fetchone()[:] == ("accepted", "Bags")
    assert conn.execute("SELECT is_rejected, image_index FROM detections").fetchone()[:] == (1, 1)
    old_survey = conn.execute("SELECT * FROM surveys").fetchone()
    assert old_survey["temperature_c"] == 40
    assert (old_survey["location_source"], old_survey["sensor_status"], old_survey["gps_accuracy_m"], old_survey["noise_index"], old_survey["notes"]) == ("manual", "none", None, None, None)
    assert (old_survey["location_method"], old_survey["weather_source"], old_survey["weather_conditions"]) == ("manual", "manual", None)
    conn.close()


def test_stage1_database_upgrades_all_the_way(tmp_path, detector, sensor):
    path = str(tmp_path / "stage1.db")
    old = build_db(path, upto=1)
    old.execute("INSERT INTO surveys (latitude, longitude) VALUES (23.1, 53.7)")
    old.commit()
    old.close()
    create_app(db_path=path, detector=detector, sensor=sensor, start_sensor=False)
    assert version(path) == 4


@pytest.mark.parametrize(
    "column,value",
    [("location_source", "'satellite'"), ("sensor_status", "'great'"), ("noise_index", "101"), ("noise_index", "-1"), ("gps_accuracy_m", "-5")],
)
def test_new_survey_columns_are_constrained(db, column, value):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(f"INSERT INTO surveys (latitude, longitude, {column}) VALUES (23, 53, {value})")


def test_stage3_database_upgrades_to_laptop_labels_and_keeps_every_survey(tmp_path, detector, sensor):
    path = str(tmp_path / "stage3.db")
    old = build_db(path, upto=3)
    assert version(path) == 3
    old.execute("INSERT INTO surveys (id, latitude, longitude, location_source, gps_accuracy_m, temperature_c, noise_index, sensor_status, notes) "
                "VALUES (1, 23.1, 53.7, 'phone', 9.5, 40, 33, 'live', 'old phone survey')")
    old.execute("INSERT INTO surveys (id, latitude, longitude, location_source, temperature_c) VALUES (2, 23.2, 53.8, 'manual', 38)")
    old.execute("INSERT INTO sensor_readings (survey_id, module, sensor, value, data_source) VALUES (1, 'mapping', 'MQ-135', 412, 'hardware')")
    old.execute("INSERT INTO campsites (id, name) VALUES (1, 'Camp')")
    old.execute("INSERT INTO cleaner_requests (campsite_id, status) VALUES (1, 'pending')")
    old.commit()
    old.close()
    create_app(db_path=path, detector=detector, sensor=sensor, start_sensor=False)
    assert version(path) == SCHEMA_VERSION == 4
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    rows = {r["id"]: r for r in conn.execute("SELECT * FROM surveys")}
    assert (rows[1]["location_method"], rows[1]["weather_source"], rows[1]["notes"], rows[1]["temperature_c"]) == ("browser", "manual", "old phone survey", 40)
    assert rows[2]["location_method"] == "manual"
    assert conn.execute("SELECT value FROM sensor_readings").fetchone()[0] == 412
    assert conn.execute("SELECT status FROM cleaner_requests").fetchone()[0] == "pending"
    conn.close()


@pytest.mark.parametrize("column,value", [("location_method", "'satellite'"), ("weather_source", "'psychic'")])
def test_the_new_label_columns_are_constrained(db, column, value):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(f"INSERT INTO surveys (latitude, longitude, {column}) VALUES (23, 53, {value})")
