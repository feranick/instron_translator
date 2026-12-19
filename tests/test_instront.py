"""instront's own tests, beside labt's template tests (which take instront's kinds from this_instrument.py): Bluehill's
channels and results, its refusals, what changed in Bluehill during a request, the dialogs it reported, the window's
values during a read, the one helper that holds Bluehill's connection, and results tables whole in a chat's answer.
labt's `copier update` never touches this file."""
from pathlib import Path

import pytest

from lab_translator import sessionui
from lab_translator.lock import InstrumentLock

from instron_translator import api, bluehill, bridge, cli, config, instrument, session
from conftest import until

EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "studies.json"


def ended(req):
    return lambda: (lambda s: s if s["state"] in ("finished", "stopped", "failed", "refused") else None)(
        api.study_status(req))


def run(studies, timeout=20):
    r = api.run_studies(studies, wait_s=0, inline=True)
    assert r["ok"] and r["started"], r
    return until(ended(r["request"]), timeout=timeout)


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
    assert st["restored"]["changed"].startswith("nothing put back")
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


def test_the_panel_shows_the_request_and_its_stop():
    """The panel shows a read request and its STOP."""
    from instron_translator import bluehill
    p = session.Panel()
    v = p.view()
    assert v["rows"][0][0] == "the Instron" and v["request"] == {}
    bluehill.sim_set(state="BluehillHome")
    r = api.run_studies({"long": {"kind": "read", "seconds": 30}}, wait_s=0, by="test")
    v = until(lambda: p.view()["request"].get("request") and p.view()["request"])
    assert v["request"] == r["request"] and v["can_stop"] and not v["can_answer"] and not v["question"]
    t = sessionui.single_texts("instront", "the Instron", "1", {"state": "idle"}, p.view(), [], asked_at=None)
    assert t["stop"] and t["request_line"].startswith(r["request"])
    p.stop(r["request"])
    until(lambda: api.study_status(r["request"])["state"] == "stopped", timeout=30)
    assert p.view()["request"] == {}


def test_a_dialog_shows_while_open_and_clears_when_answered():
    """R8 at the PC (planning.md 6.5, 2026-12-14): Bluehill's save prompt opened (a SaveSample dialog event); the
    operator discarded the change; Bluehill went SampleClosed, BluehillHome. The window kept showing the prompt and
    `instrument`'s top-level warnings were empty. Now: the dialog the helper says is open (until Bluehill's next
    state change) shows in both while open, and neither once it closed. A read is never refused for it."""
    opened = {"t": "2026-12-14T18:18:49Z", "id": "SaveSample", "text": "SaveSample: Save changes to the sample?"}
    bluehill.sim_set(state="ReadyToStartTest", dialog_open=opened,
                     events=[{"t": opened["t"], "event": "dialog", "text": opened["text"]}])
    out = api.instrument()
    assert out["instrument"]["dialog_open"] == opened and "SaveSample: Save changes" in out["warnings"][0]
    assert "since 2026-12-14T18:18:49Z" in out["warnings"][0]
    h = bridge.host()
    assert h.start(poll=0.02)
    try:
        asks = ["Bluehill asks", "SaveSample: Save changes to the sample? (answer it in Bluehill)"]
        until(lambda: asks in session.Panel().rows())
        r = api.run_studies({"now": {"kind": "read"}}, wait_s=0, inline=True)          # not refused for it
        assert until(ended(r["request"]))["state"] == "finished"
        bluehill.sim_set(state="BluehillHome", dialog_open=None,                     # discarded: the helper's end
                         events=[{"t": opened["t"], "event": "dialog", "text": opened["text"]},
                                 {"t": "2026-12-14T18:19:20Z", "event": "state", "text": "SampleClosed"},
                                 {"t": "2026-12-14T18:19:21Z", "event": "state", "text": "BluehillHome"}])
        rows = until(lambda: (lambda rs: rs if rs[0][1].startswith("Bluehill: BluehillHome") else None)(
            session.Panel().rows()))
        assert not any(r[0] == "Bluehill asks" for r in rows)                         # the stale row of R8: gone
        bridge.Link().call("status", timeout_s=5)                                     # a published status clears too
        assert bridge.Link().client.heartbeat()["instrument"]["dialog"] is None
    finally:
        h.end_when_free()
    out = api.instrument()
    assert "warnings" not in out and "dialog_open" not in out["instrument"]
    assert any(e["text"] == "SaveSample: Save changes to the sample?" for e in out["instrument"]["events"])


def test_what_changed_in_bluehill_during_a_request_is_reported():
    """instront changes nothing in Bluehill; the operator may, during a request (a sample opened): the runner reads
    Bluehill again at the end and says what differs (labt's statecompare; ftirt's STOP side effects)."""
    bluehill.sim_set(state="BluehillHome")
    r = api.run_studies({"r": {"kind": "read", "seconds": 3, "every_s": 1}}, wait_s=0, inline=True)
    until(lambda: api.study_status(r["request"]).get("stage") == "running")
    bluehill.sim_set(state="ReadyToStartTest")                     # the operator opened a sample meanwhile
    st = until(ended(r["request"]))
    assert st["state"] == "finished" and st["left_changed"]["state"] == ["BluehillHome", "ReadyToStartTest"]
    assert st["left_changed"]["sample_open"] == [False, True] and "state 'BluehillHome' ->" in st["warning"]
    r = api.run_studies({"now": {"kind": "read"}}, wait_s=0, inline=True)
    assert "left_changed" not in until(ended(r["request"]))         # nothing changed: nothing said


def test_a_failed_results_study_says_why_and_the_rest_say_not_started(monkeypatch):
    """ftirt 2026.12.12.4: an exception wrote no result for its study nor for the ones after it."""
    from instron_translator import runner

    def broken(inst, study, stopped):
        raise RuntimeError("Bluehill said no")
    monkeypatch.setitem(runner.KIND_RUNNERS, "results", broken)
    bluehill.sim_set(state="ReadyToStartTest")
    studies = {"a": {"kind": "read"}, "b": {"kind": "results"}, "c": {"kind": "read"}}
    r = api.run_studies(studies, order=["a", "b", "c"], wait_s=0, inline=True)
    st = until(ended(r["request"]))
    assert st["state"] == "failed" and set(st["results"]) == {"a", "b", "c"}
    assert st["results"]["a"]["complete"] and st["results"]["b"]["error"] == "RuntimeError: Bluehill said no"
    assert st["results"]["c"] == {"complete": False, "skipped": "not started: RuntimeError: Bluehill said no"}


def test_a_read_publishes_force_and_keeps_displacement_shown():
    """C3 at the PC: the window's values stayed frozen during a request and looked live. labt's watcher reads them
    while the bridge is idle; `status` and `read` publish what they read; otherwise the row says how old they are."""
    h = bridge.host()
    assert h.start(poll=0.02)
    try:
        hb = until(lambda: (lambda b: b if (b.get("instrument") or {}).get("as_of_how") == "watched" else None)(
            bridge.Link().client.heartbeat()))
        assert hb["instrument"]["reachable"] and session.as_of_note(hb) == ""
        assert hb["instrument"]["values"]["Force"][1] == "KiloNewtons"
        bluehill.sim_set(force_kN=1.25)
        bridge.Link().call("read", {"channels": ["Force"]}, timeout_s=5)
        inst = bridge.Link().client.heartbeat()["instrument"]
        assert inst["as_of_how"] in ("published", "watched") and abs(inst["values"]["Force"][0] - 1.25) < 0.1
        assert "Displacement" in inst["values"]                    # a read of Force alone keeps the rest shown
        # status(values=False) (snapshot / dialogs) must not overwrite live Force/Displacement with None
        bridge.Link().call("status", {"values": False}, timeout_s=5)
        after_snap = bridge.Link().client.heartbeat()["instrument"]["values"]
        assert isinstance(after_snap["Force"][0], float) and abs(after_snap["Force"][0] - 1.25) < 0.1
        assert isinstance(after_snap["Displacement"][0], float)
        bridge.Link().call("status", {"values": False, "brief": True, "channels": ["-"], "events": 0}, timeout_s=5)
        after_dlg = bridge.Link().client.heartbeat()["instrument"]["values"]
        assert isinstance(after_dlg["Force"][0], float) and isinstance(after_dlg["Displacement"][0], float)
    finally:
        h.end_when_free()
    busy = {"state": "busy", "verb": "read", "since": 1000.0, "instrument": {"reachable": True, "as_of": 990.0}}
    assert session.as_of_note(busy).startswith("as of ") and "while the bridge answers read" in session.as_of_note(busy)
    assert session.as_of_note({**busy, "instrument": {"as_of": 1001.0}}) == ""          # published during the verb


def test_local_keeps_one_helper_and_close_lets_it_go(monkeypatch):
    """One helper for the bridge (Bluehill's one connection); close() quits it, and a later local() starts anew."""
    made, quit_ = [], []

    class Fake:
        def __init__(self, log=None):
            made.append(self)

        def close(self):
            quit_.append(self)
    monkeypatch.setattr(config, "simulated", lambda: False)
    monkeypatch.setattr(bluehill, "HelperProcess", Fake)
    monkeypatch.setattr(instrument, "_HELPER", None)
    a, b = instrument.local(), instrument.local()
    assert a.link is b.link and len(made) == 1
    instrument.close()
    assert quit_ == made and instrument.local().link is not a.link and len(made) == 2
    instrument.close()


def test_long_readings_reach_the_chat_compacted_and_tables_whole(monkeypatch):
    """At most 30 readings in an answer (the full data in the request's results); a results table whole: its rows
    are specimens and its last ones the statistics."""
    from instron_translator import mcp_server, runner

    def long_read(inst, study, stopped):
        return {"channels": {"Force": {"unit": "KiloNewtons", "n": 600}}, "readings_total": 600,
                "readings": [{"t_s": float(i), "Force": 0.01 * i} for i in range(600)]}
    monkeypatch.setitem(runner.KIND_RUNNERS, "read", long_read)
    bluehill.sim_set(state="ReadyToStartTest", specimens=[{"label": f"S{i}", "max_force_kN": 4.0 + i / 100,
                                                            "strain_at_max_pct": 12.0, "modulus_MPa": 2100.0}
                                                           for i in range(40)])
    r = api.run_studies({"r": {"kind": "read", "seconds": 600}, "t": {"kind": "results", "which": "both"}},
                        wait_s=0, inline=True)
    st = until(ended(r["request"]))
    out = mcp_server._compacted(st)
    assert len(out["results"]["r"]["readings"]) == 30 and out["results"]["r"]["readings"][-1]["t_s"] == 599.0
    assert out["compacted"] == {"results.r.readings": {"shown": 30, "of": 600}}
    assert "result.json" in out["compacted_note"]
    assert out["results"]["t"] == st["results"]["t"] and len(st["results"]["t"]["specimens"]) == 40
    assert len(api.study_status(r["request"])["results"]["r"]["readings"]) == 600       # the CLI's: whole


def test_a_failure_in_bluehill_is_an_answer():
    """A Bluehill refusal through the bridge is an answer in Bluehill's words, never a crash of the bridge."""
    bluehill.sim_set(state="BluehillHome")
    h = bridge.host()
    assert h.start(poll=0.02)
    try:
        until(lambda: bridge.Link().heartbeat()["alive"])
        r = bridge.Link().call("results", {"table": 1}, timeout_s=5)
        assert not r["ok"] and r["code"] == "SampleNotOpen" and "Continue a sample" in r["error"]
        st = bridge.Link().call("status", timeout_s=5)              # Bluehill's answer, flat, with ok and reachable
        assert st["ok"] and st["reachable"] and st["state"] == "BluehillHome"
    finally:
        h.end_when_free()


def test_the_window_shows_bluehill_from_the_watcher():
    """Bluehill's state, the sample, Force and Displacement with their units: the watcher's, in the heartbeat."""
    bluehill.sim_set(state="ReadyToStartTest")
    p = session.Panel()
    h = bridge.host()
    assert h.start(poll=0.02)
    try:
        until(lambda: p.view()["rows"][0][1].startswith("Bluehill:"))
        rows = dict(p.view()["rows"])
        assert rows["the Instron"] == "Bluehill: ReadyToStartTest" and rows["the sample"] == "open, 3 tested"
        assert rows["Force"].endswith("KiloNewtons") and rows["Displacement"].endswith("Millimeters")
    finally:
        h.end_when_free()


# ---- Bluehill's files and settings (planning.md 7): a small Bluehill folder, as at the PC

def _method(path, preview):
    """A method file as Bluehill writes it: UTF-16 XML, its summary in Preview (Name, Value pairs)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    pairs = "".join(f"<Name>{k}</Name><Value>{v}</Value>" for k, v in preview.items())
    path.write_text(f'<?xml version="1.0" encoding="UTF-16"?><sample xmlns="urn:BlueSchema" version="4.0">'
                    f'<Preview>{pairs}</Preview><Header/><Method/></sample>', encoding="utf-16")


@pytest.fixture()
def bluehill_folder(tmp_path, monkeypatch):
    root = tmp_path / "Bluehill Universal"
    _method(root / "Templates" / "Instron Examples" / "Compression Example.im_comp",
            {"Compression method": "", "Method description": "This is an EXAMPLE COMPRESSION test method.",
             "Ramp rates": "Rate 1: 12.7 mm/min", "Results Table 1": "Column 1: Specimen label\nColumn 2: Maximum Force",
             "Saved with version": "4.01.21200", "image_PromptedTest.gif": "Prompted Test"})
    _method(root / "Templates" / "PLA tensile.im_tens", {"Method description": "PLA dog bones",
                                                        "Ramp rates": "Rate 1: 5 mm/min", "Saved with version": "4.43"})
    _method(root / "Templates" / "Service" / "Verification - Force Compression.im_ccyclic",
            {"Method description": "force verification"})
    _method(root / "Output" / "old PLA.is_tens", {"Saved by": "the operator"})
    (root / "Templates" / "notes.txt").write_text("not a method", encoding="utf-8")
    monkeypatch.setenv("INSTRONT_BLUEHILL_ROOT", str(root))
    bluehill.sim_set(state="BluehillHome")
    return root


def test_methods_lists_what_instront_may_load_in_bluehill_s_words(bluehill_folder):
    st = run({"all": {"kind": "methods"}, "comp": {"kind": "methods", "match": "compression example"},
              "one": {"kind": "methods", "method": "Templates/Instron Examples/Compression Example.im_comp"},
              "svc": {"kind": "methods", "method": "Templates/Service/Verification - Force Compression.im_ccyclic"},
              "out": {"kind": "methods", "method": "../secret.im_tens"}})
    listed = [m["method"] for m in st["results"]["all"]["methods"]]
    assert listed == ["Templates/Instron Examples/Compression Example.im_comp", "Templates/PLA tensile.im_tens"]
    assert st["results"]["all"]["never"] == ["Templates/Service"]                      # never the verification methods
    assert [m["method"] for m in st["results"]["comp"]["methods"]] == listed[:1]
    one = st["results"]["one"]
    assert one["test"] == "compression" and one["ramp_rates"] == ["Rate 1: 12.7 mm/min"]
    assert one["description"] == "This is an EXAMPLE COMPRESSION test method."
    assert one["results_table_1"] == ["Column 1: Specimen label", "Column 2: Maximum Force"]
    assert "image_PromptedTest.gif" not in one["bluehill_summary"]
    assert "never uses" in st["results"]["svc"]["not_possible"]
    assert "inside Bluehill's folder" in st["results"]["out"]["not_possible"]


def test_methods_blocks_never_folders_case_insensitively_and_checks_suffix(bluehill_folder):
    """Windows NTFS is case-insensitive: lowercase `Templates/service/...` must still hit `never`, and a sample whose
    stem contains `.im_` must not pass as a method."""
    _method(bluehill_folder / "Templates" / "fake.im_comp.is_tens", {"Method description": "not a method"})
    _method(bluehill_folder / "Templates" / "service_copy" / "ok.im_tens", {"Method description": "sibling ok"})
    st = run({
        "all": {"kind": "methods"},
        "lc_never": {"kind": "methods", "method": "Templates/service/Verification - Force Compression.im_ccyclic"},
        "up_never": {"kind": "methods", "method": "templates/SERVICE/Verification - Force Compression.im_ccyclic"},
        "fake_ext": {"kind": "methods", "method": "Templates/fake.im_comp.is_tens"},
        "sibling": {"kind": "methods", "method": "Templates/service_copy/ok.im_tens"},
    })
    listed = [m["method"] for m in st["results"]["all"]["methods"]]
    assert "Templates/fake.im_comp.is_tens" not in listed
    assert "Templates/service_copy/ok.im_tens" in listed
    assert "never uses" in st["results"]["lc_never"]["not_possible"]
    assert "never uses" in st["results"]["up_never"]["not_possible"]
    assert "not a Bluehill method" in st["results"]["fake_ext"]["not_possible"]
    assert st["results"]["sibling"]["complete"] and st["results"]["sibling"]["description"] == "sibling ok"


def test_samples_lists_the_saved_ones(bluehill_folder):
    st = run({"s": {"kind": "samples", "match": "pla"}})
    assert [s["sample"] for s in st["results"]["s"]["samples"]] == ["Output/old PLA.is_tens"]
    assert st["results"]["s"]["samples"][0]["test"] == "tension"


def test_load_opens_a_sample_from_a_method_only_when_none_is_open(bluehill_folder):
    m = "Templates/Instron Examples/Compression Example.im_comp"
    bluehill.sim_set(state="ReadyToStartTest")                          # a sample open: the operator's
    st = run({"l": {"kind": "load", "method": m}})
    assert "saves or closes it in Bluehill first" in st["results"]["l"]["not_possible"]
    bluehill.sim_set(state="BluehillHome")
    st = run({"l": {"kind": "load", "method": m}})
    assert st["state"] == "finished" and st["results"]["l"]["bluehill_state"] == "ReadyToStartTest"
    assert st["results"]["l"]["loaded"] == m and st["results"]["l"]["ready_to_test"]
    assert st["left_changed"]["state"] == ["BluehillHome", "ReadyToStartTest"]       # the request's own change, said
    assert st["restored"]["changed"].startswith("nothing put back")
    bluehill.sim_set(state="BluehillHome")
    st = run({"c": {"kind": "load", "sample": "Output/old PLA.is_tens"}})
    assert st["results"]["c"]["tested"] == 3
    st = run({"x": {"kind": "load", "method": "Templates/nothing here.im_tens"}})
    assert "no method" in st["results"]["x"]["not_possible"]


def test_specimen_settings_are_read_back(bluehill_folder):
    bluehill.sim_set(state="ReadyToStartTest", specimens=[])
    st = run({"s": {"kind": "specimen", "specimen": 1, "set": {
        "SpecimenWidth": {"value": 0.5, "unit": "Inches"}, "SpecimenLabel": "A1", "SpecimenGeometry": 1,
        "SpecimenExcludedState": False}}, "c": {"kind": "specimen", "choices": "SpecimenGeometry"}},
        timeout=30)
    back = {d["id"]: d for d in st["results"]["s"]["read_back"]}
    assert back["SpecimenWidth"]["value"] == 0.5 and back["SpecimenWidth"]["unit"] == "Inches"
    assert back["SpecimenLabel"]["value"] == "A1" and back["SpecimenGeometry"]["choice"] == "Circular"
    assert st["results"]["c"]["choices"][0] == {"index": 0, "choice": "Rectangular"}
    st = run({"r": {"kind": "specimen", "set": {"SpecimenLabel": "B", "SpecimenCalculatedArea": {"value": 1, "unit":
                                                                                                  "Millimeters"}}}})
    said = st["results"]["r"]["not_possible"]
    assert "ParameterIsReadOnly" in said and "SpecimenLabel = B" in said and "not touched" in said
    v = api.validate_request({"t": {"kind": "specimen", "set": {"SpecimenTestRate1": {"value": 5, "unit": "x"}}}})
    assert not v["ok"] and "a test_settings setting" in v["studies"]["t"]["errors"][0]
    bluehill.sim_set(state="BluehillHome")
    assert "shows no sample" in run({"n": {"kind": "specimen", "set": {"SpecimenLabel": "x"}}})["results"]["n"][
        "not_possible"]


def test_test_settings_ask_with_each_setting_and_read_it_back(bluehill_folder):
    """The go-ahead itself is labt's test (this_instrument.GO_AHEAD); here, what instront's question says of a
    test_settings study, and what Bluehill read back after it."""
    bluehill.sim_set(state="ReadyToStartTest")
    study = {"kind": "test_settings", "set": {"SpecimenTestRate1": {"value": 5, "unit": "MillimetersPerMinute"}}}
    r = api.run_studies({"rate": study}, wait_s=0, inline=True)
    q = until(lambda: api.study_status(r["request"]).get("awaiting_confirmation"))
    assert "SpecimenTestRate1 = 5 MillimetersPerMinute" in q["question"] and "Nothing moves" in q["question"]
    assert cli.main(["confirm", r["request"], "yes"]) == 0
    st = until(ended(r["request"]))
    assert st["state"] == "finished" and st["results"]["rate"]["read_back"][0]["value"] == 5


def test_save_puts_the_sample_in_save_to_never_over_a_file(bluehill_folder):
    run({"l": {"kind": "load", "method": "Templates/PLA tensile.im_tens"}})
    st = run({"s": {"kind": "save", "name": "PLA 2026-12-15"}})
    assert st["results"]["s"]["sample"] == "Output/instront/PLA 2026-12-15.is_tens" and st["results"]["s"]["saved"]
    assert (bluehill_folder / "Output" / "instront" / "PLA 2026-12-15.is_tens").is_file()
    st = run({"s": {"kind": "save", "name": "PLA 2026-12-15"}})
    assert "never saves over a file" in st["results"]["s"]["not_possible"]
    st = run({"s": {"kind": "save", "name": "a/b"}})
    assert "without folders" in st["results"]["s"]["not_possible"]
    assert run({"s": {"kind": "samples", "match": "2026-12-15"}})["results"]["s"]["matched"] == 1


def test_balance_reads_the_channel_after(bluehill_folder):
    bluehill.sim_set(force_kN=0.25)
    r = api.run_studies({"b": {"kind": "balance", "channel": "Force"}}, wait_s=0, inline=True)
    until(lambda: api.study_status(r["request"]).get("awaiting_confirmation"))
    assert cli.main(["confirm", r["request"], "yes"]) == 0
    st = until(ended(r["request"]))
    after = st["results"]["b"]["after"]
    assert after["unit"] == "KiloNewtons" and abs(after["value"]) < 0.02


def test_a_facility_user_gets_the_read_only_kinds_until_an_admin_allows_more(env, monkeypatch):
    from instron_translator.facility import FAC
    FAC.init()
    FAC.clear_cache()
    monkeypatch.setenv("INSTRONT_ACCESS", "user")
    FAC.clear_cache()
    kinds = set(api.study_format()["format"]["kinds"])
    assert kinds == {"read", "results", "methods", "samples"}
    r = api.validate_request({"l": {"kind": "load", "method": "Templates/PLA tensile.im_tens"}})
    assert not r["ok"]


# ---- a read's plot page and the view window (labt 2026.12.17.5)

def test_a_read_s_page_draws_the_first_channel_s_unit_against_time():
    from lab_translator import plotpage
    st = run({"r": {"kind": "read", "channels": ["Force", "Displacement"], "seconds": 2, "every_s": 1}})
    res = st["results"]["r"]
    assert res["plot_file"] == "r/plot.html" and "plot" not in res and res["readings_total"] == 3
    page = api.STORE.find(st["request"]) / res["plot_file"]
    assert plotpage.problems(page) == []
    d = plotpage.data_of(page.read_text(encoding="utf-8"))
    assert [s["name"] for s in d["series"]] == ["Force"] and d["unit"] == "KiloNewtons" and d["x_label"] == "s"
    assert len(d["series"][0]["x"]) == 3 and d["meta"]["read, not drawn (another unit)"] == "Displacement (Millimeters)"
    one = run({"o": {"kind": "read"}})["results"]["o"]
    assert "plot_file" not in one                                    # a single reading: no page


def test_the_view_window_draws_the_read_live_and_then_the_last_one(monkeypatch):
    from lab_translator import viewer as V
    from instron_translator import readings, viewer
    assert viewer.collect()["series"] == []                          # no read yet: "no data yet"
    seen = []
    real = readings.write_live

    def spy(rows, units, expected, live):
        real(rows, units, expected, live)
        if live:
            seen.append(viewer.collect())
    monkeypatch.setattr(readings, "write_live", spy)
    run({"r": {"kind": "read", "channels": ["Force"], "seconds": 2, "every_s": 1}})
    assert [d["points"] for d in seen] == [1, 2, 3] and all(d["live"] and d["expected"] == 3 for d in seen)
    after = viewer.collect()
    assert not after["live"] and after["points"] == 3 and after["note"] == "the last read"
    assert after["series"][0]["name"] == "Force" and after["unit"] == "KiloNewtons" and V.problems(after) == []
    rec = readings.read_live()
    rec.update(live=True, at=rec["at"] - 60)                         # a read whose runner died mid-way
    from lab_translator import store
    store.write_json(readings.live_path(), rec)
    assert "stopped writing" in viewer.collect()["note"] and not viewer.collect()["live"]


def test_read_statistics_thinning_and_throttling_without_numpy(monkeypatch):
    """Stdlib stats match ddof=1 / finite filtering, long reads thin to READINGS_KEPT and throttle live_read.json."""
    import math
    import subprocess
    import sys
    from instron_translator import readings

    # Importing instrument itself must never load numpy
    p = subprocess.run([sys.executable, "-X", "utf8", "-c",
                        "import sys, instron_translator.instrument; assert 'numpy' not in sys.modules"],
                       capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert p.returncode == 0, p.stderr

    samples = [
        {"Force": 1.0, "One": None, "Bad": None},
        {"Force": 2.0, "One": 5.5, "Bad": float("nan")},
        {"Force": 4.0, "One": float("nan"), "Bad": float("inf")},
        {"Force": float("nan"), "One": None, "Bad": None},
        {"Force": float("inf"), "One": None, "Bad": None},
        {"Force": None, "One": None, "Bad": None},
        {"Force": True, "One": None, "Bad": None},
    ]
    it = iter(samples)

    class FakeLink:
        def call(self, op, args=None, timeout_s=30.0):
            row = next(it)
            return {"state": "ReadyToStartTest",
                    "values": [{"name": k, "unit": "KiloNewtons", "value": v} for k, v in row.items()]}

    step = 1 / 65536
    out = instrument.Instron(FakeLink(), simulated=True).read(None, 6 * step, step, lambda: False)
    f = out["channels"]["Force"]
    assert f["n"] == 3 and f["last"] == 4.0 and f["min"] == 1.0 and f["max"] == 4.0
    assert f["mean"] == pytest.approx(7 / 3) and f["std"] == pytest.approx(math.sqrt(7 / 3))
    one = out["channels"]["One"]
    assert one["n"] == 1 and one["last"] == 5.5 and one["mean"] == 5.5 and one["std"] == 0.0
    bad = out["channels"]["Bad"]
    assert bad["n"] == 0 and bad["last"] is None and "mean" not in bad

    # Long read (> READINGS_KEPT = 600): thins to 600 keeping endpoints and throttles live_read.json after LIVE_FULL_ROWS
    idx = iter(range(650))

    class LongLink:
        def call(self, op, args=None, timeout_s=30.0):
            return {"state": "ReadyToStartTest",
                    "values": [{"name": "Force", "unit": "KiloNewtons", "value": float(next(idx))}]}

    writes = []
    real_write = readings.write_live

    def spy_write(rows, units, expected, live):
        writes.append((len(rows), live))
        real_write(rows, units, expected, live)

    monkeypatch.setattr(readings, "write_live", spy_write)
    long_out = instrument.Instron(LongLink(), simulated=True).read(["Force"], 649 * step, step, lambda: False)
    assert long_out["readings_total"] == 650 and len(long_out["readings"]) == instrument.READINGS_KEPT
    assert long_out["readings"][0]["Force"] == 0.0 and long_out["readings"][-1]["Force"] == 649.0
    assert long_out["channels"]["Force"]["n"] == 650
    live_writes = [n for n, live in writes if live]
    final_writes = [n for n, live in writes if not live]
    assert len(live_writes) == readings.LIVE_FULL_ROWS and final_writes == [650]


def test_viewer_collect_caches_and_detects_stale_without_file_change(monkeypatch):
    """Idle collect() returns the exact cached dict (hitting labt's same_obj fast path) without re-reading disk,
    yet still flips live -> stale after LIVE_STALE_S even when live_read.json stops changing."""
    import time as _time
    from lab_translator import store
    from instron_translator import readings, viewer

    now = 1_700_000_000.0
    monkeypatch.setattr(_time, "time", lambda: now)
    store.write_json(readings.live_path(), {
        "rows": [{"t_s": 0.0, "Force": 1.0}, {"t_s": 1.0, "Force": 2.0}],
        "units": {"Force": "KiloNewtons"}, "expected": 5, "readings": 2, "live": True, "at": now,
    })
    reads = []
    real_read = readings.read_live

    def spy_read():
        reads.append(1)
        return real_read()

    monkeypatch.setattr(readings, "read_live", spy_read)
    a = viewer.collect()
    b = viewer.collect()
    assert len(reads) == 1 and a is b and a["live"] and a["points"] == 2

    # Advance wall clock past LIVE_STALE_S without touching the file
    monkeypatch.setattr(_time, "time", lambda: now + readings.LIVE_STALE_S + 5)
    c = viewer.collect()
    d = viewer.collect()
    assert len(reads) == 1 and c is not a and c is d and not c["live"] and "stopped writing" in c["note"]

    # File updated -> cache invalidates and re-caches
    store.write_json(readings.live_path(), {
        "rows": [{"t_s": 0.0, "Force": 1.0}, {"t_s": 1.0, "Force": 2.0}, {"t_s": 2.0, "Force": 3.0}],
        "units": {"Force": "KiloNewtons"}, "expected": 3, "readings": 3, "live": False, "at": now + 2,
    })
    e = viewer.collect()
    f = viewer.collect()
    assert len(reads) == 2 and e is f and not e["live"] and e["points"] == 3 and e["note"] == "the last read"

    # File removed -> returns NO_DATA without serving stale cache
    readings.live_path().unlink()
    assert viewer.collect() is viewer.NO_DATA


def test_settings_winsetup_dedup_and_probe_cleanup(tmp_path, monkeypatch):
    """config.settings() reports Bluehill env vars; winsetup.install() checks Bluehill once; direct probe closes."""
    from lab_translator import winsetup as W
    from instron_translator import winsetup

    monkeypatch.setenv("INSTRONT_BLUEHILL_DIR", str(tmp_path / "bh_bin"))
    monkeypatch.setenv("INSTRONT_BLUEHILL_ROOT", str(tmp_path / "bh_root"))
    st = config.settings()
    assert st["INSTRONT_BLUEHILL_DIR"] == str(tmp_path / "bh_bin")
    assert st["INSTRONT_BLUEHILL_ROOT"] == str(tmp_path / "bh_root")

    monkeypatch.setattr(W, "add_to_path", lambda d, machine=False, log=None: True)
    log = W.Log(tmp_path / "install.log")
    winsetup.install(tmp_path / "python" / "pythonw.exe", tmp_path / "bin", on_path=False, compile_=False, log=log)
    text = (tmp_path / "install.log").read_text(encoding="utf-8")
    assert text.count("Bluehill's API") == 1 and text.count(".NET Framework") == 1

    closed = []

    class Boom:
        def snapshot(self):
            raise RuntimeError("boom")

    monkeypatch.setattr(instrument, "local", lambda: Boom())
    monkeypatch.setattr(instrument, "close", lambda: closed.append(1))
    assert cli.main(["probe"]) == 1 and closed == [1]
