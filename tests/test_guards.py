"""The guards every translator gets (labt 2026.12.12.4-5, from ftirt's and instront's notes), on instront's kinds:
the studies' order, the admin's read-only diagnostics, Bluehill's dialogs, what a request left changed, the probe, and
the bridge's verbs reading Bluehill directly. labt's template has these on its placeholder kinds (wait, move); instront
reads only, so: `read` and `results` for its kinds, and a change in Bluehill during a request for what was left."""
import json

from instron_translator import api, bluehill, bridge, cli, config, instrument, session
from instron_translator.facility import FAC
from conftest import until


def ended(req):
    return lambda: (lambda s: s if s["state"] in ("finished", "stopped", "failed", "refused") else None)(
        api.study_status(req))


def test_order_runs_the_names_as_given_not_as_they_arrive():
    """ftirt 2026-12-11: {F2_diag_at_gain2, F2_gain1, F2_diag_after} reached it sorted, and ran so."""
    studies = {"a_last": {"kind": "read"}, "b_first": {"kind": "read"}}
    v = api.validate_request(studies, order=["b_first", "a_last"])
    assert v["ok"] and v["order"] == ["b_first", "a_last"]
    bad = api.validate_request(studies, order=["b_first", "b_first", "z"])
    assert not bad["ok"] and {"order: each name once", "order: missing a_last", "order: no study named z"} <= set(
        bad["errors"])
    r = api.run_studies(studies, order=["b_first", "a_last"], wait_s=0, inline=True)
    until(ended(r["request"]))
    assert api.jobs()["requests"][0]["studies"] == ["b_first", "a_last"]


def test_diagnostics_is_the_admin_s_and_reads_everything():
    bluehill.sim_set(state="BluehillHome")
    r = api.run_studies({"d": {"kind": "diagnostics"}}, wait_s=0, inline=True)
    st = until(ended(r["request"]))
    assert st["state"] == "finished"
    snap = st["results"]["d"]["snapshot"]
    assert snap["state"] == "BluehillHome" and snap["sample_open"] is False
    assert snap["channels"]["Force"] == "KiloNewtons" and st["results"]["d"]["dialogs"] == []
    assert "diagnostics" in api.study_format()["format"]["kinds"]          # single mode: the person is the admin
    assert not api.validate_request({"d": {"kind": "diagnostics", "x": 1}})["ok"]


def test_a_facility_user_never_gets_diagnostics(env, monkeypatch):
    from lab_translator.facility import current_user
    FAC.init()
    FAC.clear_cache()
    pol, _ = FAC.load_policy()
    pol["users"][current_user()] = {"allowed": True, "kinds": ["read", "diagnostics"]}
    FAC.save_policy(pol, "test: diagnostics listed for a user")
    monkeypatch.setenv("INSTRONT_ACCESS", "user")
    FAC.clear_cache()
    assert "diagnostics" not in api.study_format()["format"]["kinds"]
    r = api.validate_request({"d": {"kind": "diagnostics"}})
    assert not r["ok"] and "the instrument admin's only" in " ".join(r["errors"])


def test_a_dialog_bluehill_reported_shows_and_reads_go_on():
    """Bluehill's API reports a dialog when it opens, not when it closes (Instron.dialogs): the window and
    `instrument` show the last one; a read is not refused (it sends nothing into Bluehill)."""
    bluehill.sim_set(events=[{"t": "2026-12-12T07:50:00Z", "event": "dialog", "text": "Save changes to the sample?"}])
    assert "Save changes to the sample?" in api.instrument()["instrument"]["warnings"][0]
    h = bridge.host()
    assert h.start(poll=0.02)
    try:
        rows = until(lambda: (lambda rs: rs if any(r[0] == "Bluehill asks" for r in rs) else None)(
            session.Panel().rows()))
        assert ["Bluehill asks", "Save changes to the sample? (answer it in Bluehill)"] in rows
    finally:
        h.end_when_free()
    r = api.run_studies({"now": {"kind": "read"}}, wait_s=0, inline=True)
    assert until(ended(r["request"]))["state"] == "finished"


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


def test_the_probe_goes_through_the_bridge_and_refuses_beside_it(capsys):
    """2026-12-12 (P3): Bluehill's API takes one client at a time; a probe started beside the bridge timed out."""
    bluehill.sim_set(state="BluehillHome")
    assert cli.main(["probe"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["through"] == "this process" and out["snapshot"]["state"] == "BluehillHome"
    h = bridge.host()
    assert h.start(poll=0.02)
    try:
        until(lambda: bridge.Link().heartbeat()["alive"])
        assert cli.main(["probe"]) == 0
        out = json.loads(capsys.readouterr().out)
        assert out["through"].startswith("the bridge") and out["snapshot"]["state"] == "BluehillHome"
        assert cli.main(["probe", "--direct"]) == 1
        assert "one client at a time" in json.loads(capsys.readouterr().out)["errors"][0]
    finally:
        h.end_when_free()


def test_the_bridge_s_verbs_never_call_the_bridge(monkeypatch):
    """2026-12-12: the template's status verb called instrument.connect(), which here is the bridge itself."""
    def no():
        raise AssertionError("a bridge verb called connect()")
    monkeypatch.setattr(instrument, "connect", no)
    h = bridge.host()
    assert h.start(poll=0.02)
    try:
        until(lambda: bridge.Link().heartbeat()["alive"])
        assert bridge.Link().call("status", timeout_s=5)["result"]["state"]
        assert "snapshot" in bridge.Link().call("snapshot", timeout_s=5)
    finally:
        h.end_when_free()


def test_the_request_line_says_running_once():
    p = session.Panel()
    r = api.run_studies({"long": {"kind": "read", "seconds": 30}}, wait_s=0, inline=True)
    line = until(lambda: (lambda v: v.get("line") if v.get("can_stop") and "running" in (v.get("line") or "")
                          else None)(p.view()["request"]))
    assert "running, running" not in line
    api.cancel(r["request"])
    until(ended(r["request"]))


def test_the_window_shows_live_values_and_says_when_they_are_old():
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
    finally:
        h.end_when_free()
    busy = {"state": "busy", "verb": "read", "since": 1000.0, "instrument": {"reachable": True, "as_of": 990.0}}
    assert session.as_of_note(busy).startswith("as of ") and "while the bridge answers read" in session.as_of_note(busy)
    assert session.as_of_note({**busy, "instrument": {"as_of": 1001.0}}) == ""          # published during the verb


def test_nan_and_infinity_are_refused():
    """2026.12.12.6: JSON from a chat can carry NaN, and every comparison with it is false."""
    for bad in (float("nan"), float("inf"), float("-inf")):
        assert not api.validate_request({"r": {"kind": "read", "seconds": bad}})["ok"]
        assert not api.validate_request({"r": {"kind": "read", "every_s": bad}})["ok"]


def test_a_failed_study_says_why_and_the_rest_say_not_started(monkeypatch):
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


def test_a_refused_request_says_so_for_every_study():
    bluehill.sim_set(running=False)
    r = api.run_studies({"a": {"kind": "read"}, "b": {"kind": "read"}}, wait_s=0, inline=True)
    st = until(ended(r["request"]))
    assert st["state"] == "refused" and "not running" in st["error"]
    assert all(v["skipped"].startswith("not started: ") for v in st["results"].values())


def test_the_bridge_releases_bluehill_when_it_stops(monkeypatch):
    """2026.12.12.6: Bluehill's API takes one client at a time; the bridge kept it after it stopped."""
    closed = []
    monkeypatch.setattr(instrument, "close", lambda: closed.append(1))
    h = bridge.host()
    assert h.start(poll=0.02)
    h.end_when_free()
    h.stop()
    assert closed == [1]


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


def test_close_after_reaches_the_facility_window(monkeypatch):
    """2026-12-12: on a facility PC a test session (--close-after) never ended."""
    from lab_translator import sessionui
    from instron_translator import facility_session
    got = {}
    monkeypatch.setattr(config, "facility_active", lambda: True)
    monkeypatch.setattr(facility_session, "main", lambda minimized=False, close_after=None: got.update(
        minimized=minimized, close_after=close_after) or 0)
    assert session.main(minimized=True, close_after=3) == 0 and got == {"minimized": True, "close_after": 3}
    assert "close_after" in __import__("inspect").signature(sessionui.main).parameters


def test_the_mcp_server_starts_without_the_instrument_s_libraries():
    """instront-mcp starts over SSH each time the Claude app does; numpy (instrument.py's) delays the tools. The MCP
    server, the API, the session window and the facility load no instrument module."""
    import subprocess
    import sys
    code = ("import sys; import instron_translator.mcp_server, instron_translator.api, instron_translator.session, "
            "instron_translator.facility, instron_translator.runner, instron_translator.cli; "
            "print(sorted(m for m in ('instron_translator.instrument', 'numpy', 'scipy') if m in sys.modules))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "[]", out.stdout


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
