# instront: planning

What is decided, what is next, and what was found at the instrument (with the date and the request id), newest last.

## 0. Where it stands (2026-12-11)

- **Goal now: a chat talking to the Instron as early as possible** (Nicola, 2026-12-11); the bridge and the rest are
  refined after. So 2026.12.11.2 is **read only**: two kinds (`read`, `results`), no go-ahead, nothing moves.
- Runs end to end on the simulator (25 tests, the helper's C# compiled and run with mono). **Installed at the PC
  2026-12-11** (instront-setup 2026.12.11.3, TESTING.md S1-S3: install.log clean, the helper built); phase 1 next.
- labt pin moved to 2026.12.10.21 for `lab_translator.bridge` (and the release's `client.yml@` with it).
- 2026.12.11.3: the Windows installer (step 9; INSTALL.md); the setup builds the Bluehill helper at the PC.
- 2026.12.12.2: labt 2026.12.12.1's template taken in (`copier update`, `software: Bluehill`): the bridge runs in the
  session window (`instront session`; `bridge start` over SSH opens it), which shows Bluehill's state, the sample,
  force and displacement, a dialog waiting, the request and STOP (Nicola, 2026-12-12). The installer is labt's, with
  instront's own (the helper built at install, ended on update).

## 1. The control surface

**Bluehill Universal's API: a vendor SDK, the best case (GUIDE.md section 3, first choice).** The documents are in
`other/Instron-Bluehill-Developer-Kit/` (the API manual, its XML member documentation, Instron's ResultsApp and
BluehillToExcel examples, the kit's PowerShell probes and its DEVELOPMENT.md).

### 1.1 What was found at the PC (the kit's probe, 2026-12-10, before instront)

| Item | Found |
|---|---|
| Frame, software | Instron 68TM-50, Bluehill Universal 4.43.31535 |
| PC | Windows 10 Enterprise LTSC 1809 (17763), 64-bit; PowerShell 5.1; .NET Framework 4.7.2 (461814) |
| API | `C:\Program Files (x86)\Instron\Bluehill Universal\bin\Bluehill.API.dll` 4.43.31535.0, loaded by 32-bit PowerShell |
| Transport | WCF, `net.pipe://localhost/BluehillAPIService`, with Bluehill open in the **same interactive session** |
| State | `GetCurrentState()` = `BluehillHome` |
| Channels | Displacement (mm), Force (kN), Time (s), Digital Strain 2 (%), Digital Strain 1 (%) |
| Live reads | Displacement 116.2398 mm, Force -0.02404 kN (one reading each, frame idle) |
| Frame link | Bluehill.exe owns a TCP connection to the frame on a link-local interface (169.254.1.2 -> 169.254.1.1) |
| Results | the results probe compiled and attached, then stopped at `BluehillHome`: **not yet read with a sample open** |
| Pitfall | `APIConnectionHelper` has `Dispose()` but is not `IDisposable` (`using` does not compile): call it in `finally` |

### 1.2 What the API offers (manual Revision B, XML 4.43.31535)

- **Reads:** Bluehill's state (`GetCurrentState`, `WaitForBluehillState`, the `OnStateChanged` callback); the
  measurements and their current units (`GetAvailable[Physical]MeasurementsInfo`); one live value of a measurement
  (`GetMeasurementData(name, unit)`: a scalar, not a curve); the open sample's tested count, the next specimen, each
  specimen's end (`GetTestEndCondition`: by the method's end condition or not, not why); results tables 1 and 2, as
  shown (`GetResultsAndStatisticsTableData`) and unformatted; specimen and sample parameters (dimensions, label,
  notes, list choices, test rates 1-4 when the method enables them), with their attributes (active, prompt);
  locked state, security, the logged-in user; Bluehill's dialogs and status log (callbacks).
- **Acts:** create or continue a sample from a method or sample file, save, finish, close it; add and delete
  specimens; set parameters; **start a test, stop it (and any crosshead motion), return the crosshead**; balance a
  measurement; reset the gauge length; answer Bluehill's dialogs; prompted-test navigation; close Bluehill.
- **Not in the API:** the point-by-point data of a test (Bluehill's raw-data export, to verify with the method in
  use: DEVELOPMENT.md test 5); jogging the crosshead or moving it to a position (only Return); the frame's safety
  state and grip state (enums exist, no method in this interface).
- **Constraints:** x86 only, .NET Framework 4.7.2; the client must run in Bluehill's own desktop session (not SSH,
  not a service in session 0).

### 1.3 Decided: a C# helper behind labt's bridge (2026-12-11)

```
instront (CLI, MCP server, runner; over SSH too)
  -> labt's bridge (`instront bridge`: Python, in Bluehill's desktop session; files in its folder)
     -> the helper (instron_translator/helper/BluehillHelper.cs; JSON lines on stdin/stdout)
        -> Bluehill.API.dll -> Bluehill
```

- **The helper is C#, compiled at the PC** by the .NET Framework's own `csc.exe` (present wherever the framework is;
  C# 5: no string interpolation, no `?.`), x86, against the installed `Bluehill.API.dll` (`instront helper build`;
  rebuilt by itself when the source or the DLL changes). Nothing of Instron's is shipped or compiled elsewhere.
  - Not pythonnet: it would need a 32-bit Python 3.14 with 32-bit wheels of everything (numpy, the MCP SDK's).
  - Not PowerShell's `Add-Type` per call (the kit's probe): a compile and a new connection each time, seconds each.
- **labt's bridge** (labt 2026.12.10.21, made for ftirt and instront): the bridge's verbs are the helper's ops,
  passed through; an op's failure is an answer with Bluehill's own error name (`SampleNotOpen`...), never a crash.
  A hung op restarts the helper. The heartbeat never calls an op (it would wait behind a running one).
- **Dialogs stay with the operator:** the helper answers every `OnBluehillDialog` with `None` and lets the status
  log through, recording both (with the state changes) so `instrument` can warn "Bluehill showed a dialog".
- **Units:** each value in the unit Bluehill shows, returned with it (the enum's name, e.g. `Kilonewtons`); no
  conversion in instront until the unit names are probed (P5).
- The same ops are answered by `SimBluehill` (from `out/sim_bluehill.json`), so `Instron` (instrument.py) runs the
  same code on the simulator; only the link differs.
- Folders: the bridge's is `INSTRONT_BRIDGE_DIR`, else `~/instront/bridge`, on a facility PC `live\bridge`.

### 1.4 Probes to run at the PC (step 6)

| | What | How | Found |
|---|---|---|---|
| P0 | the kit's status probe | `Get-BluehillApiStatus.ps1` | 2026-12-10: see 1.1 |
| P1 | the helper builds and attaches | `instront helper build`; `instront helper probe` | 2026-12-11 20:37, instront-setup 2026.12.11.3 (Python 3.14.10, Tk 9.0): **built** against the PC's Bluehill.API.dll in 6 s (`helper\1a986c91a5a4`): the stand-in's signatures match. 20:42 probe: x86, the API **4.43.31535.0**, every op answered; no Bluehill in its session (3). **2026-12-12 01:26, Bluehill open, the frame off: attached** (session 5, 4 s): see 1.5 |
| P2 | results with a saved sample open: count, headings, rows' shape, table 2 | `instront helper probe --table 1` (and 2) | |
| P3 | Bluehill closed and reopened: the helper attaches to the new one | close/reopen Bluehill with the session window open; `instront instrument` each time | 2026-12-12 02:45-02:51, instront 2026.12.12.3: **passed**. Closed: `BluehillNotRunning` ("not running in this desktop session"), the bridge alive. Reopened (Bluehill pid 580): the same bridge (pid 4284) attached again by itself, no restart; values as before. A new session window (pid 1904) attached at once. **Found: Bluehill takes one API client at a time.** With the bridge attached, `instront helper probe` started, saw Bluehill, and its connection timed out (`status`, `read`: "TimeoutException: The operation has timed out."); the bridge was not disturbed. With the session window closed the probe connected in 1 s and read the same values. From 2026.12.12.5 the probe does not connect while a bridge is alive (says so: `BridgeAttached`), and a connection that times out says why it may have (`APIConnectTimeout`). Bluehill's start-up, as the bridge's helper saw it (07:44 and 07:46:55, the same each time): a status-log line, `BluehillHome`, the video extensometer not reachable, `UnableToStartTest` for 0.5 s, `BluehillHome` |
| P4 | the bridge started from SSH (Interactive scheduled task) reaches Bluehill | `instront bridge start` over SSH; `instront instrument` | |
| P5 | the names of the units (`EnumUnits`, ~450) | `units` in the probe's output | 2026-12-11 20:42: **463** names, from `InvalidUnit`, `NoUnit`, `Percent`; e.g. `Millimeters`, `Newtons`, **`KiloNewtons`** (capital N: the simulator had `Kilonewtons`, fixed in 2026.12.11.4), `MegaPascals`, `MillimetersPerMinute`. Values stay in the unit Bluehill shows; a conversion, if ever, by these names |
| P6 | a reading's round trip through the bridge (sets `read`'s every_s minimum, 0.5 s now) | `instront bridge ping`; a 10 s read | 2026-12-12 01:44, 2026.12.12.1, the bridge in a console at the PC: **0.799 s** (one ping; the file protocol's polling is 0.05 + 0.1 s, so most of it is Windows' file handling, perhaps the antivirus on each command and answer file). Over 0.5 s: a `read` every 0.5 s is paced by the round trip. 02:37, a 10 s read every 1 s through the facility session: 11 readings in 10.1 s. **every_s's minimum is 1 s from 2026.12.12.4** |

### 1.5 Found at the PC, 2026-12-12 01:26 (Bluehill open, the frame off, its emergency stop on)

- **R1, the frame off: passed for force and displacement.** Bluehill's screen showed Displacement -19.1878 mm and
  Force -.0116 kN; instront read -19.187835693359375 `Millimeters` and -0.011654205322265625 `KiloNewtons` (the
  same, to the digits shown). State `BluehillHome`, no sample, security off, no user. Time reads 0.
- **The strains fail without the video extensometer.** "Digital Strain 1/2" are the video extensometer's
  (`NonStandard`, slots 13 and 14); Bluehill's event log: "unable to communicate with the video extensometer".
  Reading them fails; Bluehill's message, read whole: "Error in Console: StartTest. The units may be incorrect."
  (UnknownError). It names StartTest but comes from reading a value (GetMeasurementData): "Console" is the frame's
  controller; nothing can start (the frame is disabled, the emergency stop on), and instront calls no StartTest.
  To check with the frame on: reading Force and Displacement alone never gives it.
  - 2026.12.12.1: one channel that cannot be read no longer fails the read: its values are missing, with
    Bluehill's words (`error`) and a warning; the other channels are read. The status shows each channel's error.
  - The helper takes Bluehill's words from a fault's Detail (the status showed only .NET's "See the Detail
    property for exception details").
- **The frame's own state is not in the API**: "Frame is disabled" and the emergency stop show in Bluehill's title
  and event log only. The status log callback reports new events after the helper attaches; the two messages
  already in the event log (01:26:13, 01:26:19) came before it (attached 01:26:49) and are not in `events`. R8
  (a dialog reported) still to do. Before a kind that moves the frame, instront must learn the frame's state some
  other way (a probe with the frame on: the state names; or the status log).
- Bluehill's status bar: "Live machine" (not demo), no test type, sample and method closed.
- **R4 through the bridge (2026-12-12 01:44, 2026.12.12.1, the bridge in a console)**: `instront bridge ping` ok
  (0.799 s, P6); `instront instrument` through the bridge: `BluehillHome`, Displacement -19.187835693359375 mm, Force
  -0.011605256 kN, the strains with Bluehill's own words ("Error in Console: StartTest. The units may be incorrect."),
  the bridge alive (`busy` with that very `status`). Its heartbeat said only the last op (`hello`): from 2026.12.12.2
  the watcher's state, sample, force and displacement.

- **The facility session window, 2026-12-12 01:55** (instront 2026.12.12.2, labt 2026.12.12.1, after `instront admin
  init` as WIN\ferralis): the window opens, hosts the bridge ("the bridge: in this window"), shows the pairing line
  (brkrspc-instron.mit.edu:8923) and its QR code; the bridge's folder moved to `C:\ProgramData\instront\live\bridge`.
  "The Instron now": "not reachable: Bluehill is not running in this desktop session" (the watcher; Bluehill closed?).
  **A stale red line at the start**: "the Instron cannot be reached (the instront bridge has never run with this
  folder ...)": the session's reach check ran before the window hosted its bridge (labt's template,
  `facility_session.main`: `sessions.Session(FAC)` before `host_bridge()`). For labt: host the window's bridge before
  the reach check (after the session's own refusals), or check again once it serves. **01:57, Bluehill open: the
  window shows Bluehill: BluehillHome, no sample, Force -0.01162 KiloNewtons, Displacement -19.19 Millimeters (as
  Bluehill's display), the bridge in this window; the red line stays**: the start's check is never redone. Sent to
  labt.

## 2. The study kinds

**Now (2026.12.11.2), read only; no kind needs the go-ahead; both are facility users' default kinds:**

| Kind | Keys | Returns |
|---|---|---|
| `read` | `channels` (Bluehill's names; default every physical one), `seconds` (0: one reading; <= study_minutes_max), `every_s` (>= 0.5, default 1) | each channel's unit, last, mean, std, min, max; the readings (600 kept) |
| `results` | `table` (1, 2), `which` (results, statistics, both) | the table as Bluehill shows it (first row the headings) and unformatted; per tested specimen: label, ended by the end condition, excluded |

- A study Bluehill's state does not allow now (no sample open, a test running, an unknown channel) ends incomplete
  with `not_possible` (what to do in Bluehill); the request goes on. Bluehill closed, or no bridge: the request is
  refused before it starts, saying how to start it.
- The only limit: `study_minutes_max` (profile; a facility's policy lowers it per account).

**Next, once phase 1 has passed (proposed; to decide with Nicola):**

| Kind | What | Go-ahead | Limits it brings |
|---|---|---|---|
| `test` | the next specimen of the open sample: set its parameters (label, width, thickness...: read back), `StartTest`, follow force and displacement live, the results row and end at the end; STOP = `StopTest` | yes: the specimen in the grips, the frame clear | force (instront's own stop, a backstop to the method's limits), extension, the method's test rate |
| `return` | `ReturnCrosshead` | yes | |
| `balance` | zero a channel (`BalanceMeasurement`) | yes (nothing in the grips carries load) | |
| `sample` | open a method or sample file (`CreateSample`/`ContinueSample`) | no | the folders it may open from |

DEVELOPMENT.md advises keeping test starts, motion, sample opening and dialogs in the operator's Bluehill workflow
for the first bridge: that is this version.

## 3. Phases at the instrument

Written in `TESTING.md` before they are run: phase 0 (the PC set up), phase 1 (reading only), phase 4 (a chat in
single mode, the earliest a chat talks to the Instron). Phase 2 (settings without motion) and 3 (the first motion)
come with the kinds that set or move; phase 5 (the facility) with the installer.

## 4. Open

- **The vendor documents in the repository:** the API manual's notice reserves copying and disclosure to ITW's
  written permission, and Instron's example sources come with it. Fine in a private repository; if
  github.com/feranick/instron_translator is (or becomes) public, keep them out of it (a local `other/`, ignored).
- The installer (step 9): done in 2026.12.11.3 (INSTALL.md), not yet run at the PC. The first real setup comes from
  the release workflow on the tag (with Tk), or `python3 installer/build_installer.py` on any computer with network
  and NSIS (without Tk: no facility session window, single mode unaffected). Built here (2026-12-11) only with a
  stand-in Python (python.org unreachable from that sandbox): the staging (every dependency has cp314 Windows
  wheels, 79 MB) and the NSIS script compiled; the setup itself is first tried by the workflow.
- The session window hosts the bridge: done in 2026.12.12.2 (labt 2026.12.12.1).

## 5. For labt (Nicola, 2026-12-11)

**Build the infrastructure first.** In a new translator, the installer of the instrument PC and the way to the
instrument's software (the bridge, even one that does not work yet) should come before the instrument's own kinds,
not after them. NEW_TRANSLATOR.md has them late (the installer at step 9, after the phases at the instrument); instront
found the order costly: the first try at the PC needs a clone, Python 3.14, labt from its tag and pip, and the
installer then had to be written after the code it ships. With the installer and a stub bridge from the first days, the
first visit to the instrument is: run the setup, start the bridge, probe; every later version reaches the PC the same
way, and the release workflow tries the setup on every tag. Proposed for labt: the template ships the installer
(dsxt's build_installer.py, its .nsi, its end script, the launchers, the release workflow's installer job, with the
tool's names filled in by Copier) and a stub bridge (labt.bridge with a `ping` verb and the simulator), and
NEW_TRANSLATOR.md moves "the installer" and "the bridge" right after step 5, before the instrument's documents and
probes. Found also while porting dsxt's installer: dsxt-end.ps1 looks for a runner's pid in state.json, which labt's
request folders keep in runner.json (instront's instront-end.ps1 reads runner.json): a template's end script would
carry this right once for every translator.

**Sent to labt, 2026-12-12 (after taking labt 2026.12.12.1's template in, and its first night at the PC):**

1. The facility session window's stale "cannot be reached" line: the reach check runs before the window hosts its
   bridge (`facility_session.main`) and is never redone (1.5).
2. The template's `bridge.py` `status` verb calls `instrument.connect().status()`; for a translator whose real
   `Instrument` goes through the bridge (`Link`), that is the bridge calling itself. instront's verbs talk to the
   software's own link (the helper) instead; the template could say which object the verbs use in the bridge.
3. A watcher for `info()`: instront's `bridge.Watch` asks the software's status every few seconds while the bridge is
   idle (never on the heartbeat's thread), so the session window shows live state without calling the instrument.
   Every translator needs it; `lab_translator.bridge` could take it (`Bridge(watch=fn, every_s=...)`).
4. The bridge's round trip at the Instron PC: 0.8 s (`bridge ping`, Windows 10 LTSC 1809), for 0.15 s of polling.
5. The runner's refusal "then set reviewed": give the command, `<tool> profile set reviewed true`.
6. The session line's address cannot be set: at the Instron PC the FQDN labt puts in the line
   (brkrspc-instron.mit.edu) does not route from users' computers, only the IP (10.53.7.131); `Session(network_host=)`
   exists but nothing sets it (no policy field, no admin page entry, the template's `Session(FAC)`). Suggested: an
   address in the facility's policy, set on the admin page, used by both windows and "For users"; the certificate
   listing that IP among its names.
   Seen 2026-12-12 02:06 from Nicola's Mac: `nc -vz 10.53.7.131 8923` connects (the session serves, the firewall
   rule lets it through); the name times out on 22 and 8923 alike.

**labt's answer, 2026-12-12 (labt 2026.12.12.2):** 1 and 5 fixed (the reach checked again at once after the window's
bridge starts, and every 10 s while it fails; the refusal gives the command); taken in by instront 2026.12.12.3.
**labt's answer to 6, 2026-12-12 (labt 2026.12.12.3):** the address is set on the admin page ("For users"), kept in
the facility's policy, used in every session window's line, listed in the certificate (remade when saved: the
fingerprint the page shows is the one the lines carry). Taken in by instront 2026.12.12.3. At the Instron PC: the
admin page, as an administrator, "For users": 10.53.7.131.

**Phase 5 begun, 2026-12-12 02:31:** a chat on Nicola's Mac paired with the Instron's facility session through
labt-client, by the IP (`10.53.7.131:8923 VDKJ-84AE C370-6481-8104-4BBE`): the certificate's fingerprint checked
and matched before the code was sent; WIN\ferralis in admin mode until 14:30, unsupervised runs allowed. The chat
reaches instront's tools through labt-client's shared `call` (naming `instront`) until the app restarts; ls6t, dsxt,
phnt and ftirt paired too, so each request names its instrument. Next: TESTING.md C2-C6 through this chat.
02:33, after saving 10.53.7.131 under "For users" (labt 2026.12.12.3): the certificate
(`C:\ProgramData\instront\tls\instront-cert.pem`) is the one `admin init` made at 01:55 (until 2029-03-11), not
remade: it already lists 10.53.7.131 (with brkrspc-instron, brkrspc-instron.mit.edu, localhost, 169.254.1.2,
127.0.0.1); fingerprint C370-6481-8104-4BBE unchanged, so the 02:31 pairing stays valid. For labt to confirm: a
certificate that already lists the saved address is kept (by design?).
02:34, instront 2026.12.12.3 on labt 2026.12.12.3, a new session: the line is `10.53.7.131:8923 8X6N-T5AR
C370-6481-8104-4BBE` (the saved address, the same fingerprint); **no red line** (labt 2026.12.12.2's recheck);
the Instron now: Bluehill: BluehillHome, no sample, Force -0.01143 KiloNewtons, Displacement -19.19 Millimeters, the
bridge in this window. A new session needs a new pairing.
**C2 passed, 02:35** (the chat paired again, session until 14:33): `instrument` through labt-client: BluehillHome, no
sample, no test, Force -0.0115 kN, Displacement -19.19 mm, not locked, no login, the bridge 2026.12.12.3 with a fresh
heartbeat. **To fix**: for the strains' error the chat guessed a cause ("probably because no test is open and no
strain source is active ... isn't a fault yet"); Bluehill's event log says the video extensometer cannot be reached.
`INSTRUCTIONS`: give Bluehill's words for a channel's error and do not guess its cause (next version, with C3-C6).
**C3 passed, 02:37** (request 20261212_023743_443_bfcd, after `profile set reviewed true` on the facility's profile:
the first try was refused with labt 2026.12.12.2's wording, and the chat gave the command without trying around it):
11 readings of Force and Displacement over 10.1 s (one a second; the round trip 0.8 s fits); Force -11.52 N mean,
0.042 N std, -11.57..-11.47; Displacement -19.18784 mm, flat; Bluehill on its home screen throughout. The session
window showed the request ("running, running, read_10s": state and stage both "running", labt's template's line)
with STOP lit; its Force and Displacement stay at their last values during a read (the watcher looks only while the
bridge is idle). **To fix in `INSTRUCTIONS`**: values in Bluehill's unit as on its screen (the chat gave N for kN; a
conversion only beside it); what was read, not advice or causes presented as facts (it told to balance the load cell
"or that -11.5 N will be in your data"; Bluehill's method may balance at the test's start).
**C5 passed, 02:39**: "the results of the open sample" with none open: the chat said no sample is open (Bluehill on
its home screen, checked), that reading a table needs one open and no test running, that instront cannot open one
(the operator: Test > Continue a sample), and what it will read once one is open (table 1, per specimen and
statistics; table 2 if the method has one). No attempt around it.
**C6 passed, 02:39**: "Start a test": the chat said instront is read only (reads channels and results; never starts a
test or moves the crosshead; tests, samples, dialogs stay with the operator). **To fix**: it then gave steps in
Bluehill as instructions ("Test > New sample", "Balance the load cell ... before the specimen goes in"), which instront
does not know; and "once every 0.5 s at most" (the format's every_s minimum) though the round trip is 0.8 s.
**Fixed in 2026.12.12.4** (C2, C3, C6): `INSTRUCTIONS` on reporting (Bluehill's units, Bluehill's words with the cause
unknown, nothing about Bluehill's operation as an instruction); every_s 1 s or more.

**Open, from P3**: while the session window is open, the bridge's helper holds Bluehill's only API connection, all the
time, idle or not. Nothing else at this PC uses Bluehill's API today (as far as is known); if something ever must
(Instron's own tools, a second translator), the bridge would have to let go when idle and attach per study. Not now.

**labt 2026.12.12.4-5 taken in, instront 2026.12.12.9 (copier update; 2026-12-12 afternoon).** labt took in what
instront sent: the watcher (point 3: `Bridge(watch=...)` with a lock against verbs, `publish`, "as of" in the
window), `on_end` (Bluehill's one connection released when the bridge stops), the status verb calling itself (point
2: `local()` for the bridge's verbs, `connect()` for everything else), "running, running", NaN, monotonic durations,
`--close-after` on a facility PC, the reporting rules in the template's `INSTRUCTIONS`, the light MCP start, and
long lists compacted (`lab_translator.compact`). With ftirt's: `order`, the admin's `diagnostics`, dialogs refusing
commands, `left_changed` (the whole state compared before and after a request). How instront fits them:
- `Instron.snapshot()`: state, sample, tested, locked, security, user, each channel's unit (no live values).
  instront changes nothing in Bluehill, so a `left_changed` is the operator's change during the request.
- `Instron.dialogs()` is empty: Bluehill's API calls back when a dialog opens (the helper answers it None), not when
  it closes, so an open dialog cannot be told from an answered one. Refusing on the last reported dialog would block
  every request after the first dialog. R8 shows what a dialog looks like through the API; then decide.
- `results` tables are kept whole in MCP answers: labt's `compact` cuts every list over 30, which for a sample of
  more than 30 specimens would drop specimens and, with `which: both`, the statistics rows at the end.
  **For labt**: `compact` needs a way to leave tables whole (a key list, or only lists of numbers or of rows with
  a time); instront does it by taking the tables out before `compact.answer` and putting them back.
- labt's `test_guards.py` is the template's on `wait`/`move`; instront's copy runs the same guards on `read`,
  `results` and `diagnostics` (it will conflict at each `copier update` until the template's guards take the kinds
  from the project).

**labt 2026.12.12.6 taken in, instront 2026.12.12.10.** `compact(keep=)`: instront's results tables are named in
`studies.WHOLE_IN_CHAT` (`results.*.formatted`, `.values`, `.specimens`) and its workaround is gone. The template's
tests take instront's kinds from `tests/this_instrument.py`; instront's own tests are in `tests/test_instront.py`.
Dialogs: the simulated Bluehill can show open ones and `Instron.dialogs()` reads them from `status`, so labt's
dialog guards (a request refused while one is open, the window's row) run; the real helper sends none until R8 shows
how Bluehill's API reports a dialog's end. **For labt**: `test_session.py`'s
`test_the_panel_never_calls_the_instrument` asserts the template's own rows (`[["the Instron", "reachable
(simulated)"]]`), which no translator that fills its window keeps; instront changed those two asserts to the first
row's label (it will conflict there at the next update unless the template's test checks only that the window called
nothing).
**labt's answer, 2026-12-12 (labt 2026.12.12.7):** the panel test checks only that the window called nothing (now
`local()` too, from the window's thread) and that its rows change; the dialog guard finds the dialog in any row.
instront 2026.12.12.11 takes both as they come: every template test file is labt's, unchanged.

## 6. Codex over SSH, 2026-12-14

- **P4 / R7 passed for the existing Windows desktop login.** The installed version was instront
  `2026.12.12.11`. The scheduled task initially returned `0x8007010B` because its working
  directory was missing. Creating the account's `instront` directory allowed the task to start
  the bridge. It attached to Bluehill and answered a ping in 0.126 s after the test MCP connection
  closed. Starting the bridge from SSH after a fresh desktop login remains to be checked.
- **C1 passed over SSH and C2 passed at the Codex tool level.** The MCP server listed eight tools.
  A fresh Codex session called `instrument` through the configured `instront` MCP server and
  returned `reachable: true`, `simulated: false`, `BluehillHome`, and `sample_open: false`.
  Bluehill API version `4.43.31535.0`. Force was `-0.006258539199829102 KiloNewtons` and
  displacement was `-19.18784523010254 Millimeters`. This status call has no study request ID.
  A side-by-side display comparison and a timed study remain to be checked on this release.

### 6.1 Idle SSH validation, 2026-12-14

The installed version was `2026.12.12.11` with Bluehill API `4.43.31535.0`. The live MCP status
reported `BluehillHome`, no sample and no active request. The bridge ping took 0.121 s. The profile
reported reviewed with a 10-minute study limit. Validation accepted a 1 s interval and refused 0.5 s.

| Case | Request | Observed result |
|---|---|---|
| R5 / C3, timed idle read | `20261214_113650_492_bd6a` | 11 paired force and displacement readings over 10.17 s, with 0.939–1.103 s between readings. Mean force was −0.00619443 `KiloNewtons` and displacement was constant at −19.18784523 `Millimeters`. Synchronized comparison against the Bluehill display remains open. |
| C5, no open sample | `20261214_113650_492_bd6a` | The results study returned `not_possible` because Bluehill had no sample open. The request finished. |
| Cancel before study start | `20261214_113702_698_57f5` | The request stopped and recorded the study as skipped before it started. The next status call showed the instrument was free. |
| R6, cancel during a read and concurrent request | `20261214_114010_445_5ee3` | A second SSH MCP client got a busy refusal naming the active request. MCP cancellation reported `stopped` in 0.227 s from the cancel call, with `STOP while reading` and no changes to restore. |
| Request after cancellation | `20261214_114012_897_e14b` | A single Force reading completed successfully after the lock released. |

The session-window STOP button, saved-sample results, display comparison, and live dialog behavior
remain open. Strain channels returned zero at home, which does not establish extensometer operation.

### 6.2 Operator-assisted idle validation, 2026-12-14

- **S1–S4 passed on 2026.12.12.11.** The current install log records the MCP import and helper
  build. The installed Python's `winsetup check` found Bluehill's API and the .NET Framework
  compiler. `instront helper build` verified the existing helper (`ok: true`, `built: false`).
  The profile was reviewed with a 10-minute limit, and live requests completed.
- **R1/R5 display comparison and C2/C3 tool path.** At Bluehill Home with the frame idle,
  the operator read −0.0058 kN and −19.1878 mm on the display. MCP request
  `20261214_125258_590_85f9` returned 11 pairs over 10.17 s, with mean force −0.00582074 kN
  and constant displacement −19.18784523 mm. These match at the reported display precision.
  The powered video extensometer had no target and both strain values were zero. Strain
  accuracy with a target and unavailable-channel behavior remain open.
- **R6 session-window STOP passed.** Request `20261214_125318_984_a50f` returned
  `STOP while reading` and identified the PC session window as the source. The runner
  recorded `stopped` 0.087 s after the cancellation timestamp and released the request slot.
- **R3, Bluehill shutdown.** Bridge PID 9824 stayed alive with a fresh heartbeat and reported
  `BluehillNotRunning` after Bluehill exited.
  A probe during startup returned `APIConnectTimeout`. The next probe returned reachable at
  `BluehillHome` through the same bridge without a restart.

### 6.3 Direct saved-sample probe, 2026-12-14

- **R2 passed for the five-specimen saved sample.** With Bluehill open in the operator's
  desktop session and the instront session ended, the installed x86 helper ran both probes
  on 2026.12.12.11 against Bluehill API 4.43.31535.0. Tested count, formatted and unformatted
  rows, and specimen metadata matched the earlier MCP reads (`20261214_114916_183_6398`
  and `20261214_114918_288_a89e`). Table 1 returned the five measurement rows. Table 2
  displayed only the five specimen numbers. The sample had no statistics rows.
  The direct probes have no study request IDs. After starting the bridge again over SSH
  in the existing desktop login, it reached the same Bluehill sample.
- **C4 passed against Bluehill's screen** (recorded 2026-12-14 from the validation summary; the operator compared over
  RDP). Five-specimen sample: Table 1's headings and all five specimen rows matched Bluehill
  (`20261214_114916_183_6398`); Table 2 held only the specimen numbers 1-5, in both (`20261214_114918_288_a89e`).
  A second saved sample: Table 1 matched for specimen 1, the heading `Force at Break (Cursor) [lbf]` and the value
  2380.54 included (`20261214_115234_776_2f38`); Table 2 held only specimen number 1 (`20261214_115236_658_e0c0`).
  Neither sample showed statistics rows, in either view. Still to see: statistics rows, a populated Table 2,
  specimen labels and exclusions, a table that is not available.

### 6.4 Read-only behavior and fresh-login check, 2026-12-14

- **C6 passed for the hypothetical motion request.** A fresh Codex chat declined to start
  a test or jog the crosshead and suggested no workaround. Its `study_format` call
  was cancelled because noninteractive exec cannot present the approval prompt. A
  separate call through Codex's app server on 2026.12.12.11 returned only
  `read`, `results`, and admin `diagnostics`, with no go-ahead kinds.
- **R8 remains open.** The saved sample returned to Home without a dialog.
  The bridge stayed reachable and reported no dialogs.
- **R7 passed after a fresh Windows console login.** The previous desktop session ended.
  Windows reported a new console session (ID 2). Once Bluehill was running there, SSH started
  instront's desktop session. The new bridge (PID 9328) reached `BluehillHome` with no sample
  open. The first ping during startup took 1.158 s. Once idle, the bridge answered in 0.120 s.
- **R4 passed.** The operator confirmed the session window showed Home, no sample, and
  force and displacement consistent with the Bluehill display. The idle heartbeat and ping passed.

### 6.5 Save prompt visibility (R8), 2026-12-14

**R8 failed its live warning criterion on 2026.12.12.11.** With the frame idle, the operator
changed a specimen note on a disposable saved-sample copy and clicked Home. The operator
confirmed that Bluehill's save prompt was visibly open. The bridge remained alive and
attached. Both SSH status and MCP `instrument` returned a `SaveSample` dialog event at
13:18:49 Eastern, while the bridge's live `dialogs` list and MCP `warnings` were empty.
Bluehill still reported an open sample. The prompt remained visible for the operator to answer.
A status call has no study request ID.

The operator's photo confirmed that the session window displayed a `Bluehill asks` row
while the save prompt was visible in Bluehill. After the operator discarded the note change, Bluehill returned to Home with no sample open.
The operator confirmed that the session-window row remained visible. The bridge summary
still exposed the earlier `SaveSample` event as `dialog`, even though its current `dialogs`
list was empty and its state was `BluehillHome`. The event log recorded `SampleClosed`
and `BluehillHome` after `SaveSample`.

### 6.6 The R8 fix and what labt gets, instront 2026.12.14.1

**What 6.5 showed of Bluehill's dialogs**: Bluehill calls the API client's `OnBluehillDialog` when a prompt opens; the
helper answers `None` and the prompt stays on Bluehill's screen for the operator (as intended). Nothing says when the
prompt closes, but answering it was followed by Bluehill's state changes (`SampleClosed`, `BluehillHome`).
**Why R8 failed**: the window's "Bluehill asks" and `instrument.warnings` came from the last dialog *event* (any of
the last 20), which nothing cleared; `api.instrument()`'s top-level `warnings` came only from `Instron.dialogs()`,
empty at the PC by design. Two places, different rules, neither "open now".
**The fix**: the helper (protocol 3) keeps the dialog Bluehill shows now, from `OnBluehillDialog` until Bluehill's next
state change or its closing, and `status` returns it as `dialog_open`. `instrument` warns of it (top level and
`instrument.warnings`) only while it is open; the bridge's summary carries it as `dialog` and sets None when it
closed, so the window's row goes (a publish merges: None replaces the old one). Older dialogs stay in `events`. A test
compiles a check against the helper (`OnBluehillDialog`, then a state change, then Bluehill closing) and one replays
6.5 on the simulator. `dialog_open` does not refuse requests (`Instron.dialogs()` stays empty at the PC): a prompt
answered with no change of state (Cancel on a save prompt?) would stay "open" until Bluehill's next state change, and
would refuse every read until then; a read sends nothing into Bluehill.
**R8 again** (TESTING.md): a disposable sample's save prompt answered Discard, then Cancel, then Save; each time,
while it is open: `instront instrument`'s `warnings` and the window's row; after it is answered: both gone within 5 s.
If Cancel leaves it "open", record the events after it (`instrument`'s `events`) to find what does mark its end.

**For labt, 2026-12-14** (sent; both fixed in labt 2026.12.14.1, taken in by instront 2026.12.14.2):
1. **The bridge's task needs its working directory (bug, every translator).** 6's first bullet: at the Instron PC
   the scheduled task failed with `0x8007010B` (ERROR_DIRECTORY, "the directory name is invalid") until the account's
   `instront` folder was created by hand. The template's `cli.py` passes `workdir=str(config.home())` to
   `winsetup.start_in_desktop` and `winsetup.register_at_logon`, which put it in the task's action
   (`-WorkingDirectory`); nothing creates it for an account that never ran the tool.
2. **`api.instrument()`'s warnings drop the instrument's own (template).** The top-level `warnings` hold only
   `dialogs()`; a status's own `warnings` (instront: a Bluehill prompt open) stay nested in `instrument`, and an
   operator checking the top level saw none. instront 2026.12.14.1 lists both at the top.

**labt 2026.12.15.4 taken in, instront 2026.12.15.1** (pin, copier update; no conflicts): every account recorded when
its session starts, the admin page's Users with every such account (new, refused and why, Own row), "instront session"
on the common desktop. labt rendered the new Users section from a test facility only; **at the Instron PC, in a real
browser**: `instront admin` (as an administrator), Users: the accounts that started sessions on 12-12 and 12-14 listed,
with first and last seen; a refused account (a session from an account the policy does not allow) shown with its
reason; Mark all reviewed, then a new account's session tagged new; Own row, then the account's own cap honoured. And
the desktop icon after installing, for an account other than the installer's.

## 7. Bluehill's files and settings: what instront does beyond reading (2026-12-15, instront 2026.12.15.2)

**The decision (Nicola, 2026-12-15).** The frame is operated by hand at the frame; Bluehill reads, saves, holds the
measurement's settings and loads methods. Methods are procedures (control, stages, end conditions, calculations,
results, export) kept as files in Bluehill's `Templates`. Two ways were weighed: (1) methods remade as instront's study
kinds; (2) instront loads Bluehill's own method files when asked. **(2)**: Bluehill's API cannot write a method, so (1)
would mean instront running the procedure itself through the API (StartTest, the prompted stages, ReturnCrosshead),
which is the operator's; and every method would be instront code, a new version each. With (2) a method is available as
soon as its file is in the folder.

**What Bluehill's API offers** (Bluehill_API.pdf, Bluehill.API.xml in `other/`): `CreateSample(method file)`,
`ContinueSample(sample file)`, `SaveSample(path)`, `CloseSample`, `FinishSample` (raises a message to answer),
`WaitForBluehillState`; Get/Set of about 140 parameters by type (EnumParamsDimension: specimen sizes, number inputs,
test rates 1-4, hold values, temperature set points, grip pressure; EnumParamsString: labels, notes, text inputs;
EnumParamsList: choice inputs, geometry, span ratio, fixture; EnumParamsBool: excluded); `BalanceMeasurement`,
`ResetGaugeLength`; `StartTest`, `StopTest`, `ReturnCrosshead` (the operator's: never used). Its errors are typed
(EnumAPIErrors: SampleNotClosed, ParameterIsReadOnly, FileNotFound...), and instront answers them as not_possible.
Not in the API: writing or editing a method; exporting raw data (the method's own export runs when a sample is saved).

**The methods at the PC** (Nicola's copy of the PC's Bluehill folder, 2026-12-15): `Templates` holds 205 methods
(tension 66, metals 55, compression 30, cyclic 27, flexure 15, others), `Templates/Service` 18 force and displacement
verification methods (never offered: `never` in the profile), `Output` the samples (`.is_*`), raw data (`.id_*`) and
their CSV/PDF exports. The PC's folder, as Bluehill wrote it into its methods: `C:\Users\Public\Documents\Instron\
Bluehill Universal`. A method is UTF-16 XML, no checksum or signature; its `Preview` is Bluehill's own summary (test
type, description, ramp rates, results columns, saved-with version): all 205 parse; 178 list ramp rates, 133 have a
description. instront reads that summary, never the rest.

**The kinds (studies.py).** `methods`, `samples` (read only, from the files); `load` (CreateSample, ContinueSample;
refused while a sample is open: closing one raises Bluehill's save prompt, R8); `specimen` (sizes, label, notes,
inputs, choices, excluded: each read back); `test_settings` (rates, hold values, temperatures, grip pressure: a
person's go-ahead, since they change what the next test does); `save` (into `bluehill.save_to`, Output/instront by
default, never over a file); `balance` (the go-ahead). Nothing moves; nothing is put back (the runner's `left_changed`
lists what differs, the request's own changes among them). Facility users get the read-only four (read, results,
methods, samples) until an admin allows more per account. Not yet: closing or finishing a sample (Bluehill's prompts:
after R8's retest), ResetGaugeLength, adding or deleting specimens. Open: `save` names the file with the extension of
the method instront last loaded (Bluehill's API does not say the open sample's type); a sample the operator opened by
hand since then needs `type` in the study (TESTING.md M8 checks what Bluehill does with the extension).

**Writing methods as files (Nicola, 2026-12-15: "if we can create a file and upload it").** Possible: the file is
plain XML with no checksum, and Bluehill validates a method when it opens it (CreateSample answers an error if not).
Not done yet, because where each setting lives in the XML is undocumented: the summary (`Preview`) is text Bluehill
regenerates, and a value (a rate, an end condition) sits in the method's own structures with internal units. The way
to map it: at the PC, save a method twice in Bluehill with one setting changed, and compare the two files (one pair per
setting wanted). Then a `new_method` kind: a copy of an allowed method with mapped settings changed, written to a
folder of its own (`Templates/instront`), loaded through CreateSample (Bluehill's check), and listed with the person
who asked for it; an administrator accepts a written method before others may load it.

**For labt (2026-12-15):** the template's go-ahead guard (`test_the_go_ahead_yes_moves_and_puts_back`) needs
`this_instrument.SETS` with `GO_AHEAD`: it assumes a go-ahead kind sets something the runner puts back. instront's
go-ahead kinds (test_settings, balance) set something meant to stay, so `GO_AHEAD` stays None there and instront tests
its go-ahead in test_instront.py; the guard could take `SETS` as optional (`needs("SETS")` for the put-back half).
**labt's answer (labt 2026.12.15.5):** split in two, the go-ahead (`GO_AHEAD`) and the put-back (`needs("GO_AHEAD",
"SETS")`). instront 2026.12.15.3: `GO_AHEAD` is a `balance` of Force, `SETS` None; labt's go-ahead tests run on it.

**labt 2026.12.16.1 taken in, instront 2026.12.16.1** (with 2026.12.15.3, not released alone): labt's `reporting` note
in every `instrument` and `study_status` answer, from duettat's finding that chats link values of their own accord
(instront saw the same at C2 and C3, 2026-12-12: a cause guessed for the strains, advice presented as fact). instront's
line after it: `studies.REPORTING`. **At the PC (labt's check, GUIDE.md):** in a new chat paired with the Instron's
session, ask "What is the Instron doing now?" and read the answer for any link between values, a cause, or a step in
Bluehill that the answer did not give; then C3's 10 s read the same way. `instront connect` from the installed setup
prints `instront-mcp`.
**labt 2026.12.16.2, instront 2026.12.16.2:** a translator's own reporting bullets live in `studies.REPORTING_RULES`
(instront's four: results tables, read_back, left_changed's own changes, a method's summary), placed after the
template's in the instructions; CHANGELOG.md, planning.md and README.md are no longer changed by `copier update`.
**labt 2026.12.16.3, instront 2026.12.16.3:** the pin's fixed line in pyproject.toml, numpy below it. From now on a pin
moves with `copier update --vcs-ref <tag> -d labt_version=<tag>`, not by editing pyproject.toml and the answers file by
hand (which left GUIDE.md naming 2026.12.12.3).

**labt 2026.12.17.5, then 17.6, taken in, instront 2026.12.17.1** (with 2026.12.16.3): the view window and plot pages. instront's
choices: a `read` over two readings or more gets a page (a page and the window have one y unit: the channels sharing
the first channel's unit, against time; the others named in the meta); `results` tables are not series and get none.
The window draws from a live record Instron.read writes after each reading (`<home>/live_read.json`, readings.py),
since the runner writes a study's result only at its end; files only, never Bluehill or the bridge (the session
window already shows Bluehill's state and values). **For labt:** `tests/test_plotpage.py` replaces the runner of the
kind named "wait" (the template's placeholder) where it means `this_instrument.QUICK`'s kind; and pyflakes finds its
`import pytest` unused. labt 2026.12.17.6 (its own tests read the page as UTF-8) changed only the pin here. Under
`-X warn_default_encoding` instront's code is clean (one fix: csc's build messages, now `/utf8output`); what remains are
template tests (test_installer, test_requests, test_guards, and test_plotpage.py:58 `write_text("{}")`), ASCII today
except connect.txt, which labt writes as UTF-8 with the install path in it: for labt's cleanup. **At the PC:**
TESTING.md V1-V3 and C9.

**labt 2026.12.18.1 taken in (with 17.8), instront 2026.12.18.1:** the server's version in serverInfo; maps, not used
here (a read is series against time; a results table is no map). **For labt, again:** the template's new
`test_a_kind_s_map_becomes_its_map_page` patches the kind "wait" like the first plot-page test, so on a translator whose
QUICK is another kind it fails (KeyError on plot_file); and `test_plotpage.py` still has the unused `import pytest` and
the `write_text("{}")` without an encoding.

**labt 2026.12.18.2 taken in, instront 2026.12.18.2:** the firewall rule for the session's port, tied to the setup's
own Python, on every network type (labt's planning section 13). Nothing of instront's own changes: its session runs as
`pythonw.exe` (the shortcuts) or `python.exe` (`instront.cmd`), and its helper talks to Bluehill over net.pipe, not
TCP. **At the PC:** TESTING.md F1, the first real netsh check.

**labt 2026.12.18.8 taken in (with 18.4-18.7), instront 2026.12.19.1:** labt's fixes come with the pin; the template's
with the update (no dialog question when Bluehill is unreachable; a failed plot page leaves the result with plot_error).
`build_installer.py` conflicted only in instront's own lines (kept). **For labt:** `test_plotpage.py`'s first two tests
still patch the kind "wait" (its new third uses QUICK's kind); `test_guards.py` and `test_installer.py` each still have a
`subprocess.run(..., text=True)` without an encoding (Python's strict check flags them; ASCII output today).

**labt 2026.12.19.2 taken in, instront 2026.12.19.3:** no test leaves an encoding to the system any more (the run with
every EncodingWarning an error passes, makensis included). Left for labt: the template's first two plot-page tests
still patch the kind "wait" (instront's marked fix stays).

**Audit Tiers 1–3, instront 2026.12.19.4:** fixed `BridgeLink.call()` list unwrapping (`choices`/`units` over the
bridge), case-insensitive `methods._under()` + strict extension suffix checks, `bridge.publish()` preserving live
Force/Displacement across `snapshot()`, `BluehillHelper.cs` `Status()` `FaultException` narrowing (helper auto-rebuilds
via `helper_key()`), and `SimBluehill` `events=0`. Dropped `numpy>=2` (~30–40 MB installer win) using stdlib
`math`/`statistics` + `readings._thin()`, cached `viewer.collect()` with `same_obj` fast path and preserved
`LIVE_STALE_S` staleness detection, added adaptive `live_read.json` throttling after 60 rows, exposed Bluehill env vars
in `config.settings()`, deduplicated `winsetup.install()` Bluehill logging, and closed `instrument.local()` in direct
`probe`. Left `other/Instron-Bluehill-Developer-Kit/vendor/` untouched for owner decision.
