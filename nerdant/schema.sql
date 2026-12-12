-- NERDANT database schema, version 1. Safe to run repeatedly (IF NOT EXISTS).
--
-- data_source says where a value came from, so real, phone, manual and
-- simulated data are never mixed up:
--   hardware   reading from the Arduino / MQ sensor
--   phone      captured by the phone (GPS, microphone, camera)
--   manual     typed in by a person
--   simulated  demonstration value, NOT a measurement
--
-- Extending later: add columns with ALTER TABLE or new tables, bump
-- SCHEMA_VERSION in db.py, and use the `meta` JSON columns for module-specific
-- fields. `module` in sensor_readings is free text, so a new module needs no
-- schema change.
--
-- Timestamps are UTC, ISO 8601.

CREATE TABLE IF NOT EXISTS campsites (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    latitude    REAL CHECK (latitude  BETWEEN -90  AND 90),
    longitude   REAL CHECK (longitude BETWEEN -180 AND 180),
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    data_source TEXT NOT NULL DEFAULT 'manual'
                CHECK (data_source IN ('hardware', 'phone', 'manual', 'simulated'))
);

CREATE TABLE IF NOT EXISTS scans (
    id          INTEGER PRIMARY KEY,
    campsite_id INTEGER NOT NULL REFERENCES campsites (id),
    kind        TEXT NOT NULL CHECK (kind IN ('initial', 'final')),
    image_count INTEGER NOT NULL DEFAULT 0,
    notes       TEXT,
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    data_source TEXT NOT NULL DEFAULT 'phone'
                CHECK (data_source IN ('hardware', 'phone', 'manual', 'simulated'))
);

CREATE TABLE IF NOT EXISTS detections (
    id                   INTEGER PRIMARY KEY,
    scan_id              INTEGER NOT NULL REFERENCES scans (id),
    category             TEXT NOT NULL,
    confidence           REAL CHECK (confidence BETWEEN 0 AND 1),
    bbox                 TEXT,                       -- JSON, e.g. [x, y, w, h]
    is_manual_correction INTEGER NOT NULL DEFAULT 0 CHECK (is_manual_correction IN (0, 1)),
    created_at           TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    data_source          TEXT NOT NULL DEFAULT 'phone'
                         CHECK (data_source IN ('hardware', 'phone', 'manual', 'simulated'))
);

CREATE TABLE IF NOT EXISTS cleaner_requests (
    id               INTEGER PRIMARY KEY,
    campsite_id      INTEGER NOT NULL REFERENCES campsites (id),
    initial_scan_id  INTEGER REFERENCES scans (id),
    final_scan_id    INTEGER REFERENCES scans (id),
    status           TEXT NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending', 'accepted', 'completed', 'cancelled')),
    note             TEXT,
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at       TEXT,
    data_source      TEXT NOT NULL DEFAULT 'manual'
                     CHECK (data_source IN ('hardware', 'phone', 'manual', 'simulated'))
);

-- One environmental survey point. A survey mixes sources, so each group of
-- fields has its own source column instead of one record-level label.
-- MQ gas readings live in sensor_readings (survey_id links them here).
CREATE TABLE IF NOT EXISTS surveys (
    id             INTEGER PRIMARY KEY,
    location_name  TEXT,
    latitude       REAL NOT NULL CHECK (latitude  BETWEEN -90  AND 90),
    longitude      REAL NOT NULL CHECK (longitude BETWEEN -180 AND 180),
    noise_db       REAL,                              -- approximate, uncalibrated
    noise_source   TEXT NOT NULL DEFAULT 'phone'
                   CHECK (noise_source IN ('hardware', 'phone', 'manual', 'simulated')),
    temperature_c  REAL,
    humidity_pct   REAL CHECK (humidity_pct BETWEEN 0 AND 100),
    pressure_hpa   REAL,
    env_source     TEXT NOT NULL DEFAULT 'manual'
                   CHECK (env_source IN ('hardware', 'phone', 'manual', 'simulated')),
    env_source_note TEXT,                             -- e.g. "Weather app"
    env_observed_at TEXT,                             -- when the manual values were observed
    created_at     TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    meta           TEXT                               -- JSON for future fields
);

-- Raw sensor values. MQ sensors give a relative response (raw ADC), not a
-- calibrated gas concentration. data_source has no default on purpose: the
-- caller must say whether a value is real or simulated.
CREATE TABLE IF NOT EXISTS sensor_readings (
    id          INTEGER PRIMARY KEY,
    survey_id   INTEGER REFERENCES surveys (id),
    module      TEXT NOT NULL,                        -- 'mapping', 'automotive', ...
    sensor      TEXT NOT NULL,                        -- e.g. 'MQ-135'
    value       REAL NOT NULL,
    unit        TEXT NOT NULL DEFAULT 'raw',
    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    data_source TEXT NOT NULL
                CHECK (data_source IN ('hardware', 'phone', 'manual', 'simulated')),
    meta        TEXT
);

-- Eco Impact demonstration statistics. Simulated unless independently validated.
CREATE TABLE IF NOT EXISTS eco_stats (
    id          INTEGER PRIMARY KEY,
    metric      TEXT NOT NULL,
    value       REAL NOT NULL,
    unit        TEXT,
    recorded_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    data_source TEXT NOT NULL DEFAULT 'simulated'
                CHECK (data_source IN ('hardware', 'phone', 'manual', 'simulated')),
    meta        TEXT
);

CREATE INDEX IF NOT EXISTS idx_scans_campsite ON scans (campsite_id);
CREATE INDEX IF NOT EXISTS idx_detections_scan ON detections (scan_id);
CREATE INDEX IF NOT EXISTS idx_requests_status ON cleaner_requests (status);
CREATE INDEX IF NOT EXISTS idx_readings_survey ON sensor_readings (survey_id);

PRAGMA user_version = 1;
