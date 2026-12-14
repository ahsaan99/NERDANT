import json

import pytest

from nerdant.sensor import parse_line

GOOD = {"device": "NERDANT_MEGA", "sensor": "MQ135", "raw": 350, "seq": 12, "status": "ok"}


def line(drop=(), **override):
    data = {**GOOD, **override}
    for key in drop:
        data.pop(key)
    return json.dumps(data)


def test_valid_message_is_parsed():
    assert parse_line(line()) == {
        "device": "NERDANT_MEGA", "sensor": "MQ135", "raw": 350, "device_seq": 12, "status": "ok",
    }


def test_sequence_and_status_are_optional():
    parsed = parse_line(line(drop=("seq", "status")))
    assert parsed["device_seq"] is None and parsed["status"] == "ok"


def test_warming_up_status_is_accepted():
    assert parse_line(line(status="warming_up"))["status"] == "warming_up"


def test_unknown_fields_and_a_device_timestamp_are_ignored():
    parsed = parse_line(line(timestamp="2026-12-12T12:00:00Z", extra=[1, 2], source="simulated"))
    assert "timestamp" not in parsed and "source" not in parsed


def test_surrounding_whitespace_and_line_endings_are_trimmed():
    assert parse_line("  " + line() + "\r\n")["raw"] == 350


@pytest.mark.parametrize("raw", [0, 1023])
def test_raw_range_limits_are_inclusive(raw):
    assert parse_line(line(raw=raw))["raw"] == raw


@pytest.mark.parametrize(
    "text",
    [
        "",
        "   \r\n",
        "not json",
        '{"device": "NERDANT_MEGA"',  # cut off mid-message
        "[1, 2, 3]",
        '"just a string"',
        line(drop=("device",)),
        line(device=""),
        line(device="bad device!"),
        line(device="x" * 33),
        line(device=5),
        line(drop=("sensor",)),
        line(sensor="MQ2"),
        line(sensor=["MQ135"]),  # unhashable: must be a clean error, not a crash
        line(drop=("raw",)),
        line(raw="350"),
        line(raw=350.5),
        line(raw=True),
        line(raw=None),
        line(raw=-1),
        line(raw=1024),
        line(seq=-1),
        line(seq="3"),
        line(seq=False),
        line(status="great"),
        line(status=1),
        line(note="x" * 300),
    ],
)
def test_invalid_messages_raise_value_error(text):
    with pytest.raises(ValueError):
        parse_line(text)
