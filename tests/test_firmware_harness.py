"""Runs the real Arduino sketch on this PC against a stubbed Arduino API and feeds
what it prints through the same parser the app uses. This checks the message
format and logic. It is NOT a test on a real Mega, HC-05 or MQ-135."""
import os
import shutil
import subprocess

import pytest

from nerdant.sensor import parse_line

HERE = os.path.dirname(__file__)
SKETCH = os.path.join(HERE, "..", "firmware", "nerdant_mega_mq135", "nerdant_mega_mq135.ino")

pytestmark = pytest.mark.skipif(shutil.which("g++") is None, reason="needs a C++ compiler (g++)")


@pytest.fixture(scope="module")
def output(tmp_path_factory):
    exe = str(tmp_path_factory.mktemp("fw") / "sketch")
    subprocess.run(
        ["g++", "-std=c++11", "-Wall", "-Werror", "-o", exe, os.path.join(HERE, "firmware", "harness_main.cpp")],
        check=True,
    )
    return subprocess.run([exe], capture_output=True, text=True, check=True).stdout.splitlines()


def lines(output, tag):
    return [l[len(tag) + 1:] for l in output if l.startswith(tag + " ")]


def test_sketch_compiles_without_warnings_and_sends_over_serial1(output):
    assert len(lines(output, "BT")) >= 90  # about one reading every 2 seconds


def test_every_message_is_accepted_by_the_app_parser(output):
    for text in lines(output, "BT"):
        parsed = parse_line(text)
        assert parsed["device"] == "NERDANT_MEGA" and parsed["sensor"] == "MQ135"
        assert 300 <= parsed["raw"] <= 339  # the stub's analog values, averaged


def test_sequence_numbers_count_up_without_gaps(output):
    seqs = [parse_line(t)["device_seq"] for t in lines(output, "BT")]
    assert seqs == list(range(len(seqs)))


def test_warm_up_is_reported_first_then_ok(output):
    statuses = [parse_line(t)["status"] for t in lines(output, "BT")]
    assert statuses[0] == "warming_up" and statuses[-1] == "ok"
    assert statuses == sorted(statuses, key=lambda s: s == "ok")  # no going back to warming_up


def test_usb_debug_mirrors_the_bluetooth_messages(output):
    bt = lines(output, "BT")
    assert [l for l in lines(output, "USB") if l.startswith("{")] == bt


def test_readings_are_not_sent_faster_than_every_second(output):
    assert len(lines(output, "BT")) <= 200 // 1
