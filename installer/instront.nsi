; instront.nsi - the Windows installer of instron-translator (instront). Built by installer/build_installer.py:
;   makensis /DVERSION=<version> /DSTAGE=<staged files> /DOUTFILE=<setup exe> instront.nsi
; STAGE holds python\ (the embeddable Python with every package in Lib\site-packages, and tkinter), bin\ (launchers),
; docs\, examples\. Per machine, as dsxt's (its model): an administrator installs it in C:\Program Files\instront for
; every account; instront and instront-mcp on the machine's PATH (every account, SSH logins); the Start menu for every
; account (instront session: the session window, which runs the bridge, shows the request and STOP, and on a
; facility PC pairs users' chats; instront PowerShell, the guides; the admin page, their guide and Uninstall for administrators
; only); optionally the session at log-in. Each account keeps its own profile and results (~\instront, ~\instront_runs). Python does the rest
; (instron_translator.winsetup): checks, the instrument's own (winsetup.instrument_checks: Bluehill's API, the helper built), precompiling, PATH,
; connect.txt. The facility session's port (8923, TCP) is opened in the firewall for users' chats (an optional
; section); the facility folder (C:\ProgramData\instront, `instront admin init`: an optional section) is kept on
; uninstall. From instront's (labt 2026.12.10.22), itself from dsxt's.

Unicode true
SetCompressor /SOLID lzma
ManifestDPIAware true

!ifndef VERSION
  !error "VERSION is not defined: build with installer/build_installer.py"
!endif
!ifndef STAGE
  !error "STAGE is not defined: build with installer/build_installer.py"
!endif
!ifndef OUTFILE
  !define OUTFILE "instront-setup-${VERSION}.exe"
!endif
!ifdef NSIS_WIN32_MAKENSIS
  !define STAGEFILES "${STAGE}\*"
!else
  !define STAGEFILES "${STAGE}/*"
!endif

!define APPNAME "instron-translator (instront)"
!define PUBLISHER "Nicola Ferralis"
!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\instront"
!define PY "$INSTDIR\python\python.exe"

Name "${APPNAME} ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$PROGRAMFILES64\instront"
InstallDirRegKey HKLM "Software\instront" "InstallDir"
RequestExecutionLevel admin
BrandingText "${APPNAME} ${VERSION}"
ShowInstDetails show
ShowUninstDetails show

VIProductVersion "${VERSION}"
VIAddVersionKey "ProductName" "${APPNAME}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "${APPNAME} installer"
VIAddVersionKey "CompanyName" "${PUBLISHER}"
VIAddVersionKey "LegalCopyright" "${PUBLISHER}"

!include "MUI2.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "Sections.nsh"

!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "${APPNAME} ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "This installs instront for every account on this PC: LLM apps run the Instron (Instron 68TM-50) through Bluehill, each action that changes the instrument after a person's go-ahead, with what the instrument did read back.$\r$\n$\r$\nIt goes to C:\Program Files\instront, with its own Python and every package. Each account keeps its own profile and results; Bluehill can stay open.$\r$\n$\r$\ninstront's running processes are ended for the update (a running request is stopped cleanly first)."
!define MUI_FINISHPAGE_TITLE "instront is installed"
!define MUI_FINISHPAGE_TEXT "Next steps:$\r$\n$\r$\n1. Start > instront > instront session, in the account where Bluehill runs (or tick 'the session at log-in'): it runs the bridge.$\r$\n2. A person who knows the instrument: instront profile show, then instront profile set reviewed true.$\r$\n3. A first look: Start > instront > instront PowerShell, then instront instrument.$\r$\n4. The Claude app here (instront-mcp) or on another computer: connect.txt has its entry (instront-mcp over SSH)."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Show how to connect from another computer"
!define MUI_FINISHPAGE_RUN_FUNCTION OpenConnect
!define MUI_FINISHPAGE_SHOWREADME ""
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Show the installation guide"
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION OpenGuide
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED

!define MUI_CUSTOMFUNCTION_ABORT ToolAbort
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; ------------------------------------------------------------------------------------------------ helpers

; Opens a file through Explorer, a process of its own (ls6t, 2026-11-23: ExecShell from the installer, which exits
; right after, showed nothing)
!macro OpenWithExplorer path
  ${If} ${FileExists} "${path}"
    Exec '"$WINDIR\explorer.exe" "${path}"'
  ${EndIf}
!macroend

Function OpenGuide
  !insertmacro OpenWithExplorer "$INSTDIR\docs\INSTALL.html"
FunctionEnd

Function OpenConnect
  ${If} ${FileExists} "$INSTDIR\connect.txt"
    Exec '"$WINDIR\notepad.exe" "$INSTDIR\connect.txt"'
  ${EndIf}
FunctionEnd

; Shortcuts only administrators see: their permissions without Users (well-known SIDs: any Windows language)
!macro AdminsOnly LNK
  nsExec::Exec 'icacls "${LNK}" /inheritance:r /grant:r *S-1-5-32-544:F *S-1-5-18:F'
  Pop $0
!macroend

; instront's own processes end first (instront-end.ps1: a running request gets STOP and up to 60 s to stop; then the
; bridge, the MCP servers the Claude app started over SSH, the session window from this folder end)
!macro EndTool
  ${If} ${FileExists} "$INSTDIR\python\python.exe"
    InitPluginsDir
    File "/oname=$PLUGINSDIR\instront-end.ps1" "instront-end.ps1"
    DetailPrint "Ending instront's running processes (a running request is stopped cleanly first)"
    nsExec::ExecToLog '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "$PLUGINSDIR\instront-end.ps1" -InstDir "$INSTDIR"'
    Pop $0
    DetailPrint "instront-end.ps1: exit code $0 (0: none left)"
  ${EndIf}
!macroend

; python.exe still in use after that: its files cannot be replaced. $2 = "1" while it is.
!macro ToolLocked
  StrCpy $2 "0"
  ${If} ${FileExists} "$INSTDIR\python\python.exe"
    ClearErrors
    FileOpen $0 "$INSTDIR\python\python.exe" a
    ${If} ${Errors}
      StrCpy $2 "1"
    ${Else}
      FileClose $0
    ${EndIf}
  ${EndIf}
!macroend

; Up to 15 s of grace; still in use (processes this account cannot end, such as those Windows' SSH server started
; elevated): offer to run instront-end.ps1 again as an administrator (not in a silent install), then the Retry question.
!macro WaitUnlocked
  StrCpy $1 0
  ${Do}
    !insertmacro ToolLocked
    ${If} $2 == "0"
    ${OrIf} $1 > 30
      ${ExitDo}
    ${EndIf}
    IntOp $1 $1 + 1
    Sleep 500
  ${Loop}
  ${If} $2 == "1"
  ${AndIfNot} ${Silent}
    MessageBox MB_YESNO|MB_ICONQUESTION "instront is still running from $INSTDIR in processes this Windows account cannot end: most likely the Claude app's connection over SSH, which Windows runs with administrator rights.$\r$\n$\r$\nEnd them as an administrator now? (Windows asks for permission.)" IDNO instront_no_elevate
    DetailPrint "Ending instront's processes as an administrator"
    ExecShellWait "runas" "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" '-NoProfile -ExecutionPolicy Bypass -File "$PLUGINSDIR\instront-end.ps1" -InstDir "$INSTDIR" -RunnerWaitS 10' SW_SHOWMINIMIZED
    StrCpy $1 0
    ${Do}
      !insertmacro ToolLocked
      ${If} $2 == "0"
      ${OrIf} $1 > 20
        ${ExitDo}
      ${EndIf}
      IntOp $1 $1 + 1
      Sleep 500
    ${Loop}
    instront_no_elevate:
  ${EndIf}
  ${Do}
    !insertmacro ToolLocked
    ${If} $2 == "0"
      ${ExitDo}
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "An instront process from $INSTDIR could not be ended (another Windows user's, or one with administrator rights).$\r$\n$\r$\nEnd it (Task Manager, Details: python.exe from $INSTDIR\python), then press Retry." /SD IDCANCEL IDRETRY +2
    Abort "instront is still running: nothing was changed."
  ${Loop}
!macroend

; The previous version's folder moved aside, not deleted in place (phnt, 2026-12-02: a file deleted while something
; still has it open stays "delete pending" and the new one cannot be written); the old ones are deleted afterwards,
; and what cannot be yet at the next installation.
!macro MoveAside NAME
  ${If} ${FileExists} "$INSTDIR\${NAME}\*.*"
    StrCpy $1 0
    ${Do}
      ClearErrors
      Rename "$INSTDIR\${NAME}" "$INSTDIR\.old\${NAME}-$3"
      ${IfNot} ${Errors}
        ${ExitDo}
      ${EndIf}
      IntOp $1 $1 + 1
      ${If} $1 == 4
      ${OrIf} $1 == 12
        !insertmacro EndTool                   ; an instront started again meanwhile (the Claude app reconnecting)
      ${EndIf}
      ${If} $1 > 20
        DetailPrint "${NAME} could not be moved aside: deleted in place"
        RMDir /r "$INSTDIR\${NAME}"
        ${ExitDo}
      ${EndIf}
      Sleep 500
    ${Loop}
  ${EndIf}
!macroend

; While the files are replaced, instront-installing in the folder: an instront started meanwhile ends at once, on
; importing the package (instron_translator/__init__.py). Removed when the files are in, and if the installation fails or is cancelled;
; ignored when older than 15 minutes.
Function RemoveMarker
  Delete "$INSTDIR\instront-installing"
FunctionEnd

Function .onInstFailed
  Call RemoveMarker
FunctionEnd

Function ToolAbort                                  ; MUI's own .onUserAbort calls it (MUI_CUSTOMFUNCTION_ABORT)
  Call RemoveMarker
FunctionEnd

; ------------------------------------------------------------------------------------------------ sections

Section "instront (required)" SecCore
  SectionIn RO
  CreateDirectory "$INSTDIR"
  FileOpen $0 "$INSTDIR\instront-installing" w
  FileWrite $0 "instront ${VERSION} is being installed$\r$\n"
  FileClose $0
  !insertmacro EndTool
  !insertmacro WaitUnlocked
  SetOutPath "$INSTDIR"
  DetailPrint "Moving the previous version's program files aside (profiles and results are kept)"
  RMDir /r "$INSTDIR\.old"
  CreateDirectory "$INSTDIR\.old"
  System::Call "kernel32::GetTickCount() i .r3"
  !insertmacro MoveAside python
  !insertmacro MoveAside bin
  !insertmacro MoveAside docs
  !insertmacro MoveAside examples
  !insertmacro MoveAside helper                    ; the Bluehill helper the setup built (winsetup.instrument_checks)
  File /r "${STAGEFILES}"
  Call RemoveMarker
  RMDir /r "$INSTDIR\.old"                         ; what is still held stays until the next installation
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKLM "Software\instront" "InstallDir" "$INSTDIR"
  WriteRegStr HKLM "Software\instront" "Version" "${VERSION}"
  WriteRegStr HKLM "${UNINSTKEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKLM "${UNINSTKEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${UNINSTKEY}" "Publisher" "${PUBLISHER}"
  WriteRegStr HKLM "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UNINSTKEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKLM "${UNINSTKEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegStr HKLM "${UNINSTKEY}" "URLInfoAbout" "https://github.com/feranick/instron_translator"
  WriteRegDWORD HKLM "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINSTKEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKLM "${UNINSTKEY}" "EstimatedSize" "$0"
SectionEnd

Section "Add instront to every account's PATH" SecPath
SectionEnd

Section "Start menu for every account" SecMenu
  CreateDirectory "$SMPROGRAMS\instront"
  Delete "$SMPROGRAMS\instront\instront bridge.lnk"           ; labt 2026.12.10.22's: the bridge is in the session now
  CreateShortcut "$SMPROGRAMS\instront\instront session.lnk" "$INSTDIR\python\pythonw.exe" "-m instron_translator.cli session" \
    "$INSTDIR\python\pythonw.exe" 0
  CreateShortcut "$SMPROGRAMS\instront\instront view.lnk" "$INSTDIR\python\pythonw.exe" "-m instron_translator.cli view" \
    "$INSTDIR\python\pythonw.exe" 0
  CreateShortcut "$SMPROGRAMS\instront\instront PowerShell.lnk" "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" \
    '-NoExit -NoLogo -ExecutionPolicy Bypass -File "$INSTDIR\bin\instront-shell.ps1"' "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" 0
  CreateShortcut "$SMPROGRAMS\instront\instront guides.lnk" "$INSTDIR\docs"
  CreateShortcut "$SMPROGRAMS\instront\Connect from another computer (SSH).lnk" "$INSTDIR\connect.txt"
  CreateShortcut "$SMPROGRAMS\instront\instront admin page.lnk" "$INSTDIR\bin\instront.cmd" "admin" "$INSTDIR\python\python.exe" 0
  !insertmacro AdminsOnly "$SMPROGRAMS\instront\instront admin page.lnk"
  CreateShortcut "$SMPROGRAMS\instront\instront guide for administrators.lnk" "$INSTDIR\docs\ADMIN_GUIDE.html"
  !insertmacro AdminsOnly "$SMPROGRAMS\instront\instront guide for administrators.lnk"
  CreateShortcut "$SMPROGRAMS\instront\Uninstall instront.lnk" "$INSTDIR\uninstall.exe"
  !insertmacro AdminsOnly "$SMPROGRAMS\instront\Uninstall instront.lnk"
SectionEnd

; The session on the common desktop (Public Desktop: SetShellVarContext all, in .onInit), so every account that logs
; on finds it there (Nicola, 2026-12-15; labt 2026.12.15.4). The uninstaller removes it.
Section "Session on every account's desktop" SecDesktop
  CreateShortcut "$DESKTOP\instront session.lnk" "$INSTDIR\python\pythonw.exe" "-m instron_translator.cli session" \
    "$INSTDIR\python\pythonw.exe" 0
SectionEnd

; Unticked by default (as dsxt's): the session window then opens, minimized, at every log-in of every account, in
; that account's desktop session (where Bluehill runs), with the bridge. A second session or bridge for the same
; folder brings the first forward or refuses (labt), so one serves.
Section /o "Start the session at log-in (every account)" SecLogin
  CreateShortcut "$SMSTARTUP\instront session.lnk" "$INSTDIR\python\pythonw.exe" "-m instron_translator.cli session --minimized" \
    "$INSTDIR\python\pythonw.exe" 0 SW_SHOWMINIMIZED
SectionEnd

Section "-old shortcuts"
  Delete "$SMSTARTUP\instront bridge.lnk"                        ; labt 2026.12.10.22's bridge at log-in
SectionEnd

; The facility session (labt): users' chats reach the session's HTTPS port from their own computers. On every network
; category: a rule for domain and private networks never applied on a PC whose network Windows calls Public (innot's
; tester, 2026-12-17). Tied to this setup's Python (pythonw.exe: the shortcuts; python.exe: `instront session` in its
; shell), whose earlier inbound rules go first: a Cancel on Windows' own question about it adds a block rule, which wins
; over an allow rule; a rule for the program keeps Windows from asking again (labt 2026.12.18.2; tls.firewall_commands).
Section "Open port 8923 for users' chats (facility PC)" SecFirewall
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name=all dir=in program="$INSTDIR\python\pythonw.exe"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name=all dir=in program="$INSTDIR\python\python.exe"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name="instront session"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall add rule name="instront session" dir=in action=allow program="$INSTDIR\python\pythonw.exe" protocol=TCP localport=8923 profile=any'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall add rule name="instront session" dir=in action=allow program="$INSTDIR\python\python.exe" protocol=TCP localport=8923 profile=any'
  Pop $0
SectionEnd

; Unticked: an admin's choice, once. `instront admin init` (labt) makes C:\ProgramData\instront from this account's
; ~\instront (the reviewed profile), the first policy (nobody allowed; this account an admin), the session's certificate
; and the folders' permissions. Nothing is changed when the folder exists. After -setup: the packages must load first.
Section /o "Make this a facility PC (instront admin init)" SecFacility
SectionEnd

Section "-setup" SecSetup
  StrCpy $1 "--compile"
  ${If} ${SectionIsSelected} ${SecPath}
    StrCpy $1 "$1 --path"
  ${EndIf}
  DetailPrint "Setting up (checks, precompiling, PATH, connect.txt): a minute or two"
  nsExec::ExecToLog '"${PY}" -m instron_translator.winsetup install $1'
  Pop $0
  ${If} $0 == "1"
    MessageBox MB_OK|MB_ICONSTOP "The setup check failed: see the details above and $INSTDIR\install.log." /SD IDOK
    Abort "Setup check failed"
  ${ElseIf} $0 == "2"
    MessageBox MB_OK|MB_ICONEXCLAMATION "instront is installed, with warnings: see the details above (also in $INSTDIR\install.log)." /SD IDOK
  ${ElseIf} $0 != "0"
    MessageBox MB_OK|MB_ICONSTOP "The setup step could not run ($0): see $INSTDIR\install.log." /SD IDOK
    Abort "Setup step failed"
  ${EndIf}
SectionEnd

Section "-facility"
  ${If} ${SectionIsSelected} ${SecFacility}
    ${If} ${FileExists} "$COMMONPROGRAMDATA\instront\facility.json"
      DetailPrint "The facility folder exists already ($COMMONPROGRAMDATA\instront): kept as it is"
    ${Else}
      DetailPrint "instront admin init: the facility folder, its policy and certificate"
      nsExec::ExecToLog '"${PY}" -m instron_translator.cli admin init'
      Pop $0
      ${If} $0 != "0"
        MessageBox MB_OK|MB_ICONEXCLAMATION "instront admin init did not finish ($0): see the details above; it can be run again later (instront PowerShell, as an administrator)." /SD IDOK
      ${EndIf}
    ${EndIf}
  ${EndIf}
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${SecCore} "The instront commands, the session window with the bridge to Bluehill, the facility's pairing and admin page (labt), the MCP server, the Bluehill helper (built here, against this PC's Bluehill), a private Python with every package (mcp, labt, Tk), the guides and examples."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecPath} "instront and instront-mcp for every account, also over SSH (the Claude app's entry is then simply instront-mcp)."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecMenu} "Every account: instront session, instront view (the data, live), instront PowerShell, the guides, Connect from another computer. Administrators only: the admin page, their guide, Uninstall."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecDesktop} "instront session on the common desktop: every account that logs on to this PC sees it."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecLogin} "The session window (and its bridge) opens minimized at every log-in, in the desktop where Bluehill runs. Off: open it from the Start menu, or with instront bridge start over SSH."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecFirewall} "A facility PC (instront admin init): the firewall lets users' chats reach instront session on TCP 8923 (every network: domain, private and public; this setup's Python only). Off: no one else can pair."
  !insertmacro MUI_DESCRIPTION_TEXT ${SecFacility} "Once, by an administrator: instront admin init makes C:\ProgramData\instront (policy, usage, the session's certificate) from this account's profile. Kept as it is if it exists."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "instront needs 64-bit Windows (10 or 11)." /SD IDOK
    Abort
  ${EndIf}
  SetShellVarContext all
  SetRegView 64
FunctionEnd

; ------------------------------------------------------------------------------------------------ uninstall

Function un.onInit
  SetShellVarContext all
  SetRegView 64
FunctionEnd

Section "Uninstall"
  !insertmacro EndTool
  !insertmacro WaitUnlocked
  ${If} ${FileExists} "${PY}"
    DetailPrint "Removing the PATH entry"
    nsExec::ExecToLog '"${PY}" -m instron_translator.winsetup uninstall'
    Pop $0
  ${EndIf}
  RMDir /r "$SMPROGRAMS\instront"
  Delete "$DESKTOP\instront session.lnk"
  Delete "$SMSTARTUP\instront session.lnk"
  Delete "$SMSTARTUP\instront bridge.lnk"
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\bin"
  RMDir /r "$INSTDIR\docs"
  RMDir /r "$INSTDIR\examples"
  RMDir /r "$INSTDIR\helper"
  RMDir /r "$INSTDIR\.old"
  Delete "$INSTDIR\instront-installing"
  Delete "$INSTDIR\install.log"
  Delete "$INSTDIR\connect.txt"
  Delete "$INSTDIR\VERSION.txt"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKLM "${UNINSTKEY}"
  DeleteRegKey HKLM "Software\instront"
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name="instront session"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name=all dir=in program="$INSTDIR\python\pythonw.exe"'
  Pop $0
  nsExec::ExecToLog 'netsh advfirewall firewall delete rule name=all dir=in program="$INSTDIR\python\python.exe"'
  Pop $0
  DetailPrint "Kept: every account's profile and results (~\instront, ~\instront_runs), and the facility folder (C:\ProgramData\instront) if there is one."
SectionEnd
