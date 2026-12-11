"""winsetup.py: what the Windows installer runs after copying the files (labt's helpers; GUIDE.md, "The installer").

  python -m instron_translator.winsetup check      every import the installed commands need, logged; Bluehill's API
                                                   and the .NET compiler the helper is built with
  python -m instron_translator.winsetup bridge     build the helper; run the bridge at each log-in of this account, in
                                                   its desktop session (where Bluehill runs), and now
"""
from __future__ import annotations

import sys

from lab_translator import winsetup as W

MODULES = ["lab_translator", "instron_translator", "mcp", "numpy"]


def check(log: W.Log | None = None) -> bool:
    log = log or W.Log()
    ok = W.check_imports(MODULES, log, also=["instron_translator.mcp_server"])
    if ok:
        log("the MCP server loads")
    from . import bluehill
    dll, csc = bluehill.api_dir() / "Bluehill.API.dll", bluehill.csc_path()
    log(f"Bluehill's API: {dll} {'found' if dll.exists() else 'NOT FOUND (install Bluehill, or set INSTRONT_BLUEHILL_DIR)'}")
    log(f"the .NET Framework compiler: {csc} {'found' if csc.exists() else 'NOT FOUND'}")
    return ok


def bridge(log: W.Log | None = None) -> bool:
    """The helper built, and the bridge registered to run at each log-in of this account (and started now)."""
    log = log or W.Log()
    from . import bluehill, cli, config
    b = bluehill.build()
    log(f"the Bluehill helper: {b.get('exe')} ({'built' if b.get('built') else 'there'})" if b["ok"]
        else f"the Bluehill helper not built: {'; '.join(b['errors'])}")
    cmd, args = cli._bridge_command()
    return W.register_at_logon(cli.TASK, cmd, args, log=log, workdir=str(config.home()), start=True) and b["ok"]


def main(argv=None) -> int:
    a = list(sys.argv[1:] if argv is None else argv)
    if a[:1] in (["check"], ["bridge"]):
        log = W.Log()
        return W.exit_code((check if a[0] == "check" else bridge)(log), log)
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
