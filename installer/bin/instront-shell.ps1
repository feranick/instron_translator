# instront-shell.ps1 - a PowerShell window with the instront commands (Start menu: "instront PowerShell"; installed by instront-setup)
$bin = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:Path = "$bin;" + $env:Path
Set-Location $HOME
$host.UI.RawUI.WindowTitle = "instront"
Write-Host "instront (instron-translator)" -ForegroundColor Cyan
& "$bin\instront.cmd" --version
Write-Host ""
Write-Host "  instront bridge                 the bridge to Bluehill in this console (in the session where Bluehill runs)"
Write-Host "  instront bridge start | stop    the bridge started in this account's desktop session (also over SSH) | stopped"
Write-Host "  instront bridge at-logon        the bridge at each log-in of this account"
Write-Host "  instront bridge status          is it running, which version, Bluehill reached"
Write-Host "  instront instrument             the Instron now: Bluehill's state, the sample, force and displacement"
Write-Host "  instront helper probe [--table 1]   every read once, straight through Bluehill's API (TESTING.md R1, R2)"
Write-Host "  instront format                 the study format"
Write-Host "  instront run FILE / study-status ID / cancel ID"
Write-Host "  instront --help                 every command"
Write-Host ""
Write-Host "Guides: $bin\..\docs   Examples: $bin\..\examples   Connect from another computer: $bin\..\connect.txt"
Write-Host "Your profile: $HOME\instront   Results: $HOME\instront_runs"
Write-Host ""
