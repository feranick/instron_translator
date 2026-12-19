"""runner.py: one request, in its own process (`instront run-request <folder>`), started detached by api.run_studies.

In order: take the instrument (labt's lock: one request at a time, whoever's), read it as it is (refused while the
software shows a dialog: a command could go into it), ask the go-ahead once for every study that needs it (a person
allows it, or those studies are skipped), run the studies with STOP looked for between and inside them, and, however
it ended, put the set-up back, read everything again and report what still differs from before (`left_changed`:
the software's own stop may change more than instront set: ftirt's open Collect window, its range left at 5500), let
go of the instrument and write the end (state.json, the usage line). The heartbeat (runner.json) says it is alive.

The studies' own work is `KIND_RUNNERS`; a study's result is what was read back from Bluehill. A study Bluehill's state
does not allow now (no sample open, a test running, no such channel) ends incomplete with the reason, and the request
goes on (instrument.NotPossible).
"""
from __future__ import annotations

import sys
import threading
import time
import traceback
from pathlib import Path

from lab_translator import goahead, procs, statecompare
from lab_translator import requests as R
from lab_translator.lifecycle import Lifecycle
from lab_translator.lock import InstrumentLock

from . import __version__, config, profile, studies as S       # instrument: imported in run() (the MCP server and the session
#                                                  import this module for LIFE: they must start without it)

LIFE = Lifecycle("instront")
HEARTBEAT_S = 5.0


class Refused(Exception):
    """The request cannot start (nothing was done)."""


def _read(inst, study, stopped) -> dict:
    return inst.read(study.get("channels"), float(study.get("seconds", 0)), float(study.get("every_s", 1)), stopped)


def _results(inst, study, stopped) -> dict:
    return inst.results(int(study.get("table", 1)), study.get("which", "results"))


def _diagnostics(inst, study, stopped) -> dict:
    """The admin's, read only: everything Bluehill shows (Instron.snapshot), and its dialogs."""
    return {"snapshot": inst.snapshot(), "dialogs": inst.dialogs()}


# ---- Bluehill's files and settings (planning.md 7): methods.py says which files instront may use
LAST = "bluehill_last.json"                 # what instront last loaded: save's extension when the study gives none


def _files(fn):
    """A methods.Refused (a file instront may not use, or that is not there) ends the study as not_possible."""
    from . import methods
    from .instrument import NotPossible
    try:
        return fn(methods, profile.load())
    except methods.Refused as ex:
        raise NotPossible(str(ex)) from ex


def _methods(inst, study, stopped) -> dict:
    if study.get("method"):
        return _files(lambda M, prof: M.describe(M.allowed(study["method"], prof), study["method"]))
    return _files(lambda M, prof: M.listing(prof, study.get("match"), "methods"))


def _samples(inst, study, stopped) -> dict:
    return _files(lambda M, prof: M.listing(prof, study.get("match"), "samples"))


def _load(inst, study, stopped) -> dict:
    from lab_translator import store
    rel = study.get("method") or study.get("sample")
    path = _files(lambda M, prof: M.allowed(rel, prof, "sample" if study.get("sample") else "method"))
    from . import methods
    out = {"loaded": rel, **inst.load(path, sample=bool(study.get("sample")))}
    store.write_json(config.home() / LAST, {"file": rel, "type": methods.file_type(rel), "at": time.time()})
    return out


def _settings(inst, study, stopped) -> dict:
    sp = int(study.get("specimen", 0))
    if study.get("choices"):
        return {"parameter": study["choices"], "specimen": sp, "choices": inst.choices(study["choices"])}
    items = [{"type": S.PARAM_TYPES[p], "id": p, **({"value": v["value"], "unit": v["unit"]} if isinstance(v, dict)
                                                       else {"value": v})} for p, v in study["set"].items()]
    return {"specimen": sp, "read_back": inst.set_params(sp, items)}


def _save(inst, study, stopped) -> dict:
    from lab_translator import store
    from .instrument import NotPossible
    t = study.get("type") or (store.read_json(config.home() / LAST) or {}).get("type")
    if not t:
        raise NotPossible("the sample's test type is not known (instront did not load it): give type, as in its "
                          "extension (tens, comp, flex...)")
    path = _files(lambda M, prof: M.save_path(prof, study["name"], t))
    path.parent.mkdir(parents=True, exist_ok=True)           # the save_to folder, the first time
    prof = profile.load()
    rel = f"{prof['bluehill']['save_to'].rstrip('/')}/{path.name}"
    return {"sample": rel, **inst.save(path)}


def _balance(inst, study, stopped) -> dict:
    return {"channel": study["channel"], **inst.balance(study["channel"])}


KIND_RUNNERS = {"read": _read, "results": _results, "diagnostics": _diagnostics,    # one function per kind
                "methods": _methods, "samples": _samples, "load": _load, "specimen": _settings,
                "test_settings": _settings, "save": _save, "balance": _balance}


def with_plot_page(f: Path, name: str, res: dict) -> dict:
    """A kind's result with "plot": {"title", "unit", "x_label", "series": [{"name", "x", "y"}], "meta"?} (the view
    window's series), or a map {"kind": "map", "title", "unit", "x_label", "y_label", "x", "y", "z", "meta"?} (z[i][j]
    at x[j], y[i]; labt 2026.12.17.8), gets its interactive page (labt's plotpage) in the study's folder, named in the
    result as plot_file (relative to the request's folder: get_file serves it to the chat); the data are in the page,
    not in result.json (labt 2026.12.17.3, duettat's request)."""
    if not isinstance(res, dict) or not isinstance(res.get("plot"), dict):
        return res
    from lab_translator import plotpage
    out = {k: v for k, v in res.items() if k != "plot"}
    p = dict(res["plot"], title=res["plot"].get("title") or name)
    meta = {"instrument": "the Instron", "request": R.request(f).get("id", f.name), "study": name,
            "written": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        plotpage.write_plot(Path(f) / name / "plot.html", p, meta, tool="instront " + __version__)
    except (OSError, ValueError, TypeError) as ex:           # the study's result stands without its page (ftirt)
        out["plot_error"] = f"the plot page was not written: {ex}"
        return out
    out["plot_file"] = f"{name}/plot.html"
    return out


def _heartbeat(f: Path, done: threading.Event) -> None:
    while not done.is_set():
        R.heartbeat(f)
        done.wait(HEARTBEAT_S)


def run(folder) -> dict:
    """Runs the request in `folder` to its end; returns its final state."""
    from . import instrument
    f = Path(folder)
    req, studies = R.request(f), R.studies(f)
    order = req.get("order") or list(studies)
    prof = profile.load()
    stopped = lambda: R.cancelled(f) is not None or LIFE.exit_requested()      # noqa: E731
    done = threading.Event()
    threading.Thread(target=_heartbeat, args=(f, done), daemon=True).start()
    lock = InstrumentLock(config.lock_path())
    t0, acquisition, state, error, before, inst, go = time.monotonic(), 0.0, "failed", None, {}, None, None
    try:
        R.set_state(f, state="running", stage="taking the instrument", studies=len(order))
        busy = lock.take(req["id"], {"tool": "instront"})
        if busy:
            raise Refused(f"the Instron is busy with request {busy.get('request')} ({busy.get('user')}, since "
                          f"{busy.get('since')}): wait, or cancel it")
        if not config.simulated() and not prof.get("reviewed"):
            raise Refused("the profile was not reviewed by a person: `instront profile show`, then "
                          "`instront profile set reviewed true`")
        inst = instrument.connect()
        now = inst.status()
        if not now.get("reachable"):
            raise Refused(f"the Instron cannot be reached: {now.get('why')}")
        dialogs = [] if all(studies[n].get("kind") in S.ADMIN_KINDS for n in order) else inst.dialogs()
        if dialogs:
            raise Refused(f"Bluehill shows {', '.join(repr(d) for d in dialogs)}: close "
                          f"{'it' if len(dialogs) == 1 else 'them'} at the PC first (a command could go into it)")
        before = inst.snapshot()
        moving = [n for n in order if studies[n].get("kind") in S.GO_AHEAD_KINDS]
        if moving:
            R.set_state(f, stage="waiting for the go-ahead")
            go = goahead.ask(f, S.question_text(moving, studies), wait_s=prof["operator"]["answer_wait_min"] * 60,
                             stopped=lambda _f: LIFE.exit_requested())
            R.set_state(f, go_ahead={k: go.get(k) for k in ("answer", "answered_in", "waited_s")})
        state = "finished"
        for i, name in enumerate(order):
            if stopped():
                state = "stopped"
                for rest in order[i:]:              # every study has a result: these were never started
                    R.write_result(f, rest, {"complete": False, "skipped": "STOP before it started"})
                break
            s = studies[name]
            if name in moving and (go or {}).get("answer") != "yes":
                why = {"no": "the person said no", "none": "no answer in time",
                       "stopped": "STOP while waiting"}.get((go or {}).get("answer"), "no go-ahead")
                R.write_result(f, name, {"complete": False, "skipped": why})
                if (go or {}).get("answer") == "stopped":
                    state = "stopped"
                    break
                continue
            R.set_state(f, stage="running", study=name, study_index=i + 1)
            t = time.monotonic()
            try:
                res = with_plot_page(f, name, KIND_RUNNERS[s["kind"]](inst, s, stopped))
                R.write_result(f, name, {"complete": True, "seconds": round(time.monotonic() - t, 2), **res})
            except instrument.NotPossible as ex:
                R.write_result(f, name, {"complete": False, "not_possible": str(ex),
                                         "seconds": round(time.monotonic() - t, 2)})
            except instrument.Stopped as ex:
                R.write_result(f, name, {"complete": False, "stopped": str(ex),
                                         "seconds": round(time.monotonic() - t, 2)})
                state = "stopped"
                break
            except Exception as ex:                 # this study's error in its own result; the request ends
                R.write_result(f, name, {"complete": False, "error": f"{type(ex).__name__}: {ex}"[:1000],
                                         "seconds": round(time.monotonic() - t, 2)})
                raise
            finally:
                acquisition += time.monotonic() - t
    except Refused as ex:
        state, error = "refused", str(ex)
    except Exception as ex:  # noqa: BLE001 - the request ends; the set-up is still put back
        state, error = "failed", f"{type(ex).__name__}: {ex}"
        traceback.print_exc()
    finally:
        restored, left = None, {}
        if inst is not None and before:
            try:
                restored = inst.restore(before)
            except Exception as ex:  # noqa: BLE001
                restored = {"error": f"{type(ex).__name__}: {ex}"}
            try:                                    # what still differs, whoever changed it
                left = statecompare.changes(before, inst.snapshot(), ignore=inst.VOLATILE)
            except Exception as ex:  # noqa: BLE001
                left = {"(could not read it again)": [None, f"{type(ex).__name__}: {ex}"[:200]]}
        lock.release(req["id"])
        why = {"refused": error, "failed": error, "stopped": "STOP"}.get(state) or state
        for n in order:                             # every study has a result: a chat tells "never started" from
            if not R.result(f, n):                  # "lost" (ftirt 2026.12.12.4)
                R.write_result(f, n, {"complete": False, "skipped": f"not started: {why}"})
        stop = R.cancelled(f)
        R.set_state(f, state=state, stage=None, error=error, restored=restored,
                    stopped_from=(stop or {}).get("by"), seconds=round(time.monotonic() - t0, 1),
                    **({"left_changed": left, "left_changed_said": "still different on the Instron from before the "
                        "request: " + statecompare.said(left)} if left else {}))
        done.set()
        try:
            from .facility import FAC
            FAC.record_usage(FAC.request_usage(f, {**req, "studies": studies}, state, acquisition_s=acquisition))
        except Exception:  # noqa: BLE001 - usage never fails a request
            pass
    return R.state(f)


def spawn(f) -> str:
    """The runner in its own process, detached: it outlives the MCP call (and the SSH session) that started it."""
    pkg_parent = Path(__file__).resolve().parents[1]
    return procs.spawn_detached([sys.executable, "-m", "instron_translator.cli", "run-request", str(f)], f,
                                pythonpath=pkg_parent)
