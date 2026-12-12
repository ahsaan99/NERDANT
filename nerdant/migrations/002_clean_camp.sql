-- Version 2: Clean Camp workflow (Stage 2).
-- A clean_session is one visit to a campsite: initial scan, cleaning, final
-- scan(s), then a pass (certificate) or a cleaner request.

CREATE TABLE clean_sessions (
    id               INTEGER PRIMARY KEY,
    campsite_id      INTEGER NOT NULL REFERENCES campsites (id),
    stage            TEXT NOT NULL DEFAULT 'initial_scan'
                     CHECK (stage IN ('initial_scan', 'cleaning', 'final_scan',
                                      'result', 'passed', 'cleaner_requested')),
    cleanup_pct      REAL,
    certificate_code TEXT UNIQUE,
    created_at       TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    completed_at     TEXT
);

ALTER TABLE scans ADD COLUMN session_id INTEGER REFERENCES clean_sessions (id);

-- Which photo of the scan a detection is on, and whether a person rejected it
-- (duplicate or not litter). Rejected rows are kept for the audit trail.
ALTER TABLE detections ADD COLUMN image_index INTEGER NOT NULL DEFAULT 0;
ALTER TABLE detections ADD COLUMN is_rejected INTEGER NOT NULL DEFAULT 0
    CHECK (is_rejected IN (0, 1));

CREATE INDEX idx_sessions_campsite ON clean_sessions (campsite_id);
CREATE INDEX idx_scans_session ON scans (session_id);
