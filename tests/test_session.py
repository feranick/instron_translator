"""The session window (session.py, on labt's sessionui and bridge.Host): the bridge hosted in its process, one at a
time, what both windows show of instront (Panel: the instrument, the request, the go-ahead, STOP), and ending while a
request runs. The Tk windows themselves are labt's, tested there."""
import time

from lab_translator import sessionui
from lab_translator.bridge import Client

from instron_translator import api, bridge, config, facility_session, session
from conftest import until

STUDIES = {"now": {"kind": "read"}, "t": {"kind": "results"}}         # no kind needs the go-ahead yet


def test_the_session_hosts_the_bridge_one_at_a_time(monkeypatch):
    from instron_translator import instrument
    closed = []
    monkeypatch.setattr(instrument, "close", lambda: closed.append(True))     # Bluehill's one connection let go
    h = bridge.host()
    assert h.start(poll=0.02)
    c = Client("instront", config.bridge_dir())
    until(lambda: c.alive()[0])
    assert c.heartbeat()["kind"] == "session" and bridge.Link().call("ping", timeout_s=5)["mode"] == "sim"
    second = bridge.host()
    assert not second.start() and "a session" in second.error
    assert h.end_when_free() and not h.serving() and closed == [True]


def test_the_panel_shows_the_request_and_its_stop():
    """No kind needs the go-ahead yet (studies.GO_AHEAD_KINDS): the panel shows the request and STOP."""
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


def test_stop_from_the_panel():
    p = session.Panel()
    r = api.run_studies({"long": {"kind": "read", "seconds": 60}}, wait_s=0, by="test")
    until(lambda: p.view()["request"].get("can_stop"))
    p.stop(r["request"])
    st = until(lambda: (lambda s: s if s["state"] == "stopped" else None)(api.study_status(r["request"])), timeout=10)
    assert st["stopped_from"] == session.WHERE


def test_ending_the_session_waits_for_a_running_request():
    h = bridge.host()
    assert h.start(poll=0.02)
    r = api.run_studies({"long": {"kind": "read", "seconds": 2}}, wait_s=0, by="test")
    until(lambda: session.holder())
    t0 = time.time()
    assert h.end_when_free(timeout=20)                     # the request finished first, then the bridge stopped
    assert time.time() - t0 >= 0.5 and not session.holder()
    assert api.study_status(r["request"])["state"] == "finished"


def test_the_facility_panel_says_where_the_bridge_runs():
    rows = dict(facility_session.Panel().rows())
    assert rows["the bridge"] == "not running"
    h = facility_session.host_bridge()
    try:
        assert dict(facility_session.Panel().rows())["the bridge"] == "in this window"
    finally:
        facility_session.end_hosted()
    assert not h.serving()


def test_the_panel_never_calls_the_instrument(monkeypatch):
    """view() runs on the window's thread every second, with the bridge in the same process: files only (labt's
    sessionui; ftirt 2026.12.11.48 slowed the whole desktop by asking its software from here)."""
    from instron_translator import instrument

    def no(*a, **k):
        raise AssertionError("the session window called the instrument")
    monkeypatch.setattr(instrument, "connect", no)
    p = session.Panel()
    assert p.view()["rows"] == [["the Instron", "not known: the bridge is not running"]]
    h = bridge.host()
    assert h.start(poll=0.02)
    try:
        until(lambda: p.view()["rows"][0][1].startswith("Bluehill:"))   # the watcher's, in the heartbeat
        rows = dict(p.view()["rows"])
        assert rows["the Instron"] == "Bluehill: ReadyToStartTest" and rows["the sample"] == "open, 3 tested"
        assert rows["Force"].endswith("KiloNewtons") and rows["Displacement"].endswith("Millimeters")
        assert dict(facility_session.Panel().rows())["the Instron"] == "Bluehill: ReadyToStartTest"
    finally:
        h.end_when_free()
