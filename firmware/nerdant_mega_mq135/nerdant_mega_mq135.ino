/*
  NERDANT - Arduino Mega 2560 + MQ-135 + HC-05 survey firmware

  What it does
    Reads the MQ-135 analog output (AO) on A0 and sends one JSON line every
    SEND_INTERVAL_MS to the HC-05 Bluetooth module on Serial1 (the same line is
    echoed on USB Serial for debugging).

  Message format (JSON Lines, one message per line)
    {"device":"NERDANT_MEGA","sensor":"MQ135","raw":350,"seq":12,"status":"ok"}
      raw    0-1023 analog reading (10-bit ADC, 0-5 V)
      seq    counts up from 0 since power-on (the board has no real-time clock,
             so the computer stamps each message with its own receipt time)
      status "warming_up" for the first WARMUP_MS after power-on, then "ok"

  IMPORTANT
    "raw" is a relative response of an uncalibrated sensor. It is NOT a gas
    concentration, not CO2 in ppm, and not an air-quality index. Higher usually
    means a stronger response; compare readings, do not convert them.

  Wiring (see docs/WIRING.md)
    MQ-135 AO  -> A0       MQ-135 VCC -> 5 V       MQ-135 GND -> GND
    HC-05 TXD  -> RX1 (pin 19)
    HC-05 RXD  <- TX1 (pin 18) THROUGH A VOLTAGE DIVIDER (1 k series, 2 k to GND)
    HC-05 VCC / GND -> a suitable supply and common ground

  Upload
    Arduino IDE > Tools > Board > "Arduino Mega or Mega 2560", Processor
    "ATmega2560", pick the USB port, then Upload. Open the Serial Monitor at
    115200 baud to see the debug output.
*/

// ---- settings you may change ----
const int           MQ135_PIN        = A0;
const unsigned long BAUD_BLUETOOTH   = 9600;     // HC-05 default data baud rate
const unsigned long BAUD_USB         = 115200;   // USB debug output
const unsigned long SEND_INTERVAL_MS = 2000;     // one reading every 2 seconds
const unsigned long WARMUP_MS        = 120000UL; // 2 minutes flagged as warming up
const int           SAMPLES          = 10;       // analog reads averaged per reading
const char          DEVICE_ID[]      = "NERDANT_MEGA";
// ---------------------------------

unsigned long lastSendMs = 0;
unsigned long sequence = 0;
bool warmedUp = false;  // latches to true once WARMUP_MS has passed (stays true after millis() wraps)

int readAveraged() {
  long sum = 0;
  for (int i = 0; i < SAMPLES; i++) {
    sum += analogRead(MQ135_PIN);
    delay(2);
  }
  return (int)(sum / SAMPLES);
}

void setup() {
  Serial.begin(BAUD_USB);
  Serial1.begin(BAUD_BLUETOOTH);
  lastSendMs = millis();
  Serial.println(F("NERDANT Mega MQ-135 firmware started."));
  Serial.println(F("Sending JSON lines on Serial1 (HC-05). The sensor is warming up."));
}

void loop() {
  unsigned long now = millis();
  // Unsigned subtraction stays correct when millis() wraps around (after ~49 days).
  if (now - lastSendMs >= SEND_INTERVAL_MS) {
    lastSendMs = now;
    int raw = readAveraged();
    if (!warmedUp && now >= WARMUP_MS) warmedUp = true;
    const char* status = warmedUp ? "ok" : "warming_up";
    char line[96];
    snprintf(line, sizeof(line),
             "{\"device\":\"%s\",\"sensor\":\"MQ135\",\"raw\":%d,\"seq\":%lu,\"status\":\"%s\"}",
             DEVICE_ID, raw, sequence, status);
    Serial1.println(line);  // to the HC-05, then Bluetooth, then the laptop
    Serial.println(line);   // same line on USB for debugging
    sequence++;
  }
}
