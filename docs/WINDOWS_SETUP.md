# Windows 10 setup: Arduino over USB, and the live demonstration

This guide covers the hardware side of Stage 3. For installing Python and VS Code, see the main `README.md`. **No step here has been run on real hardware or on Windows 10 by the author**; the exact menu wording may differ slightly on your PC.

The demonstration runs **entirely on the laptop**: the Arduino is connected by a USB cable, and the browser on the same laptop provides the location, microphone and the dashboard. No phone, Bluetooth or wireless module is needed.

You can run the whole app **without any hardware** (section 9), so start there if you want to see it working first.

## 1. Install the Python packages

In the VS Code terminal, with `.venv` active:

```powershell
python -m pip install -r requirements.txt
python -m pip install -r requirements-hardware.txt
```

`requirements-hardware.txt` installs `pyserial`, which reads the Arduino's COM port. It is only needed for real sensor readings.

## 2. Install the Arduino IDE and upload the firmware (once)

1. Download the **Arduino IDE 2.x** for Windows from <https://www.arduino.cc/en/software> and install it.
2. Wire the MQ-135 as shown in `docs\WIRING.md` and connect the Mega to the laptop with the USB cable. Windows normally installs the driver itself. Some Mega clones use a CH340 chip and need the CH340 driver.
3. In the Arduino IDE open **Tools > Board > Arduino AVR Boards > Arduino Mega or Mega 2560**.
4. Open **Tools > Processor** and choose **ATmega2560 (Mega 2560)**.
5. Open **Tools > Port** and choose the Arduino's COM port (for example `COM5`).
6. Open `firmware\nerdant_mega_mq135\nerdant_mega_mq135.ino` with **File > Open**, then click **Verify** (tick) and **Upload** (arrow).

The firmware stays on the Arduino. You only repeat this if you change it.

**Do not leave the Serial Monitor open.** If you want to look at the raw output, open **Tools > Serial Monitor** at **115200 baud**, look, and then **close it** before starting NERDANT. Only one program can use the COM port at a time.

## 3. Find the Arduino's COM port

Any one of these works:

- Open **Device Manager** (right-click the Start button), expand **Ports (COM & LPT)** and look for **Arduino Mega 2560 (COM5)** (a clone may show as **USB-SERIAL CH340 (COM5)**). Unplug and re-plug the USB cable to see which entry appears and disappears.
- In the terminal: `python -m serial.tools.list_ports -v`
- Later, in NERDANT's dashboard, open **Change serial port** to see the detected ports.

Do not assume it is `COM5`. The number depends on your PC and can change if you use a different USB port.

## 4. Check the link before starting NERDANT

Close the Arduino Serial Monitor, then:

```powershell
python tools\serial_check.py COM5
```

Use your own port. It listens for 20 seconds, prints each reading NERDANT would accept, and counts rejected lines. Opening the port restarts the Arduino, so the first line can take a few seconds. You should see lines like `ARDUINO_MEGA MQ135 raw=245 elapsed_ms=2000 status=warming_up`.

If it fails, see the troubleshooting table below.

## 5. Configure the COM port in NERDANT and start the app

```powershell
$env:NERDANT_SENSOR_MODE="serial"
$env:NERDANT_SERIAL_PORT="COM5"
python main.py
```

The baud rate defaults to 115200, which the firmware uses. Only set `NERDANT_SERIAL_BAUD` if you changed the firmware.

Or in VS Code press **F5** and choose **NERDANT: Arduino USB sensor on COM5**; edit the port in `.vscode\launch.json` first if yours differs.

To keep the settings for new terminals: `setx NERDANT_SENSOR_MODE serial` and `setx NERDANT_SERIAL_PORT COM5`, then open a new terminal.

## 6. Confirm that readings are arriving

Open <http://127.0.0.1:5000/map> in Chrome or Edge on the same laptop. In the **Arduino USB connection** panel you should see:

- **Connected** (green), and the port with its baud rate, for example `COM5 @ 115200 baud`
- the **latest MQ-135 raw reading**, a number that changes, labelled **Arduino USB Sensor**
- **Sensor warm-up**: *Warming up* for the first 2 minutes, then *Ready*
- **Last data received**: a time and "(N s ago)", counting up between readings
- a line chart that fills in as readings arrive

If the readings stop, NERDANT shows a warning ("No new reading for N s") and the status changes. If the cable is unplugged it says **Disconnected** and reconnects by itself when the cable is back.

To switch to a different COM port without restarting, open **Change serial port** in that panel.

## 7. Take a survey on the laptop

1. Open **New survey** from the dashboard.
2. **Location**: *Use this computer's location* asks the browser for permission. Many laptops have no GPS, so Windows estimates the position from Wi-Fi, which is less precise and can fail. The accuracy is shown. If it fails, or the permission is denied, type the coordinates. *Estimate from internet connection* gives an approximate position (often kilometres off) from your public IP address and is labelled **Approximate IP Location**, never GPS.
3. **Gas sensor**: the live reading appears. Tick *Include this reading* to save it. A stale reading, or a reading that reports a wiring fault, cannot be saved.
4. **Noise**: *Measure for 5 seconds* uses the laptop microphone after permission. The relative index is calculated in the browser and no audio is recorded or sent.
5. **Weather**: type the values, or press *Get online weather for these coordinates*. Online values are labelled **Online Weather**; anything you type, or edit afterwards, is labelled **Manual Entry**.
6. **Save survey**. Repeat at the next place.

If Windows blocks them, allow access in **Settings > Privacy > Location** (turn on Location for this device and allow desktop apps) and **Settings > Privacy > Microphone** (allow desktop apps), and allow the site in the browser (the icon next to the address).

Because you use `http://127.0.0.1:5000`, the browser treats the page as secure, so **no HTTPS setup is needed on the laptop**.

## 8. Online services (optional)

Two buttons use the internet, only when you press them:

- **Online weather** sends the coordinates to Open-Meteo.
- **Estimate from internet connection** sends this computer's public IP address to a location service (ipwho.is).

The map background also loads from OpenStreetMap. To switch the two buttons off completely (for an offline demonstration): `$env:NERDANT_ONLINE_SERVICES="off"`. Manual entry always works.

## 9. Simulated mode (no hardware)

```powershell
$env:NERDANT_SENSOR_MODE="simulated"
python main.py
```

Or press **F5** and choose **NERDANT: simulated sensor**. The simulator produces made-up gas readings. They are labelled **SIMULATED** and **Simulated Data**, stored as `simulated`, shown in purple, and can be filtered out on the map ("Real sensor readings only"). They can never be mistaken for real readings.

## A suggested 5-minute demonstration

1. Start NERDANT with the Arduino connected (section 5) and open the dashboard.
2. Show the connection panel and the live chart; breathe near the sensor to show the reading react.
3. Open **New survey**, press *Use this computer's location* (or type coordinates), tick the sensor reading, measure noise, get online weather, and save.
4. Return to the dashboard: the new point on the map, the history chart and the history table, with their source labels.
5. Change the layer and filters, and switch on the heat estimate once there are 5 or more surveys.
6. Open **Ranger Mode** to show the survey list and the Clean Camp reports.

## Troubleshooting

| Problem | Try |
|---|---|
| "in use by another program" / *Access is denied* | Another program owns the port. Close the **Arduino Serial Monitor**, Arduino IDE's upload window, `serial_check.py`, or a second copy of NERDANT. NERDANT connects by itself once the port is free. |
| "that port does not exist" | Wrong COM number, or the cable is unplugged. Check Device Manager (section 3) and use **Change serial port**. |
| No port appears in Device Manager | Try another USB cable (some are charge-only) and another USB port. Install the CH340 driver for clones. |
| Connected, but "No recent data" | The Arduino is not sending. Check the firmware is uploaded and the baud rate is 115200. Press the Arduino's reset button. |
| Lines arrive but are all rejected | The baud rate does not match the firmware (115200), or the firmware is not this project's. `serial_check.py` shows what was rejected. |
| The warm-up label keeps restarting | Opening the COM port restarts the Mega (normal). It starts counting again each time NERDANT connects. |
| Gas value stuck at 0 or 1023, or "Possible wiring fault" | MQ-135 wiring (AO to A0, VCC 5V, GND) or the sensor is unpowered. |
| Gas value drifts a lot, or the Arduino resets | The sensor is still warming up, or the USB supply is weak. Use a direct laptop port or a powered hub. |
| `pyserial is not installed` | `python -m pip install -r requirements-hardware.txt` |
| *Use this computer's location* fails | Allow Location in Windows privacy settings and for the site in the browser. Many laptops have no GPS; the Wi-Fi based estimate can fail. Type the coordinates instead. |
| Microphone button greyed out or no sound | Allow the microphone in Windows privacy settings and for the site. Open the page as `http://127.0.0.1:5000`, not the network address. |
| Online buttons say "Could not reach ..." | The laptop is offline or the service is down. Type the values or coordinates instead. |

## Physical hardware test checklist (not yet done)

Tick these off on real hardware. Until then, treat the hardware path as **untested**.

- [ ] Wiring checked against `docs\WIRING.md` before applying power
- [ ] Firmware uploads; the Serial Monitor (115200) shows a JSON line every 2 s, then is closed
- [ ] `raw` responds when you breathe near the sensor, then settles again
- [ ] `status` changes from `warming_up` to `ok` after about 2 minutes
- [ ] Device Manager shows the Arduino's COM port
- [ ] `tools\serial_check.py` shows readings
- [ ] The dashboard shows **Connected**, the port, a changing value and a "last data" time
- [ ] Unplugging the USB cable shows **Disconnected**; plugging it back reconnects by itself
- [ ] Leaving another program on the port shows the "in use by another program" message
- [ ] A survey saved with the reading appears on the map with an "Arduino USB Sensor" label
- [ ] Browser location and the microphone work on your laptop (or the manual fallback is used)

## Other devices (optional, not needed for this demonstration)

NERDANT can still be opened from another device on your network by starting with `NERDANT_HOST=0.0.0.0` (the Stage 1 and 2 instructions in the README). That is not used here. Browsers only allow location and the microphone on HTTPS or `localhost`, so other devices would need HTTPS (`NERDANT_SSL_ADHOC=1`). NERDANT has no login: never expose it to the internet.
