"""instrument.py: the Instron itself: the few verbs instront needs, the same for the real one and the simulator.

The Instron is driven by Bluehill Universal; instront reaches Bluehill through its API (bluehill.py: a helper in
Bluehill's desktop session, behind labt's bridge). `Instron` holds what the verbs mean (which channels, how often, what
a result is) over a `link` that answers Bluehill's ops. So the simulator runs every line here but the link.

Two ways to it (labt's template): `local()`, the Instron over the helper itself, which only the bridge uses (in
Bluehill's session; Bluehill takes one API client at a time, so one helper, kept here, released by `close()` when the
bridge stops); `connect()`, what the CLI, the MCP server and the runner use: the Instron over the bridge
(bluehill.BridgeLink). A bridge verb never calls `connect()`: that would be the bridge calling itself. In sim mode both
are the Instron over `SimBluehill` (any computer, no bridge).

What it does (planning.md 7): live readings, the results of the open sample, a sample opened from a method or a saved
one continued, a sample's and its specimens' settings (each read back), a save, a channel balanced. Nothing moves:
every test and Bluehill's dialogs stay with the operator, at the frame and in Bluehill.
"""
from __future__ import annotations

import math
import statistics
import time

from . import bluehill, config
from .bluehill import BluehillError


class Stopped(Exception):
    """STOP arrived while the instrument acted."""


class NotPossible(Exception):
    """The study cannot be done in Bluehill's state now (no sample open, a test running, no such channel): the
    study ends incomplete with the reason; the request goes on."""


# Bluehill's own refusals that say what to do (the study cannot run now) rather than that the link failed
STATE_CODES = {"SampleNotOpen", "TestIsRunning", "ChannelDoesNotExist", "ChannelIsNotValid", "SpecimenDoesNotExist",
               "BluehillLocked", "NoUser",
               # what Bluehill refuses of a load, a setting or a save (its EnumAPIErrors; instront's FileExists)
               "SampleNotClosed", "MethodNotOpen", "MethodNotClosed", "MethodDoesNotExist", "SampleDoesNotExist",
               "FileNotFound", "FileExists", "ParameterIsReadOnly", "ParameterDoesNotExist", "IncorrectValueType",
               "OptionNotAvailable", "InsufficientPrivileges", "MaxSpecimensExceeded", "UnknownUnit"}
WHICH = {"results": "ResultsOnly", "statistics": "StatisticsOnly", "both": "ResultsAndStatistics"}
READINGS_KEPT = 600                     # a long read keeps this many readings (evenly spaced); the stats use them all


class Instron:
    """The verbs instront uses, over a link to Bluehill (bluehill.HelperProcess in the bridge, bluehill.BridgeLink
    elsewhere, or bluehill.SimBluehill)."""

    VOLATILE = ("at", "events", "events.*")        # snapshot keys that change by themselves: not compared

    def __init__(self, link, simulated: bool = False):
        self.link, self.simulated = link, simulated

    def _call(self, op: str, args: dict | None = None, timeout_s: float = 30.0):
        try:
            return self.link.call(op, args or {}, timeout_s=timeout_s)
        except BluehillError as ex:
            if ex.code in STATE_CODES:
                raise NotPossible(str(ex)) from ex
            raise

    def status(self) -> dict:
        """The instrument now: whether it can be reached; Bluehill's state, the sample, every physical channel with
        its value and unit (as Bluehill shows it), the dialog Bluehill shows now (`dialog_open`, with a warning), and
        its recent events (dialogs, states)."""
        out = {"simulated": self.simulated}
        try:
            st = self.link.call("status", {"values": True}, timeout_s=30)
        except BluehillError as ex:
            st = {"reachable": False, "why": str(ex), "code": ex.code}
        if isinstance(self.link, bluehill.BridgeLink):
            out["bridge"] = self.link.heartbeat()           # after the op: what the bridge says now
        if st.get("reachable") is False:
            return {**out, **st}
        now = st.get("dialog_open")
        out.update(reachable=True, state=st.get("state"), sample_open=st.get("sample_open"),
                   tested=st.get("tested"), specimen_under_test=st.get("specimen_under_test"),
                   channels=[{k: c.get(k) for k in ("name", "value", "unit", "type", "error") if k != "error" or c.get(k)}
                             for c in st.get("channels", [])],
                   bluehill={k: st.get(k) for k in ("locked", "security", "user", "api_assembly", "helper")},
                   events=(st.get("events") or [])[-10:])
        if isinstance(now, dict):           # until Bluehill's next state change (planning.md 6.5); older ones: events
            out["dialog_open"] = now
            out["warnings"] = [f"Bluehill shows a dialog (since {now.get('t')}): {now.get('text')}; the operator "
                               "answers it in Bluehill"]
        return out

    def snapshot(self) -> dict:
        """Everything Bluehill shows that a request could change, read only (labt's runner compares it before and
        after a request; `diagnostics` and `instront probe` return it): its state, the sample, locked, security, the
        user, and each channel by name with its unit. No live values: they change by themselves."""
        st = self.link.call("status", {"values": False}, timeout_s=30)
        return {"reachable": True, "state": st.get("state"), "sample_open": st.get("sample_open"),
                "tested": st.get("tested"), "specimen_under_test": st.get("specimen_under_test"),
                "locked": st.get("locked"), "security": st.get("security"), "user": st.get("user"),
                "channels": {c.get("name"): c.get("unit") for c in st.get("channels") or []}}

    def dialogs(self) -> list:
        """Bluehill's open dialogs, which labt's runner and bridge refuse to send commands into: the `dialogs` of
        Bluehill's status, which the real helper leaves empty; the simulator fills it (sim_set(dialogs=[...])), so
        labt's guards run. Bluehill's API calls back when a dialog opens (the helper answers it None: it stays the
        operator's), never when it closes: the helper takes the next state change as its end (`dialog_open`, shown
        in status's warnings and the window's "Bluehill asks"). That is not used to refuse requests: a dialog
        answered with no change of state (Cancel?) would refuse every read until the next one (TESTING.md R8), and a
        read sends nothing into Bluehill."""
        try:
            st = self.link.call("status", {"values": False, "brief": True, "channels": ["-"], "events": 0},
                                timeout_s=20)
        except BluehillError:
            return []                       # not reachable: status() says so; no dialog known
        return [str(d) for d in st.get("dialogs") or []]

    def read(self, channels: list[str] | None, seconds: float, every_s: float, stopped) -> dict:
        """Live readings of `channels` (default: every physical one), each `every_s` for `seconds` (0: one reading):
        each channel's unit, count, last, mean, std, min, max; the readings themselves (up to READINGS_KEPT); and,
        for two readings or more, the plot labt's runner turns into the study's page (readings.plot). After each
        reading the live record the view window draws (readings.write_live)."""
        from . import readings
        t0 = time.monotonic()
        rows, units, states, errors = [], {}, set(), {}
        expected = int(seconds // every_s) + 1 if every_s > 0 else 1
        try:
            self._readings(channels, seconds, every_s, stopped, t0, rows, units, states, errors, expected)
        finally:
            readings.write_live(rows, units, expected, live=False)
        stats = {}
        for name, unit in units.items():
            ok = [float(v) for x in rows
                  if isinstance(v := x.get(name), (int, float)) and not isinstance(v, bool) and math.isfinite(v)]
            stats[name] = {"unit": unit, "n": len(ok), "last": ok[-1] if ok else None,
                           **({"mean": statistics.fmean(ok), "std": statistics.stdev(ok) if len(ok) > 1 else 0.0,
                               "min": min(ok), "max": max(ok)} if ok else {}),
                           **({"error": errors[name]} if name in errors else {})}
        kept = readings._thin(rows, READINGS_KEPT)
        out = {"channels": stats, "readings": kept, "readings_total": len(rows),
               "seconds": round(time.monotonic() - t0, 2), "bluehill_state": sorted(s for s in states if s)}
        if errors:
            out["warnings"] = [f"{n} could not be read ({e}): its values are missing; the other channels were read"
                               for n, e in errors.items()]
        p = readings.plot(rows, units, every_s, seconds)
        if p:
            out["plot"] = p                     # labt's runner: the study's page, plot_file (the data in the page)
        return out

    def _readings(self, channels, seconds, every_s, stopped, t0, rows, units, states, errors, expected) -> None:
        from . import readings
        n, last_live = 0, -readings.LIVE_LONG_S
        while True:
            if stopped():
                raise Stopped("STOP while reading")
            r = self._call("read", {"channels": list(channels or [])}, timeout_s=20)
            now = time.monotonic()
            t = round(now - t0, 3)
            states.add(r.get("state"))
            row = {"t_s": t}
            for v in r.get("values", []):
                row[v["name"]] = v.get("value")
                units[v["name"]] = v.get("unit")
                if v.get("error"):                  # this channel could not be read now; the others were
                    errors[v["name"]] = v["error"]
            rows.append(row)
            if len(rows) <= readings.LIVE_FULL_ROWS or now - last_live >= readings.LIVE_LONG_S:
                readings.write_live(rows, units, expected, live=True)
                last_live = now
            n += 1
            nxt = n * every_s
            if nxt > seconds + 1e-9:
                break
            while time.monotonic() - t0 < nxt:
                if stopped():
                    raise Stopped("STOP while reading")
                time.sleep(min(0.05, max(0.0, nxt - (time.monotonic() - t0))))

    def results(self, table: int, which: str) -> dict:
        """The results table of the sample open in Bluehill: as Bluehill shows it (`formatted`, its first row the
        headings), its values (`values`, unformatted), and each tested specimen's label, end and exclusion."""
        r = self._call("results", {"table": int(table), "which": WHICH[which]}, timeout_s=80)
        fmt = r.get("formatted") or []
        head = fmt[0] if fmt and all(isinstance(c, str) for c in fmt[0]) else None
        return {"bluehill_state": r.get("state"), "tested": r.get("tested"), "table": r.get("table"),
                "which": which, "columns": head, "formatted": fmt, "values": r.get("values") or [],
                "specimens": r.get("specimens") or []}

    # ---- what changes Bluehill (planning.md 7): nothing here moves the frame; each answers what Bluehill says after it

    def load(self, path, sample: bool = False) -> dict:
        """A new sample from the method at `path` (Bluehill's CreateSample), or the saved sample continued
        (ContinueSample); Bluehill's state after it (ReadyToStartTest: ready for the operator's test)."""
        r = self._call("continue_sample" if sample else "create_sample", {"path": str(path), "wait_s": 20},
                       timeout_s=80)
        return {"bluehill_state": r.get("state"), "ready_to_test": r.get("ready_to_test"), "tested": r.get("tested")}

    def set_params(self, specimen: int, items: list[dict]) -> list[dict]:
        """Each {type, id, value, unit} set in Bluehill for `specimen` (0: the sample's and the default specimen's),
        in order, each read back. The first Bluehill refuses ends it: NotPossible, saying which were set before it."""
        r = self._call("set_params", {"params": [{**i, "specimen": int(specimen)} for i in items]},
                       timeout_s=10 + 5 * len(items))
        done = r.get("params") or []
        if r.get("failed"):
            f = r["failed"]
            before = ", ".join(f"{d.get('id')} = {d.get('value')}" for d in done) or "none"
            raise NotPossible(f"{f.get('id')}: {f.get('error')} (set before it, and read back: {before}; the ones "
                              "after it not touched)")
        return done

    def choices(self, param: str) -> list[dict]:
        """A choice parameter's choices in the open sample: [{index, choice}]."""
        return self._call("list_items", {"id": param}, timeout_s=20)

    def save(self, path) -> dict:
        """The open sample saved at `path` (Bluehill's SaveSample); never over a file."""
        r = self._call("save_sample", {"path": str(path)}, timeout_s=80)
        return {"saved": bool(r.get("saved")), "bluehill_state": r.get("state")}

    def balance(self, channel: str) -> dict:
        """Bluehill's balance of `channel` (its reading set to zero), and the channel read after it."""
        r = self._call("balance", {"measurement": channel}, timeout_s=50)
        after = self._call("read", {"channels": [channel]}, timeout_s=20)
        v = next(iter(after.get("values") or []), {})
        return {"bluehill_state": r.get("state"), "after": {"value": v.get("value"), "unit": v.get("unit")}}

    def stop_now(self) -> None:
        """Nothing of instront's moves: STOP ends a read between two readings, and a request between two studies."""

    def restore(self, before: dict) -> dict:
        """Nothing is put back: a loaded sample, the settings and a save are what the request was for (the runner's
        left_changed then lists what differs in Bluehill, the request's own changes among them)."""
        return {"changed": "nothing put back: what instront set in Bluehill stays (left_changed lists what differs)"}


_HELPER = None                          # the helper local() keeps: Bluehill's one API connection


def local() -> Instron:
    """The Instron over the helper (in the bridge, in Bluehill's session), or over the simulated Bluehill."""
    global _HELPER
    if config.simulated():
        return Instron(bluehill.SimBluehill(), simulated=True)
    if _HELPER is None:
        _HELPER = bluehill.HelperProcess(log=config.bridge_dir() / "helper.log")
    return Instron(_HELPER)


def close() -> None:
    """Release Bluehill's one API connection (labt's Host calls it once the bridge stopped): the helper quits; a
    later local() starts a new one."""
    global _HELPER
    h, _HELPER = _HELPER, None
    if h is not None:
        h.close()


def connect() -> Instron:
    """The Instron through the bridge in Bluehill's session, or the simulated Bluehill in sim mode."""
    if config.simulated():
        return Instron(bluehill.SimBluehill(), simulated=True)
    return Instron(bluehill.BridgeLink())
