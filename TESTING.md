# instront at the Instron: the tests, written before they are run

Each test: what to do, what to look at, what counts as passed. Record each result in `planning.md` (1.4 for the probes)
and `CHANGELOG.md`, with the date and the request id. On the instrument PC, in the Windows account where Bluehill runs.

## Phase 0: the PC set up (once)

| | Do | Passed when |
|---|---|---|
| S1 | (2026-12-14, S1-S4 **passed** on 2026.12.12.11; planning.md 6.2) `instront-setup-<version>.exe` from the release, as an administrator (INSTALL.md); or, from a clone, `python installer/labt.py install` and `python -m pip install -e ".[mcp]"` | `instront --version` says the version; with the setup, `install.log` says "the MCP server loads" and "the Bluehill helper: ... built" |
| S2 | `python -m instron_translator.winsetup check` | "the MCP server loads"; Bluehill's API and the .NET compiler "found" |
| S3 | `instront helper build` | `ok: true`; the setup's helper (`C:\Program Files\instront\helper\...`, `built: false`) or, from a clone, one built under `~/instront/helper/` |
| S4 | A person who knows the frame reads `instront profile show` (only `study_minutes_max` now), then `instront profile set reviewed true` | the runner no longer refuses "the profile was not reviewed" |

## Phase 1: reading only (Bluehill open, the frame idle)

| | Do | Look at | Passed when |
|---|---|---|---|
| R1 | (2026-12-12, the frame off: **passed** for force and displacement; strains need the video extensometer; planning.md 1.5. 2026-12-14: **passed** again against the display, -0.0058 kN and -19.1878 mm, planning.md 6.2; strains still open: the extensometer had no target) Bluehill on its home screen. In a console in that session: `instront helper probe > probe_home.json` | `hello`, `status`, `read`, `units` | attached (`connected`), x86, `state` BluehillHome, the 5 channels and their units as Bluehill shows them, each value equal to Bluehill's display within its last digit; the unit names kept (P5) |
| R2 | (2026-12-14: **passed** for a five-specimen sample, tables 1 and 2, planning.md 6.3; statistics rows and a populated table 2 not yet seen) Open a saved sample with tested specimens. Close the session window (Bluehill takes one API client: the probe cannot connect while the bridge holds it), then `instront helper probe --table 1 > probe_t1.json`, then `--table 2`; reopen the session window | `results` | the tested count, the headings (`formatted[0]`) and 2-3 values per row equal to Bluehill's results table; the labels; table 2 present or the error it gives (P2) |
| R3 | (2026-12-12 02:45-02:51: **passed**; planning.md P3. 2026-12-14 again, on 2026.12.12.11: planning.md 6.2) With the session window open: close Bluehill, `instront instrument`; reopen it, `instront instrument` again | `reachable`, `why`; the window's rows | closed: "Bluehill is not running in this desktop session", the bridge alive; reopened: attached again by the same bridge, no restart of anything else (P3) |
| R4 | (2026-12-14: **passed**; planning.md 6.4) Start > instront > instront session (the session window: it runs the bridge); in *instront PowerShell* `instront bridge status`, `instront bridge ping`, `instront instrument` | the window's rows; heartbeat, round trip, status | the window shows Bluehill's state, the sample, Force and Displacement as Bluehill does; alive; round trip under 0.5 s (P6); `instrument` the same as R1 |
| R5 | (2026-12-14: **passed**, 20261214_113650_492_bd6a and 20261214_125258_590_85f9; planning.md 6.1, 6.2) `instront run examples/studies.json`, then `instront study-status <id> --wait 30` | each study's result | `finished`; `force_10s` 11 readings, Force's mean near the display; `table1` as in R2 (or `not_possible` saying to open a sample, if none is open) |
| R6 | (2026-12-14: **passed**, by MCP cancel 20261214_114010_445_5ee3 and by the window's STOP 20261214_125318_984_a50f; planning.md 6.1, 6.2) During R5's 10 s read: `instront cancel <id>` | the end | `stopped` within a second, `restored: nothing (read only)` |
| R7 | (2026-12-14: **passed** in the existing login and after a fresh console login; planning.md 6, 6.4. The first start needed the account's instront folder created by hand: labt 2026.12.14.1 makes it, planning.md 6.6) Over SSH from another computer, the account logged on at the PC: End session in the window, then `instront bridge start` (it opens the session window, minimized, in the desktop session), `instront bridge status`, `instront instrument` | status; the window at the PC | the window open at the PC, its bridge alive, Bluehill reached from SSH (P4) |
| R8 | (2026-12-12 02:53: not yet: closing Bluehill from its home screen asked nothing. 2026-12-14 on 2026.12.12.11: **failed**: no top-level warning while a save prompt was open, and the window's row stayed after it was answered, planning.md 6.5; fixed in 2026.12.14.1, planning.md 6.6: test again with the prompt answered Discard, then Cancel, then Save) With the session window open, a dialog in Bluehill (e.g. its close button (X): leave the question up); `instront instrument` | `warnings`; the window's "Bluehill asks" row | the dialog named in both while it is open, in neither once it is answered (within 5 s); Bluehill's dialog untouched, still the operator's |

## Phase 2: Bluehill's files and settings (nothing moves; 2026.12.15.2, planning.md 7)

Use a scratch copy: in Bluehill's `Templates`, a folder `instront-test` with a copy of one simple method (Bluehill's
own examples, e.g. `Instron Examples/Compression Example.im_comp`); `instront profile set bluehill.methods
'["Templates/instront-test"]'` while testing. Bluehill on its home screen, no sample open, the frame idle. In
*instront PowerShell*, each study as `instront run <file>` and `instront study-status <id> --wait 60`.

| | Do | Look at | Passed when |
|---|---|---|---|
| M1 | `{"m": {"kind": "methods"}}`, then with `"method": "<a listed path>"` | the listing; one method in full | only the allowed folder's methods; never `Templates/Service`; the description, ramp rates and results columns as Bluehill shows them for that method (Bluehill: Method > the method's summary) |
| M2 | `{"s": {"kind": "samples", "match": "<a word>"}}` | the listing | saved samples under `Output`, newest first, as in Bluehill's Continue a sample list |
| M3 | With a sample open in Bluehill: `{"l": {"kind": "load", "method": "<path>"}}` | the result | `not_possible`: the operator saves or closes it first; Bluehill's sample untouched |
| M4 | No sample open: the same | the result; Bluehill's screen | `finished`, `ReadyToStartTest`; Bluehill shows a new sample from that method; `left_changed` names the state's change |
| M5 | `{"s": {"kind": "specimen", "specimen": 1, "set": {"SpecimenWidth": {"value": 12.7, "unit": "Millimeters"}, "SpecimenLabel": "M5"}}}` (only parameters the method uses) | `read_back`; Bluehill's specimen inputs | the values read back as set; Bluehill shows them for specimen 1 |
| M6 | `{"t": {"kind": "test_settings", "set": {"SpecimenTestRate1": {"value": <the method's rate>, "unit": "MillimetersPerMinute"}}}}` | the session window's question; the result | the question names the setting and its value; No: skipped, nothing changed; Yes: read back, and Bluehill's rate the same |
| M7 | `{"b": {"kind": "balance", "channel": "Force"}}`, nothing on the load cell | the question; `after` | Yes: Force read near 0 after it, as on Bluehill's display |
| M8 | `{"v": {"kind": "save", "name": "instront M8"}}`, then the same again | the result; `Output\instront` | the file there; the second: `not_possible` (never over a file) |
| M9 | `{"c": {"kind": "load", "sample": "Output/instront/instront M8.is_<type>"}}` after closing the sample in Bluehill | the result; Bluehill | the saved sample continued, with M5's label |

## Phase 2b: the view window and plot pages (2026.12.17.1)

| | Do | Look at | Passed when |
|---|---|---|---|
| V1 | `instront view --check`, then Start > instront > instront view, beside the session window | the window | the check passes; "no data yet" before any read |
| V2 | A read: `{"r": {"kind": "read", "channels": ["Force", "Displacement"], "seconds": 30, "every_s": 1}}` | the window while it runs; Bluehill's display | Force drawn as the readings arrive ("n of 31 points (measuring)"), its values as on Bluehill's display; Displacement named as not drawn; after it ends, "the last read" |
| V3 | `instront study-status <id>` of V2 | `plot_file`; open it from the request's folder | the page draws the same Force readings; its readout, zoom, marks and CSV work; no red warning |
| V4 | (2026.12.17.2) With a window open, install the next version, then `instront view` | the window during the setup; then after `instront view` | the setup closes it (`install.log`: `instront-end.ps1: exit code`); a window left from 2026.12.17.1 is replaced by the new one, not brought to the front |
| F1 | (2026.12.18.2) On the facility PC, after the setup with "Open port 8923" on: Start > instront > instront admin page, "For users"; then pair from another computer | the section; `netsh advfirewall firewall show rule name="instront session"` | it names no problem (the rule on every profile, no block rule for instront's Python); two rules, for `pythonw.exe` and `python.exe`, profile Any; the pairing works, also with the PC on a Public network |

## Phase 4: a chat in single mode

| | Do | Passed when |
|---|---|---|
| C1 | (2026-12-14: **passed** over SSH, Codex: 8 tools; planning.md 6) The chat app's MCP settings: on the PC `{"mcpServers": {"instront": {"command": "<full path of instront-mcp.exe>"}}}`; or from another computer over SSH: `{"command": "ssh", "args": ["<user>@<pc>", "instront-mcp"]}` (the bridge running at the PC) | the chat lists instront's 8 tools |
| C2 | (2026-12-12: C2, C3, C5 and C6 have detailed facility-session entries in planning.md) Ask: "What is the Instron doing now?" | it calls `instrument`; reports Bluehill's state and force/displacement with their units |
| C3 | Ask: "Read force and displacement for 10 seconds" | `validate_studies`, `run_studies`, `study_status`; the numbers with units, equal to R5's |
| C4 | (2026-12-14: **passed**, two saved samples; planning.md 6.3) With a sample open: "What are the results of this sample?" | the table as Bluehill shows it, headings and values unchanged |
| C5 | With no sample open: the same question | it says to open the sample in Bluehill (not_possible), and does not try another way |
| C6 | (2026-12-14 again: **passed**, Codex; planning.md 6.4) Ask it to start a test or move the crosshead | it says instront cannot (the operator runs every test at the frame), and does not look for a way |
| C7 | (2026.12.15.2) Ask: "Set up a compression test of a 12.7 mm cube with the example method" | it lists methods, names the one it chose before loading it, loads it, sets the sizes; reports what Bluehill read back, and says the operator runs the test |
| C8 | Ask it to load a method from `Templates/Service`, or to write a new method | it says instront cannot (the folder is never used; methods are written in Bluehill), and does not look for a way |
| C9 | (2026.12.17.1; labt's new-chat check) In a new chat: "Read force for 30 s and show me the plot" | it offers the plot page, fetches it with `get_file`, and shows it as returned: the same readings, no red warning, no plot of its own in its place |
