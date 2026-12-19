"""The way to Bluehill: the helper's protocol, the bridge in between, and the helper's C# compiled against the API's
signatures (tests/bluehill_stub), all without Bluehill."""
import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from instron_translator import bluehill, instrument
from instron_translator.bluehill import BluehillError, HelperProcess

ROOT = Path(__file__).resolve().parents[1]
FAKE = textwrap.dedent('''
    import json, sys, time
    for line in sys.stdin:
        r = json.loads(line)
        op = r["op"]
        if op == "hang":
            time.sleep(60)
            continue
        if op == "die":
            sys.exit(3)
        if op == "fail":
            out = {"id": r["id"], "ok": False, "error": "Bluehill shows no sample", "api_error": "SampleNotOpen"}
        else:
            out = {"id": r["id"], "ok": True, "result": {"op": op, "args": r["args"]}}
        print(json.dumps(out), flush=True)
        if op == "quit":
            break
''')


@pytest.fixture()
def fake(tmp_path):
    p = tmp_path / "fake_helper.py"
    p.write_text(FAKE, encoding="utf-8")
    h = HelperProcess([sys.executable, str(p)])
    yield h
    h.close()


def test_the_helper_protocol(fake):
    assert fake.call("status", {"values": True}) == {"op": "status", "args": {"values": True}}
    with pytest.raises(BluehillError) as e:
        fake.call("fail")
    assert e.value.code == "SampleNotOpen" and "no sample" in str(e.value)
    assert fake.last["ok"] is False and fake.alive()                       # an error is an answer: still running


def test_a_hung_or_dead_helper_is_started_again(fake):
    with pytest.raises(BluehillError) as e:
        fake.call("hang", timeout_s=1)
    assert e.value.code == "NoAnswer" and not fake.alive()
    assert fake.call("hello")["op"] == "hello"                             # a new helper
    with pytest.raises(BluehillError) as e:
        fake.call("die", timeout_s=5)
    assert e.value.code == "HelperEnded"
    assert fake.call("hello")["op"] == "hello"


@pytest.fixture()
def served(tmp_path):
    """labt's bridge with the simulated Bluehill, in this process; the Instron through its folder."""
    from lab_translator import bridge
    from instron_translator import bridge as B
    folder = tmp_path / "bridge"
    b = bridge.Bridge("instront", B.verbs(bluehill.SimBluehill()), folder, version="test", mode="sim")
    b.heartbeat()                           # as `instront bridge` does before it serves
    b.serve_in_background(poll=0.02)
    yield instrument.Instron(bluehill.BridgeLink(folder))
    b.stop_and_wait()


def test_the_probe_leaves_bluehill_to_a_running_bridge(fake, monkeypatch):
    """Bluehill takes one API client at a time (planning.md P3): while the bridge is alive the probe connects not."""
    monkeypatch.setattr(bluehill, "bridge_attached", lambda folder=None: {"alive": True, "pid": 4284, "state": "idle"})
    monkeypatch.setattr(bluehill, "HelperProcess", lambda *a, **k: fake)
    out = bluehill.probe(table=1)
    assert out["hello"]["op"] == "hello" and out["units"]["op"] == "units"              # no connection needed
    for name in ("status", "read", "results"):
        assert out[name]["code"] == "BridgeAttached" and "session window" in out[name]["error"]
    assert out["bridge"]["pid"] == 4284
    monkeypatch.setattr(bluehill, "bridge_attached", lambda folder=None: None)
    assert bluehill.probe()["read"]["op"] == "read"                                    # no bridge: it reads


def test_no_bridge_holds_nothing(tmp_path):
    assert bluehill.bridge_attached(tmp_path / "never") is None


def test_brief_status_filters_channels():
    sim = bluehill.SimBluehill()
    bluehill.sim_set(extensometer=False, events=[{"t": "1", "event": "state", "text": "ReadyToStartTest"}])
    st = sim.call("status", {"values": True, "brief": True, "channels": ["Force", "Displacement"], "events": 0})
    assert [c["name"] for c in st["channels"]] == ["Displacement", "Force"]
    assert "locked" not in st and all("error" not in c for c in st["channels"])
    assert st["events"] == []
    assert len(sim.call("status", {"values": False, "events": 1})["events"]) == 1


def test_through_the_bridge(served):
    st = served.status()
    assert st["reachable"] and st["bridge"]["alive"] and st["state"] == "ReadyToStartTest"
    assert {c["name"] for c in st["channels"]} >= {"Force", "Displacement"}
    r = served.read(["Force"], 1, 0.5, lambda: False)
    assert r["readings_total"] == 3 and r["channels"]["Force"]["unit"] == "KiloNewtons"
    assert served.results(1, "results")["tested"] == 3
    choices = served.choices("SpecimenGeometry")
    assert isinstance(choices, list) and choices[0] == {"index": 0, "choice": "Rectangular"}
    units = served.link.call("units")
    assert isinstance(units, list) and "KiloNewtons" in units
    assert "_bridge" not in served.link.call("status", {"values": False})
    bluehill.sim_set(state="BluehillHome")
    with pytest.raises(instrument.NotPossible, match="Continue a sample"):  # Bluehill's refusal crosses the bridge
        served.results(1, "results")


def test_no_bridge_says_how_to_start_it(tmp_path):
    st = instrument.Instron(bluehill.BridgeLink(tmp_path / "nobody")).status()
    assert not st["reachable"] and st["code"] == "BridgeNotRunning" and "instront bridge" in st["why"]


def _compiler():
    csc = bluehill.csc_path()
    if os.name == "nt" and csc.exists():
        return "csc", str(csc)
    if shutil.which("mcs") and shutil.which("mono"):
        return "mcs", "mcs"
    return None, None


@pytest.mark.skipif(_compiler()[0] is None, reason="no C# compiler (Windows' .NET Framework csc, or mono's mcs)")
def test_the_helper_compiles_and_answers(tmp_path):
    """BluehillHelper.cs against the API's signatures, with the options instront builds it with on the PC (C# 5,
    x86); then it answers without Bluehill: hello, units, and Bluehill not running."""
    kind, cc = _compiler()
    stub = ROOT / "tests" / "bluehill_stub" / "BluehillApiStub.cs"
    dll, exe = tmp_path / "Bluehill.API.dll", tmp_path / "helper.exe"
    refs = ["/r:System.ServiceModel.dll", "/r:System.Runtime.Serialization.dll"]
    lang = ["/langversion:5"] if kind == "mcs" else []
    subprocess.run([cc, "/nologo", "/target:library", f"/out:{dll}", *refs, str(stub)], check=True)
    src = tmp_path / "BluehillHelper.cs"
    src.write_bytes(bluehill.helper_source())
    cmd = bluehill.compile_command(src, exe, dll, csc=Path(cc) if kind == "csc" else None)
    if kind == "mcs":
        cmd = ["mcs", *lang, *[c for c in cmd[1:] if c != "/nologo"]]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert p.returncode == 0, p.stdout + p.stderr
    run = [str(exe), str(tmp_path)] if kind == "csc" else ["mono", str(exe), str(tmp_path)]
    h = HelperProcess(run)
    try:
        hello = h.call("hello", timeout_s=30)
        assert hello["helper"] == "4" and hello["bluehill_pids"] == [] and not hello["connected"]
        assert "Newtons" in h.call("units")
        with pytest.raises(BluehillError) as e:
            h.call("status")
        assert e.value.code == "BluehillNotRunning" and "open Bluehill Universal" in str(e.value)
        with pytest.raises(BluehillError) as e:
            h.call("jump")
        assert e.value.code == "UnknownOp"
    finally:
        h.close()
    # The helper's open dialog (R8, planning.md 6.5): from Bluehill's dialog callback to its next state change.
    check = tmp_path / "DialogCheck.cs"
    check.write_text("""using System; using Instron.Bluehill.API.BluehillAPI.Enums; using Instront;
class C { static void Main() {
  var e = new Events();
  Console.WriteLine(e.OpenDialog() == null ? "none" : "open");
  var r = e.OnBluehillDialog(EnumMessageID.SaveSample, "Save changes to the sample?", EnumMessageDiagResult.Yes);
  var d = e.OpenDialog();
  Console.WriteLine(r + "|" + d["id"] + "|" + d["text"]);
  e.OnStateChanged(EnumBluehillState.SampleClosed);
  Console.WriteLine(e.OpenDialog() == null ? "none" : "open");
  e.OnBluehillDialog(EnumMessageID.SaveSample, "again", EnumMessageDiagResult.Yes);
  e.OnBluehillClosing();
  Console.WriteLine(e.OpenDialog() == null ? "none" : "open");
} }""", encoding="utf-8")
    out = tmp_path / "check.exe"
    cmd = [cc, "/nologo", "/platform:x86", f"/out:{out}", f"/r:{dll}", f"/r:{exe}", *refs, str(check)]  # as the helper
    if kind == "mcs":
        cmd = ["mcs", *lang, *[c for c in cmd[1:] if c != "/nologo"]]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    assert p.returncode == 0, p.stdout + p.stderr
    p = subprocess.run([str(out)] if kind == "csc" else ["mono", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=tmp_path)
    assert p.stdout.split() == ["none", "None|SaveSample|SaveSample:", "Save", "changes", "to", "the", "sample?",
                                "none", "none"], p.stdout + p.stderr
