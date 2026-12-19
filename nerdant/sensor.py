"""Gas-sensor data from the Arduino Mega, received over a direct USB serial cable.

Arduino Mega 2560 -> USB cable -> Windows COM port -> SensorBridge (a background
thread using pyserial) -> Flask. The browser never talks to the Arduino; it asks
Flask for the latest reading.

Messages are JSON Lines, for example:
  {"sensor":"MQ135","raw":245,"elapsed_ms":2000,"status":"warming_up"}

Readings from the serial port are always labelled "hardware". Readings made by the
built-in simulator are always labelled "simulated". The two can never be confused,
because the label comes from where a reading arrived, never from the message text.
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
DEFAULT_DEVICE = "ARDUINO_MEGA"
STATUSES = ("ok", "warming_up", "fault")  # fault: reading stuck at the limit of its range
MAX_ELAPSED_MS = 4294967295  # millis() on the Arduino is a 32-bit counter
MODES = ("off", "serial", "simulated")
PORT_RE = re.compile(r"^(COM\d{1,3}|/dev/(tty|cu)[A-Za-z0-9._-]{1,30})$")
DEFAULT_BAUD = 115200


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def parse_line(text):
    """One JSON line -> {"device", "sensor", "raw", "elapsed_ms", "status"}. Raises ValueError."""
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

    sensor = message.get("sensor")
    if not isinstance(sensor, str) or sensor not in SENSORS:
        raise ValueError("missing or unknown sensor")
    raw = message.get("raw")
    low, high = SENSORS[sensor]
    if not _is_int(raw) or not low <= raw <= high:
        raise ValueError(f"raw must be a whole number from {low} to {high}")
    elapsed = message.get("elapsed_ms")
    if elapsed is not None and (not _is_int(elapsed) or not 0 <= elapsed <= MAX_ELAPSED_MS):
        raise ValueError("elapsed_ms must be a whole number of milliseconds, 0 or more")
    status = message.get("status", "ok")
    if status not in STATUSES:
        raise ValueError("unknown status")
    device = message.get("device", DEFAULT_DEVICE)
    if not isinstance(device, str) or not DEVICE_RE.match(device):
        raise ValueError("invalid device name")
    return {"device": device, "sensor": sensor, "raw": raw, "elapsed_ms": elapsed, "status": status}


def _iso(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def explain_open_error(error, port):
    """A COM-port error in plain words, with the most likely fix."""
    text = str(error)
    low = text.lower()
    if isinstance(error, PermissionError) or "permissionerror" in low or "access is denied" in low:
        return (f"Cannot open {port}: it is in use by another program (for example the Arduino Serial "
                "Monitor, or another copy of NERDANT). Close it and NERDANT will connect on its own.")
    if isinstance(error, FileNotFoundError) or "filenotfounderror" in low or "cannot find the file" in low or "no such file" in low:
        return (f"Cannot open {port}: that port does not exist. Check the Arduino is plugged in with its USB "
                "cable and that the COM number matches Device Manager.")
    return f"Cannot open {port}: {text}"


def _default_opener(port, baud):
    try:
        import serial  # pyserial, optional (requirements-hardware.txt)
    except ImportError:
        raise ImportError(
            "pyserial is not installed. Run: python -m pip install -r requirements-hardware.txt"
        ) from None
    return serial.Serial(port, baud, timeout=1)


def list_serial_ports():
    """Serial ports Windows can see, [{device, description}], or None if pyserial is missing."""
    try:
        from serial.tools import list_ports
    except ImportError:
        return None
    ports = [{"device": p.device, "description": p.description or p.device} for p in list_ports.comports()]
    return sorted(ports, key=lambda p: (len(p["device"]), p["device"]))


def display_state(snap):
    """How the connection is described on screen. One place, so every page says the same thing."""
    reading, mode = snap["reading"], snap["mode"]
    if mode == "off":
        return {"label": "Switched off", "kind": "off", "port_text": "not configured", "warmup_text": "-"}
    warmup = "-"
    if reading:
        warmup = "Possible wiring fault" if reading["fault"] else ("Warming up" if reading["warming_up"] else "Ready")
    if mode == "simulated":
        return {"label": "SIMULATED", "kind": "sim", "port_text": "no port (simulated readings)", "warmup_text": warmup}
    port_text = f"{snap['port'] or 'no port set'} @ {snap['baud']} baud"
    status = snap["status"]
    if status == "error":
        label, kind = "Error", "bad"
    elif status == "disconnected":
        label, kind = "Disconnected", "bad"
    elif status != "connected":
        label, kind = "Starting", "warm"
    elif reading is None:
        label, kind = "Connected, waiting for data", "warm"
    elif snap["stale"]:
        label, kind = "Connected, no recent data", "bad"
    elif reading["fault"]:
        label, kind = "Possible wiring fault", "bad"
    elif reading["warming_up"]:
        label, kind = "Connected (warming up)", "warm"
    else:
        label, kind = "Connected", "ok"
    return {"label": label, "kind": kind, "port_text": port_text, "warmup_text": warmup}


class SensorBridge:
    """Reads sensor values in a background thread so Flask requests never wait on the serial port."""

    def __init__(self, mode="off", port=None, baud=DEFAULT_BAUD, max_age=10.0, opener=None, clock=time.time,
                 reconnect_delay=3.0, sim_interval=1.0, history=300, seed=None):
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

    def configure(self, port=None, baud=None):
        """Change the COM port or baud rate. Restarts the reader if it was running."""
        if self.mode != "serial":
            raise ValueError("The serial port can only be changed in serial mode.")
        was_running = self.running
        self.stop()
        with self._lock:
            if port:
                self.port = port
            if baud:
                self.baud = baud
            self._readings.clear()  # readings from the old port must not look like new ones
            self.received = self.invalid = 0
            self.last_invalid = None
            self.status, self.message = "starting", "Starting..."
        if was_running:
            self.start()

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
                "raw": parsed["raw"], "elapsed_ms": parsed["elapsed_ms"], "status": parsed["status"],
                "warming_up": parsed["status"] == "warming_up", "fault": parsed["status"] == "fault",
                "source": source, "received_at": _iso(now), "ts": now,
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

    @staticmethod
    def _view(reading, now):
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

    def recent(self, limit=60):
        """The newest `limit` readings, oldest first (for charts)."""
        with self._lock:
            now = self._clock()
            return [self._view(r, now) for r in list(self._readings)[-limit:]]

    def snapshot(self):
        with self._lock:
            now = self._clock()
            latest = self._readings[-1] if self._readings else None
            view = self._view(latest, now)
            fresh = bool(view and view["age_s"] <= self.max_age)
            stale = bool(view and not fresh)
            warning = None
            if stale:
                warning = f"No new reading for {int(view['age_s'])} s. The value shown is old."
            elif view and view["fault"]:
                warning = ("The sensor reports a possible wiring fault: the reading is stuck at the limit of its "
                           "range. Check the MQ-135 wiring.")
            result = {
                "mode": self.mode, "status": self.status, "message": self.message, "connected": self.status == "connected",
                "port": self.port, "baud": self.baud, "simulated": self.mode == "simulated",
                "reading": view, "fresh": fresh, "stale": stale, "warning": warning,
                "last_received_at": view["received_at"] if view else None,
                "max_age_s": self.max_age, "received": self.received, "invalid": self.invalid,
                "last_invalid": self.last_invalid,
            }
        result["display"] = display_state(result)
        return result

    # ----- background loops -----

    def _serial_loop(self):
        if not self.port:
            self._set("error", "No COM port is set. Set NERDANT_SERIAL_PORT, for example COM5.")
            return
        while not self._stop.is_set():
            port_name, baud = self.port, self.baud
            try:
                port = self._opener(port_name, baud)
            except ImportError as error:  # pyserial missing: retrying cannot help
                self._set("error", str(error))
                return
            except Exception as error:  # unplugged, wrong port, in use by another program...
                self._set("disconnected", explain_open_error(error, port_name))
                if self._stop.wait(self.reconnect_delay):
                    break
                continue
            self._set("connected", f"Connected to {port_name} at {baud} baud.")
            try:
                while not self._stop.is_set():
                    line = port.readline()
                    if line:
                        self.handle_line(line.decode("utf-8", "replace"))
            except Exception as error:  # the cable was unplugged, or the Arduino reset the port
                self._set("disconnected", f"Lost the connection to {port_name}: {error}. Is the Arduino still plugged in?")
            finally:
                try:
                    port.close()
                except Exception:
                    log.debug("closing %s failed", port_name, exc_info=True)
            if self._stop.wait(self.reconnect_delay):
                break

    def _simulated_loop(self):
        rng = random.Random(self._seed)
        value, started = 380, time.monotonic()
        self._set("connected", "SIMULATED readings. No hardware is connected.")
        while not self._stop.is_set():
            value = min(900, max(150, value + rng.randint(-12, 12)))
            self._add({"device": "SIMULATED", "sensor": "MQ135", "raw": value,
                       "elapsed_ms": int((time.monotonic() - started) * 1000), "status": "ok"}, "simulated")
            if self._stop.wait(self.sim_interval):
                break


def sensor_from_env(env):
    """Build the bridge from NERDANT_SENSOR_* / NERDANT_SERIAL_* variables."""
    mode = env.get("NERDANT_SENSOR_MODE", "off").strip().lower()
    if mode not in MODES:
        raise ValueError(f"NERDANT_SENSOR_MODE must be one of {', '.join(MODES)} (got {mode!r}).")
    try:
        baud = int(env.get("NERDANT_SERIAL_BAUD", str(DEFAULT_BAUD)))
        max_age = float(env.get("NERDANT_SENSOR_MAX_AGE", "10"))
    except ValueError:
        raise ValueError("NERDANT_SERIAL_BAUD must be a whole number and NERDANT_SENSOR_MAX_AGE a number.") from None
    if baud <= 0 or max_age <= 0:
        raise ValueError("NERDANT_SERIAL_BAUD and NERDANT_SENSOR_MAX_AGE must be above zero.")
    return SensorBridge(mode=mode, port=env.get("NERDANT_SERIAL_PORT") or None, baud=baud, max_age=max_age)
