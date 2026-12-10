#requires -Version 5.1
<#
.SYNOPSIS
Checks the installed Bluehill Universal API from 32-bit Windows PowerShell.
.DESCRIPTION
Run from the same Windows login session as the already-open Bluehill UI.
Connects through the installed vendor library and reads application state,
physical channel names and units, and the primary force and displacement.
The API callback leaves Bluehill dialogs and status logs visible to the operator.
.PARAMETER ResultsTable
Reads table 1 or 2 from an already-open sample and prints its unformatted
results as JSON. The default of 0 reads measurement status instead.
#>
[CmdletBinding()]
param(
    [ValidateRange(0, 2)]
    [int]$ResultsTable = 0
)

$ErrorActionPreference = 'Stop'

if ($PSVersionTable.PSEdition -ne 'Desktop' -or [Environment]::Is64BitProcess) {
    throw 'Run this script with 32-bit Windows PowerShell (SysWOW64 on a 64-bit PC).'
}

$sessionId = (Get-Process -Id $PID).SessionId
$bluehill = @(Get-Process -Name Bluehill -ErrorAction SilentlyContinue |
    Where-Object { $_.SessionId -eq $sessionId })
if ($bluehill.Count -ne 1) {
    throw 'Open one Bluehill Universal window in this Windows login session before running the check.'
}

$apiDll = Join-Path ${env:ProgramFiles(x86)} 'Instron\Bluehill Universal\bin\Bluehill.API.dll'
if (-not (Test-Path -LiteralPath $apiDll -PathType Leaf)) {
    throw "The installed Bluehill API was not found at $apiDll."
}

Add-Type -AssemblyName System.ServiceModel
$assembly = [Reflection.Assembly]::LoadFrom($apiDll)

$source = @'
using System;
using System.Globalization;
using System.ServiceModel;
using Instron.Bluehill.API.BluehillAPI.Enums;
using Instron.Bluehill.API.BluehillAPI.Helpers;
using Instron.Bluehill.API.BluehillAPI.Interfaces;

[CallbackBehavior(UseSynchronizationContext = false)]
public sealed class BluehillStatusCallback : ICallback
{
    public void OnBluehillClosing() { }

    public void OnStateChanged(EnumBluehillState state) { }

    public EnumMessageDiagResult OnBluehillDialog(
        EnumMessageID messageID, string prompt, EnumMessageDiagResult defaultResponse)
    {
        return EnumMessageDiagResult.None;
    }

    public bool OnStatusLogEvent(int statusCode, string statusMessage)
    {
        return false;
    }
}

public static class BluehillStatusCheck
{
    public static object[][] Run(int resultsTable)
    {
        var helper = new APIConnectionHelper();
        try
        {
            var api = helper.EstablishConnection(new BluehillStatusCallback(), 12).GetAwaiter().GetResult();
            if (api == null)
                throw new InvalidOperationException("The Bluehill API returned no service connection.");

            var channel = api as IContextChannel;
            if (channel != null)
            {
                channel.OperationTimeout = TimeSpan.FromSeconds(8);
                if (channel.RemoteAddress != null)
                    Console.WriteLine("API endpoint: {0}", channel.RemoteAddress.Uri);
            }

            var state = api.GetCurrentState();
            Console.WriteLine("Bluehill state: {0}", state);
            if (resultsTable != 0)
                return ReadResults(api, state, resultsTable);

            var measurements = api.GetAvailablePhysicalMeasurementsInfo();
            if (measurements == null || measurements.Count == 0)
            {
                Console.WriteLine("Bluehill returned no physical measurement channels in this state.");
                return null;
            }

            foreach (var measurement in measurements)
            {
                Console.WriteLine("Channel: {0} | {1} | {2}",
                    measurement.MeasurementName, measurement.MeasurementType, measurement.CurrentUnit);
            }

            foreach (var measurement in measurements)
            {
                if (measurement.MeasurementType != EnumStandardMeasurements.Force &&
                    measurement.MeasurementType != EnumStandardMeasurements.Displacement)
                    continue;

                var value = api.GetMeasurementData(measurement.MeasurementName, measurement.CurrentUnit)
                    .GetAwaiter().GetResult();
                Console.WriteLine("Current {0}: {1} {2}", measurement.MeasurementName,
                    value.ToString("G", CultureInfo.InvariantCulture), measurement.CurrentUnit);
            }
            return null;
        }
        finally
        {
            // The installed helper exposes Dispose without implementing IDisposable.
            helper.Dispose();
        }
    }

    private static object[][] ReadResults(IBluehillAPIService api, EnumBluehillState state, int table)
    {
        if (state == EnumBluehillState.BluehillHome)
            throw new InvalidOperationException("Open a saved sample with completed specimens in Bluehill first.");
        if (state == EnumBluehillState.Testing || state == EnumBluehillState.CrossheadReturning)
            throw new InvalidOperationException("Wait for Bluehill to finish the current run before reading results.");

        var specimenCount = api.GetNumberOfTestedSpecimens();
        Console.WriteLine("Tested specimens: {0}", specimenCount);
        if (specimenCount == 0)
            return new object[0][];

        var rows = api.GetUnformattedResultsAndStatisticsTableData(table, EnumResultsAndStatisticsTable.ResultsOnly)
            .GetAwaiter().GetResult();
        return rows ?? new object[0][];
    }
}
'@

$references = @(
    [Uri].Assembly.Location,
    [System.ServiceModel.IContextChannel].Assembly.Location,
    $apiDll
)
Add-Type -TypeDefinition $source -ReferencedAssemblies $references

Write-Host ('Bluehill PID: {0}. Installed API assembly: {1}.' -f $bluehill[0].Id, $assembly.GetName().Version)
try {
    $rows = [BluehillStatusCheck]::Run($ResultsTable)
    if ($ResultsTable) {
        Write-Host ('Results table {0}: {1} rows returned.' -f $ResultsTable, $rows.Length)
        ConvertTo-Json -InputObject $rows -Depth 6
    }
} catch {
    $cause = $_.Exception.GetBaseException()
    throw ('Bluehill API check failed [{0}]: {1}' -f $cause.GetType().Name, $cause.Message)
}
