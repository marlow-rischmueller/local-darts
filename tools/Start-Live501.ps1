[CmdletBinding()]
param(
    [switch]$Live,
    [int]$Port = 8765,
    [string]$DataRoot = '',
    [string]$CalibrationDir = '',
    [switch]$OpenBrowser,
    [string]$LogDir = '',
    [switch]$PlanOnly
)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not $DataRoot) {
    $dataHome = if ($env:LOCALDARTS_DATA_DIR) { $env:LOCALDARTS_DATA_DIR } else { Join-Path $env:USERPROFILE 'LocalDartsData' }
    $DataRoot = Join-Path $dataHome 'live501'
}
$dataHome = [IO.Path]::GetDirectoryName([IO.Path]::GetFullPath($DataRoot).TrimEnd('\', '/'))
if (-not $CalibrationDir) { $CalibrationDir = Join-Path $env:USERPROFILE 'LocalDartsData\calibration\2026-11-06_abend' }
. (Join-Path $PSScriptRoot 'LocalDarts.Common.ps1')
if (-not $LogDir) { $LogDir = Join-Path $DataRoot 'logs' }
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$startPlan = Get-StartPlan -Port $Port -OpenBrowser ([bool]$OpenBrowser) -LogDir $(if ($OpenBrowser -or $PSBoundParameters.ContainsKey('LogDir')) { $LogDir } else { '' }) -Stamp $stamp
if ($PlanOnly) { $startPlan | ConvertTo-Json -Compress; exit 0 }
$serverExit = 1
$browserJob = $null
$previousPythonPath = $env:PYTHONPATH
try {
    $appPython = Join-Path $projectRoot 'app\.venv\Scripts\python.exe'
    $visionPython = Join-Path $projectRoot 'vision\.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $appPython -PathType Leaf)) { throw 'App-venv fehlt.' }
    if ($Port -lt 1 -or $Port -gt 65535) { throw 'Ungueltiger Port.' }
    $arguments = @('-m', 'localdarts.server', '--data-dir', (Join-Path $DataRoot 'app'),
        '--data-root', $dataHome, '--port', "$Port")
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
    if ($Live -or $PSBoundParameters.ContainsKey('CalibrationDir')) {
        $arguments += @('--calibration-dir', $CalibrationDir)
    }
    Write-Host "Browser: http://127.0.0.1:$Port/"
    Write-Host "Testdaten: $DataRoot"
    Write-LocalDartsConsoleLine ('Beenden: Strg+C oder Fenster schlie' + [char]0x00DF + 'en')
    if (-not $startPlan.startServer) {
        Write-Host "Server laeuft bereits auf Port $Port; es wird kein zweiter gestartet."
        if ($OpenBrowser) { Wait-ServerThenOpenBrowser -Port $Port -TimeoutSec 5 }
        exit 0
    }
    if ($OpenBrowser) {
        $browserJob = Start-Job -ArgumentList $PSScriptRoot, $Port -ScriptBlock {
            param($toolsDir, $jobPort)
            . (Join-Path $toolsDir 'LocalDarts.Common.ps1')
            Wait-ServerThenOpenBrowser -Port $jobPort -TimeoutSec 60
        }
    }
    $env:PYTHONPATH = (Join-Path $projectRoot 'app\src') + [IO.Path]::PathSeparator + (Join-Path $projectRoot 'vision\src')
    if ($startPlan.logFile) {
        New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
        Remove-OldServerLogs -LogDir $LogDir -Keep 9
        $arguments += @('--log-file', $startPlan.logFile)
    }
    $serverExit = Invoke-LocalDartsPythonConsole -Python $appPython -PythonArguments $arguments
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
} finally {
    if ($browserJob) {
        Stop-Job $browserJob -ErrorAction SilentlyContinue
        Remove-Job $browserJob -Force -ErrorAction SilentlyContinue
    }
    $env:PYTHONPATH = $previousPythonPath
}
if ($serverExit -notin @(0, 130)) {
    $exitLog = if ($startPlan.logFile) { $startPlan.logFile } else { Join-Path $LogDir "server-$stamp.log" }
    Complete-LocalDartsServer -ExitCode $serverExit -LogFile $exitLog
}
exit $serverExit
