-- Version 4: laptop-based survey (Stage 3 revision). No new tables.
-- The existing CHECK lists on surveys.location_source / env_source cannot be changed
-- in SQLite, so the more precise labels get their own columns. location_source stays
-- for older rows (new rows set it to 'phone' for a browser fix, otherwise 'manual').

-- How the coordinates were obtained:
--   browser  the browser's geolocation (Windows Location Services, Wi-Fi positioning or GPS)
--   ip       an approximate estimate from the internet connection (not GPS)
--   manual   typed in by a person
ALTER TABLE surveys ADD COLUMN location_method TEXT NOT NULL DEFAULT 'manual'
    CHECK (location_method IN ('browser', 'ip', 'manual'));
UPDATE surveys SET location_method = 'browser' WHERE location_source = 'phone';

-- Where temperature / humidity / pressure / conditions came from:
--   manual   typed in by a person (env_source_note says where from)
--   online   fetched from an online weather service and saved unedited
ALTER TABLE surveys ADD COLUMN weather_source TEXT NOT NULL DEFAULT 'manual'
    CHECK (weather_source IN ('manual', 'online'));

-- Weather conditions in words, for example "Clear sky" or "Dusty".
ALTER TABLE surveys ADD COLUMN weather_conditions TEXT;
