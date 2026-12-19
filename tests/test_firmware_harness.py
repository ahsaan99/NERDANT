"""Runs the real Arduino sketch on this PC against a stubbed Arduino API and feeds what
it prints through the same parser the app uses. This checks the message format and the
firmware logic. It is NOT a test on a real Mega or MQ-135."""
import json
import os
import shutil
import subprocess

import pytest

from nerdant.sensor import parse_line

HERE = os.path.dirname(__file__)
SKETCH = os.path.join(HERE, "..", "firmware", "nerdant_mega_mq135", "nerdant_mega_mq135.ino")
HARNESS = os.path.join(HERE, "firmware", "harness_main.cpp")

pytestmark = pytest.mark.skipif(shutil.which("g++") is None, reason="needs a C++ compiler (g++)")


def run_sketch(tmp_path_factory, *defines):
    exe = str(tmp_path_factory.mktemp("fw") / "sketch")
    subprocess.run(["g++", "-std=c++11", "-Wall", "-Werror", *defines, "-o", exe, HARNESS], check=True)
    return subprocess.run([exe], capture_output=True, text=True, check=True).stdout.splitlines()


@pytest.fixture(scope="module")
def output(tmp_path_factory):
    return run_sketch(tmp_path_factory)


def usb(output):
    return [l[4:] for l in output if l.startswith("USB ")]


def test_sketch_compiles_without_warnings_using_usb_serial_only(output):
    assert len(usb(output)) >= 90  # about one reading every 2 seconds over 200 s


def test_the_sketch_does_not_use_any_wireless_hardware():
    source = open(SKETCH, encoding="utf-8").read().lower()
    for word in ("serial1", "hc-05", "bluetooth", "esp8266", "esp-01", "softwareserial", "wifi"):
        assert word not in source, word
    assert "serial.begin(" in source  # the stub exits with an error unless the baud rate is exactly 115200


def test_the_only_output_is_json_lines_nothing_else(output):
    assert output and all(l.startswith("USB {") and l.endswith("}") for l in output)  # no banner or debug text


def test_every_message_is_accepted_by_the_app_parser(output):
    for text in usb(output):
        parsed = parse_line(text)
        assert parsed["sensor"] == "MQ135" and 300 <= parsed["raw"] <= 339 and parsed["elapsed_ms"] is not None


def test_elapsed_time_counts_up_about_every_two_seconds(output):
    elapsed = [json.loads(t)["elapsed_ms"] for t in usb(output)]
    assert elapsed[0] >= 2000
    assert all(2000 <= b - a <= 2200 for a, b in zip(elapsed, elapsed[1:]))


def test_warm_up_is_reported_first_then_ok(output):
    statuses = [json.loads(t)["status"] for t in usb(output)]
    assert statuses[0] == "warming_up" and statuses[-1] == "ok"
    assert statuses == sorted(statuses, key=lambda s: s == "ok")  # never goes back to warming_up


def test_readings_are_not_sent_faster_than_every_two_seconds(output):
    assert len(usb(output)) <= 200 // 2


@pytest.mark.parametrize("stuck", [0, 1023])
def test_a_reading_stuck_at_the_limit_is_flagged_as_a_possible_wiring_fault(tmp_path_factory, stuck):
    lines = [json.loads(t) for t in usb(run_sketch(tmp_path_factory, f"-DSTUB_ANALOG={stuck}"))]
    assert lines and all(m["status"] == "fault" and m["raw"] == stuck for m in lines)


def test_a_healthy_mid_range_reading_is_not_flagged(tmp_path_factory):
    lines = [json.loads(t) for t in usb(run_sketch(tmp_path_factory, "-DSTUB_ANALOG=512"))]
    assert lines and all(m["status"] in ("ok", "warming_up") and m["raw"] == 512 for m in lines)
