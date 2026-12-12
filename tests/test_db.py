import sqlite3

import pytest

from nerdant.db import DATA_SOURCES, SCHEMA_VERSION, init_db

TABLES = {
    "campsites",
    "scans",
    "detections",
    "cleaner_requests",
    "surveys",
    "sensor_readings",
    "eco_stats",
    "clean_sessions",
}


def table_names(db):
    rows = db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    )
    return {r[0] for r in rows}


def columns(db, table):
    return {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}


@pytest.fixture
def seeded(db):
    db.execute("INSERT INTO campsites (id, name) VALUES (1, 'Dune A')")
    db.execute("INSERT INTO scans (id, campsite_id, kind) VALUES (1, 1, 'initial')")
    db.commit()
    return db


# One valid INSERT per table that carries a data_source column; "?" is the source.
SOURCE_INSERTS = {
    "campsites": "INSERT INTO campsites (name, data_source) VALUES ('X', ?)",
    "scans": "INSERT INTO scans (campsite_id, kind, data_source) VALUES (1, 'final', ?)",
    "detections": "INSERT INTO detections (scan_id, category, data_source) VALUES (1, 'can', ?)",
    "cleaner_requests": "INSERT INTO cleaner_requests (campsite_id, data_source) VALUES (1, ?)",
    "sensor_readings": (
        "INSERT INTO sensor_readings (module, sensor, value, data_source) "
        "VALUES ('mapping', 'MQ-135', 312, ?)"
    ),
    "eco_stats": "INSERT INTO eco_stats (metric, value, data_source) VALUES ('demo', 1.5, ?)",
}


def test_init_creates_all_tables(db):
    assert table_names(db) == TABLES


def test_init_is_idempotent_and_keeps_data(app, seeded):
    with app.app_context():
        init_db()
        init_db()
    assert table_names(seeded) == TABLES
    assert seeded.execute("SELECT COUNT(*) FROM campsites").fetchone()[0] == 1


def test_schema_version_is_recorded(db):
    assert db.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION


def test_data_sources_constant_matches_spec():
    assert set(DATA_SOURCES) == {"hardware", "phone", "manual", "simulated"}


@pytest.mark.parametrize("table", SOURCE_INSERTS)
def test_invalid_data_source_is_rejected(seeded, table):
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute(SOURCE_INSERTS[table], ("guess",))


@pytest.mark.parametrize("source", DATA_SOURCES)
@pytest.mark.parametrize("table", SOURCE_INSERTS)
def test_each_valid_data_source_is_accepted(seeded, table, source):
    seeded.execute(SOURCE_INSERTS[table], (source,))


def test_sensor_reading_must_state_its_source(seeded):
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute(
            "INSERT INTO sensor_readings (module, sensor, value) VALUES ('mapping', 'MQ-2', 1)"
        )


def test_eco_stats_default_to_simulated(seeded):
    seeded.execute("INSERT INTO eco_stats (metric, value) VALUES ('demo', 2)")
    row = seeded.execute("SELECT data_source FROM eco_stats").fetchone()
    assert row["data_source"] == "simulated"


def test_survey_fields_carry_their_own_sources(db):
    db.execute("INSERT INTO surveys (latitude, longitude) VALUES (23.13, 53.77)")
    row = db.execute("SELECT noise_source, env_source FROM surveys").fetchone()
    assert (row["noise_source"], row["env_source"]) == ("phone", "manual")
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO surveys (latitude, longitude, noise_source) VALUES (23, 53, 'guess')"
        )
    with pytest.raises(sqlite3.IntegrityError):
        db.execute(
            "INSERT INTO surveys (latitude, longitude, env_source) VALUES (23, 53, 'guess')"
        )


@pytest.mark.parametrize("lat,lon", [(91, 0), (-91, 0), (0, 181), (0, -181)])
def test_survey_rejects_impossible_coordinates(db, lat, lon):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO surveys (latitude, longitude) VALUES (?, ?)", (lat, lon))


def test_foreign_keys_are_enforced(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO scans (campsite_id, kind) VALUES (999, 'initial')")


def test_scan_kind_is_limited(seeded):
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute("INSERT INTO scans (campsite_id, kind) VALUES (1, 'middle')")


def test_cleaner_request_status_defaults_to_pending_and_is_limited(seeded):
    seeded.execute("INSERT INTO cleaner_requests (campsite_id) VALUES (1)")
    row = seeded.execute("SELECT status FROM cleaner_requests").fetchone()
    assert row["status"] == "pending"
    with pytest.raises(sqlite3.IntegrityError):
        seeded.execute("INSERT INTO cleaner_requests (campsite_id, status) VALUES (1, 'lost')")


def test_schema_is_extensible_for_future_modules(db):
    for table in ("surveys", "sensor_readings", "eco_stats"):
        assert "meta" in columns(db, table)
    # `module` is free text, so a new module needs no schema change.
    db.execute(
        "INSERT INTO sensor_readings (module, sensor, value, data_source, meta) "
        "VALUES ('future_module', 'X', 1, 'manual', '{\"k\": 1}')"
    )


def test_timestamps_are_filled_automatically(seeded):
    row = seeded.execute("SELECT created_at FROM campsites").fetchone()
    assert row["created_at"].endswith("Z")
