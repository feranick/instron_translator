# Installing instront

instront runs on the Windows PC of the Instron 68TM-50, next to Bluehill Universal. A chat reaches it there
(`instront-mcp` on the PC), or from another computer over SSH (the Claude app on a Mac starts `instront-mcp` on the PC:
[From another computer, over SSH](#from-another-computer-over-ssh)).

## The installer (recommended)

`instront-setup-<version>.exe` installs instront **for every account on the PC**. An administrator runs it. It needs
no network: it carries its own Python with every package (numpy, the MCP SDK, labt, Tk for the facility's session
window). Nothing of Instron's is in it: the setup builds instront's small Bluehill helper on the PC, with the .NET
Framework's own compiler, against the `Bluehill.API.dll` Bluehill installed there.

1. **Get it** from the repository's *Releases* page (built for every version tag, see
   [Building the installer](#building-the-installer)) and copy it to the instrument PC.
2. **Bluehill can stay open**, and the Claude app too: the setup ends instront's own processes first (a running
   request is stopped cleanly).
3. **Run it** and accept Windows' administrator prompt. It is not code-signed, so SmartScreen may say *"Windows
   protected your PC"*: *More info > Run anyway*.
4. **Choose** (all on but the bridge at log-in):
   - *Add instront to every account's PATH*: `instront` and `instront-mcp` in every terminal and over SSH;
   - *Start menu for every account*: **instront bridge**, **instront session** (a facility PC), **instront
     PowerShell**, the guides, *Connect from another computer*; *Uninstall* for administrators only;
   - *Start the bridge at log-in (every account)*: off by default; on, the bridge starts in a minimized console at
     each log-in, in the desktop session where Bluehill runs;
   - *Open port 8923 for users' chats (facility PC)*.
5. **At the end** it checks that every package loads and the MCP server starts, finds Bluehill's API and the .NET
   compiler, **builds the Bluehill helper** (`C:\Program Files\instront\helper`), precompiles, and writes
   `C:\Program Files\instront\connect.txt` (the Claude app's entry). Its log: `C:\Program Files\instront\install.log`.
   Without Bluehill on the PC it still installs (with a warning): the simulator works, and each account builds the
   helper at its first use once Bluehill is there.

Then, in the Windows account where Bluehill runs:

1. **Start > instront > instront bridge**: a console that says `instront bridge ... serving`. Keep it open (minimize
   it). It reaches Bluehill for everything else: the chat, the command line, SSH. Ctrl+C or closing it stops it.
2. **The profile**, once, by a person who knows the frame: `instront profile show`, then
   `instront profile set reviewed true` (until then the instrument refuses requests; the simulator does not care).
3. **A first look**, in *instront PowerShell*: `instront instrument` (Bluehill's state, whether a sample is open,
   force and displacement with their units), and `instront helper probe` (TESTING.md, R1).

**The bridge** has to run in the same Windows session as Bluehill: Bluehill's API answers only there. Three ways:
the Start menu's *instront bridge*; at every log-in (the installer's option, or `instront bridge at-logon` for one
account); or from SSH, while the account is logged on at the PC (a locked screen is fine): `instront bridge start`
(an Interactive scheduled task; `instront bridge stop` ends it). Only one bridge serves at a time; a second one says
so and ends. `instront bridge status` says whether it runs and since when.

**Updating**: run the newer setup the same way. It ends instront's processes first (the bridge, the MCP servers the
Claude app started over SSH, the session window, the Bluehill helpers); an instront started while the files are
replaced ends at once. If Windows ran some of them with administrator rights (over SSH, for an administrator
account), the setup offers to end them as an administrator. Then start *instront bridge* again, and in the Claude
app reconnect the instront connector. A new Bluehill (an update of Bluehill Universal) gets a new helper by itself at
the next request.

**Uninstalling**: *Settings > Apps*, or Start > instront > Uninstall instront. The program files, the helper, the
Start menu, the PATH entry and the log-in shortcut go; every account's profile and results stay, and a facility
folder (`C:\ProgramData\instront`) if there is one.

**From a pip install to the installer** (`pip install -e ".[mcp]"` in a clone): stop the bridge (Ctrl+C) and quit the
chat app this last time; `python -m pip uninstall instron-translator`; run the setup. The Claude app's entry becomes
`instront-mcp` (on the PATH). The profile and results are the same files and stay.

## A chat on the PC itself

The Claude desktop app on the instrument PC: *Settings > Developer > Edit Config* (claude_desktop_config.json):

```json
{"mcpServers": {"instront": {"command": "instront-mcp"}}}
```

Restart the app; it lists instront's tools. The bridge must be running (above).

## From another computer, over SSH

On the PC: *Settings > System > Optional features > OpenSSH Server*, started and set to Automatic; your Mac's public
key in `C:\Users\<user>\.ssh\authorized_keys` (for an administrator account:
`C:\ProgramData\ssh\administrators_authorized_keys`). Then the entry from `connect.txt` goes in the Claude app's MCP
settings on the Mac:

```json
{"mcpServers": {"instront": {"command": "ssh", "args": ["-T", "-x", "-o", "BatchMode=yes", "<user>@<pc>", "instront-mcp"]}}}
```

The bridge must run at the PC, in Bluehill's session: an SSH session cannot reach Bluehill, only the bridge's files.
`ssh <user>@<pc> instront bridge start` starts it from the Mac while that account is logged on at the PC.

## A facility PC: users with their own chats (labt)

instront uses labt ([lab_translator](https://github.com/feranick/lab_translator)), as dsxt, ls6t and phnt do, so that
other people can use the Instron from their own chats, each within the limits an admin sets. The installer carries
it; nothing changes until an admin makes the facility folder.

1. **Once, as an elevated Administrator** (PowerShell, *Run as administrator*): `instront admin init`. It makes
   `C:\ProgramData\instront` with this account's reviewed profile, the first policy (nobody allowed yet; you an
   admin), the session's certificate and the folders' permissions. The bridge's folder is then its `live\bridge`,
   shared by every account.
2. **The admin page**: `instront admin` (elevated, on the PC) or `instront admin --ssh <user>@<pc>` from your Mac.
   Allow accounts and the kinds each may run (`read`, `results`: both read only), lower the longest study.
3. **A user**, logged in at the PC: *Start > instront > instront session* (and the bridge, if it is not running).
   The window shows the line to pair a chat (also as a QR code), the Instron and the request with STOP. Their chat
   needs **labt-client** once, from labt's [releases](https://github.com/feranick/lab_translator/releases/latest)
   (the entry for any instrument), or instront's own from this repository's releases (`labt-client-instront.mcpb`,
   `labt-client-instront-setup.exe`, `install-labt-client-instront.sh`). labt's
   [user's guide](https://github.com/feranick/lab_translator/blob/main/USER_GUIDE.md) has the details.

The installer opens TCP port 8923 in Windows' firewall for the users' chats (domain and private networks); a
university network may also need it open between the users' computers and the PC.

## Building the installer

`installer/build_installer.py` stages python.org's embeddable Python for 64-bit Windows, installs the package and its
dependencies into it as Windows wheels, adds Tk, the launchers, the guides and the examples, and runs NSIS on
`installer/instront.nsi`. It runs on macOS, Windows or Linux, with network access:

```bash
brew install makensis                    # macOS  (Windows: winget install NSIS.NSIS;  Linux: apt install nsis)
python3 installer/build_installer.py     # -> dist/instront-setup-<version>.exe and its .sha256
```

Built elsewhere than on Windows it has no Tk (no facility session window; single mode does not need it) unless
`--tk-from` names a Windows Python folder of the same version. `--no-nsis` stages the files only
(`build/installer/stage`); `--python 3.14.10` chooses the embeddable Python; `--sign "signtool sign /a /fd sha256
{file}"` signs the result if you have a code-signing certificate.

On GitHub, the `release` workflow does this for every version tag on a clean Windows machine: it builds the setup,
installs it silently, tries it on the simulator (`INSTRONT_MODE=sim`: the bridge, the examples, a request), installs
it again over a running bridge, uninstalls it, and attaches the setup to the tag's release, beside
labt-client-instront. *Actions > release > Run workflow* builds one by hand (kept as the run's artifact).

## From source (developers)

```
python -m venv .venv && . .venv/bin/activate        # Windows: .venv\Scripts\activate
python installer/labt.py install                    # labt, the pinned version, from its tag on GitHub
pip install -e ".[mcp,test]"
INSTRONT_MODE=sim instront bridge &                 # the simulated Bluehill behind a bridge
INSTRONT_MODE=sim instront bridge status
INSTRONT_MODE=sim instront run examples/studies.json
pytest
```
