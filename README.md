# NERDANT

**Native Ecosystem Restoration and Desert Atmosphere Network Technology**

A low-cost environmental monitoring and desert conservation prototype for Liwa, Al Dhafra, Abu Dhabi, delivered as a mobile-first web app (Python, Flask, HTML, CSS, JavaScript, SQLite).

NERDANT is the name of the application. The project folder and repository are called **`tatweer_first`**.

## Status

| Stage | What | State |
|---|---|---|
| 1 | Application foundation: Flask app, SQLite database, mobile layout, navigation, Ranger Mode view | **Built, awaiting review** |
| 2 | Clean Camp (camera, litter detection, cleanup comparison, cleaner requests) | Not started |
| 3 | Environmental Map (Arduino, GPS, noise, manual data entry, heat map) | Not started |
| 4 | Automotive demonstration, final integration, HTTPS and PWA | Not started |

The Clean Camp, Environmental Map and Eco Impact pages exist as honest "Not built yet" placeholders. No Arduino, camera or GPS code exists yet.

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

Or press **F5** and choose **NERDANT: run app**.

Open <http://127.0.0.1:5000> in your browser. Stop the server with `Ctrl+C` in the terminal (or the red square in the debug bar).

**Next time:** open the folder in VS Code, open a new terminal (the environment activates itself), and run `python main.py`.

### 5. Run the tests

```powershell
python -m pytest
```

Or use the **Testing** panel (beaker icon) in VS Code. Expected: all tests pass (`86 passed`).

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

Phone browsers allow camera and GPS only on HTTPS pages. Plain `http://` is fine for everything built so far. HTTPS will be set up before the Stage 2 camera and GPS testing (the settings below are already in place).

## Troubleshooting (Windows 10)

| Problem | Fix |
|---|---|
| `python` is not recognized, or opens the Microsoft Store | Reinstall Python with **"Add python.exe to PATH"** ticked, or try `py` instead of `python`. You can also turn off the Store shortcuts in **Settings > Apps > Apps & features > App execution aliases** (python.exe, python3.exe). Then open a new terminal. |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | See the `Set-ExecutionPolicy` command in step 3. Or use **Command Prompt** and run `.venv\Scripts\activate.bat`. |
| `pip` is not recognized | Use `python -m pip install -r requirements.txt` instead. |
| VS Code underlines `import flask` as unresolved | Select the `.venv` interpreter (`Ctrl+Shift+P`, **Python: Select Interpreter**), then **Developer: Reload Window**. |
| `Address already in use` / port 5000 busy | Run `netstat -ano \| findstr :5000`, then `taskkill /PID <number> /F`. Or use another port: `$env:NERDANT_PORT="5001"`. |
| Phone cannot open the page | Check the phone is on the same Wi-Fi, you started with `NERDANT_HOST=0.0.0.0`, the firewall allowed Python on Private networks, and you used the IPv4 address from `ipconfig`. |
| Want to start with an empty database | Stop the server, delete `instance\nerdant.db`, start again. A new one is created. |
| `ModuleNotFoundError: No module named 'flask'` | The environment is not active, or packages are not installed. Activate `.venv` and run step 3 again. |

## What works now

| Page | Address | State |
|---|---|---|
| Home | `/` | Module shortcuts, real counts from the database, data-source legend |
| Clean Camp | `/clean-camp` | Placeholder (Stage 2) |
| Environmental Map | `/map` | Placeholder (Stage 3) |
| Eco Impact | `/eco` | Placeholder (Stage 4) |
| Ranger Mode | `/ranger` | Lists pending cleaner requests and recent surveys from the database. **No login: demonstration only, not a secure dashboard.** |
| Health check | `/health` | Returns `{"status":"ok"}` |

## Database

SQLite, created automatically on first start at `instance\nerdant.db` (ignored by Git). Seven tables: `campsites`, `scans`, `detections`, `cleaner_requests`, `surveys`, `sensor_readings`, `eco_stats`.

Every value says where it came from (`data_source`): `hardware` (Arduino sensor), `phone` (GPS, microphone, camera), `manual` (typed in) or `simulated` (demonstration only, not a measurement). The database rejects any other label. Tables can be extended later with `ALTER TABLE` or new tables, and `meta` JSON columns hold module-specific fields. See the comments in `nerdant\schema.sql`.

## Settings (environment variables, all optional)

| Variable | Default | Meaning |
|---|---|---|
| `NERDANT_HOST` | `127.0.0.1` | `0.0.0.0` lets a phone on the same Wi-Fi connect |
| `NERDANT_PORT` | `5000` | Port to listen on |
| `NERDANT_DEBUG` | off | `1` turns on Flask debug mode. Never on a shared network |
| `NERDANT_SSL_CERT`, `NERDANT_SSL_KEY` | off | Paths to a certificate and key. Set **both** to serve HTTPS |

PowerShell: `$env:NAME="value"`. Command Prompt: `set NAME=value`.

## Project layout

```
tatweer_first/
  main.py              entry point (python main.py)
  requirements.txt     Flask, pytest
  pytest.ini           test configuration
  .vscode/             VS Code interpreter, test and run settings
  nerdant/
    __init__.py        create_app()
    db.py              SQLite connection and setup
    schema.sql         the 7 tables
    routes.py          pages and /health
    templates/         page templates
    static/css/app.css mobile-first styles
  tests/               pytest tests
  instance/            created at runtime: nerdant.db (not in Git)
```

## macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```
