# Installing instront on the instrument PC

instront lets LLM apps run the Instron (Instron 68TM-50): each request checked against the limits a person set,
anything that changes the instrument done only after a person's go-ahead, and what the instrument did read back. This
guide installs it on the PC that runs Bluehill. People who will use the instrument from their own computers read
labt's [USER_GUIDE.md](https://github.com/feranick/lab_translator/blob/main/USER_GUIDE.md) instead.

What is particular to the Instron: instront reaches Bluehill Universal through Bluehill's own API (tested with
Bluehill 4.43.31535), from a small helper the setup **builds at the PC**, with the .NET Framework's compiler, against the
`Bluehill.API.dll` installed there: nothing of Instron's is in the setup. The API answers only in the Windows session
where Bluehill runs, so the **session window** (Start > instront > instront session) must be open in that session: it
runs the bridge, and everything else (the chat, the command line, SSH) goes through it. Without Bluehill on the PC the
setup still installs (a warning), and each account builds the helper at its first use once Bluehill is there. This
version reads Bluehill's channels and results, loads Bluehill's methods and saved samples, sets a sample's settings and
saves it; it moves nothing (planning.md 7). Which of Bluehill's folders it may use is the profile's `bluehill` (`instront
profile show`; Bluehill's folder `C:\Users\Public\Documents\Instron\Bluehill Universal`, methods from `Templates`
except `Templates/Service`, samples from `Output`, saves into `Output\instront`): an administrator narrows them, for
example `instront profile set bluehill.methods '["Templates/instront"]'`. `planning.md` keeps the dates and findings.

## 1. What is needed

- 64-bit Windows 10 or 11, with Bluehill installed.
- An account with Administrator rights for the installation (the setup asks Windows for them).
- For the Claude app on another computer: Windows' OpenSSH Server (Settings > System > Optional features), and the
  other computer's SSH key in the account's `authorized_keys` (an administrator account:
  `C:\ProgramData\ssh\administrators_authorized_keys`). Step by step: the
  [administrator's guide](https://github.com/feranick/lab_translator/blob/main/lab_translator/guides/ADMIN_GUIDE.md), section 5 (installed beside this guide as ADMIN_GUIDE.html).

Nothing else: the setup carries its own Python and every package.

## 2. Install, or update

1. Download `instront-setup-<version>.exe` from the newest release on https://github.com/feranick/instron_translator/releases (its `.sha256` beside it).
2. Run it. Windows SmartScreen may say "Windows protected your PC" (the setup is not code-signed): More info > Run
   anyway.
3. The choices:

| Choice | What it does | Default |
|---|---|---|
| instront (required) | `C:\Program Files\instront`: the commands, the MCP server, a private Python with every package, the guides and examples | on |
| Add instront to every account's PATH | `instront` and `instront-mcp` in any terminal, also over SSH | on |
| Start menu for every account | instront session, instront PowerShell, the guides, Connect from another computer; for administrators, the admin page, their guide and Uninstall | on |
| Session on every account's desktop | instront session on the common desktop (Public Desktop): every account that logs on sees it | on |
| Start the session at log-in | the session window (with its bridge) at every log-in of every account, minimized | off |
| Open port 8923 for users' chats | the firewall rule for the facility session (a facility PC): every network (domain, private, public), this setup's Python only | on |
| Make this a facility PC | `instront admin init`, once (section 5) | off |

An update is the same: run the newer setup. It ends instront's running processes first (a running request is asked to
stop, and puts the set-up back, before anything is ended) and keeps every account's profile and results
(`~\instront`, `~\instront_runs`) and the facility folder. `install.log` in the install folder says what the setup
checked.

## 3. First steps at the PC

1. **The session window**, in the account where Bluehill runs: Start > instront > instront session, or tick
   "the session at log-in". It runs the bridge (the way to Bluehill) and shows the Instron now, the request with
   its go-ahead question (Yes / No) and STOP; End session stops the bridge, after a running request has put the set-up
   back. Over SSH, while that account is logged on at the PC: `instront bridge start` opens it, minimized. Check it:
   `instront bridge status`, then `instront bridge ping`. Leaving the PC: lock the screen or disconnect; logging
   off ends the session and its bridge, as it ends Bluehill.
2. **The profile**: a person who knows the Instron reviews the limits: `instront profile show`, then
   `instront profile set reviewed true`.
3. **A first look**: Start > instront > instront PowerShell, then `instront instrument`.

The simulator works anywhere, with no instrument: `set INSTRONT_MODE=sim` in that PowerShell, then
`instront session` (the window, on the simulator), and `instront run examples\studies.json` in that PowerShell.

## 4. The Claude app

- **On this PC:** in the Claude app's MCP settings, `{"mcpServers": {"instront": {"command": "instront-mcp"}}}`.
- **On another computer**, over SSH: `connect.txt` in the install folder (Start > instront > Connect from another
  computer) has the entry and a command that checks it. `instront connect` writes the same for another account.

Quit the Claude app completely and open it again after changing its settings, and after each update of this PC's
setup (it ends the running server; the app does not always reconnect). Replace any older "instront" entry: one that
names a `python.exe` (a pip install from before the setup) stops working once that Python is gone.

## 5. A facility PC (several people, from their own computers)

As an administrator, once: `instront admin init` (or the setup's choice) makes `C:\ProgramData\instront`: the
policy (who may use the instrument, each one's limits), usage, the session's certificate. `instront admin` opens the
admin page. A user's chat reaches the instrument through a session started at the PC (Start > instront >
instront session: the line and QR code to pair with, and the same bridge, request and STOP), on port 8923.
The line gives this PC's own name; if users' computers cannot reach the PC by that name (only by its IP, say), set
the address they can reach on the admin page, under "For users": the session's line and its certificate then carry it.
The [administrator's guide](https://github.com/feranick/lab_translator/blob/main/lab_translator/guides/ADMIN_GUIDE.md) (Start > instront > instront guide for administrators) has the rest: the admin
page, users' accounts and limits, the certificate, SSH.

## 6. Uninstall

Settings > Apps > instron-translator (instront), or Start > instront > Uninstall instront
(administrators). Profiles, results and the facility folder are kept; an account that ran
`instront bridge at-logon` runs `instront bridge stop` first to remove its scheduled task.

## When something goes wrong

| What you see | What to do |
|---|---|
| "instront is being updated on this PC" | the setup is replacing the files: try again in a minute |
| the setup cannot end a instront process | most likely the Claude app's connection over SSH (run with administrator rights): let the setup end it as an administrator, or quit the Claude app on the other computer, then Retry |
| `instront bridge status`: never run, or stopped | open the session window in the account where Bluehill runs (section 3) |
| the Claude app does not show instront's tools | run the check command in `connect.txt` from the other computer's terminal; it must print the instrument's JSON without asking for a password |
