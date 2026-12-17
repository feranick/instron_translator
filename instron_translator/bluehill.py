"""bluehill.py: how instront reaches Bluehill Universal: its API, through a helper, in Bluehill's desktop session.

Bluehill's API (Bluehill.API.dll: x86, .NET Framework 4.7.2, WCF over net.pipe) attaches only to the Bluehill running
in the same desktop session (DEVELOPMENT.md, 2026-12-10). So:

  instront (CLI, MCP server, runner; over SSH too)
     -> labt's bridge (bridge.py: in the session window, in Bluehill's desktop session; files in its folder)
        -> the helper (helper/BluehillHelper.cs, built on the PC with the .NET Framework's csc.exe; JSON lines)
           -> Bluehill.API.dll -> Bluehill

Every link speaks the same ops (`hello`, `status`, `read`, `results`, `units`): the helper answers them from Bluehill,
`SimBluehill` from a file (INSTRONT_MODE=sim), the bridge passes them on. An op's failure is an answer
(`BluehillError`, with Bluehill's own error name when it gave one), never a crash of the bridge.

  INSTRONT_BLUEHILL_DIR   the folder of Bluehill.API.dll (default: Program Files (x86)\\Instron\\Bluehill Universal\\bin)
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import queue
import random
import subprocess
import sys
import threading
import time
from importlib import resources
from pathlib import Path

from lab_translator import store

from . import config

OPS = ("hello", "status", "read", "results", "units", "create_sample", "continue_sample", "save_sample", "get_params",
       "set_params", "list_items", "balance")
HELPER_NAME = "instront-bluehill.exe"


class BluehillError(RuntimeError):
    """An op Bluehill (or the way to it) could not do; `code`: Bluehill's EnumAPIErrors name, or instront's own
    (BluehillNotRunning, BridgeNotRunning, HelperNotBuilt, NoAnswer...)."""

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.code = code


# ==================================================================== the helper: built and run on the PC
def api_dir() -> Path:
    v = os.environ.get("INSTRONT_BLUEHILL_DIR", "").strip()
    if v:
        return Path(v)
    pf86 = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
    return Path(pf86) / "Instron" / "Bluehill Universal" / "bin"


def csc_path() -> Path:
    """The .NET Framework 4.x compiler, on every Windows PC with the framework (C# 5)."""
    return Path(os.environ.get("WINDIR", r"C:\Windows")) / "Microsoft.NET" / "Framework" / "v4.0.30319" / "csc.exe"


def helper_source() -> bytes:
    return resources.files("instron_translator").joinpath("helper", "BluehillHelper.cs").read_bytes()


def helper_key() -> str:
    """The helper's identity: this source and this Bluehill.API.dll (a new instront or a new Bluehill: a new helper)."""
    dll = api_dir() / "Bluehill.API.dll"
    h = hashlib.sha256(helper_source())
    try:
        st = dll.stat()
        h.update(f"{dll}|{st.st_size}|{int(st.st_mtime)}".encode())
    except OSError:
        h.update(str(dll).encode())
    return h.hexdigest()[:12]


def installed_root() -> Path:
    """Where the installer builds the helper for every account: <install>/helper, beside the bundled Python."""
    return Path(sys.prefix).parent / "helper"


def helper_exe(root: Path | None = None) -> Path:
    """The helper for this source and DLL: under `root` if given; else the installer's if it built this one, else
    this account's (~/instront/helper), built or not."""
    if root is not None:
        return Path(root) / helper_key() / HELPER_NAME
    installed = installed_root() / helper_key() / HELPER_NAME
    return installed if installed.exists() else config.home() / "helper" / helper_key() / HELPER_NAME


def compile_command(src: Path, exe: Path, dll: Path, csc: Path | None = None) -> list[str]:
    return [str(csc or csc_path()), "/nologo", "/utf8output", "/target:exe", "/platform:x86", "/optimize+", f"/out:{exe}",
            "/r:System.ServiceModel.dll", "/r:System.Runtime.Serialization.dll", "/r:System.Web.Extensions.dll",
            f"/r:{dll}", str(src)]


def build(force: bool = False, root: Path | None = None) -> dict:
    """Compile the helper (Windows, at the PC): {ok, exe, built, output}. Nothing to do when it is there. root: the
    folder to build under (the installer: <install>/helper); default this account's."""
    exe = helper_exe(root) if root is not None else helper_exe()
    if exe.exists() and not force:
        return {"ok": True, "exe": str(exe), "built": False}
    if root is None and exe.parent.parent == installed_root():
        exe = config.home() / "helper" / helper_key() / HELPER_NAME      # --force: this account's, not Program Files
    dll, csc = api_dir() / "Bluehill.API.dll", csc_path()
    if not dll.exists():
        return {"ok": False, "exe": str(exe), "errors": [f"Bluehill's API is not at {dll}: install Bluehill Universal, "
                                                         "or set INSTRONT_BLUEHILL_DIR to its bin folder"]}
    if not csc.exists():
        return {"ok": False, "exe": str(exe), "errors": [f"the .NET Framework 4 compiler is not at {csc}"]}
    exe.parent.mkdir(parents=True, exist_ok=True)
    src = exe.parent / "BluehillHelper.cs"
    src.write_bytes(helper_source())
    p = subprocess.run(compile_command(src, exe, dll, csc), capture_output=True, text=True, timeout=120,
                       encoding="utf-8", errors="replace",          # csc writes UTF-8 with /utf8output
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    out = (p.stdout + p.stderr).strip()
    if p.returncode != 0 or not exe.exists():
        return {"ok": False, "exe": str(exe), "errors": [f"csc failed ({p.returncode})"], "output": out[-4000:]}
    return {"ok": True, "exe": str(exe), "built": True, "output": out[-2000:]}


class HelperProcess:
    """The helper as a child process: one op at a time, each answered within its time or the helper is restarted
    (a hung WCF call must not hold the bridge). `command`: the helper's command line (tests give a fake one)."""

    def __init__(self, command: list[str] | None = None, log: Path | None = None):
        self.command, self.log = command, log
        self.p: subprocess.Popen | None = None
        self.answers: queue.Queue = queue.Queue()
        self.ids = itertools.count(1)
        self.lock = threading.Lock()
        self.started_at: float | None = None
        self.last: dict | None = None           # the last op: {op, ok, why, t} (the bridge's heartbeat says it)

    def _cmd(self) -> list[str]:
        if self.command:
            return list(self.command)
        b = build()
        if not b["ok"]:
            raise BluehillError("the Bluehill helper could not be built: " + "; ".join(b["errors"])
                                + (f"\n{b.get('output', '')}" if b.get("output") else ""), "HelperNotBuilt")
        return [b["exe"], str(api_dir())]

    def _start(self) -> None:
        self.answers = queue.Queue()
        self.p = subprocess.Popen(self._cmd(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  text=True, encoding="utf-8", bufsize=1,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.started_at = time.time()
        p, answers = self.p, self.answers
        threading.Thread(target=self._read, args=(p, answers), daemon=True).start()
        threading.Thread(target=self._errors, args=(p,), daemon=True).start()

    @staticmethod
    def _read(p, answers) -> None:
        for line in p.stdout:
            line = line.strip()
            if line:
                try:
                    answers.put(json.loads(line))
                except ValueError:
                    answers.put({"id": None, "ok": False, "error": f"not JSON from the helper: {line[:200]}"})
        answers.put(None)                       # the helper ended

    def _errors(self, p) -> None:
        for line in p.stderr:
            if self.log:
                try:
                    with open(self.log, "a", encoding="utf-8") as f:
                        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} helper: {line.rstrip()}\n")
                except OSError:
                    pass

    def alive(self) -> bool:
        return self.p is not None and self.p.poll() is None

    def kill(self) -> None:
        if self.p is not None:
            try:
                self.p.kill()
                self.p.wait(timeout=5)
            except (OSError, subprocess.SubprocessError):
                pass
        self.p = None

    def call(self, op: str, args: dict | None = None, timeout_s: float = 30.0):
        try:
            out = self._call(op, args, timeout_s)
        except BluehillError as ex:
            self.last = {"op": op, "ok": False, "why": str(ex)[:300], "t": round(time.time(), 1)}
            raise
        self.last = {"op": op, "ok": True, "why": "the last op was answered", "t": round(time.time(), 1)}
        return out

    def _call(self, op: str, args: dict | None, timeout_s: float):
        with self.lock:
            if not self.alive():
                self._start()
            rid = next(self.ids)
            try:
                self.p.stdin.write(json.dumps({"id": rid, "op": op, "args": args or {}}) + "\n")
                self.p.stdin.flush()
            except OSError as ex:
                self.kill()
                raise BluehillError(f"the Bluehill helper ended ({ex}): the next op starts it again", "HelperEnded")
            end = time.monotonic() + timeout_s
            while True:
                left = end - time.monotonic()
                if left <= 0:
                    self.kill()                 # a call that hangs: start afresh next time
                    raise BluehillError(f"no answer from Bluehill to {op} within {timeout_s:.0f} s (the helper was "
                                        "restarted): is Bluehill busy or showing a dialog?", "NoAnswer")
                try:
                    a = self.answers.get(timeout=left)
                except queue.Empty:
                    continue
                if a is None:
                    self.kill()
                    raise BluehillError("the Bluehill helper ended: the next op starts it again", "HelperEnded")
                if a.get("id") == rid:
                    break
        if not a.get("ok"):
            raise BluehillError(a.get("error") or "failed", a.get("api_error"))
        return a.get("result")

    def close(self) -> None:
        if self.alive():
            try:
                self.call("quit", timeout_s=5)
            except BluehillError:
                pass
        self.kill()


# ==================================================================== the simulated Bluehill (any computer)
SIM_CHANNELS = [("Displacement", "Millimeters", "Displacement", 1), ("Force", "KiloNewtons", "Force", 2),
                ("Time", "Seconds", "Time", 0), ("Digital Strain 2", "Percent", "Strain2", 3),
                ("Digital Strain 1", "Percent", "Strain1", 4)]
# what Bluehill answered at the PC for a strain while the video extensometer could not be reached (2026-12-12)
SIM_NO_EXTENSOMETER = "Bluehill: UnknownError: Error in Console: StartTest. The units may be incorrect."
STRAINS = ("Digital Strain 2", "Digital Strain 1")
SIM_DEFAULT = {
    "running": True, "state": "ReadyToStartTest", "displacement_mm": 116.24, "force_kN": -0.024,
    "extensometer": True,                       # False: the strains fail, as at the PC without the video extensometer
    "specimens": [
        {"label": "A1", "max_force_kN": 4.912, "strain_at_max_pct": 12.31, "modulus_MPa": 2104.5},
        {"label": "A2", "max_force_kN": 5.034, "strain_at_max_pct": 11.87, "modulus_MPa": 2131.2},
        {"label": "A3", "max_force_kN": 4.871, "strain_at_max_pct": 12.95, "modulus_MPa": 2089.9},
    ],
}
NO_SAMPLE = ("BluehillStarting", "BluehillHome", "BluehillClosing", "SampleClosed", "SecurityLogInRequest")


def sim_path() -> Path:
    return config.out_dir() / "sim_bluehill.json"


def sim_set(**changes) -> dict:
    """Change the simulated Bluehill (tests, and `instront` in sim mode): state, running, specimens..."""
    s = {**SIM_DEFAULT, **(store.read_json(sim_path()) or {}), **changes}
    sim_path().parent.mkdir(parents=True, exist_ok=True)
    store.write_json(sim_path(), s)
    return s


class SimBluehill:
    """The helper's ops answered from out/sim_bluehill.json, with Bluehill's own state names and errors."""

    def __init__(self):
        self.t0 = time.time()

    def _s(self) -> dict:
        return {**SIM_DEFAULT, **(store.read_json(sim_path()) or {})}

    def _values(self, s) -> dict:
        r = random.Random()
        return {"Displacement": s["displacement_mm"] + r.gauss(0, 0.0005), "Force": s["force_kN"] + r.gauss(0, 0.002),
                "Time": 0.0, "Digital Strain 2": r.gauss(0, 0.001), "Digital Strain 1": r.gauss(0, 0.001)}

    def _up(self, s) -> None:
        if not s.get("running"):
            raise BluehillError("Bluehill is not running in this desktop session: open Bluehill Universal at the PC",
                                "BluehillNotRunning")

    def call(self, op: str, args: dict | None = None, timeout_s: float = 30.0):
        args, s = args or {}, self._s()
        if op == "hello":
            return {"helper": "sim", "api_assembly": "4.43.31535.0 (simulated)", "bluehill_pids": [4242] if s.get(
                "running") else [], "connected": bool(s.get("running")), "x86": True}
        if op == "units":
            return ["InvalidUnit", "NoUnit", "Percent", "Seconds", "Millimeters", "Newtons", "KiloNewtons"]   # 463 at the PC
        self._up(s)
        state, sample = s["state"], s["state"] not in NO_SAMPLE
        if op == "status":
            v = self._values(s)
            off = not s.get("extensometer", True)
            wanted = {str(x).lower() for x in (args.get("channels") or [])}
            chans = [row for row in SIM_CHANNELS if not wanted or row[0].lower() in wanted]
            out = {"helper": "sim", "connected": True, "state": state, "sample_open": sample,
                   "events": list(s.get("events") or [])[-int(args.get("events", 20)):],     # sim_set(events=...)
                   "dialogs": list(s.get("dialogs") or []),     # open ones: only the simulator knows (Instron.dialogs)
                   "dialog_open": s.get("dialog_open"),        # the helper's current dialog: sim_set(dialog_open={...})
                   "channels": [{"name": n, "unit": u, "type": t, "channel": c,
                                 **(({"value": None, "error": SIM_NO_EXTENSOMETER} if off and n in STRAINS
                                     else {"value": v[n]}) if args.get("values", True) else {})}
                                for n, u, t, c in chans]}
            if not args.get("brief"):
                out.update(locked=False, security=False, user="")
            if sample:
                out["tested"] = len(s["specimens"])
                if not args.get("brief"):
                    out["specimen_under_test"] = len(s["specimens"]) + 1
            return out
        if op == "read":
            names = {n.lower(): (n, u) for n, u, *_ in SIM_CHANNELS}
            wanted = list(args.get("channels") or [n for n, *_ in SIM_CHANNELS])
            missing = [w for w in wanted if w.lower() not in names]
            if missing:
                raise BluehillError(f"no channel {', '.join(missing)} in Bluehill now; it has "
                                    f"{', '.join(n for n, *_ in SIM_CHANNELS)}", "ChannelDoesNotExist")
            v = self._values(s)
            now = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
            off = not s.get("extensometer", True)
            out = []
            for w in wanted:
                n, u = names[w.lower()]
                out.append({"name": n, "unit": u, "t": now, **({"value": None, "error": SIM_NO_EXTENSOMETER,
                                                                "api_error": "UnknownError"} if off and n in STRAINS
                                                               else {"value": v[n]})})
            return {"state": state, "values": out}
        if op == "results":
            if not sample:
                raise BluehillError(f"Bluehill shows no sample ({state}): open it in Bluehill (Test > Continue a "
                                    "sample)", "SampleNotOpen")
            if state in ("Testing", "CrossheadReturning"):
                raise BluehillError(f"Bluehill is {state}: read the results once it ends", "TestIsRunning")
            sp = s["specimens"]
            which = str(args.get("which") or "ResultsOnly")
            head = ["Specimen label", "Maximum Force (kN)", "Tensile strain at Maximum Force (%)", "Modulus (MPa)"]
            rows = [[x["label"], x["max_force_kN"], x["strain_at_max_pct"], x["modulus_MPa"]] for x in sp]
            stats = []
            if which != "ResultsOnly" and sp:
                n = len(sp)
                mean = [sum(r[i] for r in rows) / n for i in (1, 2, 3)]
                stats = [["Mean", *mean]]
            body = (rows if which != "StatisticsOnly" else []) + stats
            return {"state": state, "tested": len(sp), "table": int(args.get("table") or 1), "which": which,
                    "specimens": [{"index": i + 1, "label": x["label"], "ended_by_end_condition": True,
                                   "excluded": False} for i, x in enumerate(sp)],
                    "formatted": [head, *[[str(c) if not isinstance(c, float) else f"{c:.3f}" for c in r]
                                          for r in body]] if sp else [],
                    "values": body if sp else []}
        if op in ("create_sample", "continue_sample"):
            path = str(args.get("path") or "")
            if not os.path.isfile(path):
                raise BluehillError(f"no file {path} at this PC", "FileNotFound")
            if sample:
                raise BluehillError(f"Bluehill has a sample open ({state}): the operator saves or closes it in "
                                    "Bluehill first", "SampleNotClosed")
            sim_set(state="ReadyToStartTest", file=path, params={},
                    specimens=[] if op == "create_sample" else SIM_DEFAULT["specimens"])
            return {"path": path, "ready_to_test": True, "state": "ReadyToStartTest",
                    "tested": 0 if op == "create_sample" else len(SIM_DEFAULT["specimens"])}
        if op == "save_sample":
            path = str(args.get("path") or "")
            if not sample:
                raise BluehillError(f"Bluehill shows no sample ({state})", "SampleNotOpen")
            if os.path.exists(path):
                raise BluehillError(f"{path} exists: instront never saves over a file", "FileExists")
            Path(path).write_text('<?xml version="1.0" encoding="UTF-16"?><sample><Preview><Name>Saved by</Name>'
                                  '<Value>the simulator</Value></Preview></sample>', encoding="utf-16")
            return {"path": path, "saved": True, "state": state}
        if op in ("get_params", "set_params"):
            if not sample:
                raise BluehillError(f"Bluehill shows no sample ({state})", "SampleNotOpen")
            params, done, failed = dict(s.get("params") or {}), [], None
            for p in args.get("params") or []:
                key, t = f"{p.get('specimen', 0)}:{p.get('id')}", p.get("type")
                try:
                    if int(p.get("specimen", 0)) > max(len(s["specimens"]) + 1, 1):
                        raise BluehillError(f"Bluehill: SpecimenDoesNotExist, specimen {p.get('specimen')}",
                                            "SpecimenDoesNotExist")
                    if p.get("id") in SIM_READ_ONLY:
                        raise BluehillError(f"Bluehill: ParameterIsReadOnly, setting {p.get('id')}", "ParameterIsReadOnly")
                    if t == "dimension" and p.get("unit") not in SIM_UNITS:
                        raise BluehillError(f"Bluehill has no unit named {p.get('unit')}", "UnknownUnit")
                    if op == "set_params":
                        params[key] = sim_convert(p["value"], p.get("unit"), "Millimeters") \
                            if t == "dimension" and p.get("unit") in SIM_LENGTH else p.get("value")
                    v = params.get(key)
                    if t == "dimension" and p.get("unit") in SIM_LENGTH and v is not None:
                        v = sim_convert(v, "Millimeters", p["unit"])
                    d = {"id": p.get("id"), "specimen": p.get("specimen", 0), "value": v}
                    if t == "dimension":
                        d["unit"] = p.get("unit")
                    if t == "list":
                        d["choice"] = (SIM_CHOICES[v] if isinstance(v, int) and v < len(SIM_CHOICES) else None)
                    done.append(d)
                except BluehillError as ex:
                    failed = {"id": p.get("id"), "error": str(ex), "code": ex.code}
                    break
            if op == "set_params":
                sim_set(params=params)
            return {"params": done, "state": state, **({"failed": failed} if failed else {})}
        if op == "list_items":
            if not sample:
                raise BluehillError(f"Bluehill shows no sample ({state})", "SampleNotOpen")
            return [{"index": i, "choice": c} for i, c in enumerate(SIM_CHOICES)]
        if op == "balance":
            name = str(args.get("measurement") or "")
            key = {"force": "force_kN", "displacement": "displacement_mm"}.get(name.lower())
            if not key:
                raise BluehillError(f"Bluehill: ChannelDoesNotExist, balancing {name}", "ChannelDoesNotExist")
            sim_set(**{key: 0.0})
            return {"measurement": name, "state": state}
        raise BluehillError(f"unknown op {op}: {', '.join(OPS)}", "UnknownOp")

    def close(self) -> None:
        pass


SIM_LENGTH = {"Millimeters": 1.0, "Centimeters": 10.0, "Meters": 1000.0, "Inches": 25.4}
SIM_UNITS = set(SIM_LENGTH) | {"MillimetersPerMinute", "MillimetersPerSecond", "Celsius", "Seconds", "KiloNewtons",
                               "Newtons", "Percent", "NoUnit", "PoundsPerSquareInch"}
SIM_READ_ONLY = {"SpecimenCalculatedArea", "SpecimenCalculatedFinalArea"}
SIM_CHOICES = ["Rectangular", "Circular", "Tube"]


def sim_convert(v: float, frm: str, to: str) -> float:
    return float(v) * SIM_LENGTH[frm] / SIM_LENGTH[to]


# ==================================================================== the bridge's link (anywhere)
ALLOWANCE_S = {"hello": 30, "status": 45, "read": 30, "results": 90, "units": 30,      # each op's time in the bridge
               "create_sample": 90, "continue_sample": 90, "save_sample": 90, "get_params": 60, "set_params": 300,
               "list_items": 30, "balance": 60}


class BridgeLink:
    """Bluehill's ops from anywhere (any session, over SSH), through the bridge (bridge.py) in Bluehill's session."""

    def __init__(self, folder: Path | None = None):
        from . import bridge as B
        self.link = B.Link(folder)
        self.client = self.link.client

    def call(self, op: str, args: dict | None = None, timeout_s: float = 30.0):
        from lab_translator import bridge
        try:
            out = self.client.call(op, args or {}, timeout_s=timeout_s + 5, late_s=10)
        except bridge.BridgeError as ex:
            raise BluehillError(str(ex), "BridgeNotRunning" if "not running" in str(ex) or "never run" in str(ex)
                                or "stopped" in str(ex) else "BridgeNoAnswer") from ex
        if not out.get("ok"):
            raise BluehillError(out.get("error") or "failed", out.get("code"))
        if set(out) == {"ok", "result"}:
            return out["result"]                    # a list (units)
        return {k: v for k, v in out.items() if k != "ok"}

    def heartbeat(self) -> dict:
        return self.link.heartbeat()

    def close(self) -> None:
        pass


# ==================================================================== the probe (at the PC, no bridge)
BRIDGE_HOLDS = ("the instront bridge is running (the session window) and holds Bluehill's one API connection "
                "(Bluehill takes one client at a time): use `instront instrument`, or close the session window first "
                "and probe then")


def bridge_attached(folder: Path | None = None) -> dict | None:
    """The bridge's heartbeat when a bridge is alive (and so holds Bluehill's one API connection), else None."""
    try:
        hb = BridgeLink(folder).heartbeat()
    except Exception:  # noqa: BLE001 (no bridge folder yet, or unreadable: nothing holds it)
        return None
    return hb if hb.get("alive") else None


def probe(table: int = 0, sim: bool = False) -> dict:
    """`instront helper probe`: every read op once, straight through the helper, in this session (step 6's probe;
    what each returned goes into planning.md). While a bridge is alive, only what needs no connection to Bluehill:
    Bluehill takes one API client at a time and the bridge's helper holds it (planning.md P3)."""
    hb = None if sim else bridge_attached()
    link = SimBluehill() if sim else HelperProcess()
    out: dict = {"when": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "python": sys.version.split()[0]}
    if hb:
        out["bridge"] = {k: hb.get(k) for k in ("version", "pid", "state", "age_s")}
    try:
        for name, op, args in (("hello", "hello", {}), ("status", "status", {"all_measurements": True}),
                               ("units", "units", {}), ("read", "read", {})):
            if hb and op in ("status", "read"):
                out[name] = {"error": BRIDGE_HOLDS, "code": "BridgeAttached"}
                continue
            try:
                out[name] = link.call(op, args, timeout_s=45)
            except BluehillError as ex:
                out[name] = {"error": str(ex), "code": ex.code}
        if isinstance(out.get("units"), list):
            out["units"] = {"count": len(out["units"]), "names": out["units"]}
        if table and hb:
            out["results"] = {"error": BRIDGE_HOLDS, "code": "BridgeAttached"}
        elif table:
            try:
                out["results"] = link.call("results", {"table": table, "which": "ResultsAndStatistics"},
                                           timeout_s=90)
            except BluehillError as ex:
                out["results"] = {"error": str(ex), "code": ex.code}
    finally:
        link.close()
    return out
