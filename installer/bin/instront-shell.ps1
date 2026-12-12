# instront-shell.ps1 - a PowerShell window with the instront commands (Start menu: "instront PowerShell"; installed by instront-setup)
$bin = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:Path = "$bin;" + $env:Path
Set-Location $HOME
$host.UI.RawUI.WindowTitle = "instront"
Write-Host "instront (instron-translator)" -ForegroundColor Cyan
& "$bin\instront.cmd" --version
Write-Host ""
Write-Host "  instront session                the session window: the bridge, the request, the go-ahead, STOP"
Write-Host "  instront bridge start | stop    the session window opened in this account's desktop (also over SSH) | the task removed"
Write-Host "  instront bridge at-logon        the session window at each log-in of this account"
Write-Host "  instront bridge status | ping   is it running, which version | one round trip through it"
Write-Host "  instront instrument             the Instron now (read only)"
Write-Host "  instront connect                the Claude app's entry for another computer (instront-mcp over SSH)"
Write-Host "  instront format                 the study format"
Write-Host "  instront run FILE / study-status ID / cancel ID"
Write-Host "  instront --help                 every command"
Write-Host ""
Write-Host "Guides: $bin\..\docs   Examples: $bin\..\examples   Connect from another computer: $bin\..\connect.txt"
Write-Host "Your profile: $HOME\instront   Results: $HOME\instront_runs"
Write-Host ""
