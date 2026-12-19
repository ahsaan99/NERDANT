# NERDANT

**Native Ecosystem Restoration and Desert Atmosphere Network Technology**

A low-cost environmental monitoring and desert conservation prototype for Liwa, Al Dhafra, Abu Dhabi, delivered as a mobile-first web app (Python, Flask, HTML, CSS, JavaScript, SQLite).

NERDANT is the name of the application. The project folder and repository are called **`tatweer_first`**.

## Status

| Stage | What | State |
|---|---|---|
| 1 | Application foundation: Flask app, SQLite database, mobile layout, navigation, Ranger Mode | Done |
| 2 | Clean Camp: photo scans, litter detection or manual marking, before/after comparison, certificate, cleaner requests | Done |
| 3 | **Environmental dashboard, survey and map, all on the laptop**: Arduino MQ-135 over a USB cable, browser location and microphone, manual or online weather, interactive map, charts and history | **Built, awaiting review** |
| 4 | Automotive demonstration, final integration, HTTPS and PWA | Not started |

**Hardware status: the Arduino USB path has not been tested on physical hardware.** It was tested with the firmware running on a PC and with a simulated USB serial port (see [Testing](#testing)). Nothing in the app depends on hardware: simulated mode and manual entry work without it.

The Eco Impact page is still an honest "Not built yet" placeholder.

## Windows 10 + Visual Studio Code: setup

### 1. Install the tools (once)

1. **Python 3.10 or newer** from <https://www.python.org/downloads/>. On the first installer screen tick **"Add python.exe to PATH"**.
2. **Visual Studio Code** from <https://code.visualstudio.com/>.
3. In VS Code, open the Extensions view (`Ctrl+Shift+X`) and install **Python** (by Microsoft).

### 2. Open the project

1. In VS Code choose **File > Open Folder...** and select the `tatweer_first` folder (the one containing `main.py`).
2. If asked *"Do you trust the authors?"*, choose **Yes, I trust the authors**.
3. Open a terminal with **Terminal > New Terminal** (or `` Ctrl+` ``). It opens in the project folder and should be **PowerShell**.

### 3. Create the virtual environment and install packages (once)

In the VS Code terminal:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

When the environment is active, the prompt starts with `(.venv)`.

If PowerShell says *"running scripts is disabled on this system"*, run this once, then repeat the `Activate.ps1` line:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

(To fix it for your user permanently: `Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned`.)

If VS Code shows a popup *"We noticed a new environment"*, choose **Yes**. Otherwise press `Ctrl+Shift+P`, run **Python: Select Interpreter**, and pick the one inside `.venv`. This project already points VS Code at `.venv` in `.vscode\settings.json`.

### 4. Run the app

```powershell
python main.py
```

Or press **F5** and choose **NERDANT: run app**. Open <http://127.0.0.1:5000> in your browser. Stop the server with `Ctrl+C` in the terminal.

**Next time:** open the folder in VS Code, open a new terminal (the environment activates itself), and run `python main.py`.

### 5. Run the tests

```powershell
python -m pytest
```

Or use the **Testing** panel (beaker icon) in VS Code. All tests pass. The few tests that exercise the AI model code are **skipped** unless you have installed `requirements-model.txt`.

### 6. Open it on your phone (same Wi-Fi)

By default only your own computer can reach the app. To allow your phone, either press **F5** and choose **NERDANT: run app (reachable from phone)**, or:

```powershell
$env:NERDANT_HOST="0.0.0.0"
python main.py
```

1. Run `ipconfig` and note your **IPv4 Address** (for example `192.168.1.25`).
2. When Windows Defender Firewall asks, allow Python on **Private networks**.
3. On the phone, on the same Wi-Fi, open `http://192.168.1.25:5000` (use your own address).

Use this only on a network you trust. The `$env:` setting lasts until you close that terminal.

## Using Clean Camp

Open **Clean Camp** and either pick an existing campsite or register a new one (name, and optionally its location).

1. **Initial scan.** Tap **Take photo** (opens the phone camera) or **Choose photos**. Walk around and photograph the campsite from several angles, up to 12 photos. Photograph the camp, not people.
2. **Review.** Detected litter is outlined in each photo. If AI detection is off, tap a photo where you see litter to mark it (choose the type first). Use **Not litter** to reject a wrong or duplicate item. Rejected items are kept on record but not counted.
3. **Clean up**, then **Start final scan** and photograph the same spots again.
4. **Result.** The app compares the two scans: `cleanup % = (found before - found after) / found before x 100`. If it reaches the pass mark (90% by default) you can get a **Clean Camp certificate**. Otherwise you can **clean up and scan again**, or **request a cleaner**. You can refresh the request status on the same page.
5. **Rangers** open **Ranger Mode** to see campsite reports, review the photos, and accept, complete or cancel cleaner requests.

These are estimates from photos. Detection can miss or invent items, and angle and lighting change what is seen, so the review step matters. A passed session is locked so its evidence cannot be changed afterwards.

### AI detection model (optional)

The app works **without** a model: you mark litter by hand. To turn on automatic detection you must supply a model, because a generic object detector will miss most litter. You need:

- a **YOLOv8-style ONNX model trained on litter** (for example, trained on a litter dataset such as TACO, then exported with `yolo export model=best.pt format=onnx imgsz=640`)
- a labels file with one class name per line, in the model's class order

Put them at `models\litter.onnx` and `models\litter.labels.txt`, then:

```powershell
python -m pip install -r requirements-model.txt
python main.py
```

The Clean Camp page shows **"AI detection is on"** when the model loaded. If it says it is off, the page also gives the reason (file not found, missing packages, no labels file). To use other file locations, set `NERDANT_MODEL` and `NERDANT_MODEL_LABELS`. Detection runs on the laptop, not the phone.

The detection plumbing is tested, but no litter-trained model was available during development, so **detection accuracy on real litter has not been measured**. Judge it on your own photos and keep the manual review step.

### Camera and GPS on a phone

- **Taking photos works over plain `http://`**, because the button opens the phone's own camera app.
- **The "Use my location" button needs HTTPS.** Without it you can type the coordinates or leave them blank.

To try HTTPS on your own network with a temporary self-signed certificate:

```powershell
python -m pip install -r requirements-https.txt
$env:NERDANT_HOST="0.0.0.0"
$env:NERDANT_SSL_ADHOC="1"
python main.py
```

Then open `https://192.168.1.25:5000` (your IPv4 address) on the phone. The browser warns that the certificate is not trusted; choose **Advanced** and continue. If you already have a certificate and key (for example from the `mkcert` tool), set `NERDANT_SSL_CERT` and `NERDANT_SSL_KEY` instead.

## Stage 3 demonstration on Windows 10 (laptop only)

Everything runs on one laptop: **Arduino Mega 2560 -> USB cable -> laptop -> NERDANT in the laptop's browser.** There is no phone, Bluetooth or wireless module in this setup.

### Run it (exact steps)

1. Install the Python packages (VS Code terminal, `.venv` active):
   ```powershell
   python -m pip install -r requirements.txt
   python -m pip install -r requirements-hardware.txt
   ```
2. Wire the MQ-135 to the Mega as in [`docs\WIRING.md`](docs/WIRING.md) (VCC to 5V, GND to GND, AO to A0), upload `firmware\nerdant_mega_mq135\nerdant_mega_mq135.ino` with the Arduino IDE, and plug the Mega into the laptop with its USB cable. Close the Arduino Serial Monitor.
3. Find the COM port in **Device Manager > Ports (COM & LPT)** (for example `COM5`). Do not assume it is COM5.
4. Start NERDANT:
   ```powershell
   $env:NERDANT_SENSOR_MODE="serial"
   $env:NERDANT_SERIAL_PORT="COM5"
   python main.py
   ```
   (or press **F5** in VS Code and choose **NERDANT: Arduino USB sensor on COM5**)
5. Open <http://127.0.0.1:5000/map> and confirm the **Arduino USB connection** panel says **Connected** with a changing reading.

No hardware? Use `$env:NERDANT_SENSOR_MODE="simulated"` (readings are clearly labelled SIMULATED), or leave the sensor off and use manual entry. Full guide, COM-port troubleshooting and a demo script: [`docs\WINDOWS_SETUP.md`](docs/WINDOWS_SETUP.md).

### The dashboard (`Map` tab)

- **Arduino USB connection**: Connected or Disconnected, the COM port and baud rate, the latest MQ-135 raw reading with its source label, the warm-up status, the time the last reading arrived, and a warning when readings go stale or the sensor reports a possible wiring fault. A **Change serial port** box lists the detected ports.
- **Live chart** of the last 5 minutes of raw readings.
- **Map** (OpenStreetMap, opens on Liwa): every survey is a circle coloured by the chosen **layer** (MQ-135 relative gas response, relative noise, temperature, humidity, pressure), each with a legend. Grey circles have no value for that layer. Click a circle for the details. Filter by time and by real or simulated sensor data. A **heat estimate** can be switched on once at least 5 surveys have a value; it is labelled as an estimate and the real circles stay on top.
- **Survey history chart** and **survey history table**, following the same layer and filters, with a source label on every value.

### The survey (`New survey`)

1. **Location**: *Use this computer's location* (browser geolocation, with permission; shows the accuracy) or type the coordinates. *Estimate from internet connection* gives an approximate, non-GPS position. Many laptops have no GPS, so the browser may only be able to estimate from Wi-Fi, or fail. Manual coordinates always work.
2. **Gas sensor**: the live reading; tick the box to save it with the survey.
3. **Noise**: *Measure for 5 seconds* uses the laptop microphone, with permission. The level is calculated in the browser as a **relative index from 0 to 100**. No audio is recorded or uploaded. It is not decibels.
4. **Weather**: type temperature, humidity, optional pressure and conditions, or press *Get online weather for these coordinates* (Open-Meteo). Missing values stay missing.

### Source labels

Every value shows where it came from, and the labels cannot be forged by editing the form:

| Label | Meaning |
|---|---|
| **Arduino USB Sensor** | A real reading received over the USB cable |
| **Simulated Data** | From the built-in simulator, never a real measurement |
| **Laptop Geolocation** | From the browser's location service (accuracy shown) |
| **Approximate IP Location** | From the internet connection: approximate, not GPS |
| **Laptop Microphone** | Relative noise index from the microphone |
| **Manual Entry** | Typed in by a person (coordinates or weather) |
| **Online Weather** | Fetched from the online weather service and saved unedited. Edit any value and it becomes Manual Entry |

### What the numbers are, and are not

- The **MQ-135 value is a relative response (0 to 1023) of an uncalibrated sensor.** It is not a gas concentration, not CO2 in ppm, not a pollution percentage and not an air-quality index, and nothing in the app says otherwise.
- Online weather is **model data for the location, not measured on site.** An IP location can be kilometres off.

### Optional online services

Two buttons use the internet, and only when pressed: online weather (sends the coordinates to Open-Meteo) and the IP location estimate (sends this computer's public IP address to ipwho.is). The map background also loads from OpenStreetMap. Set `NERDANT_ONLINE_SERVICES=off` to switch the two buttons off for an offline demonstration.

### Locations and the microphone need a secure page

On the laptop, `http://127.0.0.1:5000` counts as secure, so location and microphone work without HTTPS. If you open NERDANT from another device by its network address, the browser disables them (the page says so), and you can type the coordinates.

## Troubleshooting (Windows 10)

| Problem | Fix |
|---|---|
| `python` is not recognized, or opens the Microsoft Store | Reinstall Python with **"Add python.exe to PATH"** ticked, or try `py` instead of `python`. You can also turn off the Store shortcuts in **Settings > Apps > Apps & features > App execution aliases** (python.exe, python3.exe). Then open a new terminal. |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | See the `Set-ExecutionPolicy` command in step 3. Or use **Command Prompt** and run `.venv\Scripts\activate.bat`. |
| `pip` is not recognized | Use `python -m pip install -r requirements.txt` instead. |
| VS Code underlines `import flask` as unresolved | Select the `.venv` interpreter (`Ctrl+Shift+P`, **Python: Select Interpreter**), then **Developer: Reload Window**. |
| `Address already in use` / port 5000 busy | Run `netstat -ano \| findstr :5000`, then `taskkill /PID <number> /F`. Or use another port: `$env:NERDANT_PORT="5001"`. |
| Phone cannot open the page | Check the phone is on the same Wi-Fi, you started with `NERDANT_HOST=0.0.0.0`, the firewall allowed Python on Private networks, and you used the IPv4 address from `ipconfig`. |
| "Take photo" does nothing | Allow camera access for the browser in the phone's settings. Some phones open the gallery instead of the camera; use **Choose photos** then. |
| Page says "AI detection is off" but I added a model | Read the reason printed on that page. Check the file names, that `litter.labels.txt` exists, and that you ran `python -m pip install -r requirements-model.txt`. |
| `ModuleNotFoundError: No module named 'cryptography'` | Run `python -m pip install -r requirements-https.txt`, or don't use `NERDANT_SSL_ADHOC`. |
| Dashboard says Disconnected, or the COM port is in use | Close the Arduino Serial Monitor (only one program can use the port), check the COM number in Device Manager, use **Change serial port** on the dashboard. See the troubleshooting table in `docs\WINDOWS_SETUP.md`, or run `python tools\serial_check.py COM5`. |
| Location or microphone button is greyed out | Open the page as `http://127.0.0.1:5000` on the laptop (not the network address) and allow the permission in the browser and in Windows privacy settings. Or type the coordinates. |
| Want to start from scratch | Stop the server and delete the `instance` folder (database and uploaded photos). It is recreated on the next start. |
| `ModuleNotFoundError: No module named 'flask'` | The environment is not active, or packages are not installed. Activate `.venv` and run step 3 again. |

## What works now

| Page | Address | State |
|---|---|---|
| Home | `/` | Module shortcuts, real counts from the database, data-source legend |
| Clean Camp | `/clean-camp` | Complete workflow |
| Certificate | `/certificate/<code>` | Printable certificate |
| Environmental dashboard and map | `/map` | Arduino USB status, live chart, map, layers, filters, heat estimate, history chart and table |
| New survey | `/map/survey` | Location, Arduino reading, microphone and weather survey form |
| Survey details | `/map/surveys/<id>` | One survey with source labels |
| Eco Impact | `/eco` | Placeholder (Stage 4) |
| Ranger Mode | `/ranger` | Cleaner requests, campsite reports, environmental surveys (`/ranger/surveys`, `/ranger/surveys/<id>`). **No login: demonstration only, not a secure dashboard.** |
| Sensor | `/api/sensor/latest`, `/api/sensor/history`, `/api/sensor/ports` | JSON: latest reading and connection state, recent readings, detected COM ports |
| Survey data | `/api/surveys` | JSON used by the map (`?range=24h\|7d\|30d\|all&sensor=any\|real\|simulated\|none`) |
| Online helpers | `POST /api/weather`, `POST /api/location/ip` | Only when a button is pressed |
| Health check | `/health` | Returns `{"status":"ok"}` |

## Database

SQLite, created automatically on first start at `instance\nerdant.db`, with uploaded photos in `instance\uploads` (both ignored by Git). Eight tables: `campsites`, `scans`, `detections`, `cleaner_requests`, `surveys`, `sensor_readings`, `eco_stats` and `clean_sessions`. A survey is a row in `surveys` (location, GPS accuracy, relative noise index, manual weather values with their source and time, notes, sensor status). Its MQ-135 value is a linked row in `sensor_readings`.

Every measured or entered value says where it came from (`data_source`): `hardware` (Arduino sensor), `phone` (GPS, microphone, camera), `manual` (typed or marked by a person) or `simulated` (demonstration only, not a measurement). The database rejects any other label.

An older database is upgraded automatically on start, keeping its data. The base schema is `nerdant\schema.sql` and every later change is a numbered file in `nerdant\migrations`. New modules can add tables or columns the same way, and `meta` JSON columns hold module-specific fields.

## Settings (environment variables, all optional)

| Variable | Default | Meaning |
|---|---|---|
| `NERDANT_HOST` | `127.0.0.1` | `0.0.0.0` lets a phone on the same Wi-Fi connect |
| `NERDANT_PORT` | `5000` | Port to listen on |
| `NERDANT_DEBUG` | off | `1` turns on Flask debug mode. Never on a shared network |
| `NERDANT_SSL_CERT`, `NERDANT_SSL_KEY` | off | Paths to a certificate and key. Set **both** to serve HTTPS |
| `NERDANT_SSL_ADHOC` | off | `1` serves HTTPS with a temporary self-signed certificate (needs `requirements-https.txt`) |
| `NERDANT_CLEAN_THRESHOLD` | `90` | Clean Camp pass mark, in percent |
| `NERDANT_MODEL` | `models\litter.onnx` | Path to the detection model |
| `NERDANT_MODEL_LABELS` | next to the model | Path to the labels file |
| `NERDANT_MODEL_CONF` | `0.25` | Minimum confidence (0 to 1) for a detection to be kept |
| `NERDANT_SENSOR_MODE` | `off` | `off`, `serial` (real Arduino over USB) or `simulated` |
| `NERDANT_SERIAL_PORT` | none | The Arduino's COM port, for example `COM5` (serial mode) |
| `NERDANT_SERIAL_BAUD` | `115200` | Baud rate. Must match the firmware |
| `NERDANT_SENSOR_MAX_AGE` | `10` | Seconds after which a reading counts as stale (warning shown) and cannot be saved |
| `NERDANT_ONLINE_SERVICES` | `on` | `off` disables the online weather and IP location buttons |
| `NERDANT_IP_LOCATION_URL` | `https://ipwho.is/` | Service used for the approximate IP location |

PowerShell: `$env:NAME="value"`. Command Prompt: `set NAME=value`.

## Project layout

```
tatweer_first/
  main.py                  entry point (python main.py)
  requirements.txt         Flask, pytest
  requirements-hardware.txt  optional: pyserial, for the Arduino
  requirements-model.txt   optional: AI model packages
  requirements-https.txt   optional: temporary HTTPS
  pytest.ini               test configuration
  .vscode/                 VS Code interpreter, test and run profiles
  docs/                    WIRING.md, WINDOWS_SETUP.md
  firmware/nerdant_mega_mq135/   Arduino Mega sketch (.ino), USB serial only
  tools/serial_check.py    check the Arduino's USB link without the app
  models/                  put litter.onnx and litter.labels.txt here (optional)
  nerdant/
    __init__.py            create_app()
    db.py                  SQLite connection, setup and upgrades
    schema.sql             base tables (version 1)
    migrations/            numbered upgrades (2 Clean Camp, 3 survey, 4 laptop labels)
    routes.py              Home, Eco, Ranger, /health
    clean_camp.py          Clean Camp workflow and Ranger review pages
    survey.py              survey validation, storage, map data and layers
    survey_routes.py       survey, dashboard and sensor pages and APIs
    sensor.py              USB serial parser, serial bridge, simulator
    online.py              optional online weather and IP location
    cleanup.py, detector.py  Clean Camp rules and the ONNX adapter
    templates/             page templates
    static/                CSS, JavaScript (charts, dashboard, map, survey), vendored Leaflet
  tests/                   pytest tests (tests/firmware = Arduino stub)
  instance/                created at runtime: database and photos (not in Git)
```

## Testing

```powershell
python -m pytest
```

All **486** tests pass on a full install. On a plain install (only `requirements.txt`) the few tests that need the optional AI-model packages are skipped, and the firmware tests are skipped if there is no C++ compiler (`g++`). Tests are in groups, and the difference matters:

| Kind | What it covers | Status |
|---|---|---|
| **Automated tests** (in this repo, `pytest`) | USB serial message parsing (valid, invalid, incomplete), disconnection, reconnection, stale readings, configurable COM port and baud rate, COM-port error messages, sensor status text, survey saving, location and weather validation, online-service handling (against mocked responses), truthful source labels, map data and filters, Ranger integration, database upgrades from every earlier stage, Stage 1 and 2 regression tests | Passing |
| **Simulated hardware tests** | The real Arduino sketch compiled and run on a PC against a stub Arduino library (USB serial only), its output parsed by the app's parser, including the wiring-fault case (in `pytest`, needs `g++`). Also, as one-off checks outside the repo: the app reading that firmware output through a real `pyserial` port on a pseudo-terminal, including a fault, unplugging and switching COM port | Passing |
| **Real-browser checks** (one-off, not in the repo) | Headless Chromium: location granted, denied, unavailable and missing; microphone unavailable and a known 440 Hz tone; IP location and online weather (mocked service) and with no internet; the dashboard, charts, map, filters and history table; 15 pages at phone, tablet and desktop widths | Passing |
| **Physical hardware tests** | A real Mega and MQ-135, a real USB cable and Windows COM port, a real laptop location service and microphone | **Not done.** Use the checklist at the end of `docs\WINDOWS_SETUP.md` |

The online weather and IP location services were **not contacted for real** during development (the build environment has no internet); they were tested against mocked responses and against the no-internet failure path. The response formats come from the services' public documentation and may need adjusting.

## Known limitations

- **Hardware untested.** Wiring, the Windows COM port and the USB behaviour are documented but unverified on real hardware.
- **Opening the COM port restarts the Arduino**, so the warm-up label starts again each time NERDANT connects.
- **MQ-135 readings are relative and uncalibrated.** They are not concentrations or an air-quality index, and drift with warm-up time, temperature and humidity.
- **Noise is a relative index** from one computer's microphone, not calibrated decibels.
- **Laptop location is often imprecise or unavailable** (no GPS; Wi-Fi based; permissions). The IP estimate can be kilometres off. Manual coordinates always work.
- **Online weather is model data**, not an on-site measurement. Online services need internet and can change or fail.
- **Manual values are only as good as their source.** The app labels them and checks only sane ranges.
- **Map tiles need internet** (OpenStreetMap). Without it the circles still show on a blank background. Leaflet itself is bundled.
- **Heat estimate** blurs between survey points. It is an estimate for orientation, not a measurement of unsurveyed areas.
- **No login, no CSRF protection.** Anyone who can reach the app can read and add surveys and change cleaner requests. Keep it on the laptop (the default) or a trusted network and never expose it to the internet. Only the laptop itself can change the serial port.
- **Map accessibility:** circles are not keyboard-navigable. The history table and the Ranger list show the same data as text.
- **Single sensor.** Only the MQ-135 is supported. Clean Camp still uses a camera or file chooser for photos.

## macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```
