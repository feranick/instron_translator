"""winsetup.py: what the Windows installer does beyond copying files (installer/instront.nsi calls it; dsxt's model).

The installer puts a private Python (python.org's embeddable build, every dependency already in its
Lib/site-packages, tkinter added) in <install>/python and the launchers in <install>/bin, for every account
(C:\\Program Files\\instront). Then it runs, with that Python:

  python -m instron_translator.winsetup install [--path] [--compile]
  python -m instron_translator.winsetup uninstall
  python -m instron_translator.winsetup check
  python -m instron_translator.winsetup bridge      (an account's own: the bridge at each of its log-ins, and now)

install:   every package imports, the MCP server loads, tkinter works (the facility's session window); Bluehill's
           API and the .NET Framework's compiler found; the Bluehill helper built once into <install>/helper, for every
           account (a warning if Bluehill is not there: it is then built for each account at first use);
           precompiles (--compile); <install>/bin on the machine's PATH (--path: every account, and SSH logins);
           <install>/connect.txt: how the Claude app on another computer starts instront-mcp here over SSH.
uninstall: removes the PATH entry. Profiles and results (each account's INSTRONT_HOME, INSTRONT_OUT) are kept.
check:     the imports, Bluehill's API and the compiler (no change).
Exit codes: 0 done, 1 failed, 2 done with warnings (the installer then asks to read its details).
"""
from __future__ import annotations

import argparse
import getpass
import json
import os
import socket
import sys
from pathlib import Path

from lab_translator import winsetup as W
from lab_translator.winsetup import Log

MODULES = ["numpy", "psutil", "cryptography", "segno", "mcp", "lab_translator", "instron_translator"]


def check(log: Log | None = None) -> bool:
    """Every package imports, then the MCP server loads: its line, "the MCP server loads", is what the installer's
    test looks for in install.log."""
    log = log or Log()
    ok = W.check_imports(MODULES, log, also=["instron_translator.mcp_server"])
    if ok:
        log("the MCP server loads")
    bluehill_found(log)
    return ok


def bluehill_found(log: Log) -> bool:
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


def tk(log: Log) -> None:
    try:
        import tkinter
        log(f"tkinter {tkinter.TkVersion}: the session window (a facility PC) can open")
    except Exception as exc:  # noqa: BLE001
        log.warn(f"no tkinter ({exc}): the facility's session window cannot open (single mode is not affected)")


def helper(install_dir: Path, log: Log) -> None:
    """The Bluehill helper, built once for every account into <install>/helper (bluehill.helper_exe looks there
    first)."""
    from . import bluehill
    if not ((bluehill.api_dir() / "Bluehill.API.dll").exists() and bluehill.csc_path().exists()):
        return                                  # bluehill_found said why
    b = bluehill.build(root=install_dir / "helper")
    if b["ok"]:
        log(f"the Bluehill helper: {b['exe']} ({'built' if b.get('built') else 'already there'})")
    else:
        log.warn(f"the Bluehill helper was not built ({'; '.join(b['errors'])}): each account builds it at first "
                 f"use (`instront helper build` shows why){chr(10) + b['output'] if b.get('output') else ''}")


def precompile(python: Path, log: Log) -> None:
    import compileall
    import re
    site = Path(python).parent / "Lib" / "site-packages"
    log(f"precompiling {site}")
    compileall.compile_dir(str(site), quiet=1, rx=re.compile(r"[\\/](tests?|testing)[\\/]"), workers=0)


def connect_entry(on_path: bool, python: Path) -> dict:
    """The Claude app's MCP entry on another computer: SSH to this PC and start instront-mcp."""
    target = f"{getpass.getuser()}@{socket.gethostname()}"
    cmd = "instront-mcp" if on_path else f'"{python}" -m instron_translator.mcp_server'
    return {"mcpServers": {"instront": {"command": "ssh", "args": ["-T", "-x", "-o", "BatchMode=yes", target, cmd]}}}


def write_connect(folder: Path, python: Path, on_path: bool, log: Log) -> Path | None:
    p = folder / "connect.txt"
    text = ("instront from another computer (the Claude app on a Mac): the entry for its MCP settings\n"
            "(Claude desktop: Settings > Developer > Edit Config, claude_desktop_config.json). The account is the one\n"
            "that installed instront: use the account you log in with over SSH (OpenSSH Server must be on, and your\n"
            "SSH key in that account's authorized_keys). The bridge must run at the PC, in the desktop session where\n"
            "Bluehill runs (Start > instront > instront bridge, or `instront bridge start` over SSH while that\n"
            "account is logged on at the PC).\n\n"
            "On the PC itself, the entry is {\"mcpServers\": {\"instront\": {\"command\": \"instront-mcp\"}}}.\n\n"
            + json.dumps(connect_entry(on_path, python), indent=2) + "\n")
    try:
        p.write_text(text, encoding="utf-8")
        log(f"how to connect from another computer: {p}")
        return p
    except OSError as exc:
        log.warn(f"connect.txt not written ({exc})")
        return None


def install(python: Path, bindir: Path, on_path: bool, compile_: bool, log: Log) -> int:
    from . import __version__
    log(f"instront {__version__}: Python {sys.version.split()[0]} at {python}")
    if not check(log):
        log("the installed packages do not load: the installation is incomplete")
        return 1
    tk(log)
    helper(bindir.parent, log)
    if compile_:
        precompile(python, log)
    if on_path and not W.add_to_path(bindir, machine=True, log=log) and log.warnings:
        log("PATH: use the Start menu's 'instront PowerShell' meanwhile")
    write_connect(bindir.parent, python, on_path, log)
    return 2 if log.warnings else 0


def uninstall(bindir: Path, log: Log) -> int:
    W.remove_from_path(bindir, machine=True, log=log)
    log("kept: each account's profile and results (~\\instront, ~\\instront_runs); an account that ran `instront "
        "bridge at-logon` keeps its scheduled task 'instront bridge' until `instront bridge stop` (it fails "
        "harmlessly without instront); remove the 'instront' entry from the Claude app on the other computer yourself")
    return 2 if log.warnings else 0


def bridge(log: Log | None = None) -> bool:
    """This account: the helper built, the bridge at each of its log-ins in its desktop session, and now."""
    log = log or Log()
    from . import bluehill, cli, config
    b = bluehill.build()
    log(f"the Bluehill helper: {b.get('exe')} ({'built' if b.get('built') else 'there'})" if b["ok"]
        else f"the Bluehill helper not built: {'; '.join(b['errors'])}")
    cmd, args = cli._bridge_command()
    return W.register_at_logon(cli.TASK, cmd, args, log=log, workdir=str(config.home()), start=True) and b["ok"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="winsetup", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("action", choices=["install", "uninstall", "check", "bridge"])
    ap.add_argument("--path", action="store_true", help="add the launchers' folder to the machine's PATH")
    ap.add_argument("--compile", action="store_true", help="precompile the packages")
    ap.add_argument("--python", help="the Python instront runs with (default: this one)")
    ap.add_argument("--bin", help="the launchers' folder (default: <python>/../bin)")
    a = ap.parse_args(argv)
    python = Path(a.python or sys.executable).resolve()
    bindir = Path(a.bin).resolve() if a.bin else python.parent.parent / "bin"
    if a.action in ("check", "bridge"):
        log = Log()
        return W.exit_code((check if a.action == "check" else bridge)(log), log)
    log = Log(python.parent.parent / "install.log")
    if os.name != "nt":
        log("winsetup install/uninstall are for Windows")
        return 1
    return install(python, bindir, a.path, a.compile, log) if a.action == "install" else uninstall(bindir, log)


if __name__ == "__main__":
    sys.exit(main())
