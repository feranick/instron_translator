# Breakerspace Instron development handoff

## Verified on December 10, 2026

| Item | Observation |
|---|---|
| Frame and software | Instron 68TM-50 with Bluehill Universal 4.43.31535. |
| Control PC | 64-bit Windows 10 Enterprise LTSC, build 17763. Windows PowerShell 5.1 and .NET Framework 4.7.2 (registry release 461814). |
| Installed API | `Bluehill.API.dll`, assembly version `4.43.31535.0`. A 32-bit Windows PowerShell process successfully loaded it. |
| Local SDK transport | The installed helper connected to `net.pipe://localhost/BluehillAPIService` with Bluehill open in the same interactive Windows session. |
| Initial state | `GetCurrentState()` returned `BluehillHome`. |
| Physical channel list | Displacement in millimeters, Force in kilonewtons, Time in seconds, Digital Strain 2 in percent, and Digital Strain 1 in percent. |
| Live scalar reads | Displacement `116.239837646484 mm` and force `-0.0240396785736084 kN`. These are individual readings from the probe run. |
| Frame transport | Windows showed an established TCP connection owned by `Bluehill.exe` on its dedicated Ethernet interface. In that snapshot the PC used `169.254.1.2:57882` and the frame used `169.254.1.1:48362`. The port numbers are observations from one session. |
| Completed results | The results-mode probe compiled and reconnected, then saw `BluehillHome` and stopped at the sample prerequisite. A call with a completed sample open is still pending. |

The instrument is identified in the [Breakerspace Instron guide](https://breakerspace.mit.edu/instruments/instron.html). The .NET Framework registry value is documented in [Microsoft's release table](https://learn.microsoft.com/en-us/dotnet/framework/install/how-to-determine-which-versions-are-installed#net-framework-45-and-later).

## Bridge design

Run an x86 .NET Framework helper on the Windows control PC. It attaches to the running Bluehill instance using `APIConnectionHelper.EstablishConnection()`. A CLI or MCP layer can call the helper. Bluehill owns the frame TCP session and provides application state, measurement values, and sample results through the local SDK. Use the [lab_translator repository](https://github.com/feranick/lab_translator) as the integration reference for the surrounding CLI and MCP conventions. This handoff covers the Instron side of that integration.

Start with these operations:

| Operation | Vendor API | Initial validation |
|---|---|---|
| Status | `GetCurrentState()` and `GetAvailablePhysicalMeasurementsInfo()` | Report state and channel names with units on the home screen and with a saved sample open. |
| Live measurement | `GetMeasurementData(name, unit)` | Read one scalar force or displacement value and compare it to the Bluehill display with the frame idle. Include the unit and acquisition time in the client output. |
| Completed results | `GetNumberOfTestedSpecimens()` and `GetUnformattedResultsAndStatisticsTableData(table, ResultsOnly)` | Read table 1 for a saved sample and compare the count, headings, and representative values with Bluehill. Keep the returned rows intact until their shape has been confirmed. |
| Point-by-point curves | Bluehill's raw-data export | Verify a sample export from the actual installed method and then parse it. The documented `GetMeasurementData` call returns a scalar. The unformatted table method is intended to return underlying values in the calculated results table. |

For the first bridge, keep test starts, motion, sample opening, and dialog choices in the operator's Bluehill workflow. After the direct Windows run works, test how the helper will run under the intended launcher. The probe explicitly checks for a Bluehill process in its own Windows session. An SSH shell, service, or scheduled task can have a different session. Verify the actual account and session before deciding where to host the helper.

The probe prints diagnostic lines before its results JSON. For a machine-facing CLI, emit a structured response on standard output and put connection diagnostics on standard error.

## API details that matter

- Use the `APIConnectionHelper` and `IBluehillAPIService` interfaces. The manual covers client setup and x86 in pp. 8–10, connection and cleanup in pp. 17–18, callbacks in pp. 22–25, and the measurement and results operations in Chapter 4. [Installed API manual](vendor/Bluehill_API.pdf)
- The installed helper has a callable `Dispose()` method. A C# `using` block failed to compile on this assembly because the type could not be converted to `IDisposable`. The working probe calls `Dispose()` explicitly in `finally`.
- The documented callback can intercept dialogs and the status log. The probe leaves dialogs visible using `EnumMessageDiagResult.None` and allows the status log with a `false` return. The vendor example projects also demonstrate launching Bluehill and responding to dialogs, so use the probe for the first run. [Installed API manual](vendor/Bluehill_API.pdf)
- The help package ships prebuilt sample bundles with their own DLL. Use the installed version `4.43.31535.0` from the control PC when testing the supported interface. The included source projects retain their original reference settings and may need the DLL hint path adjusted.
- `ResultsApp` is the C# reference for reading result tables. `BluehillToExcel` is a VB.NET example of reading tables in response to state callbacks. The full installed examples, including `SpecimenApp`, are under `C:\Program Files (x86)\Common Files\Instron\Help\Bluehill Universal\Bluehill API Examples`.

## Tests before wiring up MCP

1. Rerun the status probe on the control PC with Bluehill open. Compare the returned channel names and units with the Bluehill UI.
2. Open a known completed sample and validate Results Table 1. Record the application state, specimen count, row shape, and whether the selected sample exposes Table 2. Save only results appropriate for sharing.
3. Run the probe again after closing and reopening Bluehill through its normal UI to verify the helper attaches to the new process. Compare the behavior from the planned CLI launcher with the interactive run.
4. Implement the initial bridge around these confirmed reads. Test application-closed, sample-closed, and API-timeout cases before wiring the CLI commands into MCP.
5. Verify raw export separately if the workflow needs time, force, displacement, or strain curves for each specimen. Use a file generated by the exact method being evaluated. [Breakerspace saving and export guidance](https://breakerspace.mit.edu/instruments/instron.html#save-and-export-results)
