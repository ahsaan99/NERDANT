"""Check the Arduino link without starting NERDANT.

Usage (Windows):  python tools\\serial_check.py COM5
          options: --baud 9600  --seconds 20

Prints every reading the app would accept, and counts lines it would reject.
Needs pyserial:  python -m pip install -r requirements-hardware.txt
"""
import argparse
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from nerdant.sensor import parse_line  # noqa: E402


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("port", help="COM port of the HC-05, for example COM5")
    parser.add_argument("--baud", type=int, default=9600)
    parser.add_argument("--seconds", type=int, default=20)
    args = parser.parse_args()
    try:
        import serial
    except ImportError:
        sys.exit("pyserial is not installed. Run: python -m pip install -r requirements-hardware.txt")
    try:
        port = serial.Serial(args.port, args.baud, timeout=1)
    except Exception as error:
        sys.exit(f"Cannot open {args.port}: {error}")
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
                      f"seq={reading['device_seq']} status={reading['status']}")
    print(f"Done: {good} good line(s), {bad} rejected.")
    if good == 0:
        print("No valid readings. Check pairing, the COM port number, the baud rate and the wiring.")


if __name__ == "__main__":
    main()
