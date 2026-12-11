# instront: the Instron for LLM-based tools

instront (instron_translator) lets a chat run studies on the Instron (Instron 68TM-50): it writes `{name: study}`,
instront checks it against the limits a person set, runs it one request at a time with a person's go-ahead before
anything moves, and reports what it read back. On a shared facility PC it runs on labt (lab_translator): each
account's limits, usage, sessions paired from the user's own computer, the admin page.

The Instron is a 68TM-50 universal testing frame (50 kN), driven by Bluehill Universal on its PC. instront reaches
Bluehill through Bluehill's own API: a small C# helper built at the PC, in Bluehill's desktop session, behind labt's
bridge (planning.md 1.3). **Today it reads only**: live readings of Bluehill's channels (force, displacement, strain,
time) and the results tables of the sample the operator has open in Bluehill. It does not start tests, move the
crosshead, open samples or answer Bluehill's dialogs: those stay with the operator, in Bluehill (planning.md 2).

At the PC (TESTING.md, phase 0): `instront helper build` once, then `instront bridge` in the session where Bluehill
runs (or `instront bridge start` from SSH, `instront bridge at-logon` for every log-in).

## Install

On the instrument PC: `instront-setup-<version>.exe` from the releases (INSTALL.md). For development:

```
python installer/labt.py install
pip install -e ".[mcp,test]"
pytest -q tests                     # on the simulated instrument
```

## Use

| | |
|---|---|
| a chat on the instrument PC or over SSH | `instront-mcp` (stdio) |
| a facility user's chat | `instront session` at the PC, then labt-client pairs (labt's USER_GUIDE) |
| the command line | `instront --help` |
| the simulator | `INSTRONT_MODE=sim` (`instront bridge --sim` serves it through a bridge) |
| the bridge to Bluehill | `instront bridge` (in Bluehill's session), `instront bridge start` (from SSH), `instront bridge status` |

## Documents

`INSTALL.md` (the installer, the bridge, a chat on the PC or over SSH, a facility PC), `GUIDE.md` (how to build
instront for the instrument), `planning.md` (what was found and decided), `TESTING.md`
(the tests at the instrument), `CHANGELOG.md`. The vendor's documents and the kit's probes: `other/`.

Generated from labt's translator template (labt 2026.12.10.20); `copier update` brings its later changes.
