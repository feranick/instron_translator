"""viewer.py: what `instront view` draws, the Instron's readings, live (labt's view window: lab_translator.viewer).

The window is labt's, beside the session window (Start > instront > instront view): each second it calls collect()
and draws what it returns. This file is instront's own: `copier update` never overwrites it.

What it draws: a `read`'s readings, from the live record Instron.read writes after each one (readings.py,
<home>/live_read.json): while the read runs, its readings as they arrive ("n of N points (measuring)"); after it, the
last read's. The channels drawn are those with the first channel's unit (Force and others in KiloNewtons, say), each
against time (s), as on the read's plot page. **Files only**: never Bluehill, never the bridge (the session window
shows Bluehill's state and values). A `results` table is no series: the window does not draw it.
"""
from __future__ import annotations

import time

NO_DATA = {"title": "no data yet", "series": [], "points": 0, "expected": None, "live": False,
           "note": "a read (instront's `read` kind, over some seconds) is drawn here as it runs"}


def collect() -> dict:
    """The running read's readings as they arrive, else the last read's; "no data yet" before any."""
    from . import readings
    rec = readings.read_live()
    if not rec or not rec.get("rows"):
        return dict(NO_DATA)
    unit, drawn, series = readings.series(rec["rows"], rec.get("units") or {})
    if not series:
        return dict(NO_DATA)
    at = float(rec.get("at") or 0)
    live = bool(rec.get("live")) and time.time() - at < readings.LIVE_STALE_S
    out = {"title": f"{', '.join(drawn)} over time", "unit": unit, "x_label": "s", "series": series,
           "points": int(rec.get("readings") or len(rec["rows"])), "expected": rec.get("expected"), "live": live,
           "time": time.strftime("%H:%M:%S", time.localtime(at)), "file": str(readings.live_path())}
    if rec.get("live") and not live:
        out["note"] = "the read stopped writing its readings (its request ended without a last record)"
    elif not live:
        out["note"] = "the last read"
    other = {n: u for n, u in (rec.get("units") or {}).items() if n not in drawn}
    if other:
        out["note"] = (out.get("note", "") + "; " if out.get("note") else "") + "not drawn (another unit): " + \
            ", ".join(f"{n} ({u})" for n, u in other.items())
    return out
