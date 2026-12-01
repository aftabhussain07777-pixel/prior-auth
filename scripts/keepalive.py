"""Keep a sleeping free-tier web service awake.

Render's free instances spin down after 15 minutes without inbound traffic.
Pinging /api/health before that threshold keeps it running.

  python scripts/keepalive.py --once            # single ping (cron mode)
  python scripts/keepalive.py                   # loop, every 600s
  python scripts/keepalive.py --interval 840    # 14 min, still under the timer

Quota note: an always-on service uses ~744 instance hours in a 31-day month,
against Render's 750 free hours per workspace. It fits — with ~6h to spare.

Run it on something that is itself always on: a VPS, a Raspberry Pi, or an
external cron (cron-job.org, UptimeRobot). A laptop that sleeps is not reliable.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

DEFAULT_URL = os.getenv("KEEPALIVE_URL", "https://prior-auth.onrender.com/api/health")


def ping(url: str, timeout: float) -> tuple[bool, int | None, float, str]:
    started = time.perf_counter()
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "prior-auth-keepalive/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read(200).decode("utf-8", "replace")
            return resp.status == 200, resp.status, time.perf_counter() - started, body
    except urllib.error.HTTPError as e:
        return False, e.code, time.perf_counter() - started, str(e)[:120]
    except Exception as e:  # noqa: BLE001 — network errors are expected sometimes
        return False, None, time.perf_counter() - started, str(e)[:120]


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"{ts} {msg}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default=DEFAULT_URL)
    ap.add_argument("--interval", type=float, default=600.0, help="seconds between pings (default 600)")
    ap.add_argument("--timeout", type=float, default=90.0)
    ap.add_argument("--once", action="store_true", help="single ping, exit non-zero on failure (cron mode)")
    args = ap.parse_args()

    if args.interval >= 900:
        log(f"warning: interval {args.interval:.0f}s >= 900s — the instance may sleep between pings")

    if args.once:
        ok, status, elapsed, body = ping(args.url, args.timeout)
        log(f"{'UP' if ok else 'DOWN'} status={status} {elapsed:.2f}s {body[:80]}")
        return 0 if ok else 1

    log(f"keepalive started url={args.url} interval={args.interval:.0f}s")
    consecutive_failures = 0
    try:
        while True:
            ok, status, elapsed, body = ping(args.url, args.timeout)
            if ok:
                consecutive_failures = 0
                log(f"UP status={status} {elapsed:.2f}s")
            else:
                consecutive_failures += 1
                log(f"DOWN status={status} {elapsed:.2f}s failures={consecutive_failures} {body}")
            time.sleep(args.interval)
    except KeyboardInterrupt:
        log("stopped")
        return 0


if __name__ == "__main__":
    sys.exit(main())