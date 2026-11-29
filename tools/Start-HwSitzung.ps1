[CmdletBinding()]
param(
    [string]$DataRoot = '',
    [string]$CalibrationDir = '',
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
. (Join-Path $PSScriptRoot 'LocalDarts.Common.ps1')

if (-not $DataRoot) { $DataRoot = $env:LOCALDARTS_DATA_DIR }
if (-not $DataRoot) { $DataRoot = Join-Path $env:USERPROFILE 'LocalDartsData' }
if (-not $CalibrationDir) { $CalibrationDir = Join-Path $DataRoot 'calibration\2026-11-06_abend' }

if (-not $PlanOnly) {
    $live = @(Get-LocalDartsLiveProcesses)
    if ($live.Count) {
        $livePids = ($live | ForEach-Object ProcessId) -join ', '
        throw "LocalDarts Live-Server oder Vision-Worker aktiv (PID $livePids). Bitte regulaer beenden und erneut starten."
    }
    Write-Host 'HW1 nur nach Bereitschaftsmeldung verwenden. Board leer, Licht normal.'
    Write-Host "Datenstamm: $DataRoot"
    Write-Host "Kalibrierung: $CalibrationDir"
}

$visionPython = Join-Path $projectRoot 'vision\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $visionPython -PathType Leaf)) { throw 'Vision-venv fehlt.' }
$arguments = @('-B', '-X', 'utf8', '-u', (Join-Path $projectRoot 'vision\tools\hw_sitzung.py'),
    '--data-dir', $DataRoot, '--calibration-dir', $CalibrationDir)
if ($PlanOnly) { $arguments += '--plan-only' }
$previousEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    if ($PlanOnly) {
        & $visionPython @arguments
        $sessionExit = $LASTEXITCODE
    } else {
        $sessionExit = Invoke-LocalDartsPythonConsole -Python $visionPython -PythonArguments $arguments
    }
} finally {
    [Console]::OutputEncoding = $previousEncoding
}
exit $sessionExit
