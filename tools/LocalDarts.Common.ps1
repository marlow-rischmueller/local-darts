# Gemeinsame Funktionen fuer Start-Live501.ps1 (Dot-Sourcing: . .\LocalDarts.Common.ps1).
# Startet selbst nichts.

function Test-ServerHealthy {
    param([int]$Port)
    # Nur fuer Tests: LOCALDARTS_TEST_HEALTH=up|down ersetzt die echte Abfrage.
    if ($env:LOCALDARTS_TEST_HEALTH -eq 'up') { return $true }
    if ($env:LOCALDARTS_TEST_HEALTH -eq 'down') { return $false }
    try {
        $response = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri "http://127.0.0.1:$Port/api/health"
        return ($response.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Get-StartPlan {
    param([int]$Port, [bool]$OpenBrowser, [string]$LogDir, [string]$Stamp)
    # Einzelinstanz nur mit -OpenBrowser (Autostart); sonst bleibt das bisherige Verhalten.
    $running = $OpenBrowser -and (Test-ServerHealthy -Port $Port)
    $logFile = $null
    if (($OpenBrowser -or $LogDir) -and -not $running) {
        $logFile = Join-Path $LogDir "server-$Stamp.log"
    }
    [ordered]@{
        startServer = (-not $running)
        openBrowser = $OpenBrowser
        url         = "http://127.0.0.1:$Port/"
        logFile     = $logFile
    }
}

function Remove-OldServerLogs {
    param([string]$LogDir, [int]$Keep = 10)
    if (-not (Test-Path -LiteralPath $LogDir -PathType Container)) { return }
    $old = @(Get-ChildItem -LiteralPath $LogDir -File -Filter 'server-*.log' |
        Sort-Object Name -Descending | Select-Object -Skip $Keep)
    foreach ($file in $old) { Remove-Item -LiteralPath $file.FullName }
}

function Wait-ServerThenOpenBrowser {
    param([int]$Port, [int]$TimeoutSec = 60)
    $deadline = (Get-Date).AddSeconds($TimeoutSec)
    while ((Get-Date) -lt $deadline) {
        if (Test-ServerHealthy -Port $Port) {
            try { Start-Process "http://127.0.0.1:$Port/" }
            catch { Write-Host "Browser konnte nicht geoeffnet werden: $($_.Exception.Message)" }
            return
        }
        Start-Sleep -Milliseconds 500
    }
    Write-Host "Server antwortet nach $TimeoutSec s nicht; Browser wird nicht geoeffnet."
}
