[CmdletBinding()]
param(
    [switch]$Live,
    [int]$Port = 8765,
    [string]$DataRoot = (Join-Path $env:USERPROFILE 'LocalDartsData\live501'),
    [string]$CalibrationDir = ''
)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not $CalibrationDir) { $CalibrationDir = Join-Path $env:USERPROFILE 'LocalDartsData\calibration\2026-11-06_abend' }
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
$previousPythonPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = (Join-Path $projectRoot 'app\src') + [IO.Path]::PathSeparator + (Join-Path $projectRoot 'vision\src')
    & $appPython @arguments
    $serverExit = $LASTEXITCODE
} finally {
    $env:PYTHONPATH = $previousPythonPath
}
exit $serverExit
