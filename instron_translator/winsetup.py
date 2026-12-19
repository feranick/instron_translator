"""winsetup.py: what the Windows installer does beyond copying files (installer/instront.nsi calls it).

The installer puts a private Python (python.org's embeddable build, every dependency already in its
Lib/site-packages, tkinter added) in <install>/python and the launchers in <install>/bin, for every account
(C:\\Program Files\\instront). Then it runs, with that Python:

  python -m instron_translator.winsetup install [--path] [--compile]
  python -m instron_translator.winsetup uninstall
  python -m instron_translator.winsetup check        every import the installed commands need, logged (no change)

install:   every package imports, the MCP server loads ("the MCP server loads": the release workflow looks for it in
           install.log), tkinter works (labt's session window), the instrument's own checks; precompiles (--compile);
           <install>/bin on the machine's PATH (--path: every account, and SSH logins); <install>/connect.txt: how
           the Claude app on another computer starts instront-mcp here over SSH.
uninstall: removes the PATH entry. Each account's profile and results (~\\instront, ~\\instront_runs) and the facility
           folder (C:\\ProgramData\\instront) are kept.
Exit codes: 0 done, 1 failed, 2 done with warnings (the installer then says so).

`instront connect` (cli.py): the same entry for this account, printed and written to ~\\instront\\connect.txt.
The common steps are labt's (lab_translator.winsetup); the instrument's own are `instrument_checks`.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

from lab_translator import winsetup as W

MODULES = ["lab_translator", "instron_translator", "mcp", "cryptography", "segno", "psutil", "filelock"]
NEEDS = ("The session window must be open at the PC, in the desktop session where Bluehill runs: it runs the "
         "bridge (Start > instront > instront session, or `instront bridge start` over SSH).")


def check(log: W.Log | None = None, bluehill: bool = True) -> bool:
    log = log or W.Log()
    ok = W.check_imports(MODULES, log, also=["instron_translator.mcp_server"])
    if ok:
        log("the MCP server loads")
    if bluehill:
        bluehill_found(log)
    return ok


def bluehill_found(log: W.Log) -> bool:
    """Bluehill's API and the .NET Framework's compiler, where the helper is built from."""
    from . import bluehill
    dll, csc = bluehill.api_dir() / "Bluehill.API.dll", bluehill.csc_path()
    if dll.exists():
        log(f"Bluehill's API: {dll}")
    else:
        log.warn(f"Bluehill's API is not at {dll}: install Bluehill Universal (or set INSTRONT_BLUEHILL_DIR); "
                 "instront runs on the simulator meanwhile (INSTRONT_MODE=sim)")
    if csc.exists():
        log(f"the .NET Framework compiler: {csc}")
    else:
        log.warn(f"the .NET Framework 4 compiler is not at {csc}: the Bluehill helper cannot be built")
    return dll.exists() and csc.exists()


def instrument_checks(install_dir: Path, log: W.Log) -> None:
    """Bluehill's API and the compiler found, and the Bluehill helper built once, for every account, into
    <install>/helper (bluehill.helper_exe looks there first). A missing piece is a warning (the installer finishes
    and says so), never a failure: instront still runs on the simulator, and each account builds the helper at its
    first use once Bluehill is there."""
    from . import bluehill
    if not bluehill_found(log):
        return
    b = bluehill.build(root=install_dir / "helper")
    if b["ok"]:
        log(f"the Bluehill helper: {b['exe']} ({'built' if b.get('built') else 'already there'})")
    else:
        log.warn(f"the Bluehill helper was not built ({'; '.join(b['errors'])}): each account builds it at first "
                 f"use (`instront helper build` shows why){chr(10) + b['output'] if b.get('output') else ''}")


def connect_text(python: Path, on_path: bool, target: str | None = None) -> str:
    entry = W.connect_entry("instront", "instron_translator", python, on_path, target)
    return W.connect_text("instront", "instron_translator", entry, python, on_path, needs=NEEDS)


def install(python: Path, bindir: Path, on_path: bool, compile_: bool, log: W.Log) -> int:
    from . import __version__
    log(f"instront {__version__}: Python {sys.version.split()[0]} at {python}")
    if not check(log, bluehill=False):
        log("the installed packages do not load: the installation is incomplete")
        return 1
    W.check_tk(log, without="go-aheads are then `instront confirm` at the PC")
    instrument_checks(bindir.parent, log)
    if compile_:
        W.precompile(python, log)
    if on_path and not W.add_to_path(bindir, machine=True, log=log) and log.warnings:
        log("PATH: use the Start menu's 'instront PowerShell' meanwhile")
    W.write_connect(bindir.parent, connect_text(W.console_python(python), on_path), log)
    return 2 if log.warnings else 0


def uninstall(bindir: Path, log: W.Log) -> int:
    W.remove_from_path(bindir, machine=True, log=log)
    log("kept: each account's profile and results (~\\instront, ~\\instront_runs) and the facility folder; an account "
        "that ran `instront bridge at-logon` keeps its scheduled task 'instront session' until `instront bridge stop`; "
        "remove the 'instront' entry from the Claude app on the other computer yourself")
    return 2 if log.warnings else 0


def connect(user: str | None = None, host: str | None = None, on_path: bool | None = None) -> str:
    """`instront connect`: the entry and its check, printed by the CLI and written to ~/instront/connect.txt.
    on_path None: `instront-mcp` when this is the installed setup and its bin is on the PATH (as the installer's
    connect.txt), else this Python's full path (a pip install); True or False to choose (labt 2026.12.16.1)."""
    from . import config
    if on_path is None:
        on_path = W.installed_on_path("instront")
    target = f"{user or getpass.getuser()}@{host or W.this_host()}"
    text = connect_text(W.console_python(sys.executable), on_path, target)
    W.write_connect(config.home(), text, W.Log())
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="winsetup", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("action", choices=["install", "uninstall", "check"])
    ap.add_argument("--path", action="store_true", help="add the launchers' folder to the machine's PATH")
    ap.add_argument("--compile", action="store_true", help="precompile the packages")
    ap.add_argument("--python", help="the Python instront runs with (default: this one)")
    ap.add_argument("--bin", help="the launchers' folder (default: <python>/../bin)")
    a = ap.parse_args(argv)
    python = Path(a.python or sys.executable).resolve()
    bindir = Path(a.bin).resolve() if a.bin else python.parent.parent / "bin"
    if a.action == "check":
        log = W.Log()
        return W.exit_code(check(log), log)
    log = W.Log(python.parent.parent / "install.log")
    if os.name != "nt":
        log("winsetup install/uninstall are for Windows")
        return 1
    return install(python, bindir, a.path, a.compile, log) if a.action == "install" else uninstall(bindir, log)


if __name__ == "__main__":
    sys.exit(main())
