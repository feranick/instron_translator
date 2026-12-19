"""The Windows installer's parts that run anywhere: winsetup (the checks, the Claude app's entry), the marker an update
leaves, the guides' links, the installer's own files, and its NSIS script where makensis is installed (GitHub's
Windows runner, a developer's computer). The setup itself is built, installed, updated and uninstalled on Windows by
the release workflow."""
import importlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from lab_translator import winsetup as W

import instron_translator
from instron_translator import cli, config, winsetup

ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "installer"


def build_installer():
    spec = importlib.util.spec_from_file_location("build_installer", INSTALLER / "build_installer.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    return b


def test_the_installed_commands_load(capsys):
    assert winsetup.check(W.Log())
    assert "the MCP server loads" in capsys.readouterr().out


def test_install_writes_the_entry_with_instront_mcp_on_the_path(tmp_path, monkeypatch):
    added = []
    monkeypatch.setattr(W, "add_to_path", lambda d, machine=False, log=None: added.append((Path(d), machine)) or True)
    log = W.Log(tmp_path / "install.log")
    code = winsetup.install(tmp_path / "python" / "pythonw.exe", tmp_path / "bin", on_path=True, compile_=False,
                            log=log)
    assert code in (0, 2)                                    # 2: a warning (no Tk here)
    assert added == [(tmp_path / "bin", True)]               # every account's PATH
    text = (tmp_path / "connect.txt").read_text(encoding="utf-8")
    assert '"instront-mcp"' in text and "instront bridge start" in text
    assert "the MCP server loads" in (tmp_path / "install.log").read_text(encoding="utf-8")


def test_without_the_path_the_entry_runs_the_module_with_the_console_python(tmp_path):
    py = Path(r"C:\Program Files\instront\python\pythonw.exe")
    e = W.connect_entry("instront", "instron_translator", py, False, target="me@pc", shell="powershell")["mcpServers"]["instront"]
    assert e["command"] == "ssh" and "ServerAliveInterval=30" in e["args"] and e["args"][-2] == "me@pc"
    assert e["args"][-1] == r'& "C:\Program Files\instront\python\python.exe" -m instron_translator.mcp_server'
    assert W.connect_entry("instront", "instron_translator", py, True, target="me@pc")["mcpServers"]["instront"]["args"][-1] == "instront-mcp"


def test_instront_connect_prints_and_writes_the_entry(capsys):
    assert cli.main(["connect", "--user", "me", "--host", "pc.example.org"]) == 0
    out = capsys.readouterr().out
    text = (config.home() / "connect.txt").read_text(encoding="utf-8")
    assert text.strip() in out and "me@pc.example.org" in text and "-m instron_translator.cli instrument'" in text


def test_instront_connect_gives_instront_mcp_from_the_installed_setup(capsys, monkeypatch):
    """duettat 2026-12-16: from the installed setup (its bin on the PATH) the entry is `instront-mcp`, as the
    installer's connect.txt; --full-path, or a pip install, gives this Python's full path (labt 2026.12.16.1)."""
    from lab_translator import winsetup as W
    monkeypatch.setattr(W, "installed_on_path", lambda tool, python=None, path=None: True)
    assert cli.main(["connect", "--user", "me", "--host", "pc"]) == 0
    out = capsys.readouterr().out
    assert '"instront-mcp"' in out and "-m instron_translator.mcp_server" not in out
    assert cli.main(["connect", "--user", "me", "--host", "pc", "--full-path"]) == 0
    assert "-m instron_translator.mcp_server" in capsys.readouterr().out
    monkeypatch.setattr(W, "installed_on_path", lambda tool, python=None, path=None: False)
    assert cli.main(["connect", "--user", "me", "--host", "pc"]) == 0
    assert "-m instron_translator.mcp_server" in capsys.readouterr().out
    assert cli.main(["connect", "--user", "me", "--host", "pc", "--on-path"]) == 0
    assert '"instront-mcp"' in capsys.readouterr().out


def test_an_update_in_progress_ends_instront_at_once(tmp_path, monkeypatch):
    """instront-installing beside the Python's folder: importing the package ends the process (exit 75)."""
    (tmp_path / "python").mkdir()
    marker = tmp_path / "instront-installing"
    marker.write_text("x", encoding="utf-8")
    monkeypatch.setattr(sys, "prefix", str(tmp_path / "python"))
    with pytest.raises(SystemExit) as e:
        importlib.reload(instron_translator)
    assert e.value.code == 75
    os.utime(marker, (0, 0))                                 # older than 15 minutes: a setup that did not finish
    importlib.reload(instron_translator)


def test_labt_s_guides_travel_with_the_setup(tmp_path):
    """labt 2026.12.19.4: the administrator's guide (labt's lab_translator/guides) goes in the setup beside this
    translator's guides, with instront's name, prefix and port; the Start menu has it for administrators."""
    b = build_installer()
    (tmp_path / "ADMIN_GUIDE.md").write_text("# Admin\n<!-- labt only: x -->\n`<tool>` names any\n<!-- /labt only -->\n"
                                             "`<tool> admin` `<PREFIX>_FACILITY` port `<port>`\n", encoding="utf-8")
    src = dict(b.guide_sources(tmp_path))
    assert list(src)[:len(b.DOCS)] == list(b.DOCS) and "ADMIN_GUIDE.md" in src
    assert src["ADMIN_GUIDE.md"] == "# Admin\n`instront admin` `INSTRONT_FACILITY` port `8923`\n"
    assert "ADMIN_GUIDE.md" not in dict(b.guide_sources(tmp_path / "none"))      # an older labt: left out
    assert b.doc_links_to_repo('<a href="ADMIN_GUIDE.html#x">a</a>', ver="V") == '<a href="ADMIN_GUIDE.html#x">a</a>'
    nsi = (INSTALLER / "instront.nsi").read_text(encoding="utf-8")
    assert '"$SMPROGRAMS\\instront\\instront guide for administrators.lnk" "$INSTDIR\\docs\\ADMIN_GUIDE.html"' in nsi


def test_the_guides_link_repository_files_at_this_tag():
    """labt 2026.12.18.3: every relative link that is not a shipped guide goes to the repository at the tag (a
    script and a JSON stayed broken while only .md links went)."""
    b = build_installer()
    html = b.doc_links_to_repo('<a href="planning.md#x">p</a> <a href="INSTALL.html">i</a>', ver="2026.01.01.1")
    assert "/blob/2026.01.01.1/planning.md#x" in html and 'href="INSTALL.html"' in html
    links = {"tools/read_sops.ps1": "/blob/V/tools/read_sops.ps1", "docs/commands.json#k": "/blob/V/docs/commands.json#k",
             "./tests/data/x.json": "/blob/V/tests/data/x.json", "examples/": "/tree/V/examples",
             "./": "/tree/V"}
    for link, to in links.items():
        assert b.doc_links_to_repo(f'<a href="{link}">x</a>', ver="V") == f'<a href="{b.REPO}{to}">x</a>', link
    for link in ("#section", "README.html#a", "./README.html#a", "INSTALL.md", "./INSTALL.md",
                 "https://example.org/a.json", "mailto:x@example.org", "/abs", "../outside.md"):
        assert b.doc_links_to_repo(f'<a href="{link}">x</a>', ver="V") == f'<a href="{link}">x</a>', link


def test_the_installer_s_files_are_there():
    nsi = (INSTALLER / "instront.nsi").read_text(encoding="utf-8")
    for f in re.findall(r'File "/oname=[^"]+" "([^"]+)"', nsi):
        assert (INSTALLER / f).exists(), f
    for f in ("instront.cmd", "instront-mcp.cmd", "instront-shell.ps1"):
        assert (INSTALLER / "bin" / f).exists(), f
    b = build_installer()
    assert b.version() == instron_translator.__version__
    assert all((ROOT / d).exists() for d in b.DOCS) and (ROOT / "examples").is_dir()
    assert "8923" in nsi and "instron_translator.winsetup install" in nsi and "instront-installing" in nsi
    # the session on the common desktop (every account sees it), removed by the uninstaller (labt 2026.12.15.4)
    assert 'CreateShortcut "$DESKTOP\\instront session.lnk"' in nsi and 'Delete "$DESKTOP\\instront session.lnk"' in nsi
    # the view window beside the session (labt 2026.12.17.2): pythonw, like the session's
    assert '"$SMPROGRAMS\\instront\\instront view.lnk" "$INSTDIR\\python\\pythonw.exe" "-m instron_translator.cli view"' in nsi
    init = nsi[nsi.index("Function .onInit"):]
    assert "SetShellVarContext all" in init[:init.index("FunctionEnd")]        # $DESKTOP: the common desktop
    end = (INSTALLER / "instront-end.ps1").read_text(encoding="utf-8")
    assert "runner.json" in end and "instront-exit" in end           # labt's request folders: the runner's pid


@pytest.mark.skipif(not shutil.which("makensis"), reason="NSIS not installed here")
def test_the_nsis_script_compiles(tmp_path):
    st = tmp_path / "stage"
    for d in ("python", "bin", "docs", "examples"):
        (st / d).mkdir(parents=True)
    for f in ("python/python.exe", "python/pythonw.exe", "docs/INSTALL.html"):
        (st / f).write_text("", encoding="utf-8")
    for f in (INSTALLER / "bin").iterdir():
        shutil.copy2(f, st / "bin" / f.name)
    out = tmp_path / "instront-setup-test.exe"
    p = subprocess.run(["makensis", "-V2", "-WX", "-DVERSION=2026.01.01.1", f"-DSTAGE={st}", f"-DOUTFILE={out}",
                        str(INSTALLER / "instront.nsi")], capture_output=True, text=True,
                       encoding="locale", errors="replace")   # makensis writes in the system's own encoding
    assert p.returncode == 0, p.stdout + p.stderr
    assert out.stat().st_size > 50_000


def test_the_labt_pin_is_kept_apart_from_the_instrument_s_libraries():
    """labt 2026.12.16.3: the pin's line, then a fixed line, then the instrument's own libraries: a pin move at
    `copier update` then never touches a line next to theirs, and merges on its own."""
    lines = (ROOT / "pyproject.toml").read_text(encoding="utf-8").splitlines()
    pin = next(i for i, line in enumerate(lines) if line.strip().startswith('"lab_translator=='))
    assert lines[pin + 1].strip() == "# the instrument's own libraries go below this line"
