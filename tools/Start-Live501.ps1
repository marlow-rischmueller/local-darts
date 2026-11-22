[CmdletBinding()]
param(
    [switch]$Live,
    [int]$Port = 8765,
    [string]$DataRoot = (Join-Path $env:USERPROFILE 'LocalDartsData\live501'),
    [string]$CalibrationDir = '',
    [switch]$OpenBrowser,
    [string]$LogDir = '',
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not $CalibrationDir) { $CalibrationDir = Join-Path $env:USERPROFILE 'LocalDartsData\calibration\2026-11-06_abend' }
. (Join-Path $PSScriptRoot 'LocalDarts.Common.ps1')
if (-not $LogDir) { $LogDir = Join-Path $DataRoot 'logs' }
$startPlan = Get-StartPlan -Port $Port -OpenBrowser ([bool]$OpenBrowser) -LogDir $(if ($OpenBrowser -or $PSBoundParameters.ContainsKey('LogDir')) { $LogDir } else { '' }) -Stamp (Get-Date -Format 'yyyyMMdd-HHmmss')
if ($PlanOnly) { $startPlan | ConvertTo-Json -Compress; exit 0 }
$appPython = Join-Path $projectRoot 'app\.venv\Scripts\python.exe'
$visionPython = Join-Path $projectRoot 'vision\.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $appPython -PathType Leaf)) { throw 'App-venv fehlt.' }
if ($Port -lt 1 -or $Port -gt 65535) { throw 'Ungueltiger Port.' }
$arguments = @('-m', 'localdarts.server', '--data-dir', (Join-Path $DataRoot 'app'), '--port', "$Port")
if ($Live) {
    if (-not (Test-Path -LiteralPath $visionPython -PathType Leaf)) { throw 'Vision-venv fehlt.' }
    $CalibrationDir = (Resolve-Path -LiteralPath $CalibrationDir).Path
    foreach ($cameraId in @('S15', 'S16', 'S20')) {
        foreach ($fileName in @('board.json', 'board_reference.png')) {
            if (-not (Test-Path -LiteralPath (Join-Path $CalibrationDir "$cameraId\$fileName") -PathType Leaf)) {
                throw "Kalibrierdatei fehlt: $cameraId\$fileName"
            }
        }
    }
    $arguments += @('--live', '--live-python', $visionPython,
        '--live-worker-arg=--calibration-dir', "--live-worker-arg=$CalibrationDir",
        '--live-worker-arg=--test-data-dir', "--live-worker-arg=$(Join-Path $DataRoot 'captures')")
    Write-Host 'LIVE: Nur nach Bereitschaftsmeldung, Lichtring an und Board leer verwenden.'
} else {
    Write-Host 'Manueller Oberflaechentest; Kameras bleiben geschlossen. Fuer Hardwaretest -Live verwenden.'
}
Write-Host "Browser: http://127.0.0.1:$Port/"
Write-Host "Testdaten: $DataRoot"
Write-Host 'Beenden: erst Test beenden im Browser, dann hier Strg+C.'
if (-not $startPlan.startServer) {
    Write-Host "Server laeuft bereits auf Port $Port; es wird kein zweiter gestartet."
    if ($OpenBrowser) { Wait-ServerThenOpenBrowser -Port $Port -TimeoutSec 5 }
    exit 0
}
$browserJob = $null
if ($OpenBrowser) {
    $browserJob = Start-Job -ArgumentList $PSScriptRoot, $Port -ScriptBlock {
        param($toolsDir, $jobPort)
        . (Join-Path $toolsDir 'LocalDarts.Common.ps1')
        Wait-ServerThenOpenBrowser -Port $jobPort -TimeoutSec 60
    }
}
$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = (Join-Path $projectRoot 'app\src') + [IO.Path]::PathSeparator + (Join-Path $projectRoot 'vision\src')
    if ($startPlan.logFile) {
        New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
        Remove-OldServerLogs -LogDir $LogDir -Keep 9
        # stderr wird nicht als Fehler behandelt; $LASTEXITCODE bleibt der Exitcode des Servers.
        $ErrorActionPreference = 'Continue'
        # Pipe-Ausgabe als UTF-8 und ungepuffert, damit Umlaute und letzte Zeilen vor einem Absturz im Log landen.
        $env:PYTHONIOENCODING = 'utf-8'; $env:PYTHONUNBUFFERED = '1'
        [Console]::OutputEncoding = [Text.Encoding]::UTF8
        & $appPython @arguments 2>&1 | ForEach-Object {
            $line = "$_"
            Write-Host $line
            Add-Content -LiteralPath $startPlan.logFile -Value $line -Encoding UTF8
        }
        $serverExit = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
    } else {
        & $appPython @arguments
        $serverExit = $LASTEXITCODE
    }
} finally {
    if ($browserJob) { Stop-Job $browserJob; Remove-Job $browserJob -Force }
    $env:PYTHONPATH = $previousPythonPath
}
exit $serverExit
