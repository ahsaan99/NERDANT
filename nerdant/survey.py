"""Environmental surveys: validation, storage and map data (Stage 3).

A survey is one visit to one place: GPS (or typed) coordinates, an optional MQ-135
reading from the Arduino, an optional relative noise estimate from the phone, and
optional weather values typed in by a person. Missing values stay missing. Nothing
is estimated, filled in or guessed.
"""
import json
import math
from datetime import datetime, timedelta, timezone

GAS_SENSOR = "MQ-135"
MAX_RESULTS = 2000
MIN_HEAT_POINTS = 5  # a heat estimate needs at least this many surveys with a value

MEASUREMENT_LIMITS = {
    "temperature_c": ("Temperature", -20, 65, " °C"),
    "humidity_pct": ("Relative humidity", 0, 100, " %"),
    "pressure_hpa": ("Atmospheric pressure", 300, 1100, " hPa"),
}

# One entry per map layer. The key is read by the map script.
LAYERS = [
    {"key": "gas", "unit_short": "raw", "label": "MQ-135 gas response (relative)", "unit": "raw 0-1023", "min": 0, "max": 1023,
     "note": "Relative response of an uncalibrated sensor. Not a gas concentration, CO2 reading or air-quality index."},
    {"key": "noise", "unit_short": "index", "label": "Noise (relative index)", "unit": "index 0-100", "min": 0, "max": 100,
     "note": "Estimated from one phone's microphone. Not decibels, and not comparable between phones."},
    {"key": "temperature", "unit_short": "°C", "label": "Temperature (manual)", "unit": "°C", "min": 10, "max": 50,
     "note": "Typed in by the surveyor, with its stated source."},
    {"key": "humidity", "unit_short": "%", "label": "Humidity (manual)", "unit": "%", "min": 0, "max": 100,
     "note": "Relative humidity typed in by the surveyor."},
    {"key": "pressure", "unit_short": "hPa", "label": "Pressure (manual)", "unit": "hPa", "min": 980, "max": 1040,
     "note": "Atmospheric pressure typed in by the surveyor."},
]

RANGES = {"all": None, "24h": timedelta(hours=24), "7d": timedelta(days=7), "30d": timedelta(days=30)}
SENSOR_FILTERS = ("any", "real", "simulated", "none")


def _number(text):
    """A finite float, or None when blank. A comma is accepted as the decimal point."""
    text = (text or "").strip()
    if not text:
        return None
    if "," in text and "." not in text:
        text = text.replace(",", ".")
    value = float(text)
    if not math.isfinite(value):
        raise ValueError("not finite")
    return value


def validate_survey(form, sensor):
    """Check a submitted survey. Returns (values, errors); errors maps field -> message."""
    errors = {}

    def number(field, label, low=None, high=None, unit="", required=False):
        try:
            value = _number(form.get(field))
        except ValueError:
            errors[field] = f"{label} must be a number."
            return None
        if value is None:
            if required:
                errors[field] = f"{label} is required."
            return None
        if (low is not None and value < low) or (high is not None and value > high):
            errors[field] = f"{label} must be between {low:g} and {high:g}{unit}."
            return None
        return value

    def text(field, label, limit):
        value = (form.get(field) or "").strip()
        if len(value) > limit:
            errors[field] = f"{label} must be {limit} characters or fewer."
            return None
        return value or None

    values = {
        "latitude": number("latitude", "Latitude", -90, 90, required=True),
        "longitude": number("longitude", "Longitude", -180, 180, required=True),
    }

    source = (form.get("location_source") or "manual").strip()
    accuracy = None
    if source not in ("phone", "manual"):
        errors["location"] = "Unknown location source."
    elif source == "phone":
        try:
            accuracy = _number(form.get("gps_accuracy_m"))
        except ValueError:
            accuracy = None
        if accuracy is None or not 0 <= accuracy <= 100000:
            errors["location"] = "A GPS location needs a valid accuracy. Press 'Use my GPS' again, or type the coordinates."
            accuracy = None
    values.update(location_source=source if source in ("phone", "manual") else "manual", gps_accuracy_m=accuracy)
    values["location_name"] = text("location_name", "Location name", 80)
    values["notes"] = text("notes", "Notes", 500)

    values["noise_index"] = number("noise_index", "Noise index", 0, 100)
    for field, (label, low, high, unit) in MEASUREMENT_LIMITS.items():
        values[field] = number(field, label, low, high, unit)

    manual = [values[f] for f in MEASUREMENT_LIMITS]
    has_manual = any(v is not None for v in manual)
    values["env_source"] = "manual"
    values["env_source_note"] = text("env_source_note", "Source note", 120) if has_manual else None
    values["env_observed_at"] = None
    observed = (form.get("env_observed_at") or "").strip()
    if has_manual and observed:
        try:
            values["env_observed_at"] = datetime.fromisoformat(observed).isoformat(timespec="minutes")
        except ValueError:
            errors["env_observed_at"] = "Observation time is not valid."

    reading = None
    if form.get("include_sensor") == "1":
        try:
            seq = int((form.get("reading_seq") or "").strip())
        except ValueError:
            errors["sensor"] = "No sensor reading was selected. Wait for a reading to appear, or untick the box."
        else:
            reading = sensor.get_reading(seq)
            if reading is None:
                errors["sensor"] = "That sensor reading is no longer available. Wait for a new one, or untick the box."
            elif reading["age_s"] > sensor.max_age:
                errors["sensor"] = (f"The sensor reading is older than {sensor.max_age:g} seconds. "
                                    "Wait for a new reading, or untick the box.")
                reading = None
    values["reading"] = reading
    values["bridge_state"] = sensor.snapshot()["status"]
    if reading is None:
        values["sensor_status"] = "none"
    elif reading["source"] == "simulated":
        values["sensor_status"] = "simulated"
    else:
        values["sensor_status"] = "warming_up" if reading["warming_up"] else "live"

    if reading is None and values["noise_index"] is None and not has_manual:
        errors["measurements"] = "Add at least one measurement: a sensor reading, a noise estimate, or a manual value."
    return values, errors


def create_survey(db, v):
    """Save a validated survey (and its sensor reading, if any). Returns the survey id."""
    survey_id = db.execute(
        "INSERT INTO surveys (location_name, latitude, longitude, location_source, gps_accuracy_m, noise_index,"
        " temperature_c, humidity_pct, pressure_hpa, env_source, env_source_note, env_observed_at, notes,"
        " sensor_status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (v["location_name"], v["latitude"], v["longitude"], v["location_source"], v["gps_accuracy_m"],
         v["noise_index"], v["temperature_c"], v["humidity_pct"], v["pressure_hpa"], v["env_source"],
         v["env_source_note"], v["env_observed_at"], v["notes"], v["sensor_status"]),
    ).lastrowid
    reading = v["reading"]
    if reading:
        meta = {"device": reading["device"], "device_seq": reading["device_seq"], "bridge_seq": reading["seq"],
                "warming_up": reading["warming_up"], "bridge_state": v["bridge_state"]}
        db.execute(
            "INSERT INTO sensor_readings (survey_id, module, sensor, value, unit, recorded_at, data_source, meta)"
            " VALUES (?, 'mapping', ?, ?, 'raw', ?, ?, ?)",
            (survey_id, GAS_SENSOR, reading["raw"], reading["received_at"], reading["source"], json.dumps(meta)),
        )
    db.commit()
    return survey_id


_SELECT = (
    "SELECT s.*, r.value AS gas_raw, r.data_source AS gas_source, r.recorded_at AS gas_recorded_at, r.meta AS gas_meta "
    "FROM surveys s LEFT JOIN sensor_readings r ON r.id = "
    "(SELECT MAX(id) FROM sensor_readings WHERE survey_id = s.id AND sensor = 'MQ-135') "
)


def survey_dict(row):
    gas = None
    if row["gas_raw"] is not None:
        meta = json.loads(row["gas_meta"]) if row["gas_meta"] else {}
        gas = {"raw": row["gas_raw"], "source": row["gas_source"], "recorded_at": row["gas_recorded_at"],
               "warming_up": bool(meta.get("warming_up")), "device": meta.get("device")}
    return {
        "id": row["id"], "location_name": row["location_name"], "latitude": row["latitude"],
        "longitude": row["longitude"], "location_source": row["location_source"],
        "gps_accuracy_m": row["gps_accuracy_m"], "created_at": row["created_at"], "gas": gas,
        "sensor_status": row["sensor_status"], "noise_index": row["noise_index"],
        "noise_source": row["noise_source"], "temperature_c": row["temperature_c"],
        "humidity_pct": row["humidity_pct"], "pressure_hpa": row["pressure_hpa"],
        "env_source": row["env_source"], "env_source_note": row["env_source_note"],
        "env_observed_at": row["env_observed_at"], "notes": row["notes"],
    }


def get_survey(db, survey_id):
    row = db.execute(_SELECT + "WHERE s.id = ?", (survey_id,)).fetchone()
    return survey_dict(row) if row else None


def list_surveys(db, range_key="all", sensor="any", limit=MAX_RESULTS):
    """Newest first. `sensor` filters on the MQ-135 reading: any, real, simulated, none."""
    where, args = [], []
    delta = RANGES.get(range_key)
    if delta:
        where.append("s.created_at >= ?")
        args.append((datetime.now(timezone.utc) - delta).strftime("%Y-%m-%dT%H:%M:%SZ"))
    if sensor == "real":
        where.append("r.data_source = 'hardware'")
    elif sensor == "simulated":
        where.append("r.data_source = 'simulated'")
    elif sensor == "none":
        where.append("r.id IS NULL")
    sql = _SELECT + ("WHERE " + " AND ".join(where) + " " if where else "") + "ORDER BY s.created_at DESC, s.id DESC LIMIT ?"
    return [survey_dict(r) for r in db.execute(sql, (*args, limit))]


def count_surveys(db):
    return db.execute("SELECT COUNT(*) FROM surveys").fetchone()[0]
