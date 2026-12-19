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
_CACHE: tuple | None = None             # (key, raw_live, at, base, other_note, out)


def _build(base: dict, raw_live: bool, live: bool, other_note: str) -> dict:
    out = {**base, "live": live}
    note = ("the read stopped writing its readings (its request ended without a last record)"
            if raw_live and not live else ("" if live else "the last read"))
    if other_note:
        note = f"{note}; {other_note}" if note else other_note
    if note:
        out["note"] = note
    return out


def collect() -> dict:
    """The running read's readings as they arrive, else the last read's; "no data yet" before any."""
    global _CACHE
    from . import readings
    p = readings.live_path()
    try:
        st = p.stat()
    except OSError:
        _CACHE = None
        return NO_DATA
    key = (str(p), st.st_ino, st.st_mtime_ns, st.st_size)
    cached = _CACHE
    if cached is not None and cached[0] == key:
        _, raw_live, at, base, other_note, out = cached
        if base is None or not raw_live:
            return out
        live = time.time() - at < readings.LIVE_STALE_S
        if live == out["live"]:
            return out
        out = _build(base, raw_live, live, other_note)
        _CACHE = (key, raw_live, at, base, other_note, out)
        return out
    rec = readings.read_live()
    if not rec:
        return NO_DATA
    if not rec.get("rows"):
        _CACHE = (key, False, 0.0, None, "", NO_DATA)
        return NO_DATA
    unit, drawn, series = readings.series(rec["rows"], rec.get("units") or {})
    if not series:
        _CACHE = (key, False, 0.0, None, "", NO_DATA)
        return NO_DATA
    at = float(rec.get("at") or 0)
    raw_live = bool(rec.get("live"))
    live = raw_live and time.time() - at < readings.LIVE_STALE_S
    base = {"title": f"{', '.join(drawn)} over time", "unit": unit, "x_label": "s", "series": series,
            "points": int(rec.get("readings") or len(rec["rows"])), "expected": rec.get("expected"),
            "time": time.strftime("%H:%M:%S", time.localtime(at)), "file": str(p)}
    other = {n: u for n, u in (rec.get("units") or {}).items() if n not in drawn}
    other_note = ("not drawn (another unit): " + ", ".join(f"{n} ({u})" for n, u in other.items())) if other else ""
    out = _build(base, raw_live, live, other_note)
    _CACHE = (key, raw_live, at, base, other_note, out)
    return out
