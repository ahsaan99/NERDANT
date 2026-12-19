import sys
import threading
import time

import pytest

from nerdant.sensor import SensorBridge, explain_open_error, list_serial_ports, sensor_from_env

GOOD = b'{"sensor":"MQ135","raw":350,"elapsed_ms":2000,"status":"ok"}\n'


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
    """Yields its lines, then behaves like a USB cable that has been unplugged."""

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
    """Open but silent, like a serial port with a 1 s timeout and no data."""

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
    assert (r["raw"], r["source"], r["elapsed_ms"], r["seq"], r["status"]) == (350, "hardware", 2000, 1, "ok")
    assert r["device"] == "ARDUINO_MEGA" and r["received_at"].endswith("Z")
    assert snap["fresh"] is True and snap["stale"] is False and snap["received"] == 1
    assert snap["last_received_at"] == r["received_at"]


def test_invalid_lines_are_counted_and_never_replace_the_last_reading():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line(GOOD.decode())
    for bad in ('{"raw": 9999}', "garbage", '{"sensor":"MQ135","raw":"high"}', '{"sensor":"MQ135"}', '{"sensor":"MQ135","raw":12'):
        bridge.handle_line(bad)
    snap = bridge.snapshot()
    assert snap["reading"]["raw"] == 350 and snap["invalid"] == 5 and snap["received"] == 1
    assert snap["last_invalid"] and "garbage" not in snap["last_invalid"]


def test_blank_lines_are_ignored_not_counted_as_errors():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line("\r\n")
    assert bridge.snapshot()["invalid"] == 0


def test_a_serial_message_cannot_claim_to_be_simulated():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line('{"sensor":"MQ135","raw":10,"source":"simulated"}')
    assert bridge.snapshot()["reading"]["source"] == "hardware"


def test_warming_up_and_fault_statuses_are_flagged():
    bridge = SensorBridge(mode="serial", port="COM9")
    bridge.handle_line('{"sensor":"MQ135","raw":10,"status":"warming_up"}')
    assert bridge.snapshot()["reading"]["warming_up"] is True
    assert bridge.snapshot()["warning"] is None
    bridge.handle_line('{"sensor":"MQ135","raw":1023,"status":"fault"}')
    snap = bridge.snapshot()
    assert snap["reading"]["fault"] is True and "wiring" in snap["warning"].lower()


def test_readings_go_stale_with_a_warning_but_are_kept():
    clock = Clock()
    bridge = SensorBridge(mode="serial", port="COM9", max_age=10, clock=clock)
    bridge.handle_line(GOOD.decode())
    clock.now += 9
    assert bridge.snapshot()["fresh"] is True and bridge.snapshot()["warning"] is None
    clock.now += 2
    snap = bridge.snapshot()
    assert snap["fresh"] is False and snap["stale"] is True
    assert snap["reading"]["raw"] == 350 and snap["reading"]["age_s"] == pytest.approx(11)
    assert "no new reading" in snap["warning"].lower()


def test_a_reading_can_be_found_again_by_its_sequence_number():
    bridge = SensorBridge(mode="serial", port="COM9", history=3)
    for raw in (100, 200, 300, 400):
        bridge.handle_line('{"sensor":"MQ135","raw":%d}' % raw)
    assert bridge.get_reading(4)["raw"] == 400
    assert bridge.get_reading(2)["raw"] == 200
    assert bridge.get_reading(1) is None  # fell out of the short history
    assert bridge.get_reading(99) is None


def test_recent_returns_the_newest_readings_oldest_first():
    bridge = SensorBridge(mode="serial", port="COM9")
    for raw in (1, 2, 3, 4, 5):
        bridge.handle_line('{"sensor":"MQ135","raw":%d}' % raw)
    assert [r["raw"] for r in bridge.recent(3)] == [3, 4, 5]
    assert [r["raw"] for r in bridge.recent(99)] == [1, 2, 3, 4, 5]
    assert all("ts" not in r for r in bridge.recent(2))


def test_off_mode_does_nothing():
    bridge = SensorBridge(mode="off")
    bridge.start()
    snap = bridge.snapshot()
    assert snap["status"] == "disabled" and snap["reading"] is None and not bridge.running and snap["connected"] is False


# ---------- the serial thread ----------

def test_missing_com_port_setting_is_reported():
    bridge = SensorBridge(mode="serial", port=None)
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["status"] == "error")
    assert "NERDANT_SERIAL_PORT" in bridge.snapshot()["message"]
    bridge.stop()


def test_the_configured_port_and_baud_rate_are_used_to_open_the_port():
    opened = []
    bridge = SensorBridge(mode="serial", port="COM7", baud=57600, opener=lambda p, b: opened.append((p, b)) or IdlePort())
    bridge.start()
    assert wait_for(lambda: opened)
    assert opened[0] == ("COM7", 57600)
    snap = bridge.snapshot()
    assert (snap["port"], snap["baud"]) == ("COM7", 57600)
    bridge.stop()


def test_the_default_baud_rate_is_115200():
    assert SensorBridge(mode="serial", port="COM9").snapshot()["baud"] == 115200


def test_arduino_unplugged_is_reported_and_retried_without_crashing():
    attempts = []

    def opener(port, baud):
        attempts.append((port, baud))
        raise OSError("could not open port 'COM5': FileNotFoundError(2, 'The system cannot find the file specified.', None, 2)")

    bridge = SensorBridge(mode="serial", port="COM5", opener=opener, reconnect_delay=0.01)
    bridge.start()
    assert wait_for(lambda: len(attempts) >= 3)
    snap = bridge.snapshot()
    assert snap["status"] == "disconnected" and snap["connected"] is False and snap["reading"] is None
    assert "COM5" in snap["message"] and "does not exist" in snap["message"]
    assert bridge.running
    bridge.stop()
    assert not bridge.running


def test_reconnects_after_the_cable_is_unplugged_and_plugged_back_in():
    script = [
        OSError("not plugged in yet"),
        FakePort([GOOD, b"garbage\n", GOOD]),  # then the cable is pulled
        OSError("still unplugged"),
        FakePort([b'{"sensor":"MQ135","raw":777,"elapsed_ms":4000}\n']),
    ]
    ports, seen = [], []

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
    assert wait_for(lambda: bridge.snapshot()["status"] == "connected")
    bridge.stop()
    assert ports[0].closed and ports[1].closed  # dropped ports are always closed


def test_connected_but_silent_is_not_fresh():
    port = IdlePort()
    bridge = SensorBridge(mode="serial", port="COM5", opener=lambda p, b: port, reconnect_delay=0.01)
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["status"] == "connected")
    snap = bridge.snapshot()
    assert snap["fresh"] is False and snap["reading"] is None and snap["connected"] is True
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


def test_the_real_opener_reports_a_missing_pyserial_with_the_fix(monkeypatch):
    monkeypatch.setitem(sys.modules, "serial", None)  # makes "import serial" fail, as on a plain install
    bridge = SensorBridge(mode="serial", port="COM5")  # default opener
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["status"] == "error")
    assert "requirements-hardware.txt" in bridge.snapshot()["message"]


def test_stop_is_safe_to_call_twice_and_before_start():
    bridge = SensorBridge(mode="serial", port="COM5", opener=lambda p, b: IdlePort(), reconnect_delay=0.01)
    bridge.stop()
    bridge.start()
    bridge.stop()
    bridge.stop()


# ---------- COM port conflicts, in plain words ----------

@pytest.mark.parametrize(
    "error,expected",
    [
        (PermissionError(13, "Access is denied."), "another program"),
        (OSError("could not open port 'COM5': PermissionError(13, 'Access is denied.', None, 5)"), "another program"),
        (FileNotFoundError(2, "The system cannot find the file specified."), "does not exist"),
        (OSError("could not open port 'COM9': FileNotFoundError(2, 'No such file', None, 2)"), "does not exist"),
    ],
)
def test_open_errors_are_explained(error, expected):
    text = explain_open_error(error, "COM5")
    assert expected in text and "COM5" in text


def test_an_unknown_open_error_still_names_the_port_and_the_original_message():
    text = explain_open_error(OSError("weird failure"), "COM5")
    assert "COM5" in text and "weird failure" in text


def test_a_busy_port_is_shown_with_the_serial_monitor_hint():
    def opener(port, baud):
        raise OSError("could not open port 'COM5': PermissionError(13, 'Access is denied.', None, 5)")

    bridge = SensorBridge(mode="serial", port="COM5", opener=opener, reconnect_delay=0.01)
    bridge.start()
    assert wait_for(lambda: bridge.snapshot()["status"] == "disconnected")
    message = bridge.snapshot()["message"].lower()
    assert "serial monitor" in message and "another program" in message
    bridge.stop()


# ---------- changing the port while running ----------

def test_the_port_can_be_changed_while_running():
    opened = []
    bridge = SensorBridge(mode="serial", port="COM5", opener=lambda p, b: opened.append(p) or IdlePort(), reconnect_delay=0.01)
    bridge.start()
    assert wait_for(lambda: opened == ["COM5"])
    bridge.handle_line(GOOD.decode())
    bridge.configure(port="COM6")
    assert wait_for(lambda: "COM6" in opened)
    snap = bridge.snapshot()
    assert snap["port"] == "COM6" and snap["reading"] is None and snap["received"] == 0  # old data is dropped
    bridge.stop()


def test_configure_only_restarts_a_running_bridge_and_only_in_serial_mode():
    bridge = SensorBridge(mode="serial", port="COM5")
    bridge.configure(port="COM8", baud=9600)
    assert not bridge.running and bridge.snapshot()["port"] == "COM8" and bridge.snapshot()["baud"] == 9600
    with pytest.raises(ValueError):
        SensorBridge(mode="simulated").configure(port="COM8")


# ---------- listing ports ----------

def test_listing_ports_without_pyserial_returns_none(monkeypatch):
    monkeypatch.setitem(sys.modules, "serial", None)
    monkeypatch.setitem(sys.modules, "serial.tools", None)
    monkeypatch.setitem(sys.modules, "serial.tools.list_ports", None)
    assert list_serial_ports() is None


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

def test_sensor_from_env_defaults_to_off_with_a_115200_baud_rate():
    bridge = sensor_from_env({})
    assert bridge.mode == "off" and bridge.snapshot()["baud"] == 115200


def test_sensor_from_env_reads_serial_settings():
    bridge = sensor_from_env({
        "NERDANT_SENSOR_MODE": "serial", "NERDANT_SERIAL_PORT": "COM7",
        "NERDANT_SERIAL_BAUD": "57600", "NERDANT_SENSOR_MAX_AGE": "5",
    })
    snap = bridge.snapshot()
    assert (bridge.mode, snap["port"], snap["baud"], snap["max_age_s"]) == ("serial", "COM7", 57600, 5.0)


@pytest.mark.parametrize(
    "env",
    [
        {"NERDANT_SENSOR_MODE": "bluetooth"},
        {"NERDANT_SENSOR_MODE": "serial", "NERDANT_SERIAL_BAUD": "fast"},
        {"NERDANT_SENSOR_MODE": "serial", "NERDANT_SERIAL_BAUD": "0"},
        {"NERDANT_SENSOR_MODE": "serial", "NERDANT_SENSOR_MAX_AGE": "-1"},
    ],
)
def test_sensor_from_env_rejects_bad_settings(env):
    with pytest.raises(ValueError):
        sensor_from_env(env)


# ---------- how the connection is described on the dashboard ----------

def display(bridge):
    return bridge.snapshot()["display"]


def test_display_switched_off_and_simulated():
    assert display(SensorBridge(mode="off")) == {"label": "Switched off", "kind": "off", "port_text": "not configured", "warmup_text": "-"}
    sim = SensorBridge(mode="simulated")
    sim._set("connected", "x")
    assert display(sim)["label"] == "SIMULATED" and display(sim)["kind"] == "sim" and "no port" in display(sim)["port_text"]


def test_display_disconnected_error_and_waiting():
    bridge = SensorBridge(mode="serial", port="COM5")
    assert display(bridge)["port_text"] == "COM5 @ 115200 baud"
    bridge._set("disconnected", "x")
    assert display(bridge)["label"] == "Disconnected" and display(bridge)["kind"] == "bad"
    bridge._set("error", "x")
    assert display(bridge)["label"] == "Error"
    bridge._set("connected", "x")
    assert display(bridge)["label"] == "Connected, waiting for data" and display(bridge)["warmup_text"] == "-"
    assert display(SensorBridge(mode="serial", port=None))["port_text"] == "no port set @ 115200 baud"


def test_display_connected_warming_ready_stale_and_fault():
    clock = Clock()
    bridge = SensorBridge(mode="serial", port="COM5", max_age=10, clock=clock)
    bridge._set("connected", "x")
    bridge.handle_line('{"sensor":"MQ135","raw":10,"status":"warming_up"}')
    assert (display(bridge)["label"], display(bridge)["kind"], display(bridge)["warmup_text"]) == ("Connected (warming up)", "warm", "Warming up")
    bridge.handle_line('{"sensor":"MQ135","raw":300,"status":"ok"}')
    assert (display(bridge)["label"], display(bridge)["kind"], display(bridge)["warmup_text"]) == ("Connected", "ok", "Ready")
    clock.now += 30
    assert (display(bridge)["label"], display(bridge)["kind"]) == ("Connected, no recent data", "bad")
    clock.now -= 30
    bridge.handle_line('{"sensor":"MQ135","raw":1023,"status":"fault"}')
    assert (display(bridge)["label"], display(bridge)["warmup_text"]) == ("Possible wiring fault", "Possible wiring fault")
