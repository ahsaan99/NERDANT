# Wiring: Arduino Mega 2560 + MQ-135 over USB

> **Status: not physically tested.** This follows your confirmed hardware and standard practice. Nobody has powered this circuit while writing it. Check every connection against your own boards before applying power.

The Stage 3 setup uses only the **Arduino Mega 2560**, the **MQ-135 gas sensor module**, three jumper wires and a **USB cable** (USB-A to USB-B, the square "printer" type) to the laptop. There is **no wireless part**: no Bluetooth module, no ESP8266, no Wi-Fi link between the Arduino and the laptop.

```
                           +---------------------+
   MQ-135 module           |  Arduino Mega 2560  |
   +-----------+           |                     |
   | VCC  o----+-----------+--> 5V               |
   | GND  o----+-----------+--> GND              |        USB cable
   | AO   o----+-----------+--> A0               |<=====================>  Windows laptop
   | DO   o    (not connected)                   |  (USB-B port)            (runs NERDANT)
   +-----------+           +---------------------+
```

## Connections

| MQ-135 pin | Arduino Mega | Notes |
|---|---|---|
| VCC | **5V** | Regulated 5 V. The sensor heater draws roughly 150 mA. |
| GND | **GND** | Common ground. |
| AO | **A0** | Analog output. This is the value the firmware reads. |
| DO | not connected | The module's on/off threshold output is not used. |

| Arduino Mega | Laptop |
|---|---|
| USB-B port | A USB port on the laptop, using the USB cable |

The Arduino sends its readings through that USB connection, and the same cable powers it and is used to upload the firmware.

## Powering

- A laptop USB port supplies up to about 500 mA. The Mega plus the MQ-135 heater fits comfortably.
- Plug into the laptop directly, or use a **powered** USB hub. Avoid unpowered hubs and very long or thin cables: a weak supply makes the reading erratic and can reset the Arduino repeatedly.
- The sensor heater gets warm. Do not cover the sensor and do not touch it while it is on.

## Warm-up

The MQ-135 needs time to heat up. The firmware labels the first **2 minutes** after the Arduino starts as `warming_up`, and the app shows that on screen. Datasheets suggest a much longer preheat (up to about 24 hours) for stable readings, so let it run longer before trusting trends.

**Opening the COM port restarts the Mega.** This is normal for Arduino boards. Every time NERDANT (or the Arduino Serial Monitor) opens the port, the warm-up label starts again, even though the heater was already warm.

## Wiring faults

If the analog reading sits at the very bottom or top of its range (0 to 2, or 1021 to 1023), the firmware sends `"status":"fault"` and the dashboard shows **Possible wiring fault**. Check that AO is really on A0, that VCC is on 5V and GND on GND. A faulty reading cannot be saved into a survey.

## What the reading means

The firmware sends the raw analog value, 0 to 1023 (0 V to 5 V on the Mega's 10-bit converter). It is a **relative response of an uncalibrated sensor**.

NERDANT does **not** convert it into ppm, CO2, an air-quality index, a percentage of pollution or a certified measurement. That would need calibration against reference gases, which this prototype does not have.

## Only one program at a time

Only **one program** can use the Arduino's COM port. Do **not** have the Arduino Serial Monitor open while NERDANT (or `tools\serial_check.py`) is running. Close the Serial Monitor first. If another program holds the port, NERDANT shows "in use by another program" and connects by itself once the port is free.

## Before you connect power

1. MQ-135 AO goes to **A0**, VCC to **5V**, GND to **GND**.
2. Nothing else is connected to the Mega's pins.
3. The USB cable is plugged into the Mega's USB-B port and a laptop port.
4. The Arduino Serial Monitor is closed.

The firmware is `firmware\nerdant_mega_mq135\nerdant_mega_mq135.ino`.
