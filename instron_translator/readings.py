"""readings.py: a `read`'s readings as series, for its plot page and the view window (labt 2026.12.17.5).

A page and the window draw one unit on their y axis: the series are the channels that share the first read channel's
unit (Force and other KiloNewtons channels, say), each against the time of its reading (s); the other channels are
named in the page's meta, not drawn. The live record (`<home>/live_read.json`) is the running read's readings,
written after each one by Instron.read; the view window draws it (viewer.collect), and after the read ends it keeps
its last readings (live: false). The window reads that file only, never Bluehill.
"""
from __future__ import annotations

import time
from pathlib import Path

from . import config

LIVE = "live_read.json"
LIVE_STALE_S = 30                       # a record not written for this long while "live": its read has stopped
LIVE_FULL_ROWS = 60                     # write every sample up to this many rows; throttle longer reads
LIVE_LONG_S = 3.0                       # live_read.json write interval once a read grows past LIVE_FULL_ROWS
POINTS_MAX = 3000                       # per series in a page or the window (the chat copies a page whole)


def live_path() -> Path:
    return config.home() / LIVE


def _thin(rows: list, n: int) -> list:
    if len(rows) <= n:
        return rows
    step = (len(rows) - 1) / (n - 1)
    return [rows[round(i * step)] for i in range(n)]


def series(rows: list[dict], units: dict) -> tuple[str, list[str], list[dict]]:
    """(the unit drawn, the channels drawn, [{name, x, y}]): each channel with the first channel's unit, against t_s
    (a reading a channel lacked: None, a gap)."""
    names = [n for n in units if any(isinstance(r.get(n), (int, float)) for r in rows)]
    if not names:
        return "", [], []
    unit = units[names[0]]
    drawn = [n for n in names if units[n] == unit]
    rows = _thin(rows, POINTS_MAX)
    xs = [r.get("t_s") for r in rows]
    return unit, drawn, [{"name": n, "x": xs, "y": [r.get(n) if isinstance(r.get(n), (int, float)) else None
                                                   for r in rows]} for n in drawn]


def plot(rows: list[dict], units: dict, every_s: float, seconds: float) -> dict | None:
    """A read's plot for labt's runner (its page, plot_file): None for a single reading."""
    if len(rows) < 2:
        return None
    unit, drawn, s = series(rows, units)
    if not s:
        return None
    meta = {"channels drawn": ", ".join(drawn), "every_s": every_s, "seconds asked": seconds,
            "readings": len(rows)}
    other = {n: u for n, u in units.items() if n not in drawn}
    if other:
        meta["read, not drawn (another unit)"] = ", ".join(f"{n} ({u})" for n, u in other.items())
    return {"title": f"{', '.join(drawn)} over time", "unit": unit, "x_label": "s", "series": s, "meta": meta}


def write_live(rows: list[dict], units: dict, expected: int | None, live: bool) -> None:
    """The live record, after each reading (and once more when the read ends: live False)."""
    from lab_translator import store
    try:
        store.write_json(live_path(), {"rows": _thin(rows, POINTS_MAX), "units": units, "expected": expected,
                                       "readings": len(rows), "live": live, "at": time.time()})
    except OSError:
        pass                            # the window's record never fails a read


def read_live() -> dict | None:
    from lab_translator import store
    p = live_path()
    return store.read_json(p) if p.is_file() else None
