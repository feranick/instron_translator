"""The desktop-session bridge (bridge.py, on labt's): a round trip on the simulator, its heartbeat, the CLI's status
and ping, and what a caller hears when no bridge runs."""
import pytest

from lab_translator.bridge import BridgeError

from instron_translator import bridge, cli, config
from conftest import until


@pytest.fixture()
def served():
    b = bridge.make()
    b.serve_in_background(poll=0.02)
    until(lambda: bridge.Link().heartbeat()["alive"])
    yield b
    b.stop_and_wait()


def test_ping_and_status_go_through_the_bridge(served):
    link = bridge.Link()
    r = link.call("ping", timeout_s=5)
    assert r["mode"] == "sim" and r["version"]
    st = link.call("status", timeout_s=5)                               # Bluehill's status, read by the bridge
    assert st["ok"] and st["result"]["state"] == "ReadyToStartTest"
    until(lambda: link.heartbeat()["instrument"].get("reachable"))      # the watcher's, in the heartbeat
    hb = link.heartbeat()
    assert hb["alive"] and hb["mode"] == "sim" and hb["instrument"]["state"] == "ReadyToStartTest"
    assert hb["instrument"]["values"]["Force"][1] == "KiloNewtons"
    assert config.bridge_dir().name == "sim_bridge"


def test_the_cli_says_status_and_ping(served, capsys):
    assert cli.main(["bridge", "status"]) == 0
    assert cli.main(["bridge", "ping"]) == 0
    assert '"round_trip_s"' in capsys.readouterr().out


def test_no_bridge_says_how_to_start_it(capsys):
    with pytest.raises(BridgeError) as e:
        bridge.Link().call("ping", timeout_s=1)
    assert "instront bridge start" in str(e.value)
    assert cli.main(["bridge", "ping"]) == 1 and cli.main(["bridge", "status"]) == 1


def test_an_unknown_verb_is_an_answer(served):
    with pytest.raises(BridgeError) as e:
        bridge.Link().call("jump", timeout_s=5)
    assert "jump" in str(e.value)


def test_a_failure_in_bluehill_is_an_answer(served):
    from instron_translator import bluehill
    bluehill.sim_set(state="BluehillHome")
    r = bridge.Link().call("results", {"table": 1}, timeout_s=5)
    assert not r["ok"] and r["code"] == "SampleNotOpen" and "Continue a sample" in r["error"]


def test_the_task_opens_the_session_window():
    cmd, args = bridge.command()
    assert args == "-m instron_translator.cli session --minimized" and bridge.TASK == "instront session"
