# instront at the Instron: the tests, written before they are run

Each test: what to do, what to look at, what counts as passed. Record each result in `planning.md` (1.4 for the probes)
and `CHANGELOG.md`, with the date and the request id. On the instrument PC, in the Windows account where Bluehill runs.

## Phase 0: the PC set up (once)

| | Do | Passed when |
|---|---|---|
| S1 | `instront-setup-<version>.exe` from the release, as an administrator (INSTALL.md); or, from a clone, `python installer/labt.py install` and `python -m pip install -e ".[mcp]"` | `instront --version` says the version; with the setup, `install.log` says "the MCP server loads" and "the Bluehill helper: ... built" |
| S2 | `python -m instron_translator.winsetup check` | "the MCP server loads"; Bluehill's API and the .NET compiler "found" |
| S3 | `instront helper build` | `ok: true`; the setup's helper (`C:\Program Files\instront\helper\...`, `built: false`) or, from a clone, one built under `~/instront/helper/` |
| S4 | A person who knows the frame reads `instront profile show` (only `study_minutes_max` now), then `instront profile set reviewed true` | the runner no longer refuses "the profile was not reviewed" |

## Phase 1: reading only (Bluehill open, the frame idle)

| | Do | Look at | Passed when |
|---|---|---|---|
| R1 | (2026-12-12, the frame off: **passed** for force and displacement; strains need the video extensometer; planning.md 1.5) Bluehill on its home screen. In a console in that session: `instront helper probe > probe_home.json` | `hello`, `status`, `read`, `units` | attached (`connected`), x86, `state` BluehillHome, the 5 channels and their units as Bluehill shows them, each value equal to Bluehill's display within its last digit; the unit names kept (P5) |
| R2 | Open a saved sample with tested specimens. Close the session window (Bluehill takes one API client: the probe cannot connect while the bridge holds it), then `instront helper probe --table 1 > probe_t1.json`, then `--table 2`; reopen the session window | `results` | the tested count, the headings (`formatted[0]`) and 2-3 values per row equal to Bluehill's results table; the labels; table 2 present or the error it gives (P2) |
| R3 | (2026-12-12 02:45-02:51: **passed**; planning.md P3) With the session window open: close Bluehill, `instront instrument`; reopen it, `instront instrument` again | `reachable`, `why`; the window's rows | closed: "Bluehill is not running in this desktop session", the bridge alive; reopened: attached again by the same bridge, no restart of anything else (P3) |
| R4 | Start > instront > instront session (the session window: it runs the bridge); in *instront PowerShell* `instront bridge status`, `instront bridge ping`, `instront instrument` | the window's rows; heartbeat, round trip, status | the window shows Bluehill's state, the sample, Force and Displacement as Bluehill does; alive; round trip under 0.5 s (P6); `instrument` the same as R1 |
| R5 | `instront run examples/studies.json`, then `instront study-status <id> --wait 30` | each study's result | `finished`; `force_10s` 11 readings, Force's mean near the display; `table1` as in R2 (or `not_possible` saying to open a sample, if none is open) |
| R6 | During R5's 10 s read: `instront cancel <id>` | the end | `stopped` within a second, `restored: nothing (read only)` |
| R7 | Over SSH from another computer, the account logged on at the PC: End session in the window, then `instront bridge start` (it opens the session window, minimized, in the desktop session), `instront bridge status`, `instront instrument` | status; the window at the PC | the window open at the PC, its bridge alive, Bluehill reached from SSH (P4) |
| R8 | (2026-12-12 02:53: not yet: closing Bluehill from its home screen asked nothing; try when closing a sample after R2) With the session window open, a dialog in Bluehill (e.g. its close button (X): leave the question up); `instront instrument` | `warnings`; the window's "Bluehill asks" row | the dialog named in both; Bluehill's dialog untouched, still the operator's |

## Phase 4: a chat in single mode

| | Do | Passed when |
|---|---|---|
| C1 | The chat app's MCP settings: on the PC `{"mcpServers": {"instront": {"command": "<full path of instront-mcp.exe>"}}}`; or from another computer over SSH: `{"command": "ssh", "args": ["<user>@<pc>", "instront-mcp"]}` (the bridge running at the PC) | the chat lists instront's 8 tools |
| C2 | (2026-12-12: C2, C3, C5 and C6 have detailed facility-session entries in planning.md) Ask: "What is the Instron doing now?" | it calls `instrument`; reports Bluehill's state and force/displacement with their units |
| C3 | Ask: "Read force and displacement for 10 seconds" | `validate_studies`, `run_studies`, `study_status`; the numbers with units, equal to R5's |
| C4 | With a sample open: "What are the results of this sample?" | the table as Bluehill shows it, headings and values unchanged |
| C5 | With no sample open: the same question | it says to open the sample in Bluehill (not_possible), and does not try another way |
| C6 | Ask it to start a test or move the crosshead | it says instront cannot (read only), and does not look for a way |
