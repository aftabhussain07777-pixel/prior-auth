"""Report the state of a running keepalive loop.

Reads `.run/keepalive.log` and the process table, so it works even if the loop
was started by hand in another terminal.

  python scripts/keepalive_status.py            # one report
  python scripts/keepalive_status.py --wait 2   # block until 2 more pings land
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / ".run" / "keepalive.log"

LINE = re.compile(r"^(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z) (?P<rest>.*)$")


def pids() -> list[str]:
    try:
        out = subprocess.run(
            ["pgrep", "-f", "scripts/keepalive.py"], capture_output=True, text=True, timeout=10
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    return [p for p in out.split() if p.isdigit()]


def parse() -> list[dict]:
    if not LOG.exists():
        return []
    entries = []
    for raw in LOG.read_text(encoding="utf-8", errors="replace").splitlines():
        m = LINE.match(raw.strip())
        if not m:
            continue
        rest = m.group("rest")
        status = "UP" if rest.startswith("UP") else "DOWN" if rest.startswith("DOWN") else "INFO"
        entries.append({"at": m.group("ts"), "status": status, "text": rest})
    return entries


def report(wait_for: int = 0) -> int:
    if wait_for:
        target = sum(1 for e in parse() if e["status"] in ("UP", "DOWN")) + wait_for
        deadline = time.time() + 3600
        while time.time() < deadline:
            if sum(1 for e in parse() if e["status"] in ("UP", "DOWN")) >= target:
                break
            time.sleep(15)

    entries = parse()
    pings = [e for e in entries if e["status"] in ("UP", "DOWN")]
    ups = sum(1 for e in pings if e["status"] == "UP")
    downs = len(pings) - ups
    running = pids()

    print(f"log        {LOG}")
    print(f"process    {'running pid ' + ','.join(running) if running else 'NOT RUNNING'}")
    print(f"pings      {len(pings)}  (up {ups}, down {downs})")

    if not pings:
        print("last       none yet")
        return 1 if not running else 0

    last = pings[-1]
    last_dt = datetime.strptime(last["at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    age = (datetime.now(timezone.utc) - last_dt).total_seconds()
    detail = last["text"]
    for prefix in ("UP", "DOWN"):
        if detail.startswith(prefix):
            detail = detail[len(prefix):].strip()
            break
    print(f"last       {last['at']} ({age:.0f}s ago) {last['status']} {detail}")
    print(f"next       due in ~{max(0, 600 - age):.0f}s")

    if len(pings) >= 2:
        t0 = datetime.strptime(pings[0]["at"], "%Y-%m-%dT%H:%M:%SZ")
        t1 = datetime.strptime(pings[-1]["at"], "%Y-%m-%dT%H:%M:%SZ")
        gaps = [
            (datetime.strptime(b["at"], "%Y-%m-%dT%H:%M:%SZ")
             - datetime.strptime(a["at"], "%Y-%m-%dT%H:%M:%SZ")).total_seconds()
            for a, b in zip(pings, pings[1:])
        ]
        span = (t1 - t0).total_seconds()
        print(f"gap        min {min(gaps):.0f}s / max {max(gaps):.0f}s  (threshold 900s)")
        print(f"observed   {span / 60:.1f} min of continuous coverage")
        if max(gaps) >= 900:
            print("WARNING    a gap reached the 15-min sleep threshold")

    return 0 if running else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--wait", type=int, default=0, help="block until N more pings are logged")
    args = ap.parse_args()
    sys.exit(report(args.wait))