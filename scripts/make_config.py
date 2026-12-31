#!/usr/bin/env python3
"""Connect to a PVS6 and write config.toml with its inverters listed.

Usage: make_config.py --host IP [--serial SERIAL] [--output FILE]

Panels are numbered in serial order, 8 to a row, because the PVS6 does not know
where they are on the roof. Edit the labels afterwards. Never overwrites a file.
"""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import requests

import pvs6

PER_ROW = 8


def read_serial(host: str) -> str | None:
    """Ask the PVS6 for its own serial number (no login needed on most firmware)."""
    try:
        resp = requests.get(f"http://{host}/cgi-bin/dl_cgi/supervisor/info", timeout=15)
        info = resp.json()
        return str(info.get("supervisor", info).get("SERIAL") or "") or None
    except (requests.exceptions.RequestException, ValueError, AttributeError):
        return None


def render(host: str, serial: str, inverters: list[str]) -> str:
    q = json.dumps  # a JSON string is also a valid TOML string
    lines = [
        "# Settings for this house. See config.example.toml.",
        "# After a change: sudo systemctl restart pvs6-collector pvs6-api",
        "",
        "[pvs6]",
        f"host = {q(host)}",
        f"serial = {q(serial)}",
        "interval = 20  # seconds between readings; daily charts assume it never changed",
        "",
        "# Inverter serial = position on the roof. R1C2 is row 1, column 2.",
        "# These positions are placeholders: change them to match your roof.",
        "[panels]",
    ]
    for i, sn in enumerate(sorted(set(inverters))):
        label = f"R{i // PER_ROW + 1}C{i % PER_ROW + 1}"
        lines.append(f"{q(sn)} = {q(label)}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", required=True)
    parser.add_argument("--serial")
    parser.add_argument("--output", type=Path, default=ROOT / "config.toml")
    args = parser.parse_args()

    if args.output.exists():
        print(f"{args.output} already exists, leaving it alone.")
        return 0

    serial = args.serial or read_serial(args.host)
    if not serial:
        print("The PVS6 did not report its serial number. Check the IP address, or enter the serial from the unit's label.",
              file=sys.stderr)
        return 3

    client = pvs6.PVS6Client(host=args.host, serial=serial)
    try:
        client.connect()
        devices = client.get_device_list()
    except (pvs6.PVS6Error, requests.exceptions.RequestException) as e:
        print(f"Could not read from the PVS6: {e}", file=sys.stderr)
        return 1
    if not devices:
        print("The PVS6 answered but listed no devices.", file=sys.stderr)
        return 1

    inverters = [
        d["SERIAL"] for d in devices
        if (d.get("TYPE") or d.get("DEVICE_TYPE")) == pvs6.DEVICE_TYPE_INVERTER and d.get("SERIAL")
    ]
    fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write(render(args.host, serial, inverters))
    print(f"Wrote {args.output} with {len(inverters)} panel(s).")
    if not inverters:
        print("No inverters were listed. Add them under [panels] later.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
