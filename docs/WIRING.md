# Wiring: Arduino Mega 2560 + MQ-135 + HC-05

> **Status: not physically tested.** This wiring follows your confirmed hardware notes and standard practice. Nobody has powered this circuit while writing it. Check every connection against your own boards before applying power.

Only three parts are used in Stage 3: the **Arduino Mega 2560**, the **MQ-135 gas sensor module** and the **HC-05 Bluetooth module**. Leave everything else in your parts box out of the circuit.

## Connections

### HC-05 to Arduino Mega (uses `Serial1`)

| HC-05 pin | Arduino Mega | Notes |
|---|---|---|
| STATE | not connected | |
| TXD | **RX1 (pin 19)** | Direct. The HC-05 sends 3.3 V logic, which the Mega reads as HIGH. |
| RXD | **TX1 (pin 18) through a voltage divider** | See below. Never connect it directly. |
| GND | GND | Common ground is required. |
| VCC | regulated supply | See "Powering the HC-05". |
| last pin, labelled **OTN** | **not connected** | Leave it disconnected until you know what it is (see below). |

### MQ-135 module to Arduino Mega

| MQ-135 pin | Arduino Mega | Notes |
|---|---|---|
| AO | **A0** | The analog output used by the firmware. |
| DO | not connected | The digital threshold output is not used. |
| GND | GND | Common ground. |
| VCC | **5 V** | Regulated. The sensor heater draws roughly 150 mA. |

## The voltage divider on TX1 -> HC-05 RXD

The Mega's TX1 pin outputs 5 V. The HC-05's RXD input is designed for 3.3 V, and not every breakout board protects it. Reduce the signal with two resistors:

```
Mega TX1 (pin 18) ---[ 1 kOhm ]---+---> HC-05 RXD
                                  |
                              [ 2 kOhm ]
                                  |
Mega GND -------------------------+---> (also joins HC-05 GND)
```

Output = 5 V x 2 k / (1 k + 2 k) = **about 3.3 V**. Use 1 kOhm in series from TX1 and 2 kOhm from the RXD node to GND. If you only have other values, keep the ratio near 1 : 2 (for example 10 k and 20 k).

## Powering the HC-05

Breakout boards differ, so check yours:

- **Board with a small voltage regulator** (usually marked for 3.6 V to 6 V): VCC can go to the Mega's **5 V** pin.
- **Bare 3.3 V module without a regulator:** do **not** use 5 V. Power it from the Mega's **3V3** pin (the pin can supply about 50 mA, which is borderline during pairing).
- **Not sure:** look for the regulator chip and the voltage printed on the board, or search for your exact board's datasheet before powering.

## The pin labelled "OTN"

Your notes say the last pin is labelled OTN and its identity is not verified. On most 6-pin HC-05 boards the last pin is **EN / KEY**. If that is what it is, holding it HIGH while powering up puts the module into AT-command mode (a different baud rate, 38400), which you do **not** want for normal use. So: **leave it disconnected.** If you ever need AT mode, look up your exact board first.

## Powering and warm-up

- Power the Mega from USB (laptop or power bank) or a proper 7 to 12 V supply. A weak supply makes MQ-135 readings drift.
- The MQ-135 heater needs time. Datasheets suggest a long preheat (up to about 24 hours) for stable readings. For this prototype the firmware labels the first **2 minutes** "warming up", and the app shows that on screen. Let it run longer, ideally 10 minutes or more, before trusting trends.
- Take readings with the sensor in similar conditions (not blocked, not in direct wind). Readings also change with temperature and humidity.

## What the readings mean

The firmware sends the raw analog value, 0 to 1023 (0 V to 5 V on the Mega's 10-bit converter). It is a **relative response of an uncalibrated sensor**.

NERDANT does **not** convert it into ppm, CO2, "air quality" or a percentage of pollution. That would need calibration against reference gases, which this prototype does not have.

## Before you connect power

1. HC-05 RXD goes to the **divider**, not straight to TX1.
2. HC-05 TXD goes to RX1 (pin 19), and RXD side to TX1 (pin 18). TX and RX are crossed.
3. All three grounds (Mega, HC-05, MQ-135) are joined.
4. HC-05 VCC matches your board's rating.
5. The OTN/last pin is not connected.
6. MQ-135 AO is on A0 and VCC is 5 V.

The firmware is `firmware\nerdant_mega_mq135\nerdant_mega_mq135.ino`. Because the HC-05 is on `Serial1`, the USB cable (Serial0) stays free for uploading and debugging.
