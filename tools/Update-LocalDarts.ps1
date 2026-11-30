[CmdletBinding(DefaultParameterSetName = 'Update')]
param(
    [Parameter(Mandatory, ParameterSetName = 'Update')][string]$Ref,
    [Parameter(Mandatory, ParameterSetName = 'Rollback')][switch]$Rollback,
    [Parameter(ParameterSetName = 'Rollback')][switch]$RestoreData,
    [Parameter(ParameterSetName = 'Update')][string]$RepoRoot,
    [string]$InstallRoot,
    [string]$DataRoot,
    [Parameter(ParameterSetName = 'Update')][string]$CalibrationDir
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'LocalDarts.Common.ps1')
. (Join-Path $PSScriptRoot 'LocalDarts.Release.ps1')

function Open-LocalDartsServerLock {
    param([string]$ServerData)
    # PK-09 laesst die Datei nach dem Serverstopp liegen. Entscheidend ist Byte 0.
    $lock = [IO.File]::Open((Join-Path $ServerData 'server.lock'), 'OpenOrCreate', 'ReadWrite', 'ReadWrite')
    try {
        $lock.Lock(0, 1)
    } catch {
        $lock.Dispose()
        throw 'Die Serversperre ist belegt. LocalDarts vor Update oder Rollback beenden.'
    }
    $lock
}

$InstallRoot = Get-LocalDartsInstallRoot $InstallRoot
if (-not $DataRoot) { $DataRoot = Get-LocalDartsDataRoot }
$DataRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($DataRoot)
$serverData = Join-Path $DataRoot 'live501\app'
$dataArgs = @('--data-dir', $serverData, '--data-root', $DataRoot)
$historyPath = Join-Path $InstallRoot 'history.json'
$operation = Open-LocalDartsInstallLock $InstallRoot
$serverLock = $null
try {
    $active = Get-LocalDartsCurrentRelease $InstallRoot
    if (-not $active) { throw 'Keine aktive Installation. Zuerst Install-LocalDarts.ps1 ausfuehren.' }
    $serverLock = Open-LocalDartsServerLock $serverData
    $history = @()
    if (Test-Path -LiteralPath $historyPath) {
        # PowerShell 5.1 gibt ein JSON-Array als ein Objekt aus; ForEach-Object zählt die Einträge einzeln auf.
        $history = @(Get-Content -LiteralPath $historyPath -Raw -Encoding UTF8 | ConvertFrom-Json | ForEach-Object { $_ })
    }

    if ($Rollback) {
        $entry = $history | Where-Object { $_.new -eq $active } | Select-Object -Last 1
        if (-not $entry -or $entry.dataRoot -ne $DataRoot -or
            (Split-Path -Parent $entry.old) -ne (Join-Path $InstallRoot 'releases') -or
            -not (Test-Path -LiteralPath $entry.old -PathType Container) -or
            (Test-Path -LiteralPath (Join-Path $entry.old '.incomplete'))) {
            throw 'Kein passendes vorheriges Release fuer diesen Datenstamm vorhanden.'
        }
        $schemaProbe = @'
from pathlib import Path
import sqlite3
import sys
uri = Path(sys.argv[1]).as_uri() + '?mode=ro'
with sqlite3.connect(uri, uri=True) as db:
    print(int(db.execute('SELECT value FROM schema_meta WHERE key = ?', ('schema_version',)).fetchone()[0]))
'@
        $schema = Invoke-LocalDartsReleasePython $InstallRoot $active app @(
            '-c', $schemaProbe, (Join-Path $serverData 'localdarts.db'))
        if ([int]$schema -ne [int]$entry.schemaVersion) {
            if (-not $RestoreData) {
                throw 'DB-Schema hat sich geaendert. Rollback erfordert -RestoreData und ausdrueckliche Bestaetigung.'
            }
            if ((Read-Host 'Daten seit dem Update gehen verloren. Zum Wiederherstellen JA eingeben') -cne 'JA') {
                throw 'Wiederherstellung abgebrochen.'
            }
            $serverLock.Dispose()
            $serverLock = $null
            Invoke-LocalDartsReleasePython $InstallRoot $active app (
                @('-m', 'localdarts.storage.restore') + $dataArgs + @($entry.backup, '--overwrite')) | Out-Host
            $serverLock = Open-LocalDartsServerLock $serverData
        }
        Set-LocalDartsCurrentRelease $InstallRoot $entry.old
        Write-Host "Rollback: $($entry.old)"
        return
    }

    if (-not $CalibrationDir) {
        $fallback = Join-Path $env:USERPROFILE 'LocalDartsData\calibration\2026-11-06_abend'
        $CalibrationDir = Get-LiveCalibrationDirectory (Join-Path $DataRoot 'calibration\active.json') $fallback
    }
    $CalibrationDir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($CalibrationDir)
    $serverLock.Dispose()
    $serverLock = $null
    $backup = Invoke-LocalDartsReleasePython $InstallRoot $active app (
        @('-m', 'localdarts.server') + $dataArgs + @('--calibration-dir', $CalibrationDir, '--pre-update-backup'))
    $serverLock = Open-LocalDartsServerLock $serverData
    $backup = (Get-Item -LiteralPath $backup).FullName
    $manifest = Get-Content -LiteralPath (Join-Path $backup 'manifest.json') -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($manifest.reason -ne 'pre-update' -or -not $manifest.schema_version) {
        throw 'Pre-Update-Sicherung hat kein gueltiges Manifest.'
    }
    $next = New-LocalDartsRelease $InstallRoot (Get-LocalDartsRepoRoot $RepoRoot) $Ref
    if ($next -eq $active) {
        Write-Host "Bereits aktiv: $active"
        return
    }
    $supportedSchema = Invoke-LocalDartsReleasePython $InstallRoot $next app @(
        '-c', 'from localdarts.storage.store import SCHEMA_VERSION; print(SCHEMA_VERSION)')
    if ([int]$supportedSchema -lt [int]$manifest.schema_version) {
        throw 'Das Zielrelease unterstuetzt das aktuelle DB-Schema nicht. Fuer einen Rueckwechsel -Rollback verwenden.'
    }
    $history += [pscustomobject]@{
        old = $active
        new = $next
        backup = $backup
        time = [DateTimeOffset]::Now.ToString('o')
        schemaVersion = [int]$manifest.schema_version
        dataRoot = $DataRoot
    }
    $pending = Join-Path $InstallRoot ('history-' + [guid]::NewGuid() + '.tmp')
    try {
        [IO.File]::WriteAllText($pending, (ConvertTo-Json -InputObject $history))
        Set-LocalDartsCurrentRelease $InstallRoot $next
        try {
            if ([IO.File]::Exists($historyPath)) { [IO.File]::Replace($pending, $historyPath, [NullString]::Value) }
            else { [IO.File]::Move($pending, $historyPath) }
        } catch {
            Set-LocalDartsCurrentRelease $InstallRoot $active
            throw
        }
    } finally {
        [IO.File]::Delete($pending)
    }
    Write-Host "Aktiviert: $next"
} finally {
    if ($serverLock) { $serverLock.Dispose() }
    $operation.Dispose()
}
