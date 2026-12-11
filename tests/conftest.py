"""Every test on the simulated instrument, in its own folders (no instrument, any computer)."""
import time

import pytest

from instron_translator import profile


@pytest.fixture(autouse=True)
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("INSTRONT_MODE", "sim")
    monkeypatch.setenv("INSTRONT_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("INSTRONT_OUT", str(tmp_path / "out"))
    monkeypatch.setenv("INSTRONT_FACILITY", str(tmp_path / "facility"))      # not made: single mode
    monkeypatch.delenv("INSTRONT_PROFILE", raising=False)
    monkeypatch.delenv("INSTRONT_ACCESS", raising=False)
    from instron_translator.facility import FAC
    FAC.clear_cache()
    return tmp_path


@pytest.fixture()
def chat_answers():
    profile.set_value("operator.chat_answers", True)


def until(f, timeout=20.0, every=0.05):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        v = f()
        if v:
            return v
        time.sleep(every)
    raise AssertionError("timed out")
