"""config.py: settings (environment variables only) and the folders instront writes to.

| Variable | Meaning | Default |
|---|---|---|
| INSTRONT_MODE | instrument, or sim (the simulated instrument: any computer, no instrument) | instrument |
| INSTRONT_HOME | the profile, the lock (single mode) | ~/instront |
| INSTRONT_OUT | the request folders; the simulator's state (sim_*) | ~/instront_runs |
| INSTRONT_PROFILE | the machine profile (a person reviews it) | $HOME/profile.json; on a facility PC, the facility's |
| INSTRONT_FACILITY | the facility folder (labt: policy, usage, the shared profile and lock) | %ProgramData%\\instront on Windows |
| INSTRONT_ACCESS | `user`: this process is a facility user whatever its account (an admin's test entry; labt reads it) | unset |
"""
from __future__ import annotations

import os
from pathlib import Path

MODES = ("instrument", "sim")


def _path(var: str, default: Path) -> Path:
    v = os.environ.get(var, "").strip()
    return Path(v).expanduser() if v else default


def mode() -> str:
    m = os.environ.get("INSTRONT_MODE", "instrument").strip().lower() or "instrument"
    if m not in MODES:
        raise ValueError(f"INSTRONT_MODE={m!r}: use one of {', '.join(MODES)}")
    return m


def simulated() -> bool:
    return mode() == "sim"


def home() -> Path:
    return _path("INSTRONT_HOME", Path.home() / "instront")


def out_dir() -> Path:
    return _path("INSTRONT_OUT", Path.home() / "instront_runs")


def facility_dir() -> Path | None:
    """The facility folder (labt), whether or not `instront admin init` has made it."""
    v = os.environ.get("INSTRONT_FACILITY", "").strip()
    if v:
        return Path(v).expanduser()
    if os.name == "nt":
        return Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "instront"
    return None


def facility_active() -> bool:
    f = facility_dir()
    return bool(f and (f / "facility.json").exists())


def profile_path() -> Path:
    """The profile: INSTRONT_PROFILE; on a facility PC the facility's (every account reads the one a person
    reviewed; users cannot change it); else this account's."""
    default = (facility_dir() / "profile.json") if facility_active() else (home() / "profile.json")
    return _path("INSTRONT_PROFILE", default)


def lock_path() -> Path:
    """The instrument lock's record (labt's InstrumentLock adds <name>.lock beside it): on a facility PC in live\\,
    shared by every account (one request at a time, whoever's); else this account's home. The simulator's apart."""
    name = ("sim_" if simulated() else "") + "lock.json"
    if facility_active():
        return facility_dir() / "live" / name
    return home() / name


def settings() -> dict:
    return {"INSTRONT_MODE": mode(), "INSTRONT_HOME": str(home()), "INSTRONT_OUT": str(out_dir()),
            "INSTRONT_PROFILE": str(profile_path()),
            "INSTRONT_FACILITY": str(facility_dir()) if facility_dir() else None, "facility": facility_active()}
