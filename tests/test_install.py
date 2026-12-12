"""The Bluehill helper as the installer leaves it: the installer's build comes first, a missing Bluehill says so
(labt's test_installer.py checks the installer's files; the release workflow builds and installs the setup)."""
from instron_translator import bluehill


def test_the_installed_helper_comes_first(tmp_path, monkeypatch):
    monkeypatch.setattr(bluehill, "installed_root", lambda: tmp_path / "Program Files" / "instront" / "helper")
    mine = bluehill.helper_exe()
    assert "Program Files" not in str(mine) and mine.name == bluehill.HELPER_NAME     # none installed: this account's
    installed = bluehill.installed_root() / bluehill.helper_key() / bluehill.HELPER_NAME
    installed.parent.mkdir(parents=True)
    installed.write_bytes(b"MZ")
    assert bluehill.helper_exe() == installed
    assert bluehill.build()["built"] is False                                       # there: nothing to build


def test_no_bluehill_says_so(tmp_path, monkeypatch):
    monkeypatch.setenv("INSTRONT_BLUEHILL_DIR", str(tmp_path / "nothing"))
    b = bluehill.build(root=tmp_path / "helper")
    assert not b["ok"] and "Bluehill's API is not at" in b["errors"][0]
