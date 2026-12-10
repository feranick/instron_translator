# Breakerspace Instron Bluehill developer kit

This kit is for initial testing and development on the Breakerspace **Instron 68TM-50** running **Bluehill Universal 4.43.31535**. The installed API has already returned Bluehill state, measurement channel names and units, and live force and displacement from the home screen. The next test is to retrieve the results table for an existing sample. See [verified behavior and outstanding tests](DEVELOPMENT.md).

## Run on the control PC

Extract the ZIP and open **Windows PowerShell** in the extracted folder. Use the same Windows login session as Bluehill and open Bluehill with the frame idle. The script uses the DLL installed with Bluehill. The command starts **32-bit Windows PowerShell** for the x86 API and scopes the execution policy setting to that process.

```powershell
$bluehillPowerShell32 = "$env:windir\SysWOW64\WindowsPowerShell\v1.0\powershell.exe"
& $bluehillPowerShell32 -NoProfile -ExecutionPolicy Bypass -File ".\tools\Get-BluehillApiStatus.ps1"
```

A successful run prints the Bluehill process ID, the installed API assembly version, application state, and available physical channels. It also prints selected live readings when available. The probe returns dialog handling to the operator and disposes its own API connection on exit.

### Read results from a saved sample

1. In Bluehill, select **Test → Continue a sample** and open a saved native Bluehill sample containing completed specimens. Use **Browse samples** if it is absent from the recent list. [Illustrated Bluehill Test screen](https://files.mtil.illinois.edu/data/_Lab_Procedure_Notes/_Test_Control_Software_Notes/Test_Control_Software_Aug-2023.pdf#page=2)
2. Once its existing specimen results are visible, run the command below with the frame idle. Use a sample you can share if the output will be passed to another developer.
3. Expect a tested specimen count and a JSON array of results-table rows. Compare the count and a few values with Bluehill. Select `-ResultsTable 2` for a sample that uses the second results table.

```powershell
& $bluehillPowerShell32 -NoProfile -ExecutionPolicy Bypass -File ".\tools\Get-BluehillApiStatus.ps1" -ResultsTable 1
```

If the probe reports `BluehillHome` and prompts you to open a sample, the API connection succeeded. Open the sample in the **Test** workflow and rerun. If the sample is visible and the API still reports `BluehillHome`, capture the screen name and the printed state. The results mode reads data from the sample already open in Bluehill.

## Files

| File or folder | Purpose |
|---|---|
| [DEVELOPMENT.md](DEVELOPMENT.md) | Verified baseline, development plan, and test checklist. |
| [tools/Get-BluehillApiStatus.ps1](tools/Get-BluehillApiStatus.ps1) | Working application and measurement probe with an optional results query. The C# source is embedded in the PowerShell script. |
| [tools/Get-InstronInventory.ps1](tools/Get-InstronInventory.ps1) | Windows software and passive network inventory for reproducing the machine survey. |
| [vendor/Bluehill_API.pdf](vendor/Bluehill_API.pdf) | API manual from the control PC's Bluehill installation. |
| [vendor/Bluehill.API.xml](vendor/Bluehill.API.xml) | XML member documentation accompanying the installed API assembly. |
| [vendor/examples](vendor/examples) | ResultsApp and BluehillToExcel source projects from the installed Bluehill help package. |

The examples are development references. Build your client for **x86** and target **.NET Framework 4.7.2**. Reference `C:\Program Files (x86)\Instron\Bluehill Universal\bin\Bluehill.API.dll` on the control PC. For compilation elsewhere, obtain that exact installed assembly, version `4.43.31535.0`, plus the .NET Framework 4.7.2 targeting pack for the development machine. Run hardware-connected tests on the control PC. The ZIP supplies the vendor documentation and source examples. The executable vendor SDK dependency is supplied by the Bluehill installation.
