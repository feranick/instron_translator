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

Verbs: `ping` (a round trip, nothing touched) and Bluehill's ops (`hello`, `status`, `read`, `results`, `units`),
each passed to the helper (or to SimBluehill in sim mode); a failure is an answer ({ok: false, error, code}: Bluehill's
own words), never a crash of the bridge. All tier 0: nothing here sets or moves. A watcher asks Bluehill's status
every WATCH_S while the bridge is idle, so the heartbeat (`info`) and the session window show Bluehill's state, the
sample, force and displacement, and a dialog waiting, without the window ever calling Bluehill (labt's sessionui).
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

from . import __version__, config

TASK = "instront session"
START_HINT = ("open the session window at the PC, in the account where Bluehill runs (Start > instront > "
              "instront session), or from SSH with `instront bridge start` while that account is logged on")
WATCH_S = 5.0                       # Bluehill's status, while the bridge is idle
SHOWN = ("Force", "Displacement")   # the channels the heartbeat (and the session window) carries


def link(sim: bool | None = None):
    """What the bridge's verbs talk to: the Bluehill helper (a child process), or the simulated Bluehill."""
    from . import bluehill
    sim = config.simulated() if sim is None else sim
    return bluehill.SimBluehill() if sim else bluehill.HelperProcess(log=config.bridge_dir() / "helper.log")


def verbs(lk) -> dict:
    """What the bridge does: `ping`, and Bluehill's ops passed to `lk`. A failure is an answer, in Bluehill's words."""
    from lab_translator import bridge
    from .bluehill import ALLOWANCE_S, OPS, BluehillError

    def ping(ctx):
        return {"pong": time.time(), "version": __version__, "mode": config.mode()}

    def op(name):
        def fn(ctx):
            try:
                return {"ok": True, "result": lk.call(name, ctx.args, timeout_s=max(1.0, ctx.remaining() - 1.0))}
            except BluehillError as ex:
                return {"ok": False, "error": str(ex), "code": ex.code}
        return fn

    out = {"ping": bridge.Verb(ping, 5, tier=0, doc="a round trip: nothing touched")}
    out.update({name: bridge.Verb(op(name), ALLOWANCE_S[name], tier=0, doc=f"Bluehill: {name}") for name in OPS})
    return out


class Watch:
    """Bluehill's status every WATCH_S while the bridge is idle, kept for `info` (the heartbeat): never on the
    heartbeat's thread (an op would wait behind a running verb and leave the heartbeat stale)."""

    def __init__(self, lk):
        self.lk, self.last = lk, {"reachable": None, "why": "not looked at yet"}

    def summary(self, st: dict) -> dict:
        ch = {c.get("name"): c for c in st.get("channels") or []}
        dialogs = [e for e in st.get("events") or [] if e.get("event") == "dialog"]
        out = {"reachable": True, "why": "attached to Bluehill", "state": st.get("state"),
               "sample_open": st.get("sample_open"), "tested": st.get("tested"), "at": round(time.time(), 1),
               "values": {n: [ch[n].get("value"), ch[n].get("unit")] for n in SHOWN if n in ch}}
        if dialogs:
            out["dialog"] = dialogs[-1].get("text")
        return out

    def look(self) -> dict:
        from .bluehill import BluehillError
        try:
            self.last = self.summary(self.lk.call(
                "status", {"values": True, "brief": True, "channels": list(SHOWN), "events": 10}, timeout_s=25))
        except BluehillError as ex:
            self.last = {"reachable": False, "why": str(ex), "code": ex.code, "at": round(time.time(), 1)}
        return self.last

    def run(self, b) -> None:
        while not b.stopped.is_set():
            if b.state == "idle":
                try:
                    self.look()
                except Exception as ex:  # noqa: BLE001 - the watcher never ends the bridge
                    self.last = {"reachable": False, "why": f"{type(ex).__name__}: {ex}"[:300]}
            b.stopped.wait(WATCH_S)

    def info(self) -> dict:
        return dict(self.last)


def make(sim: bool | None = None, kind: str = "console"):
    """The bridge with its link and its watcher (started with it)."""
    from lab_translator import bridge
    if sim:
        import os
        os.environ["INSTRONT_MODE"] = "sim"
    lk = link()
    watch = Watch(lk)
    b = bridge.Bridge("instront", verbs(lk), config.bridge_dir(), version=__version__, info=watch.info,
                      mode="sim" if config.simulated() else "bluehill", kind=kind)
    b.link, b.watcher = lk, watch
    threading.Thread(target=watch.run, args=(b,), name="instront-bridge-watch", daemon=True).start()
    return b


def host():
    """The bridge as the session window hosts it (labt's bridge.Host): ending waits for a running request and closes
    the Bluehill helper so Bluehill's one API slot is freed cleanly."""
    from lab_translator import bridge
    from lab_translator.lock import InstrumentLock

    class _Host(bridge.Host):
        def stop(self, timeout: float = 5.0) -> bool:
            try:
                return super().stop(timeout)
            finally:
                self.bridge.link.close()

        def end_when_free(self, timeout: float = bridge.END_WAIT_S) -> bool:
            try:
                return super().end_when_free(timeout)
            finally:
                self.bridge.link.close()

    return _Host(make(kind="session"), holding=lambda: InstrumentLock(config.lock_path()).holder())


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
        b.link.close()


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
