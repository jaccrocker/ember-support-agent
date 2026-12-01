#!/usr/bin/env python3
"""Records one Chrome window as timestamped PNG frames until a stop file appears.

Usage: record_window.py OUT_DIR TITLE_SUBSTRING STOP_FILE
Frames are named <epoch_ms>.png; macOS screencapture -l reads the window even when other apps cover it.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

out, hint, stop = Path(sys.argv[1]), sys.argv[2].lower(), Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)


def window_id() -> str:
    r = subprocess.run(["cua-driver", "call", "list_windows", json.dumps({"app": "Google Chrome"})], capture_output=True, text=True, check=True)
    hits = [w for w in json.loads(r.stdout)["windows"] if hint in (w.get("title") or "").lower()]
    if len(hits) != 1:
        sys.exit(f"expected one window matching {hint!r}, found {len(hits)}")
    return str(hits[0]["window_id"])


wid = window_id()
print("recording window", wid, flush=True)
while not stop.exists():
    t = int(time.time() * 1000)
    subprocess.run(["screencapture", "-l", wid, "-x", "-o", str(out / f"{t}.png")], check=False)
