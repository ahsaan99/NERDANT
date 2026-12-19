import pytest

from nerdant.sensor import SensorBridge
from nerdant.survey import validate_survey

BASE = {"latitude": "23.13", "longitude": "53.77", "temperature_c": "41"}
HW = '{"sensor":"MQ135","raw":350,"elapsed_ms":2000,"status":"ok"}'


def check(form=None, sensor=None, **extra):
    data = {**BASE, **(form or {}), **extra}
    return validate_survey(data, sensor or SensorBridge(mode="serial", port="COM9"))


def errors_of(**kw):
    return check(**kw)[1]


def test_minimal_manual_survey_is_valid():
    values, errors = check()
    assert errors == {}
    assert (values["latitude"], values["longitude"]) == (23.13, 53.77)
    assert (values["location_method"], values["gps_accuracy_m"]) == ("manual", None)
    assert (values["temperature_c"], values["env_source"]) == (41.0, "manual")
    assert (values["noise_index"], values["reading"], values["sensor_status"]) == (None, None, "none")


def test_gps_location_keeps_its_accuracy():
    values, errors = check(location_method="browser", gps_accuracy_m="12.5")
    assert errors == {} and values["location_method"] == "browser" and values["gps_accuracy_m"] == 12.5


def test_manual_coordinates_never_carry_a_gps_accuracy():
    values, _ = check(location_method="manual", gps_accuracy_m="12.5")
    assert values["gps_accuracy_m"] is None


@pytest.mark.parametrize("extra", [{"location_method": "browser"}, {"location_method": "browser", "gps_accuracy_m": "abc"},
                                   {"location_method": "browser", "gps_accuracy_m": "-1"}, {"location_method": "satellite"}])
def test_a_browser_location_needs_a_valid_accuracy(extra):
    assert "location" in errors_of(form=extra)


@pytest.mark.parametrize("field", ["latitude", "longitude"])
@pytest.mark.parametrize("value", ["", "  ", "abc", "nan", "inf", "-inf", "1e999"])
def test_coordinates_must_be_real_numbers(field, value):
    assert field in errors_of(form={field: value})


@pytest.mark.parametrize("field,value", [("latitude", "90.01"), ("latitude", "-91"), ("longitude", "180.5"), ("longitude", "-181")])
def test_coordinates_must_be_in_range(field, value):
    assert "between" in errors_of(form={field: value})[field]


def test_coordinates_at_the_limits_are_valid():
    assert errors_of(form={"latitude": "90", "longitude": "-180"}) == {}


def test_a_comma_is_accepted_as_the_decimal_separator():
    values, errors = check(form={"temperature_c": "41,5", "latitude": "23,13"})
    assert errors == {} and values["temperature_c"] == 41.5 and values["latitude"] == 23.13


@pytest.mark.parametrize(
    "field,bad",
    [("temperature_c", "-20.1"), ("temperature_c", "65.1"), ("temperature_c", "hot"),
     ("humidity_pct", "-1"), ("humidity_pct", "100.1"), ("humidity_pct", "wet"),
     ("pressure_hpa", "299"), ("pressure_hpa", "1101"), ("pressure_hpa", "x")],
)
def test_manual_measurements_are_range_checked(field, bad):
    assert field in errors_of(form={field: bad})


@pytest.mark.parametrize("field,good", [("temperature_c", "-20"), ("temperature_c", "65"), ("humidity_pct", "0"),
                                        ("humidity_pct", "100"), ("pressure_hpa", "300"), ("pressure_hpa", "1100")])
def test_manual_measurement_limits_are_inclusive(field, good):
    assert errors_of(form={field: good}) == {}


def test_blank_manual_fields_stay_empty_and_are_never_filled_in():
    values, errors = check(form={"humidity_pct": "", "pressure_hpa": "  "})
    assert errors == {} and values["humidity_pct"] is None and values["pressure_hpa"] is None


def test_manual_source_note_and_time_are_kept_with_the_values():
    values, errors = check(env_source_note="Weather app", env_observed_at="2026-12-12 14:30")
    assert errors == {} and values["env_source_note"] == "Weather app"
    assert values["env_observed_at"] == "2026-12-12T14:30"


def test_manual_note_and_time_without_any_value_are_dropped():
    values, _ = check(form={"temperature_c": ""}, noise_index="40", env_source_note="Weather app",
                      env_observed_at="2026-12-12T14:30")
    assert values["env_source_note"] is None and values["env_observed_at"] is None


def test_an_invalid_observation_time_is_rejected():
    assert "env_observed_at" in errors_of(env_observed_at="yesterday-ish")


@pytest.mark.parametrize("value,ok", [("0", True), ("100", True), ("42.5", True), ("-0.1", False), ("100.1", False), ("loud", False)])
def test_noise_index_is_between_0_and_100(value, ok):
    assert ("noise_index" in errors_of(noise_index=value)) is (not ok)


def test_noise_index_is_stored_as_a_phone_value():
    values, _ = check(noise_index="42.5")
    assert values["noise_index"] == 42.5


@pytest.mark.parametrize("field,limit", [("notes", 500), ("location_name", 80), ("env_source_note", 120)])
def test_text_fields_have_length_limits(field, limit):
    assert field not in errors_of(**{field: "x" * limit})
    assert field in errors_of(**{field: "x" * (limit + 1)})


def test_a_survey_needs_at_least_one_measurement():
    errors = errors_of(form={"temperature_c": ""})
    assert "measurements" in errors


def test_a_sensor_reading_alone_is_enough():
    sensor = SensorBridge(mode="serial", port="COM9")
    sensor.handle_line(HW)
    values, errors = check(form={"temperature_c": ""}, sensor=sensor, include_sensor="1", reading_seq="1")
    assert errors == {} and values["reading"]["raw"] == 350 and values["sensor_status"] == "live"


def test_warming_up_and_simulated_readings_get_their_own_status():
    sensor = SensorBridge(mode="serial", port="COM9")
    sensor.handle_line('{"device":"X","sensor":"MQ135","raw":9,"status":"warming_up"}')
    assert check(sensor=sensor, include_sensor="1", reading_seq="1")[0]["sensor_status"] == "warming_up"
    sim = SensorBridge(mode="simulated")
    sim._add({"device": "SIMULATED", "sensor": "MQ135", "raw": 9, "elapsed_ms": None, "status": "ok"}, "simulated")
    assert check(sensor=sim, include_sensor="1", reading_seq="1")[0]["sensor_status"] == "simulated"


def test_a_reading_is_ignored_unless_the_box_is_ticked():
    sensor = SensorBridge(mode="serial", port="COM9")
    sensor.handle_line(HW)
    values, _ = check(sensor=sensor, reading_seq="1")
    assert values["reading"] is None and values["sensor_status"] == "none"


@pytest.mark.parametrize("seq", ["", "abc", "99", "-1"])
def test_asking_for_a_missing_reading_is_an_error(seq):
    sensor = SensorBridge(mode="serial", port="COM9")
    sensor.handle_line(HW)
    assert "sensor" in errors_of(sensor=sensor, include_sensor="1", reading_seq=seq)


def test_a_stale_reading_is_refused():
    now = [1000.0]
    sensor = SensorBridge(mode="serial", port="COM9", max_age=10, clock=lambda: now[0])
    sensor.handle_line(HW)
    now[0] += 11
    assert "older than" in errors_of(sensor=sensor, include_sensor="1", reading_seq="1")["sensor"]


def test_weather_conditions_alone_count_as_a_measurement_and_keep_their_source_note():
    values, errors = check(form={"temperature_c": ""}, weather_conditions="Dusty", env_source_note="Looked outside")
    assert errors == {} and values["weather_conditions"] == "Dusty" and values["weather_source"] == "manual"
    assert values["env_source_note"] == "Looked outside"


def test_weather_conditions_have_a_length_limit():
    assert "weather_conditions" not in errors_of(weather_conditions="x" * 60)
    assert "weather_conditions" in errors_of(weather_conditions="x" * 61)


def test_a_reading_that_reports_a_wiring_fault_is_refused():
    sensor = SensorBridge(mode="serial", port="COM9")
    sensor.handle_line('{"sensor":"MQ135","raw":1023,"status":"fault"}')
    error = errors_of(sensor=sensor, include_sensor="1", reading_seq="1")["sensor"]
    assert "wiring fault" in error


def test_an_unknown_location_method_is_rejected():
    assert "location" in errors_of(location_method="teleport")


def test_without_the_online_helper_nothing_can_be_labelled_online_or_ip():
    values, _ = check(location_method="ip", location_fetch_id="abc", weather_fetch_id="abc")
    assert values["location_method"] == "manual" and values["weather_source"] == "manual"
