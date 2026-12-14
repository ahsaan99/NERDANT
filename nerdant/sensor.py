"""Gas-sensor data from the Arduino Mega, received over the HC-05 Bluetooth serial link.

Arduino Mega -> HC-05 -> Windows Bluetooth COM port -> SensorBridge (a background
thread) -> Flask. The browser never talks to Bluetooth; it asks Flask for the
latest reading.

Messages are JSON Lines, for example:
  {"device":"NERDANT_MEGA","sensor":"MQ135","raw":350,"seq":12,"status":"ok"}

Readings from the serial port are always labelled "hardware". Readings made by
the built-in simulator are always labelled "simulated". The two can never be
confused, because the label comes from where the reading arrived, never from the
message text.
"""
import json
import logging
import random
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone

log = logging.getLogger(__name__)

MAX_LINE = 256
SENSORS = {"MQ135": (0, 1023)}  # accepted sensor id -> allowed raw range (10-bit ADC)
DEVICE_RE = re.compile(r"^[A-Za-z0-9_-]{1,32}$")
STATUSES = ("ok", "warming_up")
MODES = ("off", "serial", "simulated")


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def parse_line(text):
    """One JSON line -> {"device", "sensor", "raw", "device_seq", "status"}. Raises ValueError."""
    text = text.strip()
    if not text:
        raise ValueError("empty line")
    if len(text) > MAX_LINE:
        raise ValueError("line too long")
    try:
        message = json.loads(text)
    except ValueError:
        raise ValueError("not valid JSON") from None
    if not isinstance(message, dict):
        raise ValueError("not a JSON object")

    device = message.get("device")
    if not isinstance(device, str) or not DEVICE_RE.match(device):
        raise ValueError("missing or invalid device")
    sensor = message.get("sensor")
    if not isinstance(sensor, str) or sensor not in SENSORS:
        raise ValueError("missing or unknown sensor")
    raw = message.get("raw")
    low, high = SENSORS[sensor]
    if not _is_int(raw) or not low <= raw <= high:
        raise ValueError(f"raw must be a whole number from {low} to {high}")
    seq = message.get("seq")
    if seq is not None and (not _is_int(seq) or seq < 0):
        raise ValueError("seq must be a whole number, 0 or more")
    status = message.get("status", "ok")
    if status not in STATUSES:
        raise ValueError("unknown status")
    return {"device": device, "sensor": sensor, "raw": raw, "device_seq": seq, "status": status}


def _iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _default_opener(port, baud):
    try:
        import serial  # pyserial, optional (requirements-hardware.txt)
    except ImportError:
        raise ImportError(
            "pyserial is not installed. Run: python -m pip install -r requirements-hardware.txt"
        ) from None
    return serial.Serial(port, baud, timeout=1)


class SensorBridge:
    """Reads sensor values in a background thread so Flask requests never wait on Bluetooth."""

    def __init__(self, mode="off", port=None, baud=9600, max_age=10.0, opener=None, clock=time.time,
                 reconnect_delay=3.0, sim_interval=1.0, history=120, seed=None):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {', '.join(MODES)}")
        self.mode, self.port, self.baud = mode, port, baud
        self.max_age = float(max_age)
        self._opener = opener or _default_opener
        self._clock = clock
        self.reconnect_delay, self.sim_interval, self._seed = reconnect_delay, sim_interval, seed
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._readings = deque(maxlen=history)
        self._counter = 0
        self.received = self.invalid = 0
        self.last_invalid = None
        self.status = "disabled" if mode == "off" else "starting"
        self.message = {
            "off": "Sensor is switched off (NERDANT_SENSOR_MODE=off).",
            "serial": "Starting...",
            "simulated": "Starting the simulator...",
        }[mode]

    # ----- lifecycle -----

    @property
    def running(self):
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.mode == "off" or self.running:
            return
        self._stop.clear()
        target = self._serial_loop if self.mode == "serial" else self._simulated_loop
        self._thread = threading.Thread(target=target, name="nerdant-sensor", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)

    def _set(self, status, message):
        with self._lock:
            self.status, self.message = status, message

    # ----- readings -----

    def _add(self, parsed, source):
        with self._lock:
            self._counter += 1
            now = self._clock()
            self._readings.append({
                "seq": self._counter, "device": parsed["device"], "sensor": parsed["sensor"],
                "raw": parsed["raw"], "device_seq": parsed["device_seq"],
                "warming_up": parsed["status"] == "warming_up", "source": source,
                "received_at": _iso(now), "ts": now,
            })
            self.received += 1

    def handle_line(self, text):
        """Parse one line from the device. Bad lines are counted and dropped, never raised."""
        if not text.strip():
            return
        try:
            parsed = parse_line(text)
        except ValueError as error:
            with self._lock:
                self.invalid += 1
                self.last_invalid = str(error)
            return
        self._add(parsed, "hardware")

    def _view(self, reading, now):
        if reading is None:
            return None
        view = {k: v for k, v in reading.items() if k != "ts"}
        view["age_s"] = round(now - reading["ts"], 1)
        return view

    def get_reading(self, seq):
        with self._lock:
            now = self._clock()
            for reading in self._readings:
                if reading["seq"] == seq:
                    return self._view(reading, now)
        return None

    def snapshot(self):
        with self._lock:
            now = self._clock()
            latest = self._readings[-1] if self._readings else None
            view = self._view(latest, now)
            return {
                "mode": self.mode, "status": self.status, "message": self.message,
                "port": self.port, "baud": self.baud, "simulated": self.mode == "simulated",
                "reading": view, "fresh": bool(view and view["age_s"] <= self.max_age),
                "max_age_s": self.max_age, "received": self.received, "invalid": self.invalid,
                "last_invalid": self.last_invalid,
            }

    # ----- background loops -----

    def _serial_loop(self):
        if not self.port:
            self._set("error", "No COM port is set. Set NERDANT_SERIAL_PORT, for example COM5.")
            return
        while not self._stop.is_set():
            try:
                port = self._opener(self.port, self.baud)
            except ImportError as error:  # pyserial missing: retrying cannot help
                self._set("error", str(error))
                return
            except Exception as error:  # not paired, wrong port, in use, out of range...
                self._set("disconnected", f"Cannot open {self.port}: {error}")
                if self._stop.wait(self.reconnect_delay):
                    break
                continue
            self._set("connected", f"Connected to {self.port}")
            try:
                while not self._stop.is_set():
                    line = port.readline()
                    if line:
                        self.handle_line(line.decode("utf-8", "replace"))
            except Exception as error:  # link dropped
                self._set("disconnected", f"Lost the connection to {self.port}: {error}")
            finally:
                try:
                    port.close()
                except Exception:
                    log.debug("closing %s failed", self.port, exc_info=True)
            if self._stop.wait(self.reconnect_delay):
                break

    def _simulated_loop(self):
        rng = random.Random(self._seed)
        value = 380
        self._set("connected", "SIMULATED readings. No hardware is connected.")
        while not self._stop.is_set():
            value = min(900, max(150, value + rng.randint(-12, 12)))
            self._add({"device": "SIMULATED", "sensor": "MQ135", "raw": value,
                       "device_seq": None, "status": "ok"}, "simulated")
            if self._stop.wait(self.sim_interval):
                break


def sensor_from_env(env):
    """Build the bridge from NERDANT_SENSOR_* / NERDANT_SERIAL_* variables."""
    mode = env.get("NERDANT_SENSOR_MODE", "off").strip().lower()
    if mode not in MODES:
        raise ValueError(f"NERDANT_SENSOR_MODE must be one of {', '.join(MODES)} (got {mode!r}).")
    try:
        baud = int(env.get("NERDANT_SERIAL_BAUD", "9600"))
        max_age = float(env.get("NERDANT_SENSOR_MAX_AGE", "10"))
    except ValueError:
        raise ValueError("NERDANT_SERIAL_BAUD must be a whole number and NERDANT_SENSOR_MAX_AGE a number.") from None
    if baud <= 0 or max_age <= 0:
        raise ValueError("NERDANT_SERIAL_BAUD and NERDANT_SENSOR_MAX_AGE must be above zero.")
    return SensorBridge(mode=mode, port=env.get("NERDANT_SERIAL_PORT") or None, baud=baud, max_age=max_age)
