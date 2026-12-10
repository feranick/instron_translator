#requires -Version 5.1
<#
.SYNOPSIS
Collects local Bluehill/Instron software metadata and a passive network snapshot.
.DESCRIPTION
Reads Windows inventory and selected vendor configuration files. Reports only
the names of configuration markers, with no configuration values or file copies.
Does not start Bluehill, contact the frame, capture packets, or change settings.
Run in Windows PowerShell on the Instron PC. A standard user is sufficient for
the first pass. Some system process paths may require administrator access.
.PARAMETER NetworkOnly
Skip the vendor file and software inventory. Use for a second network snapshot.
.PARAMETER FrameInterfaceIndex
Include this network interface in the frame-link snapshot, even if its IPv4
address is not link-local. The first report lists all adapter interface indices.
.PARAMETER OutputDirectory
Existing local directory for the JSON report. Defaults to Downloads or TEMP.
#>
[CmdletBinding()]
param(
    [switch]$NetworkOnly,
    [ValidateRange(1, 2147483647)]
    [int]$FrameInterfaceIndex,
    [string]$OutputDirectory
)

$vendor = '(?i)instron|blue[ ._-]?hill|trend[ ._-]?tracker|wave[ ._-]?matrix'
$started = [DateTime]::UtcNow
$notes = [System.Collections.Generic.List[string]]::new()

function Read-Inventory {
    param([string]$Label, [scriptblock]$Query)
    try {
        & $Query
    } catch {
        $notes.Add(('{0} - {1}' -f $Label, $_.Exception.Message))
    }
}

function Get-ExecutablePath {
    param([string]$Value)
    if ($Value -match '^\s*"?([^"]+?\.(?:exe|dll|ocx|sys))(?=["\s,]|$)') {
        [Environment]::ExpandEnvironmentVariables($Matches[1])
    }
}

function Test-LocalDirectory {
    param([string]$Path)
    if ($Path -match '^[a-z]:\\') {
        try {
            ([IO.DriveInfo]::new($Path.Substring(0, 3))).DriveType -eq 'Fixed' -and
                (Test-Path -LiteralPath $Path -PathType Container)
        } catch {
            $false
        }
    }
}

if (-not $OutputDirectory) {
    $OutputDirectory = Join-Path $env:USERPROFILE 'Downloads'
    if (-not (Test-LocalDirectory $OutputDirectory)) {
        $OutputDirectory = $env:TEMP
    }
}
if (-not (Test-LocalDirectory $OutputDirectory)) {
    throw 'Choose an existing directory on a local fixed drive for the report.'
}

Write-Host 'Reading Windows processes, adapters, and connection tables...'
$os = Read-Inventory 'Windows version' { Get-CimInstance Win32_OperatingSystem -ErrorAction Stop }
$processes = @(Read-Inventory 'Process inventory' {
    Get-CimInstance Win32_Process -Property ProcessId, Name, ExecutablePath -ErrorAction Stop |
        Select-Object ProcessId, Name, ExecutablePath
})
$processById = @{}
foreach ($process in $processes) {
    $processById[[int]$process.ProcessId] = $process
}
$vendorProcesses = @($processes | Where-Object {
    $_.Name -match $vendor -or $_.ExecutablePath -match $vendor
})
$vendorProcessIds = @($vendorProcesses.ProcessId)

$adapters = @(Read-Inventory 'Network adapters' {
    Get-NetAdapter -ErrorAction Stop |
        Select-Object InterfaceIndex, Name, InterfaceDescription, Status, MacAddress, LinkSpeed, HardwareInterface
})
$addresses = @(Read-Inventory 'IP addresses' {
    Get-NetIPAddress -ErrorAction Stop |
        Select-Object InterfaceIndex, InterfaceAlias, AddressFamily, IPAddress, PrefixLength, PrefixOrigin
})
$routes = @(Read-Inventory 'IPv4 default routes' {
    Get-NetRoute -AddressFamily IPv4 -ErrorAction Stop |
        Where-Object DestinationPrefix -eq '0.0.0.0/0' |
        Select-Object InterfaceIndex, InterfaceAlias, NextHop, RouteMetric
})

$frameIndices = @($addresses | Where-Object IPAddress -like '169.254.*' |
    Select-Object -ExpandProperty InterfaceIndex -Unique)
if ($PSBoundParameters.ContainsKey('FrameInterfaceIndex')) {
    if ($FrameInterfaceIndex -notin $adapters.InterfaceIndex) {
        $notes.Add("Interface index $FrameInterfaceIndex was not found in the adapter table.")
    }
    $frameIndices = @($FrameInterfaceIndex)
}
$frameAddresses = @($addresses | Where-Object { $_.InterfaceIndex -in $frameIndices } |
    Select-Object -ExpandProperty IPAddress)
$adapterCounters = @(Read-Inventory 'Network adapter counters' {
    $adapters | Where-Object { $_.InterfaceIndex -in $frameIndices -and $_.Status -eq 'Up' } |
        ForEach-Object {
            $adapter = $_
            Get-NetAdapterStatistics -Name $adapter.Name -ErrorAction Stop |
                Select-Object @{Name = 'InterfaceIndex'; Expression = { $adapter.InterfaceIndex }},
                    Name, ReceivedBytes, SentBytes, ReceivedUnicastPackets, SentUnicastPackets
        }
})
$neighbors = @(Read-Inventory 'IPv4 neighbor cache' {
    if ($frameIndices.Count) {
        Get-NetNeighbor -AddressFamily IPv4 -ErrorAction Stop |
            Where-Object { $_.InterfaceIndex -in $frameIndices } |
            Select-Object InterfaceIndex, IPAddress, LinkLayerAddress,
                @{Name = 'State'; Expression = { [string]$_.State }}
    }
})
$socketSnapshot = [DateTime]::UtcNow
$tcp = @(Read-Inventory 'TCP table' {
    Get-NetTCPConnection -ErrorAction Stop | Where-Object {
        $_.OwningProcess -in $vendorProcessIds -or $_.LocalAddress -in $frameAddresses -or
        $_.RemoteAddress -like '169.254.*' -or
        ($_.State -eq 'Listen' -and $_.LocalAddress -in @('127.0.0.1', '::1'))
    } | Select-Object LocalAddress, LocalPort, RemoteAddress, RemotePort, OwningProcess,
        @{Name = 'State'; Expression = { [string]$_.State }},
        @{Name = 'ProcessName'; Expression = { $processById[[int]$_.OwningProcess].Name }}
})
$udp = @(Read-Inventory 'UDP endpoints' {
    Get-NetUDPEndpoint -ErrorAction Stop | Where-Object {
        $_.OwningProcess -in $vendorProcessIds -or $_.LocalAddress -in $frameAddresses
    } | Select-Object LocalAddress, LocalPort, OwningProcess,
        @{Name = 'ProcessName'; Expression = { $processById[[int]$_.OwningProcess].Name }}
})
$framework = Read-Inventory '.NET Framework version' {
    Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' -ErrorAction Stop |
        Select-Object Version, Release
}

$report = [ordered]@{
    StartedUtc = $started.ToString('o')
    Windows = $os | Select-Object Caption, Version, BuildNumber, OSArchitecture
    PowerShell = $PSVersionTable.PSVersion.ToString()
    PowerShellIs64Bit = [Environment]::Is64BitProcess
    DotNetFramework4 = $framework
    InstrumentProcesses = $vendorProcesses
    Network = [ordered]@{
        SocketSnapshotUtc = $socketSnapshot.ToString('o')
        Adapters = $adapters
        IPAddresses = $addresses
        IPv4DefaultRoutes = $routes
        InterfaceIndicesExamined = $frameIndices
        InterfaceSelection = $(if ($PSBoundParameters.ContainsKey('FrameInterfaceIndex')) {
            'Explicit interface index'
        } else {
            'IPv4 link-local address (169.254.x.x); may include unrelated or unconfigured adapters'
        })
        SelectedAdapterCounters = $adapterCounters
        IPv4NeighborCache = $neighbors
        SelectedTCPConnections = $tcp
        SelectedUDPEndpoints = $udp
    }
}

if (-not $NetworkOnly) {
    Write-Host 'Looking for Bluehill installations, services, and API files...'
    $uninstallKeys = @(
        'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall'
    )
    $installed = @(Read-Inventory 'Installed vendor products' {
        foreach ($key in $uninstallKeys) {
            if (Test-Path -LiteralPath $key) {
                Get-ChildItem -LiteralPath $key -ErrorAction Continue |
                    Get-ItemProperty -ErrorAction Continue |
                    Where-Object { $_.DisplayName -match $vendor -or $_.Publisher -match $vendor } |
                    Select-Object DisplayName, DisplayVersion, Publisher, InstallLocation,
                        @{Name = 'DisplayBinary'; Expression = { Get-ExecutablePath $_.DisplayIcon }}
            }
        }
    })
    $services = @(Read-Inventory 'Vendor services' {
        Get-CimInstance Win32_Service -ErrorAction Stop | Where-Object {
            $_.Name -match $vendor -or $_.DisplayName -match $vendor -or $_.PathName -match $vendor
        } | Select-Object Name, DisplayName, State, StartMode, ProcessId,
            @{Name = 'BinaryPath'; Expression = { Get-ExecutablePath $_.PathName }}
    })

    $com = @(Read-Inventory 'Vendor-named COM registrations' {
        $views = @([Microsoft.Win32.RegistryView]::Registry32)
        if ([Environment]::Is64BitOperatingSystem) {
            $views += [Microsoft.Win32.RegistryView]::Registry64
        }
        foreach ($view in $views) {
            $classes = [Microsoft.Win32.RegistryKey]::OpenBaseKey([Microsoft.Win32.RegistryHive]::ClassesRoot, $view)
            try {
                foreach ($name in $classes.GetSubKeyNames() -match $vendor) {
                    $clsidKey = $classes.OpenSubKey("$name\CLSID")
                    if ($clsidKey) {
                        try {
                            [pscustomobject]@{
                                RegistryView = $view.ToString()
                                ProgID = $name
                                CLSID = $clsidKey.GetValue('')
                            }
                        } finally {
                            $clsidKey.Dispose()
                        }
                    }
                }
            } finally {
                $classes.Dispose()
            }
        }
    })

    $baseDirectories = @(
        "$($env:SystemDrive)\", $env:ProgramFiles, ${env:ProgramFiles(x86)}, $env:ProgramW6432,
        $env:CommonProgramFiles, ${env:CommonProgramFiles(x86)}, $env:CommonProgramW6432,
        $env:ProgramData, $env:APPDATA, $env:LOCALAPPDATA, $env:USERPROFILE,
        [Environment]::GetFolderPath('CommonDocuments')
    ) | Where-Object { $_ } | Sort-Object -Unique

    $rootCandidates = @(
        foreach ($directory in $baseDirectories) {
            if (Test-LocalDirectory $directory) {
                Get-ChildItem -LiteralPath $directory -Directory -Force -ErrorAction SilentlyContinue |
                    Where-Object Name -Match $vendor | Select-Object -ExpandProperty FullName
            }
        }
        foreach ($path in $installed.InstallLocation) {
            if ($path) { [Environment]::ExpandEnvironmentVariables($path.Trim().Trim('"')) }
        }
        foreach ($binary in @($installed.DisplayBinary) + @($vendorProcesses.ExecutablePath) + @($services.BinaryPath)) {
            if ($binary) { Split-Path -Path $binary -Parent }
        }
    )
    $roots = @(
        foreach ($path in ($rootCandidates | Sort-Object -Unique)) {
            if (Test-LocalDirectory $path) {
                $directory = Get-Item -LiteralPath $path -Force -ErrorAction SilentlyContinue
                if ($directory -and -not ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint) -and
                    $directory.FullName -match $vendor -and $directory.FullName -notin $baseDirectories -and
                    -not $directory.FullName.StartsWith("$env:windir\", [StringComparison]::OrdinalIgnoreCase)) {
                    $directory.FullName
                }
            }
        }
    ) | Sort-Object -Unique

    $seen = @{}
    $configMarkers = [ordered]@{
        WcfServiceModel = '(?i)<\s*system\.serviceModel\b'
        WcfService = '(?i)<\s*(?:service|host|baseAddresses)\b'
        WcfClientOrEndpoint = '(?i)<\s*(?:client|endpoint)\b'
        WcfNamedPipe = '(?i)netNamedPipeBinding|net\.pipe://'
        WcfTcp = '(?i)netTcpBinding|net\.tcp://'
        WcfHttp = '(?i)basicHttpBinding|wsHttpBinding|webHttpBinding'
        WcfMetadata = '(?i)serviceMetadata|\bmex(?:Http|Https|Tcp|NamedPipe)Binding\b'
        Loopback = '(?i)\blocalhost\b|\b127\.0\.0\.1\b|\[::1\]'
        LinkLocal = '(?i)\b169\.254\.\d{1,3}\.\d{1,3}\b'
    }
    $apiHint = '(?i)\bapi\b|api(?=\.|dll|help|service|host|client|proxy)|api$|sdk|automation|automated|interop|activex|service.?model|wcf|service.?host|service.?contract|remote.?control|external.?control|\bexample|\bsample.?code'
    $controllerHint = '(?i)controller|frame|ethernet|communication|connection|transport|firmware|protocol|driver|\b6800\b'
    $relevantExtension = '(?i)^\.(?:exe|dll|ocx|tlb|olb|config|json|ini|xml|wsdl|xsd|chm|pdf|txt|md|htm|html|cs|vb|sln|csproj|vbproj|vbs|ps1|py|msi)$'
    $docs = '(?i)^\.(?:chm|pdf|txt|md|htm|html|wsdl|xsd|sln|csproj|vbproj|tlb|olb|ocx)$'
    $files = @(
        foreach ($root in $roots) {
            $pending = [System.Collections.Generic.Stack[object]]::new()
            $pending.Push(@{ Path = $root; Depth = 0 })
            while ($pending.Count) {
                $entry = $pending.Pop()
                if ($seen.ContainsKey($entry.Path)) { continue }
                $seen[$entry.Path] = $true
                $entries = Read-Inventory "Folder $($entry.Path)" {
                    Get-ChildItem -LiteralPath $entry.Path -Force -ErrorAction Stop
                }
                foreach ($item in $entries) {
                    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { continue }
                    if ($item.PSIsContainer) {
                        if ($entry.Depth -lt 8) {
                            $pending.Push(@{ Path = $item.FullName; Depth = $entry.Depth + 1 })
                        }
                        continue
                    }
                    if ($item.Extension -notmatch $relevantExtension) { continue }

                    $relativePath = $item.FullName.Substring($root.TrimEnd('\').Length + 1)
                    $markersFound = @()
                    if ($item.Length -le 2MB -and (
                        $item.Extension -eq '.config' -or
                        ($item.Extension -in @('.xml', '.json', '.ini') -and
                            $relativePath -match "($apiHint)|($controllerHint)|($vendor)")
                    )) {
                        try {
                            $configText = Get-Content -LiteralPath $item.FullName -Raw -ErrorAction Stop
                            $markersFound = @(foreach ($marker in $configMarkers.Keys) {
                                if ($configText -match $configMarkers[$marker]) { $marker }
                            })
                        } catch {
                            $notes.Add(('Configuration read failed: {0}' -f $item.FullName))
                        }
                    }

                    $priority = 0
                    $reason = ''
                    if ($markersFound -contains 'WcfServiceModel' -or $relativePath -match $apiHint) {
                        $priority = 1
                        $reason = 'API, integration, or WCF clue'
                    } elseif ($relativePath -match $controllerHint -or $markersFound -contains 'LinkLocal') {
                        $priority = 2
                        $reason = 'Controller or network clue'
                    } elseif ($item.Extension -match $docs -or $item.Extension -in @('.exe', '.config') -or
                        ($item.Extension -eq '.dll' -and $item.Name -match $vendor)) {
                        $priority = 3
                        $reason = 'Documentation, application, or supporting binary/configuration'
                    }
                    if ($priority) {
                        [pscustomobject]@{
                            Priority = $priority
                            Reason = $reason
                            Path = $item.FullName
                            Bytes = $item.Length
                            LastWriteUtc = $item.LastWriteTimeUtc.ToString('o')
                            ConfigMarkers = $markersFound
                        }
                    }
                }
            }
        }
    )

    $report['InstalledProducts'] = $installed
    $report['InstrumentServices'] = $services
    $report['VendorNamedCOM'] = $com
    $report['SearchRoots'] = @($roots)
    $report['CandidateFileCount'] = $files.Count
    $report['CandidateFiles'] = @($files | Sort-Object Priority, Path | Select-Object -First 600)
    if ($files.Count -gt 600) {
        $notes.Add('The report includes the first 600 candidates, ordered by priority and path.')
    }
}

$report['Notes'] = $notes.ToArray()
$report['FinishedUtc'] = [DateTime]::UtcNow.ToString('o')
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$reportPath = Join-Path $OutputDirectory "Instron-Inventory-$stamp.json"
$report | ConvertTo-Json -Depth 7 | Set-Content -LiteralPath $reportPath -Encoding UTF8 -ErrorAction Stop

Write-Host ''
Write-Host 'Report to upload:'
Write-Host $reportPath
Write-Host ('Vendor processes: {0}. Selected TCP entries: {1}. Selected UDP entries: {2}.' -f
    $vendorProcesses.Count, $tcp.Count, $udp.Count)
if (-not $NetworkOnly) {
    Write-Host ('Vendor products: {0}. Candidate files: {1}.' -f $installed.Count, $files.Count)
}
