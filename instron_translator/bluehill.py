"""bluehill.py: how instront reaches Bluehill Universal: its API, through a helper, in Bluehill's desktop session.

Bluehill's API (Bluehill.API.dll: x86, .NET Framework 4.7.2, WCF over net.pipe) attaches only to the Bluehill running
in the same desktop session (DEVELOPMENT.md, 2026-12-10). So:

  instront (CLI, MCP server, runner; over SSH too)
     -> labt's bridge (`instront bridge`, a Python process in Bluehill's desktop session; files in its folder)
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

OPS = ("hello", "status", "read", "results", "units")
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
    return [str(csc or csc_path()), "/nologo", "/target:exe", "/platform:x86", "/optimize+", f"/out:{exe}",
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
            out = {"helper": "sim", "connected": True, "state": state, "sample_open": sample, "locked": False,
                   "security": False, "user": "", "events": [],
                   "channels": [{"name": n, "unit": u, "type": t, "channel": c,
                                 **(({"value": None, "error": SIM_NO_EXTENSOMETER} if off and n in STRAINS
                                     else {"value": v[n]}) if args.get("values", True) else {})}
                                for n, u, t, c in SIM_CHANNELS]}
            if sample:
                out.update(tested=len(s["specimens"]), specimen_under_test=len(s["specimens"]) + 1)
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
        raise BluehillError(f"unknown op {op}: {', '.join(OPS)}", "UnknownOp")

    def close(self) -> None:
        pass


# ==================================================================== the bridge (in Bluehill's desktop session)
ALLOWANCE_S = {"hello": 30, "status": 45, "read": 30, "results": 90, "units": 30}
START_HINT = ("start it at the PC, in the session where Bluehill runs (Start > instront > instront bridge), or from "
              "SSH with `instront bridge start` while that account is logged on")


def bridge_verbs(link) -> dict:
    """labt bridge verbs passing each op to `link` (the helper, or SimBluehill). A failure is an answer
    ({ok: false, error, code}), so the caller gets Bluehill's own words."""
    from lab_translator import bridge

    def verb(op):
        def fn(ctx):
            try:
                return {"ok": True, "result": link.call(op, ctx.args, timeout_s=max(1.0, ctx.remaining() - 1.0))}
            except BluehillError as ex:
                return {"ok": False, "error": str(ex), "code": ex.code}
        return fn

    verbs = {op: bridge.Verb(verb(op), ALLOWANCE_S[op], tier=0, doc=f"Bluehill: {op}") for op in OPS}
    verbs["ping"] = bridge.Verb(lambda ctx: {"ok": True, "result": {"pong": time.time()}}, 5, tier=0)
    return verbs


def make_bridge(sim: bool | None = None):
    from lab_translator import bridge
    from . import __version__
    sim = config.simulated() if sim is None else sim
    link = SimBluehill() if sim else HelperProcess(log=config.bridge_dir() / "helper.log")
    folder = config.bridge_dir()
    folder.mkdir(parents=True, exist_ok=True)

    def info():
        """For the heartbeat, every few seconds: never an op (it would wait behind a running one and leave the
        heartbeat stale); what the last op found."""
        last = getattr(link, "last", None)
        if sim:
            return {"reachable": bool(SimBluehill()._s().get("running")), "why": "simulated"}
        if not last:
            return {"reachable": None, "why": "no op yet (the first one starts the helper and attaches)"}
        return {"reachable": bool(last.get("ok")), "why": last.get("why"), "last_op": last.get("op"),
                "at": last.get("t")}

    b = bridge.Bridge("instront", bridge_verbs(link), folder, version=__version__, info=info,
                      mode="sim" if sim else "bluehill")
    return b, link


def serve(sim: bool | None = None, out=print) -> int:
    """`instront bridge`: serve in this console until Ctrl+C, or the setup's request to end."""
    from lab_translator import bridge
    from lab_translator.lock import InstrumentLock
    from .runner import LIFE
    b, link = make_bridge(sim)
    try:
        return bridge.main_serve(b, lifecycle=LIFE, holding=lambda: InstrumentLock(config.lock_path()).holder(),
                                 out=out, start_hint="")
    finally:
        link.close()


class BridgeLink:
    """The ops from anywhere (any session, over SSH), through the bridge's folder."""

    def __init__(self, folder: Path | None = None):
        from lab_translator import bridge
        self.client = bridge.Client("instront", folder or config.bridge_dir(), start_hint=START_HINT)

    def call(self, op: str, args: dict | None = None, timeout_s: float = 30.0):
        from lab_translator import bridge
        try:
            out = self.client.call(op, args or {}, timeout_s=timeout_s + 5, late_s=10)
        except bridge.BridgeError as ex:
            raise BluehillError(str(ex), "BridgeNotRunning" if "not running" in str(ex) or "never run" in str(ex)
                                or "stopped" in str(ex) else "BridgeNoAnswer") from ex
        if not out.get("ok"):
            raise BluehillError(out.get("error") or "failed", out.get("code"))
        return out.get("result")

    def heartbeat(self) -> dict:
        hb = self.client.heartbeat()
        ok, why = self.client.alive(hb)
        return {"alive": ok, "why": why, **{k: hb.get(k) for k in ("version", "mode", "pid", "state", "verb",
                                                                   "age_s", "instrument")}}

    def close(self) -> None:
        pass


# ==================================================================== the probe (at the PC, no bridge)
def probe(table: int = 0, sim: bool = False) -> dict:
    """`instront helper probe`: every read op once, straight through the helper, in this session (step 6's probe;
    what each returned goes into planning.md)."""
    link = SimBluehill() if sim else HelperProcess()
    out: dict = {"when": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "python": sys.version.split()[0]}
    try:
        for name, op, args in (("hello", "hello", {}), ("status", "status", {"all_measurements": True}),
                               ("units", "units", {}), ("read", "read", {})):
            try:
                out[name] = link.call(op, args, timeout_s=45)
            except BluehillError as ex:
                out[name] = {"error": str(ex), "code": ex.code}
        if isinstance(out.get("units"), list):
            out["units"] = {"count": len(out["units"]), "names": out["units"]}
        if table:
            try:
                out["results"] = link.call("results", {"table": table, "which": "ResultsAndStatistics"},
                                           timeout_s=90)
            except BluehillError as ex:
                out["results"] = {"error": str(ex), "code": ex.code}
    finally:
        link.close()
    return out
