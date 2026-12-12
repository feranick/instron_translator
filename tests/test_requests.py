"""A request from start to end on the simulator: validation, the runner, each kind, STOP, one at a time."""
import json
from pathlib import Path

from lab_translator.lock import InstrumentLock

from instron_translator import api, bluehill, cli, config
from conftest import until

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "studies.json"


def ended(req):
    return lambda: (lambda s: s if s["state"] in ("finished", "stopped", "failed", "refused") else None)(
        api.study_status(req))


def run(studies, timeout=20):
    r = api.run_studies(studies, wait_s=0, inline=True)
    assert r["ok"] and r["started"], r
    return until(ended(r["request"]), timeout=timeout)


def test_validation_says_the_fix():
    assert api.validate_request(json.loads(EXAMPLES.read_text()))["ok"]
    v = api.validate_request({"a": {"kind": "read", "every_s": 0.5}, "b": {"kind": "read", "seconds": 99999},
                              "c": {"kind": "jump"}, "d": {"kind": "read", "speed": 2},
                              "e": {"kind": "read", "channels": "Force"}, "f": {"kind": "results", "table": 3},
                              "g": {"kind": "results", "which": "all"}})
    assert not v["ok"]
    text = " ".join(v["errors"])
    for part in ("a: every_s: a number, 1 or more", "b: seconds 99999 is over the longest study", "c: kind 'jump'",
                 "d: unknown keys speed", "e: channels: a list", "f: table: 1 or 2", "g: which: one of"):
        assert part in text, part
    assert not api.validate_request({})["ok"]


def test_the_study_minutes_limit():
    """The profile's study_minutes_max (facility.LIMITS): a read longer than it is refused."""
    assert api.validate_request({"r": {"kind": "read", "seconds": 600, "every_s": 10}})["ok"]
    assert cli.main(["profile", "set", "limits.study_minutes_max", "1"]) == 0
    v = api.validate_request({"r": {"kind": "read", "seconds": 61}})
    assert not v["ok"] and "over the longest study (1 min" in v["errors"][0]


def test_a_read_reports_each_channel_with_its_unit():
    st = run({"once": {"kind": "read"}, "some": {"kind": "read", "channels": ["force", "Displacement"],
                                                 "seconds": 2, "every_s": 1}})
    assert st["state"] == "finished", st
    once, some = st["results"]["once"], st["results"]["some"]
    assert once["complete"] and once["readings_total"] == 1
    assert set(once["channels"]) == {"Displacement", "Force", "Time", "Digital Strain 2", "Digital Strain 1"}
    assert some["readings_total"] == 3 and set(some["channels"]) == {"Force", "Displacement"}
    f = some["channels"]["Force"]
    assert f["unit"] == "KiloNewtons" and f["n"] == 3 and f["min"] <= f["mean"] <= f["max"]
    assert st["restored"] == {"changed": "nothing (read only)"}
    assert InstrumentLock(config.lock_path()).holder() is None


def test_a_channel_that_fails_does_not_sink_the_others():
    """2026-12-12 at the PC: the video extensometer unreachable, its strains failed and the whole read with them."""
    bluehill.sim_set(extensometer=False)
    st = run({"r": {"kind": "read", "seconds": 2, "every_s": 1}})
    r = st["results"]["r"]
    assert st["state"] == "finished" and r["complete"]
    assert r["channels"]["Force"]["n"] == 3 and r["channels"]["Displacement"]["n"] == 3
    s1 = r["channels"]["Digital Strain 1"]
    assert s1["n"] == 0 and s1["last"] is None and "Error in Console" in s1["error"]
    assert any("Digital Strain 1 could not be read" in w for w in r["warnings"])
    chans = {c["name"]: c for c in api.instrument()["instrument"]["channels"]}
    assert chans["Digital Strain 2"]["value"] is None and "Error in Console" in chans["Digital Strain 2"]["error"]
    assert "error" not in chans["Force"]


def test_an_unknown_channel_is_not_possible_and_the_request_goes_on():
    st = run({"bad": {"kind": "read", "channels": ["Torque"]}, "good": {"kind": "read", "channels": ["Force"]}})
    assert st["state"] == "finished"
    bad = st["results"]["bad"]
    assert not bad["complete"] and "no channel Torque" in bad["not_possible"] and "Force" in bad["not_possible"]
    assert st["results"]["good"]["complete"]


def test_results_of_the_open_sample():
    st = run({"t": {"kind": "results", "which": "both"}})
    r = st["results"]["t"]
    assert r["complete"] and r["tested"] == 3 and r["columns"][0] == "Specimen label"
    assert len(r["formatted"]) == 1 + 3 + 1 and len(r["values"]) == 3 + 1          # headings, 3 specimens, the mean
    assert [s["label"] for s in r["specimens"]] == ["A1", "A2", "A3"]


def test_results_without_a_sample_say_what_to_do():
    bluehill.sim_set(state="BluehillHome")
    st = run({"t": {"kind": "results"}})
    assert st["state"] == "finished" and "Continue a sample" in st["results"]["t"]["not_possible"]
    bluehill.sim_set(state="Testing")
    st = run({"t": {"kind": "results"}})
    assert "once it ends" in st["results"]["t"]["not_possible"]


def test_bluehill_closed_refuses_the_request():
    bluehill.sim_set(running=False)
    assert not api.instrument()["instrument"]["reachable"]
    st = run({"r": {"kind": "read"}})
    assert st["state"] == "refused" and "Bluehill is not running" in st["error"]


def test_stop_ends_it_at_once():
    r = api.run_studies({"long": {"kind": "read", "seconds": 60}, "next": {"kind": "results"}}, wait_s=0, inline=True)
    until(lambda: api.study_status(r["request"])["stage"] == "running")          # the read has started
    assert api.cancel(r["request"], by="test")["ok"]
    st = until(ended(r["request"]), timeout=5)
    assert st["state"] == "stopped" and st["stopped_from"] == "test"
    assert not st["results"]["long"]["complete"] and "STOP while reading" in st["results"]["long"]["stopped"]
    assert st["results"]["next"] == {"complete": False, "skipped": "not started: STOP"}       # labt's wording


def test_stop_before_the_first_study_still_says_each_study_s_fate(monkeypatch):
    """STOP while the request is still taking the instrument (2026-12-11, on a Mac: the KeyError 'long')."""
    from instron_translator import instrument
    slow = instrument.Instron.status
    monkeypatch.setattr(instrument.Instron, "status", lambda self: (__import__("time").sleep(0.5), slow(self))[1])
    r = api.run_studies({"long": {"kind": "read", "seconds": 60}}, wait_s=0, inline=True)
    until(lambda: api.study_status(r["request"])["state"] == "running")
    assert api.cancel(r["request"], by="test")["ok"]
    st = until(ended(r["request"]), timeout=5)
    assert st["state"] == "stopped" and st["results"]["long"] == {"complete": False,
                                                                   "skipped": "STOP before it started"}


def test_one_request_at_a_time():
    lk = InstrumentLock(config.lock_path())
    assert lk.take("someone_else") is None
    try:
        r = api.run_studies({"r": {"kind": "read"}}, wait_s=0, inline=True)
        assert not r["ok"] and "busy with request someone_else" in r["errors"][0]
    finally:
        lk.release("someone_else")


def test_the_runner_in_its_own_process():
    r = api.run_studies({"r": {"kind": "read"}}, wait_s=0)
    assert r["ok"] and "detached" in r["runner"]
    st = until(ended(r["request"]), timeout=60)
    assert st["state"] == "finished", st


def test_the_command_line(capsys):
    assert cli.main(["validate", str(EXAMPLES)]) == 0
    assert cli.main(["profile", "set", "limits.study_minutes_max", "0.1"]) == 0
    assert cli.main(["validate", str(EXAMPLES)]) == 1                          # 10 s is now too long
    capsys.readouterr()
    assert cli.main(["status"]) == 0 and '"instront"' in capsys.readouterr().out
    assert cli.main(["instrument"]) == 0 and '"ReadyToStartTest"' in capsys.readouterr().out


def test_non_finite_numbers_are_rejected():
    for bad in (float("nan"), float("inf"), float("-inf")):
        assert not api.validate_request({"r": {"kind": "read", "seconds": bad}})["ok"]
        assert not api.validate_request({"r": {"kind": "read", "every_s": bad}})["ok"]


def test_mcp_compacts_long_readings_and_api_import_is_lazy():
    import subprocess
    import sys
    from instron_translator import mcp_server
    rows = [{"t_s": float(i), "Force": float(i)} for i in range(100)]
    raw = {"ok": True, "state": "finished", "results": {"r": {"complete": True, "readings": rows, "readings_total": 100}}}
    table = {"complete": True, "columns": ["Specimen", "Max Force"],
             "formatted": [["Specimen", "Max Force"]] + [[str(i), "1.0"] for i in range(40)] + [["Mean", "1.0"]]}
    raw["results"]["t"] = table
    out = mcp_server._compacted(raw)
    assert len(out["results"]["r"]["readings"]) == 30 and out["results"]["r"]["readings_total"] == 100
    assert out["compacted"] == {"results.r.readings": {"shown": 30, "of": 100}} and "never" in out["compacted_note"]
    assert out["results"]["t"] == table                         # a results table whole: specimens, then statistics
    assert out["results"]["r"]["readings"][0]["t_s"] == 0.0 and out["results"]["r"]["readings"][-1]["t_s"] == 99.0
    assert len(raw["results"]["r"]["readings"]) == 100          # original untouched
    root = Path(__file__).resolve().parents[1]
    code = "import sys; import instron_translator.api; assert 'numpy' not in sys.modules"
    p = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
