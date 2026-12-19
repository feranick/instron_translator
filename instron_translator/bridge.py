"""bridge.py: instront's desktop-session bridge (labt's `lab_translator.bridge`), and how the rest of instront calls it.

Bluehill's API attaches only to the Bluehill running in the same desktop session (planning.md 1.1): not over SSH, not
from a service. So one process in that session, the bridge, holds the Bluehill helper (bluehill.py) and answers its
ops, and everything else (instront's CLI, the MCP server, the runner, over SSH too) asks it through files in its
folder (config.bridge_dir()). It runs in the session window (session.py: `host()`), so a person at the PC sees it with
Bluehill's state, the request and STOP, and ending the session ends it.

  instront session                      the session window with the bridge (Start > instront > instront session)
  instront bridge start | at-logon      the session window opened, minimized, in this account's desktop from
                                        anywhere, SSH too (a scheduled task, "instront session") | at each of its log-ins
  instront bridge stop                  the task removed (End session closes an open window)
  instront bridge status | ping         its heartbeat | one round trip through it
  instront bridge [--sim]               the bridge alone, in this console: tests and diagnosis

Verbs: `ping` (a round trip, nothing touched), `snapshot` (labt's: everything Bluehill shows, for `instront probe`),
and Bluehill's ops (`hello`, `status`, `read`, `results`, `units`), each passed to the helper that `instrument.local()`
keeps (or to SimBluehill in sim mode): Bluehill's answer with `ok` and `reachable` (a list: in `result`); a failure is
an answer ({ok: false, error, code}: Bluehill's own words), never a crash of the bridge. Reads are tier 0; what
changes Bluehill (CHANGES: a sample loaded or saved, a setting, a balance) is tier 1, which labt's bridge refuses while
Bluehill shows a dialog (a command could go into it); nothing here moves the frame (tier 2). labt's watcher asks Bluehill's status every WATCH_S while
no verb runs (`watch`), so the heartbeat and the session window show Bluehill's state, the sample, force and
displacement, and a dialog it reported, without the window ever calling Bluehill (labt's sessionui); `read` and
`status` publish what they read, so the window stays live during a request. When the bridge stops, the helper is
closed (labt's Host `on_end`): Bluehill takes one API client at a time (planning.md P3).
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

from . import __version__, config

TASK = "instront session"
START_HINT = ("open the session window at the PC, in the account where Bluehill runs (Start > instront > "
              "instront session), or from SSH with `instront bridge start` while that account is logged on")
WATCH_S = 5.0                       # Bluehill's status, while the bridge is idle
SHOWN = ("Force", "Displacement")   # the channels the heartbeat (and the session window) carries


CHANGES = ("create_sample", "continue_sample", "save_sample", "set_params", "balance")    # tier 1: Bluehill changed


def link(sim: bool | None = None):
    """What the bridge's verbs talk to: the helper instrument.local() keeps, or the simulated Bluehill."""
    from . import bluehill, instrument
    sim = config.simulated() if sim is None else sim
    return bluehill.SimBluehill() if sim else instrument.local().link


def summary(st: dict) -> dict:
    """What the heartbeat carries of a `status` answer, for the session window."""
    ch = {c.get("name"): c for c in st.get("channels") or []}
    now = st.get("dialog_open")                     # the helper's: from Bluehill's dialog to its next state change
    out = {"reachable": True, "why": "attached to Bluehill", "state": st.get("state"),
           "sample_open": st.get("sample_open"), "tested": st.get("tested"),
           "values": {n: [ch[n].get("value"), ch[n].get("unit")] for n in SHOWN if n in ch and "value" in ch[n]},
           "dialogs": [str(d) for d in st.get("dialogs") or []],
           "dialog": now.get("text") if isinstance(now, dict) else None}  # None clears the window's row (R8)
    return out


def verbs(lk=None, shown: dict | None = None) -> dict:
    """What the bridge does: `ping`, `snapshot`, and Bluehill's ops passed to `lk` (default: link()). A failure is
    an answer, in Bluehill's words. `status` and `read` publish what they read (labt's ctx.publish); `shown`: the
    values last shown, shared with the watcher, so a read of some channels keeps the others in the window."""
    from lab_translator import bridge
    from . import instrument
    from .bluehill import ALLOWANCE_S, OPS, BluehillError
    lk = link() if lk is None else lk
    shown = {} if shown is None else shown

    def ping(ctx):
        return {"pong": time.time(), "version": __version__, "mode": config.mode()}

    def publish(ctx, name, args, result):
        try:
            if name == "status" and isinstance(result, dict):
                sm = summary(result)
                if args.get("values", True):
                    shown.update(sm["values"])
                ctx.publish({**sm, "values": dict(shown)})
            elif name == "read" and isinstance(result, dict):
                vals = {v.get("name"): [v.get("value"), v.get("unit")] for v in result.get("values") or []
                        if v.get("name") in SHOWN}
                if vals:
                    shown.update(vals)
                    ctx.publish({"values": dict(shown), "state": result.get("state")})
        except Exception:  # noqa: BLE001 - the window's view never fails a verb
            pass

    def op(name):
        def fn(ctx):
            try:
                r = lk.call(name, ctx.args, timeout_s=max(1.0, ctx.remaining() - 1.0))
            except BluehillError as ex:
                return {"ok": False, "error": str(ex), "code": ex.code}
            publish(ctx, name, ctx.args, r)
            if isinstance(r, dict):                 # flat, as the template's verbs answer (labt's guards read it so)
                return {**r, "ok": True, "reachable": True}
            return {"ok": True, "result": r}
        return fn

    def snapshot(ctx):
        inst = instrument.Instron(lk, simulated=config.simulated())
        return {"snapshot": inst.snapshot(), "dialogs": inst.dialogs()}

    out = {"ping": bridge.Verb(ping, 5, tier=0, doc="a round trip: nothing touched"),
           "snapshot": bridge.Verb(snapshot, 60, tier=0, doc="everything Bluehill shows, and its dialogs")}
    out.update({name: bridge.Verb(op(name), ALLOWANCE_S[name], tier=1 if name in CHANGES else 0,
                                  doc=f"Bluehill: {name}") for name in OPS})
    return out


def watcher(lk, shown: dict | None = None):
    """labt's watcher's function: Bluehill's state, the sample, force and displacement (a brief status: no process
    scan, only SHOWN), every WATCH_S while no verb runs; a failure is a reading too ({reachable: false, why})."""
    from .bluehill import BluehillError

    def look() -> dict:
        try:
            sm = summary(lk.call("status", {"values": True, "brief": True, "channels": list(SHOWN), "events": 10},
                                 timeout_s=25))
        except BluehillError as ex:
            return {"reachable": False, "why": str(ex), "code": ex.code}
        if shown is not None:
            shown.update(sm["values"])
        return sm
    return look


def info() -> dict:
    """Before the watcher's first reading (its readings go over this in the heartbeat)."""
    return {"reachable": None, "why": "not looked at yet", "dialogs": []}


def make(sim: bool | None = None, kind: str = "console"):
    """The bridge, its verbs on the helper instrument.local() keeps, and labt's watcher on it."""
    from lab_translator import bridge
    if sim:
        import os
        os.environ["INSTRONT_MODE"] = "sim"
    lk, shown = link(), {}
    b = bridge.Bridge("instront", verbs(lk, shown), config.bridge_dir(), version=__version__, info=info,
                      dialogs=lambda: [], watch=watcher(lk, shown), every_s=WATCH_S, mode="sim" if config.simulated() else "bluehill", kind=kind)
    b.link = lk
    return b


def host():
    """The bridge as the session window hosts it (labt's bridge.Host): ending waits for a running request, then
    releases Bluehill's one API connection (instrument.close, labt's on_end)."""
    from lab_translator import bridge
    from lab_translator.lock import InstrumentLock
    from . import instrument
    return bridge.Host(make(kind="session"), holding=lambda: InstrumentLock(config.lock_path()).holder(),
                       on_end=instrument.close)


def serve(sim: bool | None = None, out=print) -> int:
    """`instront bridge`: serve in this process until Ctrl+C, or the setup's request to end (a running request first
    finishes: labt's end_when_free)."""
    from lab_translator import bridge
    from lab_translator.lock import InstrumentLock
    from .runner import LIFE
    b = make(sim)
    try:
        return bridge.main_serve(b, lifecycle=LIFE, holding=lambda: InstrumentLock(config.lock_path()).holder(),
                                 out=out, start_hint="")
    finally:
        from . import instrument
        instrument.close()


def command() -> tuple[str, str]:
    """The session window's command for a scheduled task: pythonw beside this Python (no console) if there is one."""
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return str(w if w.exists() else exe), "-m instron_translator.cli session --minimized"


class Link:
    """The bridge's verbs from anywhere (any session, over SSH), through its folder."""

    def __init__(self, folder: Path | None = None):
        from lab_translator import bridge
        self.client = bridge.Client("instront", folder or config.bridge_dir(), start_hint=START_HINT)

    def call(self, verb: str, args: dict | None = None, timeout_s: float = 30.0) -> dict:
        """The verb's result; labt's BridgeError when the bridge is not running, too slow, or answers an error."""
        return self.client.call(verb, args or {}, timeout_s=timeout_s, late_s=10)

    def heartbeat(self) -> dict:
        hb = self.client.heartbeat()
        ok, why = self.client.alive(hb)
        return {"alive": ok, "why": why, **{k: hb.get(k) for k in ("version", "mode", "pid", "state", "verb",
                                                                   "age_s", "instrument")}}
