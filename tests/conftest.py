import sqlite3

import pytest

from nerdant import create_app
from nerdant.sensor import SensorBridge


class FakeDetector:
    """Stands in for the AI model: returns whatever `results` holds for every image."""

    name = "fake-model"
    is_ai = True

    def __init__(self):
        self.results = []
        self.calls = 0
        self.error = None

    def detect(self, image_path):
        self.calls += 1
        if self.error:
            raise self.error
        return list(self.results)


@pytest.fixture
def detector():
    return FakeDetector()


@pytest.fixture
def sensor():
    """A hardware-mode bridge that is never started: tests feed it lines directly."""
    return SensorBridge(mode="serial", port="COM9")


@pytest.fixture
def app(tmp_path, detector, sensor):
    app = create_app(db_path=str(tmp_path / "test.db"), detector=detector, sensor=sensor, start_sensor=False)
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def db(app):
    """A separate connection to the test database, for arranging and checking data."""
    conn = sqlite3.connect(app.config["DATABASE"])
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    yield conn
    conn.close()


@pytest.fixture
def jpeg():
    return b"\xff\xd8\xff\xe0" + b"\x00" * 64
