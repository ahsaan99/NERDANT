-- Version 3: Environmental Survey (Stage 3). Extends the existing surveys table;
-- no new tables. The MQ-135 value for a survey is a row in sensor_readings
-- (survey_id links it). Existing rows and all Clean Camp tables are untouched.

-- GPS accuracy in metres, when the location came from the phone's GPS.
ALTER TABLE surveys ADD COLUMN gps_accuracy_m REAL
    CHECK (gps_accuracy_m IS NULL OR gps_accuracy_m >= 0);

-- Where the coordinates came from: the phone's GPS, or typed in by a person.
ALTER TABLE surveys ADD COLUMN location_source TEXT NOT NULL DEFAULT 'manual'
    CHECK (location_source IN ('phone', 'manual'));

-- Relative noise indicator, 0-100, estimated from the phone microphone. It is NOT
-- decibels and is not calibrated (noise_db from version 1 is no longer used).
ALTER TABLE surveys ADD COLUMN noise_index REAL
    CHECK (noise_index IS NULL OR noise_index BETWEEN 0 AND 100);

-- State of the gas sensor reading saved with this survey.
--   live        a real Arduino reading        warming_up  real, but the sensor was still warming up
--   simulated   from the simulator            none        no sensor reading was saved
ALTER TABLE surveys ADD COLUMN sensor_status TEXT NOT NULL DEFAULT 'none'
    CHECK (sensor_status IN ('live', 'warming_up', 'simulated', 'none'));

ALTER TABLE surveys ADD COLUMN notes TEXT;

CREATE INDEX idx_surveys_created ON surveys (created_at);
