"""The Windows installer's parts that run anywhere: where the helper is looked for, the Claude app's entry, and the
installer's files (the setup itself is built, installed and tried on Windows by the release workflow)."""
import re
from pathlib import Path

from instron_translator import bluehill, winsetup

ROOT = Path(__file__).resolve().parents[1]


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


def test_the_claude_app_s_entry():
    e = winsetup.connect_entry(True, Path("python.exe"))["mcpServers"]["instront"]
    assert e["command"] == "ssh" and e["args"][-1] == "instront-mcp"


def test_the_installer_s_files_are_there():
    nsi = (ROOT / "installer" / "instront.nsi").read_text()
    for f in re.findall(r'File "/oname=[^"]+" "([^"]+)"', nsi):
        assert (ROOT / "installer" / f).exists(), f
    for f in ("instront.cmd", "instront-mcp.cmd", "instront-shell.ps1"):
        assert (ROOT / "installer" / "bin" / f).exists(), f
        assert f.removesuffix(".cmd").removesuffix(".ps1") in nsi or f.endswith(".cmd")
    import importlib.util
    spec = importlib.util.spec_from_file_location("build_installer", ROOT / "installer" / "build_installer.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    assert b.version() == __import__("instron_translator").__version__
    assert all((ROOT / d).exists() for d in b.DOCS)
    assert "8923" in nsi and "instron_translator.winsetup install" in nsi and "instront-installing" in nsi
