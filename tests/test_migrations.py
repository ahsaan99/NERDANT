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
