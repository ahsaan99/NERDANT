import json

import pytest

from nerdant.sensor import parse_line

GOOD = {"sensor": "MQ135", "raw": 245, "elapsed_ms": 2000, "status": "warming_up"}


def line(drop=(), **override):
    data = {**GOOD, **override}
    for key in drop:
        data.pop(key)
    return json.dumps(data)


def test_the_documented_example_message_is_parsed():
    parsed = parse_line('{"sensor":"MQ135","raw":245,"elapsed_ms":2000,"status":"warming_up"}')
    assert parsed == {"device": "ARDUINO_MEGA", "sensor": "MQ135", "raw": 245, "elapsed_ms": 2000, "status": "warming_up"}


def test_elapsed_time_and_status_are_optional():
    parsed = parse_line(line(drop=("elapsed_ms", "status")))
    assert parsed["elapsed_ms"] is None and parsed["status"] == "ok"


@pytest.mark.parametrize("status", ["ok", "warming_up", "fault"])
def test_known_statuses_are_accepted(status):
    assert parse_line(line(status=status))["status"] == status


def test_a_device_name_is_optional_but_kept_when_given():
    assert parse_line(line(device="MEGA_LAB"))["device"] == "MEGA_LAB"


def test_unknown_fields_are_ignored_and_the_source_cannot_be_chosen_by_the_message():
    parsed = parse_line(line(extra=[1, 2], source="simulated", timestamp="2026-12-12T12:00:00Z"))
    assert "source" not in parsed and "timestamp" not in parsed and "extra" not in parsed


def test_whitespace_and_line_endings_are_trimmed():
    assert parse_line("  " + line() + "\r\n")["raw"] == 245


@pytest.mark.parametrize("raw", [0, 1023])
def test_raw_range_limits_are_inclusive(raw):
    assert parse_line(line(raw=raw))["raw"] == raw


@pytest.mark.parametrize("elapsed", [0, 4294967295])
def test_elapsed_time_limits_are_inclusive(elapsed):
    assert parse_line(line(elapsed_ms=elapsed))["elapsed_ms"] == elapsed


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   \r\n",
        "not json",
        '{"sensor": "MQ135", "raw": 245',  # cut off mid-message (an unplugged cable or a reset)
        '{"sensor":"MQ135","raw":24',
        "[1, 2, 3]",
        '"just a string"',
        "null",
        "42",
        line(drop=("sensor",)),  # missing sensor
        line(drop=("raw",)),  # missing reading
        "{}",
        line(sensor=""),
        line(sensor="MQ2"),
        line(sensor=["MQ135"]),  # unhashable: must be a clean error, not a crash
        line(sensor=None),
        line(raw="245"),
        line(raw=245.5),
        line(raw=True),
        line(raw=None),
        line(raw=-1),
        line(raw=1024),
        line(raw=10**30),
        line(elapsed_ms=-1),
        line(elapsed_ms="2000"),
        line(elapsed_ms=2.5),
        line(elapsed_ms=False),
        line(elapsed_ms=4294967296),
        line(status="great"),
        line(status=1),
        line(device=""),
        line(device="bad device!"),
        line(device="x" * 33),
        line(device=5),
        line(note="x" * 300),
        "\x00\x01\x02garbage",
    ],
)
def test_invalid_or_incomplete_messages_raise_value_error(text):
    with pytest.raises(ValueError):
        parse_line(text)


def test_error_messages_never_echo_the_raw_line():
    secret = "SECRET-" + "x" * 20
    with pytest.raises(ValueError) as caught:
        parse_line('{"sensor": "%s", "raw": 1}' % secret)
    assert secret not in str(caught.value)
