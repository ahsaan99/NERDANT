# NERDANT

**Native Ecosystem Restoration and Desert Atmosphere Network Technology**

A low-cost environmental monitoring and desert conservation prototype for Liwa, Al Dhafra, Abu Dhabi, delivered as a mobile-first web app (Python, Flask, HTML, CSS, JavaScript, SQLite).

NERDANT is the name of the application. The project folder and repository are called **`tatweer_first`**.

## Status

| Stage | What | State |
|---|---|---|
| 1 | Application foundation: Flask app, SQLite database, mobile layout, navigation, Ranger Mode view | Done |
| 2 | **Clean Camp**: photo scans, litter detection or manual marking, before/after comparison, certificate, cleaner requests, Ranger review | **Built, awaiting review** |
| 3 | Environmental Map (Arduino, GPS, noise, manual data entry, heat map) | Not started |
| 4 | Automotive demonstration, final integration, HTTPS and PWA | Not started |

The Map and Eco Impact pages are honest "Not built yet" placeholders. No Arduino code exists yet.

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
| Want to start from scratch | Stop the server and delete the `instance` folder (database and uploaded photos). It is recreated on the next start. |
| `ModuleNotFoundError: No module named 'flask'` | The environment is not active, or packages are not installed. Activate `.venv` and run step 3 again. |

## What works now

| Page | Address | State |
|---|---|---|
| Home | `/` | Module shortcuts, real counts from the database, data-source legend |
| Clean Camp | `/clean-camp` | Complete workflow described above |
| Certificate | `/certificate/<code>` | Printable certificate (use the browser's print) |
| Environmental Map | `/map` | Placeholder (Stage 3) |
| Eco Impact | `/eco` | Placeholder (Stage 4) |
| Ranger Mode | `/ranger` | Pending cleaner requests, campsite reports with photos, survey records. **No login: demonstration only, not a secure dashboard.** Anyone who can open the page can change request statuses. |
| Health check | `/health` | Returns `{"status":"ok"}` |

## Database

SQLite, created automatically on first start at `instance\nerdant.db`, with uploaded photos in `instance\uploads` (both ignored by Git). Eight tables: `campsites`, `scans`, `detections`, `cleaner_requests`, `surveys`, `sensor_readings`, `eco_stats` and `clean_sessions`.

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

PowerShell: `$env:NAME="value"`. Command Prompt: `set NAME=value`.

## Project layout

```
tatweer_first/
  main.py                  entry point (python main.py)
  requirements.txt         Flask, pytest
  requirements-model.txt   optional: AI model packages
  requirements-https.txt   optional: temporary HTTPS
  pytest.ini               test configuration
  .vscode/                 VS Code interpreter, test and run settings
  models/                  put litter.onnx and litter.labels.txt here (optional)
  nerdant/
    __init__.py            create_app()
    db.py                  SQLite connection, setup and upgrades
    schema.sql             base tables (version 1)
    migrations/            numbered upgrades (version 2 = Clean Camp)
    routes.py              Home, Map, Eco, Ranger, /health
    clean_camp.py          Clean Camp workflow and Ranger review pages
    cleanup.py             cleanup percentage and categories
    detector.py            manual marking and the ONNX model adapter
    templates/             page templates
    static/                CSS and JavaScript
  tests/                   pytest tests
  instance/                created at runtime: database and photos (not in Git)
```

## macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```
