/*
  NERDANT - Arduino Mega 2560 + MQ-135, USB serial firmware

  What it does
    Reads the MQ-135 analog output (AO) on A0 and sends one JSON line every
    SEND_INTERVAL_MS over the USB cable (Serial, 115200 baud). The laptop reads
    it from the Arduino's COM port. No wireless module is used.

  Message format (JSON Lines, one message per line, nothing else is printed)
    {"sensor":"MQ135","raw":245,"elapsed_ms":2000,"status":"warming_up"}
      raw         0-1023 analog reading (10-bit ADC, 0-5 V)
      elapsed_ms  milliseconds since the Arduino started (it has no real-time
                  clock; the laptop stamps each message with its own time)
      status      "warming_up"  for the first WARMUP_MS after power-on / reset
                  "ok"          normal
                  "fault"       the reading is stuck at the very bottom or top of
                                its range: usually a wiring problem (AO not
                                connected, or shorted). Check the wiring.

  IMPORTANT
    "raw" is a relative response of an uncalibrated sensor. It is NOT a gas
    concentration, not CO2 in ppm, not an air-quality index and not a certified
    pollution measurement. Higher usually means a stronger response; compare
    readings, do not convert them.

  Wiring (see docs/WIRING.md)
    MQ-135 AO  -> A0       MQ-135 VCC -> 5 V       MQ-135 GND -> GND
    Arduino Mega USB-B port -> USB cable -> the Windows laptop

  Upload
    Arduino IDE > Tools > Board > "Arduino Mega or Mega 2560", Processor
    "ATmega2560", pick the USB port, then Upload.

  One program at a time
    Only one program can use the COM port. Close the Arduino Serial Monitor
    before starting NERDANT. NERDANT restarts the Arduino when it opens the port
    (normal for the Mega), so the warm-up label starts again.
*/

// ---- settings you may change ----
const int           MQ135_PIN        = A0;
const unsigned long BAUD_USB         = 115200;   // must match NERDANT_SERIAL_BAUD
const unsigned long SEND_INTERVAL_MS = 2000;     // one reading every 2 seconds
const unsigned long WARMUP_MS        = 120000UL; // first 2 minutes are flagged warming_up
const int           SAMPLES          = 10;       // analog reads averaged per reading
const int           RAIL_LOW         = 2;        // at or below this: possible wiring fault
const int           RAIL_HIGH        = 1021;     // at or above this: possible wiring fault
// ---------------------------------

unsigned long lastSendMs = 0;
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
  lastSendMs = millis();
}

void loop() {
  unsigned long now = millis();
  // Unsigned subtraction stays correct when millis() wraps around (after ~49 days).
  if (now - lastSendMs >= SEND_INTERVAL_MS) {
    lastSendMs = now;
    int raw = readAveraged();
    if (!warmedUp && now >= WARMUP_MS) warmedUp = true;
    const char* status = warmedUp ? "ok" : "warming_up";
    if (raw <= RAIL_LOW || raw >= RAIL_HIGH) status = "fault";  // never hide a possible wiring problem
    char line[96];
    snprintf(line, sizeof(line),
             "{\"sensor\":\"MQ135\",\"raw\":%d,\"elapsed_ms\":%lu,\"status\":\"%s\"}",
             raw, now, status);
    Serial.println(line);
  }
}
