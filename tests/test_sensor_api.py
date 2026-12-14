import threading
import time

from nerdant import create_app
from nerdant.sensor import SensorBridge

GOOD = '{"device":"NERDANT_MEGA","sensor":"MQ135","raw":350,"seq":1}'


def test_latest_endpoint_before_any_reading(client):
    body = client.get("/api/sensor/latest").get_json()
    assert body["reading"] is None and body["fresh"] is False and body["mode"] == "serial"


def test_latest_endpoint_reports_the_newest_reading(client, sensor):
    sensor.handle_line(GOOD)
    response = client.get("/api/sensor/latest")
    body = response.get_json()
    assert response.headers["Cache-Control"] == "no-store"
    assert body["reading"]["raw"] == 350 and body["reading"]["source"] == "hardware" and body["fresh"] is True


def test_latest_endpoint_stays_fast_while_the_bluetooth_link_is_stuck(tmp_path, detector):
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
    opened = []
    bridge = SensorBridge(mode="serial", port="COM5", opener=lambda p, b: opened.append(1) or (_ for _ in ()).throw(OSError("x")), reconnect_delay=0.05)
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
