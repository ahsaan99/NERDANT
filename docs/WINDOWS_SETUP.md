# Windows 10 setup: sensor, Bluetooth, phone, HTTPS

This guide covers the hardware side of Stage 3. For installing Python and VS Code, see the main `README.md`. **No step here has been run on real hardware or on Windows 10 by the author**; the exact menu wording may differ slightly on your PC.

You can use the whole app **without any hardware** (section 11), so start there if you want to see it working first.

## 1. Python packages

In the VS Code terminal, with `.venv` active:

```powershell
python -m pip install -r requirements.txt
python -m pip install -r requirements-hardware.txt
```

`requirements-hardware.txt` installs `pyserial`, which reads the Bluetooth COM port. It is only needed for real sensor readings.

## 2. Install the Arduino IDE

1. Download the **Arduino IDE 2.x** for Windows from <https://www.arduino.cc/en/software> and install it.
2. Plug in the Mega with its USB cable. Windows normally installs the driver itself. Some Mega clones use a CH340 chip and need the CH340 driver.

## 3. Select the Arduino Mega 2560

1. In the Arduino IDE open **Tools > Board > Arduino AVR Boards > Arduino Mega or Mega 2560**.
2. Open **Tools > Processor** and choose **ATmega2560 (Mega 2560)**.
3. Open **Tools > Port** and choose the COM port that appears when the Mega is plugged in (for example `COM3`). This is the **USB** port, not the Bluetooth one.

## 4. Upload the firmware

1. Wire the circuit as in `docs\WIRING.md` (the HC-05 can stay connected during upload; it uses `Serial1`).
2. In the Arduino IDE choose **File > Open** and open `firmware\nerdant_mega_mq135\nerdant_mega_mq135.ino`.
3. Click **Verify** (tick), then **Upload** (arrow).
4. Open **Tools > Serial Monitor** and set **115200 baud**. Every 2 seconds you should see a line like:

```
{"device":"NERDANT_MEGA","sensor":"MQ135","raw":350,"seq":12,"status":"warming_up"}
```

`status` is `warming_up` for the first 2 minutes and `ok` afterwards. If `raw` sits at 0 or 1023, check the MQ-135 wiring.

## 5. Pair the HC-05 with Windows

1. Power the Mega. The HC-05's LED should blink (usually quickly while it is waiting for a connection).
2. Open **Settings > Devices > Bluetooth & other devices**, turn Bluetooth on, and choose **Add Bluetooth or other device > Bluetooth**.
3. Pick **HC-05** and enter the PIN **1234** (some modules use **0000**).
4. An HC-05 can only be connected to one device at a time, so make sure your phone is not paired to it.

## 6. Find the Bluetooth COM port

Any one of these works:

- **Settings > Devices > Bluetooth & other devices**, then under *Related settings* choose **More Bluetooth options**, open the **COM Ports** tab, and note the port whose direction is **Outgoing** for HC-05 (for example `COM5`). Ignore the *Incoming* one.
- **Device Manager** (right-click Start) > **Ports (COM & LPT)** > *Standard Serial over Bluetooth link (COMx)*.
- In the terminal: `python -m serial.tools.list_ports -v`

If the COM port number changes later, repeat this step.

## 7. Check the link before starting NERDANT

```powershell
python tools\serial_check.py COM5
```

Use your own port. It listens for 20 seconds and prints each reading NERDANT would accept, and counts rejected lines. Opening the port the first time can take a few seconds. You should see lines like `NERDANT_MEGA MQ135 raw=350 seq=12 status=warming_up`.

If it fails, see the troubleshooting table below.

## 8. Configure the COM port in NERDANT and start the app

```powershell
$env:NERDANT_SENSOR_MODE="serial"
$env:NERDANT_SERIAL_PORT="COM5"
python main.py
```

Or in VS Code press **F5** and choose **NERDANT: HC-05 sensor on COM5 (phone access)**; edit the port in `.vscode\launch.json` first if yours differs.

To keep the setting for new terminals: `setx NERDANT_SENSOR_MODE serial` and `setx NERDANT_SERIAL_PORT COM5`, then open a new terminal.

If you changed the HC-05's data baud rate, also set `NERDANT_SERIAL_BAUD`. The default is 9600, which is the HC-05's factory data rate.

Open `http://127.0.0.1:5000/map/survey`. The *Gas sensor* panel should say **Connected** with a number that changes. NERDANT keeps trying to reconnect if the Bluetooth link drops.

## 9. Use the app from your phone (same Wi-Fi)

The laptop does both jobs: Bluetooth to the Arduino, and Wi-Fi to the phone.

1. Start with `NERDANT_HOST` set so the server accepts other devices:
   ```powershell
   $env:NERDANT_HOST="0.0.0.0"
   ```
   (The two VS Code "phone access" profiles already do this.)
2. Run `ipconfig` and note the **IPv4 Address**, for example `192.168.1.25`.
3. When Windows Defender Firewall asks, allow Python on **Private networks**.
4. On the phone, on the same Wi-Fi, open `http://192.168.1.25:5000/map`.

Only do this on a network you trust. NERDANT has no login. **Do not expose it to the internet.**

## 10. HTTPS for GPS and microphone

Phone browsers only allow GPS and microphone on a **secure page**: HTTPS, or `localhost`. Plain `http://192.168.1.25:5000` is not secure, so the survey page will say so, disable those two buttons, and still let you type coordinates and weather values.

Choose one:

**A. Temporary self-signed certificate (simplest).**
```powershell
python -m pip install -r requirements-https.txt
$env:NERDANT_HOST="0.0.0.0"
$env:NERDANT_SSL_ADHOC="1"
python main.py
```
Open `https://192.168.1.25:5000/map/survey` on the phone. The browser warns the certificate is not trusted; choose **Advanced** and continue. Whether GPS and microphone then work depends on the phone's browser, so please test it.

**B. Chrome on Android, development only.** Open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`, add `http://192.168.1.25:5000`, set it to **Enabled** and relaunch Chrome. Never leave this on for general browsing.

**C. A trusted local certificate** made with the `mkcert` tool (the phone must trust its root certificate). Then use `NERDANT_SSL_CERT` and `NERDANT_SSL_KEY`.

**D. No HTTPS at all:** type the coordinates and weather values. Everything else still works.

## 11. Simulated mode (no hardware)

```powershell
$env:NERDANT_SENSOR_MODE="simulated"
python main.py
```

Or press **F5** and choose **NERDANT: simulated sensor (phone access)**. The simulator produces made-up gas readings. They are labelled **SIMULATED** on screen, stored as `simulated`, shown with a purple label, and can be filtered out on the map ("Real sensor readings only"). They can never be mistaken for real readings.

## Troubleshooting

| Problem | Try |
|---|---|
| `serial_check` says *Cannot open COM5* | Wrong port number (repeat step 6), HC-05 not paired, HC-05 out of range or unpowered, or another program already has the port open (close any serial monitor or other copy of NERDANT). |
| The first connection takes many seconds, or times out | Normal for Bluetooth on Windows. NERDANT keeps retrying every few seconds. |
| Connected, but "No recent reading" | The Arduino is not sending. Open the Arduino Serial Monitor (115200) and check lines appear. Check HC-05 TXD goes to RX1 (pin 19). Check the baud rate (9600). |
| Lines arrive but all are *rejected* | The baud rate does not match, or the wiring is crossed. `serial_check` shows what was rejected. |
| HC-05 pairs, but no COM port appears | Open **More Bluetooth options > COM Ports** and look for an Outgoing port. Remove the device and pair it again. |
| `pyserial is not installed` | `python -m pip install -r requirements-hardware.txt` |
| Gas value stuck at 0 or 1023 | MQ-135 wiring (AO to A0, VCC 5 V, GND), or the sensor is not powered. |
| Gas value drifts a lot | The sensor is still warming up, or the supply is weak. Wait, and use a good supply. |
| Phone cannot open the page | Same Wi-Fi? `NERDANT_HOST=0.0.0.0`? Firewall allowed Python on Private networks? Correct IPv4 address? |
| GPS or microphone button is disabled | The page is not secure. See section 10, or type the values. |

## Physical hardware test checklist (not yet done)

Tick these off on real hardware. Until then, treat the hardware path as **untested**.

- [ ] Wiring checked against `docs\WIRING.md` before applying power
- [ ] Firmware uploads; Serial Monitor shows a JSON line every 2 s
- [ ] `raw` responds when you breathe near the sensor, then settles again
- [ ] `status` changes from `warming_up` to `ok` after about 2 minutes
- [ ] HC-05 pairs and a COM port is found
- [ ] `tools\serial_check.py` shows readings
- [ ] The survey page shows **Connected** with a changing value
- [ ] Moving the HC-05 far away or unplugging it shows **Not connected**, and it reconnects when restored
- [ ] A survey saved with the reading appears on the map with a "Sensor" label
- [ ] GPS and microphone work from your phone (with your chosen HTTPS option)
