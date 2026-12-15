# instront: the Instron for LLM-based tools

instront (instron_translator) lets a chat run studies on the Instron (Instron 68TM-50): it writes `{name: study}`,
instront checks it against the limits a person set, runs it one request at a time with a person's go-ahead before
anything moves, and reports what it read back. On a shared facility PC it runs on labt (lab_translator): each
account's limits, usage, sessions paired from the user's own computer, the admin page.

The Instron is a 68TM-50 universal testing frame (50 kN), driven by Bluehill Universal on its PC. instront reaches
Bluehill through Bluehill's own API: a small C# helper built at the PC, in Bluehill's desktop session, behind labt's
bridge (planning.md 1.3). It reads Bluehill's channels (force, displacement, strain, time) and the results tables of
the open sample; lists Bluehill's methods and saved samples and describes them in Bluehill's own words; opens a new
sample from a method or continues a saved one; sets a sample's and its specimens' settings (test rates, temperatures
and grip pressure with a person's go-ahead), each read back; saves the sample; balances a channel (planning.md 7). It
moves nothing: the operator runs every test at the frame and answers Bluehill's dialogs. Methods stay Bluehill's
files, in the folders an administrator allows (the profile's `bluehill`).

At the PC: the setup (INSTALL.md) builds the Bluehill helper; then **Start > instront > instront session** in the
account where Bluehill runs: the session window, which runs the bridge to Bluehill and shows Bluehill's state, force
and displacement, the request and STOP (or `instront bridge start` from SSH, `instront bridge at-logon` at every
log-in).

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
| the instrument PC | `instront-setup-<version>.exe` from the releases (https://github.com/feranick/instron_translator/releases): `INSTALL.md` |
| a chat on the instrument PC or over SSH | `instront-mcp` (stdio); `instront connect` gives the Claude app's entry for another computer |
| the session window at the PC (the bridge to Bluehill, the request, the go-ahead, STOP) | `instront session`; `instront bridge start` (from SSH), `bridge status`, `bridge ping` |
| a probe at the PC (everything readable, as JSON, to paste) | `instront probe` |
| a facility user's chat | `instront session` at the PC, then labt-client pairs (labt's USER_GUIDE) |
| the command line | `instront --help` |
| the session window at the PC (the bridge to Bluehill, the request, STOP) | `instront session`; `instront bridge start` (from SSH), `bridge status`, `bridge ping` |
| the Claude app's entry for another computer | `instront connect` |
| the simulator | `INSTRONT_MODE=sim` (`instront bridge --sim` serves it through a bridge) |

## Documents

`INSTALL.md` (the installer, the bridge, a chat on the PC or over SSH, a facility PC), `GUIDE.md` (how to build
instront for the instrument), `planning.md` (what was found and decided), `TESTING.md`
(the tests at the instrument), `CHANGELOG.md`. The vendor's documents and the kit's probes: `other/`.

Generated from labt's translator template (labt 2026.12.12.3); `copier update` brings its later changes.
