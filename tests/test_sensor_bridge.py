import threading
import time

import pytest

from nerdant.sensor import SensorBridge, sensor_from_env

GOOD = b'{"device":"NERDANT_MEGA","sensor":"MQ135","raw":350,"seq":1,"status":"ok"}\n'


def wait_for(condition, timeout=3.0):
    end = time.time() + timeout
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.01)
    return False


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


class FakePort:
    """Yields its lines, then behaves like a Bluetooth link that has dropped."""

    def __init__(self, lines):
        self.lines = list(lines)
        self.closed = False

    def readline(self):
        if self.lines:
            return self.lines.pop(0)
        raise OSError("device disconnected")

    def close(self):
        self.closed = True


class IdlePort:
    """Connected but silent, like a serial port with a 1 s timeout and no data."""

    def __init__(self):
        self.closed = threading.Event()

    def readline(self):
        time.sleep(0.02)
        return b""

    def close(self):
        self.closed.set()


# ---------- messages ----------

def test_a_valid_line_becomes_a_hardware_reading():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line(GOOD.decode())
    snap = bridge.snapshot()
    r = snap["reading"]
    assert (r["raw"], r["source"], r["device"], r["device_seq"], r["seq"]) == (350, "hardware", "NERDANT_MEGA", 1, 1)
    assert r["received_at"].endswith("Z") and snap["fresh"] is True and snap["received"] == 1


def test_invalid_lines_are_counted_and_never_replace_the_last_reading():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line(GOOD.decode())
    for bad in ('{"raw": 9999}', "garbage", '{"device":"X","sensor":"MQ135","raw":"high"}'):
        bridge.handle_line(bad)
    snap = bridge.snapshot()
    assert snap["reading"]["raw"] == 350 and snap["invalid"] == 3 and snap["received"] == 1
    assert snap["last_invalid"]


def test_blank_lines_are_ignored_not_counted_as_errors():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line("\r\n")
    assert bridge.snapshot()["invalid"] == 0


def test_a_serial_message_cannot_claim_to_be_simulated():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line('{"device":"X","sensor":"MQ135","raw":10,"source":"simulated"}')
    assert bridge.snapshot()["reading"]["source"] == "hardware"


def test_warming_up_is_flagged():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line('{"device":"X","sensor":"MQ135","raw":10,"status":"warming_up"}')
    assert bridge.snapshot()["reading"]["warming_up"] is True


def test_readings_go_stale_but_are_kept():
    clock = Clock()
    bridge = SensorBridge(mode="serial", port="COM9", max_age=10, clock=clock)
    bridge.handle_line(GOOD.decode())
    clock.now += 9
    assert bridge.snapshot()["fresh"] is True
    clock.now += 2
    snap = bridge.snapshot()
    assert snap["fresh"] is False and snap["reading"]["raw"] == 350 and snap["reading"]["age_s"] == pytest.approx(11)


def test_a_reading_can_be_found_again_by_its_sequence_number():
    bridge = SensorBridge(mode="serial", port="COM9", history=3)
    for raw in (100, 200, 300, 400):
        bridge.handle_line('{"device":"X","sensor":"MQ135","raw":%d}' % raw)
    assert bridge.get_reading(4)["raw"] == 400
    assert bridge.get_reading(2)["raw"] == 200
    assert bridge.get_reading(1) is None  # fell out of the short history
    assert bridge.get_reading(99) is None


def test_off_mode_does_nothing():
    bridge = SensorBridge(mode="off")
    bridge.start()
    snap = bridge.snapshot()
    assert snap["status"] == "disabled" and snap["reading"] is None and not bridge.running


# ---------- the serial thread ----------

def test_missing_com_port_setting_is_reported():
    bridge = SensorBridge(mode="serial", port=None)
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["status"] == "error")
    assert "NERDANT_SERIAL_PORT" in bridge.snapshot()["message"]
    bridge.stop()


def test_bluetooth_unavailable_is_reported_and_retried_without_crashing():
    attempts = []

    def opener(port, baud):
        attempts.append((port, baud))
        raise OSError("could not open port 'COM5': the device is not ready")

    bridge = SensorBridge(mode="serial", port="COM5", baud=9600, opener=opener, reconnect_delay=0.01)
    bridge.start()
    assert wait_for(lambda: len(attempts) >= 3)
    snap = bridge.snapshot()
    assert snap["status"] == "disconnected" and "COM5" in snap["message"] and snap["reading"] is None
    assert bridge.running and attempts[0] == ("COM5", 9600)
    bridge.stop()
    assert not bridge.running


def test_reconnects_after_a_dropped_connection_and_keeps_reading():
    script = [
        OSError("not paired yet"),
        OSError("still not ready"),
        FakePort([GOOD, b"garbage\n", GOOD]),  # then the link drops
        FakePort([b'{"device":"NERDANT_MEGA","sensor":"MQ135","raw":777,"seq":2}\n']),
    ]
    ports = []

    def opener(port, baud):
        item = script.pop(0) if script else IdlePort()
        if isinstance(item, Exception):
            raise item
        ports.append(item)
        return item

    bridge = SensorBridge(mode="serial", port="COM5", opener=opener, reconnect_delay=0.01)
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["reading"] and bridge.snapshot()["reading"]["raw"] == 777)
    snap = bridge.snapshot()
    assert snap["received"] == 3 and snap["invalid"] == 1
    assert wait_for(lambda: snap and bridge.snapshot()["status"] == "connected")
    bridge.stop()
    assert ports[0].closed and ports[1].closed  # dropped ports are always closed


def test_connected_but_silent_is_not_fresh():
    port = IdlePort()
    bridge = SensorBridge(mode="serial", port="COM5", opener=lambda p, b: port, reconnect_delay=0.01)
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["status"] == "connected")
    snap = bridge.snapshot()
    assert snap["fresh"] is False and snap["reading"] is None
    bridge.stop()
    assert port.closed.is_set()


def test_missing_pyserial_is_reported_with_the_fix():
    def opener(port, baud):
        raise ImportError("pyserial is not installed. Run: python -m pip install -r requirements-hardware.txt")

    bridge = SensorBridge(mode="serial", port="COM5", opener=opener)
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["status"] == "error")
    assert "requirements-hardware.txt" in bridge.snapshot()["message"]
    assert wait_for(lambda: not bridge.running)  # no point retrying


def test_stop_is_safe_to_call_twice_and_before_start():
    bridge = SensorBridge(mode="serial", port="COM5", opener=lambda p, b: IdlePort(), reconnect_delay=0.01)
    bridge.stop()
    bridge.start()
    bridge.stop()
    bridge.stop()


# ---------- simulated mode ----------

def test_simulated_readings_are_always_labelled_simulated():
    bridge = SensorBridge(mode="simulated", sim_interval=0.01, seed=1)
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["received"] >= 3)
    snap = bridge.snapshot()
    assert snap["simulated"] is True and "simulated" in snap["message"].lower()
    assert {bridge.get_reading(i)["source"] for i in range(1, 4)} == {"simulated"}
    assert snap["reading"]["device"] == "SIMULATED" and 0 <= snap["reading"]["raw"] <= 1023
    bridge.stop()


def test_hardware_mode_never_produces_simulated_readings():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line(GOOD.decode())
    assert bridge.snapshot()["simulated"] is False


# ---------- configuration ----------

def test_sensor_from_env_defaults_to_off():
    assert sensor_from_env({}).mode == "off"


def test_sensor_from_env_reads_serial_settings():
    bridge = sensor_from_env({
        "NERDANT_SENSOR_MODE": "serial", "NERDANT_SERIAL_PORT": "COM7",
        "NERDANT_SERIAL_BAUD": "38400", "NERDANT_SENSOR_MAX_AGE": "5",
    })
    snap = bridge.snapshot()
    assert (bridge.mode, snap["port"], snap["baud"], snap["max_age_s"]) == ("serial", "COM7", 38400, 5.0)


@pytest.mark.parametrize(
    "env",
    [
        {"NERDANT_SENSOR_MODE": "bluetooth"},
        {"NERDANT_SENSOR_MODE": "serial", "NERDANT_SERIAL_BAUD": "fast"},
        {"NERDANT_SENSOR_MODE": "serial", "NERDANT_SENSOR_MAX_AGE": "-1"},
    ],
)
def test_sensor_from_env_rejects_bad_settings(env):
    with pytest.raises(ValueError):
        sensor_from_env(env)


def test_the_real_opener_reports_a_missing_pyserial_with_the_fix(monkeypatch):
    import sys
    monkeypatch.setitem(sys.modules, "serial", None)  # makes "import serial" fail, as on a plain install
    bridge = SensorBridge(mode="serial", port="COM5")  # default opener
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["status"] == "error")
    assert "requirements-hardware.txt" in bridge.snapshot()["message"]
