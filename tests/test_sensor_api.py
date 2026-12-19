import threading
import time

import pytest

from nerdant import create_app
from nerdant.sensor import SensorBridge

GOOD = '{"sensor":"MQ135","raw":350,"elapsed_ms":2000,"status":"ok"}'


def test_latest_endpoint_before_any_reading(client):
    body = client.get("/api/sensor/latest").get_json()
    assert body["reading"] is None and body["fresh"] is False and body["mode"] == "serial"
    assert (body["port"], body["baud"], body["connected"], body["stale"], body["last_received_at"]) == ("COM9", 115200, False, False, None)


def test_latest_endpoint_reports_the_newest_reading(client, sensor):
    sensor.handle_line(GOOD)
    response = client.get("/api/sensor/latest")
    body = response.get_json()
    assert response.headers["Cache-Control"] == "no-store"
    assert body["reading"]["raw"] == 350 and body["reading"]["source"] == "hardware" and body["fresh"] is True
    assert body["reading"]["elapsed_ms"] == 2000 and body["last_received_at"] == body["reading"]["received_at"]


def test_a_stale_reading_is_flagged_with_a_warning(tmp_path, detector):
    now = [100.0]
    bridge = SensorBridge(mode="serial", port="COM9", max_age=5, clock=lambda: now[0])
    bridge.handle_line(GOOD)
    now[0] += 30
    app = create_app(db_path=str(tmp_path / "t.db"), detector=detector, sensor=bridge, start_sensor=False)
    body = app.test_client().get("/api/sensor/latest").get_json()
    assert body["stale"] is True and body["fresh"] is False and "no new reading" in body["warning"].lower()


def test_history_endpoint_returns_recent_readings_oldest_first(client, sensor):
    for raw in (10, 20, 30, 40):
        sensor.handle_line('{"sensor":"MQ135","raw":%d}' % raw)
    body = client.get("/api/sensor/history?limit=3").get_json()
    assert [r["raw"] for r in body["readings"]] == [20, 30, 40]
    assert all(r["source"] == "hardware" and r["received_at"] for r in body["readings"])
    assert client.get("/api/sensor/history").get_json()["readings"][0]["raw"] == 10


@pytest.mark.parametrize("limit", ["abc", "0", "-5", "9999"])
def test_history_limit_is_validated(client, limit):
    assert client.get(f"/api/sensor/history?limit={limit}").status_code == 400


def test_latest_endpoint_stays_fast_while_the_arduino_port_is_stuck(tmp_path, detector):
    release = threading.Event()
    bridge = SensorBridge(mode="serial", port="COM5", opener=lambda p, b: release.wait(5), reconnect_delay=0.01)
    app = create_app(db_path=str(tmp_path / "t.db"), detector=detector, sensor=bridge, start_sensor=True)
    client = app.test_client()
    started = time.time()
    body = client.get("/api/sensor/latest").get_json()  # first request also starts the bridge
    assert time.time() - started < 1.0
    assert body["status"] in ("starting", "connecting", "disconnected")
    release.set()
    bridge.stop()


def test_bridge_is_started_once_by_the_first_request(tmp_path, detector):
    bridge = SensorBridge(mode="serial", port="COM5", opener=lambda p, b: (_ for _ in ()).throw(OSError("x")), reconnect_delay=0.05)
    app = create_app(db_path=str(tmp_path / "t.db"), detector=detector, sensor=bridge, start_sensor=True)
    assert not bridge.running  # not before a request (so the debug reloader's parent never opens the port)
    client = app.test_client()
    client.get("/health")
    client.get("/health")
    assert bridge.running
    bridge.stop()


def test_bridge_is_not_started_when_disabled_for_tests(app, client, sensor):
    client.get("/health")
    assert not sensor.running


# ---------- choosing the COM port ----------

PORTS = [{"device": "COM3", "description": "USB-SERIAL CH340 (COM3)"}, {"device": "COM5", "description": "Arduino Mega 2560 (COM5)"}]


@pytest.fixture
def ports_client(tmp_path, detector, sensor):
    app = create_app(db_path=str(tmp_path / "p.db"), detector=detector, sensor=sensor, start_sensor=False, list_ports=lambda: PORTS)
    return app.test_client()


def test_detected_ports_are_listed_with_the_current_one(ports_client):
    body = ports_client.get("/api/sensor/ports").get_json()
    assert body["pyserial"] is True and body["ports"] == PORTS and body["current"] == "COM9"


def test_ports_list_says_when_pyserial_is_missing(tmp_path, detector, sensor):
    app = create_app(db_path=str(tmp_path / "q.db"), detector=detector, sensor=sensor, start_sensor=False, list_ports=lambda: None)
    body = app.test_client().get("/api/sensor/ports").get_json()
    assert body["pyserial"] is False and body["ports"] == []


def test_the_port_can_be_chosen_from_the_dashboard(ports_client, sensor):
    response = ports_client.post("/api/sensor/port", data={"port": "COM5"})
    assert response.status_code == 200 and response.get_json()["port"] == "COM5" and sensor.snapshot()["port"] == "COM5"


@pytest.mark.parametrize("bad", ["", "COM", "COM5; rm -rf", "..\\..\\evil", "http://x", "COM1234", "/etc/passwd"])
def test_a_port_name_that_is_not_a_serial_port_is_refused(ports_client, sensor, bad):
    assert ports_client.post("/api/sensor/port", data={"port": bad}).status_code == 400
    assert sensor.snapshot()["port"] == "COM9"


def test_the_port_can_only_be_changed_from_the_laptop_itself(ports_client, sensor):
    response = ports_client.post("/api/sensor/port", data={"port": "COM5"}, environ_overrides={"REMOTE_ADDR": "192.168.1.50"})
    assert response.status_code == 403 and sensor.snapshot()["port"] == "COM9"


def test_the_port_cannot_be_changed_when_the_sensor_is_not_in_serial_mode(tmp_path, detector):
    app = create_app(db_path=str(tmp_path / "s.db"), detector=detector, sensor=SensorBridge(mode="simulated"), start_sensor=False)
    assert app.test_client().post("/api/sensor/port", data={"port": "COM5"}).status_code == 409


def test_a_web_page_from_another_site_cannot_change_the_serial_port(ports_client, sensor):
    # Browsers attach an Origin header to cross-site POSTs. Our own dashboard sends the page's own origin.
    foreign = ports_client.post("/api/sensor/port", data={"port": "COM5"}, headers={"Origin": "https://evil.example"})
    assert foreign.status_code == 403 and sensor.snapshot()["port"] == "COM9"
    own = ports_client.post("/api/sensor/port", data={"port": "COM5"}, headers={"Origin": "http://localhost"})
    assert own.status_code == 200 and sensor.snapshot()["port"] == "COM5"


def test_a_request_without_an_origin_header_still_works_from_the_laptop(ports_client, sensor):
    assert ports_client.post("/api/sensor/port", data={"port": "COM6"}).status_code == 200
