"""Check the Arduino's USB serial link without starting NERDANT.

Usage (Windows):  python tools\\serial_check.py COM5
          options: --baud 115200  --seconds 20

Prints every reading the app would accept, and counts lines it would reject.
Close the Arduino Serial Monitor first: only one program can use the COM port.
Opening the port restarts the Arduino, so the first line can take a few seconds.
Needs pyserial:  python -m pip install -r requirements-hardware.txt
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nerdant.sensor import explain_open_error, parse_line  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("port", help="the Arduino's COM port, for example COM5")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--seconds", type=int, default=20)
    args = parser.parse_args()
    try:
        import serial
    except ImportError:
        sys.exit("pyserial is not installed. Run: python -m pip install -r requirements-hardware.txt")
    try:
        port = serial.Serial(args.port, args.baud, timeout=1)
    except Exception as error:
        sys.exit(explain_open_error(error, args.port))
    print(f"Listening on {args.port} at {args.baud} baud for {args.seconds} s...")
    good = bad = 0
    end = time.time() + args.seconds
    with port:
        while time.time() < end:
            line = port.readline().decode("utf-8", "replace")
            if not line.strip():
                continue
            try:
                reading = parse_line(line)
            except ValueError as error:
                bad += 1
                print(f"  rejected ({error}): {line.strip()[:60]!r}")
            else:
                good += 1
                print(f"  {reading['device']} {reading['sensor']} raw={reading['raw']} "
                      f"elapsed_ms={reading['elapsed_ms']} status={reading['status']}")
    print(f"Done: {good} good line(s), {bad} rejected.")
    if good == 0:
        print("No valid readings. Check the COM port number, the USB cable, the baud rate (115200), that the firmware is uploaded, and that no other program has the port open.")


if __name__ == "__main__":
    main()
