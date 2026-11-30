[CmdletBinding()]
param(
    [switch]$Transfer,
    [string]$Generation = '2026-11-07_live501',
    [string]$Destination = 'Z:\LocalDartsBackups\CustomDartSoftware',
    [string]$DataRoot = '',
    [string]$CalibrationDir = '',
    [string]$LogDirectory = ''
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'LocalDarts.Common.ps1')
if (-not $DataRoot) { $DataRoot = Get-LocalDartsDataRoot }
$attemptLog = $null
trap {
    if ($attemptLog) {
        try { Add-Content -LiteralPath $attemptLog -Value ("FAILED: " + $_.ToString()) -Encoding UTF8 } catch { }
    }
    throw $_
}
function Assert-NoReparseAncestors([string]$Path) {
    $candidate = [IO.Path]::GetFullPath($Path)
    while ($candidate) {
        if (Test-Path -LiteralPath $candidate) {
            if ((Get-Item -LiteralPath $candidate -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) {
                throw "Verknuepfung im Pfad: $candidate"
            }
        }
        $parent = [IO.Directory]::GetParent($candidate)
        if ($null -eq $parent) { break }
        $candidate = $parent.FullName
    }
}
if ($Generation -notmatch '^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$') { throw 'Ungueltiger Generationsname.' }
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if ($Transfer) {
    $database = Join-Path $DataRoot 'live501\app\localdarts.db'
    Assert-NoReparseAncestors $database
    if (-not (Test-Path -LiteralPath $database -PathType Leaf)) {
        throw "Spieldatenbank fehlt unter $database. Mit -DataRoot den Datenstamm der Live-Spieldatenbank angeben."
    }
}
if (-not $CalibrationDir) { $CalibrationDir = Join-Path $env:USERPROFILE 'LocalDartsData\calibration\2026-11-06_abend' }
$sources = [ordered]@{ datasets = (Join-Path $DataRoot 'datasets'); calibration = $CalibrationDir }
foreach ($optionalSource in @('captures', 'app\reports')) {
    $optionalPath = Join-Path $DataRoot "live501\$optionalSource"
    if (Test-Path -LiteralPath $optionalPath -PathType Container) {
        $sources[$optionalSource.Replace('\', '_')] = $optionalPath
    }
}
foreach ($entry in $sources.GetEnumerator()) {
    if (-not (Test-Path -LiteralPath $entry.Value -PathType Container)) { throw "Quelle fehlt: $($entry.Value)" }
    Write-Host "$($entry.Key): $($entry.Value)"
}
Write-Host "Zielgeneration: $([IO.Path]::Combine($Destination, $Generation))"
if (-not $Transfer) {
    Write-Host 'PLAN: keine Zielpruefung und keine Uebertragung. Nach Nutzerbestaetigung mit -Transfer aufrufen.'
    exit 0
}
if (-not $LogDirectory) { $LogDirectory = Join-Path $projectRoot '.local\live501\backup-logs' }
Assert-NoReparseAncestors $LogDirectory
New-Item -ItemType Directory -Force -Path $LogDirectory | Out-Null
$attemptLog = Join-Path $LogDirectory ($Generation + '-' + [guid]::NewGuid().ToString('N') + '.log')
$copyLog = $attemptLog + '.robocopy.log'
Set-Content -LiteralPath $attemptLog -Value ("START: " + [DateTimeOffset]::Now.ToString('o') + " destination=$Destination generation=$Generation") -Encoding UTF8
# Check availability before any target creation or database snapshot.
$destinationRoot = [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($Destination))
if (-not (Test-Path -LiteralPath $destinationRoot -PathType Container)) { throw "Ziellaufwerk nicht erreichbar: $destinationRoot" }
$target = [IO.Path]::GetFullPath([IO.Path]::Combine($Destination, $Generation))
$staging = Join-Path $DataRoot "backup-staging\$Generation"
foreach ($protectedPath in @($database, $staging)) {
    $protectedFull = [IO.Path]::GetFullPath($protectedPath).TrimEnd('\')
    if ($target -eq $protectedFull -or $target.StartsWith($protectedFull + '\', [StringComparison]::OrdinalIgnoreCase) -or
        $protectedFull.StartsWith($target.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Sicherungsziel darf nicht mit Datenbank oder SQLite-Staging ueberlappen.'
    }
}
foreach ($entry in $sources.GetEnumerator()) {
    $sourceFull = (Resolve-Path -LiteralPath $entry.Value).Path.TrimEnd('\')
    if ($target -eq $sourceFull -or $target.StartsWith($sourceFull + '\', [StringComparison]::OrdinalIgnoreCase) -or
        $sourceFull.StartsWith($target.TrimEnd('\') + '\', [StringComparison]::OrdinalIgnoreCase)) {
        throw 'Sicherungsziel und Quelle duerfen nicht ineinander liegen.'
    }
    Assert-NoReparseAncestors $sourceFull
    if (Get-ChildItem -LiteralPath $sourceFull -Recurse -Force | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) {
        throw "Verknuepfung in Quelle: $sourceFull"
    }
}
Assert-NoReparseAncestors $target
$ownerFile = Join-Path $target '.localdarts-copy-generation'
$ownerText = "localdarts.copy-backup/1:$Generation"
if (Test-Path -LiteralPath $target) {
    if (-not (Test-Path -LiteralPath $ownerFile -PathType Leaf) -or
        (Get-Content -LiteralPath $ownerFile -Raw).Trim() -ne $ownerText) {
        throw 'Unbekanntes vorhandenes Ziel bleibt unveraendert.'
    }
    if (Get-ChildItem -LiteralPath $target -Recurse -Force | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) {
        throw 'Verknuepfung im bestehenden Sicherungsziel.'
    }
} else {
    New-Item -ItemType Directory -Path $target | Out-Null
    Set-Content -LiteralPath $ownerFile -Value $ownerText -Encoding UTF8
}
$log = Join-Path $target 'transfer.log'
$manifestFile = Join-Path $target 'manifest.json'
$failureFile = Join-Path $target 'incomplete.txt'
if (Test-Path -LiteralPath $manifestFile) {
    throw 'Generation bereits abgeschlossen. Neue Generation verwenden; bestehende Sicherung bleibt erhalten.'
}
Set-Content -LiteralPath $failureFile -Value 'INCOMPLETE: Uebertragung/Hashpruefung noch nicht abgeschlossen.' -Encoding UTF8
try {
    # Existing API uses SQLite backup(), including committed WAL content.
    # Its isolated local staging contains only this tool's generated snapshots.
    Assert-NoReparseAncestors $staging
    $stagingOwner = Join-Path $staging '.localdarts-snapshot-staging'
    $stagingText = "localdarts.sqlite-staging/1:$Generation"
    if (Test-Path -LiteralPath $staging) {
        if (-not (Test-Path -LiteralPath $stagingOwner -PathType Leaf) -or
            (Get-Content -LiteralPath $stagingOwner -Raw).Trim() -ne $stagingText) {
            throw 'Unbekanntes SQLite-Staging bleibt unveraendert.'
        }
        if (Get-ChildItem -LiteralPath $staging -Recurse -Force | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) {
            throw 'Verknuepfung im SQLite-Staging.'
        }
    } else {
        New-Item -ItemType Directory -Path $staging | Out-Null
        Set-Content -LiteralPath $stagingOwner -Value $stagingText -Encoding UTF8
    }
    $previousPythonPath = $env:PYTHONPATH
    try {
        $python = Join-Path $projectRoot 'app\.venv\Scripts\python.exe'
        if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw 'Python der App-venv fehlt.' }
        $env:PYTHONPATH = Join-Path $projectRoot 'app\src'
        $snapshotCode = @'
import sys
from datetime import datetime
from pathlib import Path
from localdarts.storage.backup import create_backup
root = Path(sys.argv[2])
print(create_backup(Path(sys.argv[1]), root, now=datetime.now().astimezone(), reason='network-copy').path)
'@
        try {
            $snapshot = & $python -c $snapshotCode $database $staging
        } catch {
            throw "Python der App-venv konnte nicht gestartet werden: $_"
        }
        if ($LASTEXITCODE -ne 0 -or -not $snapshot) { throw 'Konsistenter SQLite-Snapshot fehlgeschlagen.' }
        $sources['database_snapshot'] = [string]$snapshot
    } finally { $env:PYTHONPATH = $previousPythonPath }
    $manifest = [ordered]@{ format = 'localdarts.copy-backup/1'; generation = $Generation; files = @(); sources = $sources; complete = $false }
    foreach ($entry in $sources.GetEnumerator()) {
        $sourcePath = (Resolve-Path -LiteralPath $entry.Value).Path
        $targetPath = Join-Path $target $entry.Key
        $before = @(Get-ChildItem -LiteralPath $sourcePath -Recurse -File -Force | ForEach-Object {
            [pscustomobject]@{ FullName = $_.FullName; Length = $_.Length; LastWriteTimeUtc = $_.LastWriteTimeUtc }
        })
        if (Get-ChildItem -LiteralPath $sourcePath -Recurse -Force | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint }) {
            throw "Verknuepfung in Quelle: $sourcePath"
        }
        # /E copies, /Z resumes interrupted files; no move, mirror, purge or deletion.
        & robocopy.exe $sourcePath $targetPath /E /Z /COPY:DAT /DCOPY:T /R:2 /W:1 /XJ /NP "/UNILOG+:$copyLog" | Out-Host
        if ($LASTEXITCODE -ge 8) { throw "Robocopy fehlgeschlagen: $($entry.Key), Exit $LASTEXITCODE" }
        foreach ($original in $before) {
            $relative = $original.FullName.Substring($sourcePath.Length).TrimStart('\')
            $copyPath = Join-Path $targetPath $relative
            $sourceHash = (Get-FileHash -LiteralPath $original.FullName -Algorithm SHA256).Hash
            $copyHash = (Get-FileHash -LiteralPath $copyPath -Algorithm SHA256).Hash
            if ($sourceHash -ne $copyHash) {
                Add-Content -LiteralPath $log -Value "Hashfehler, erneute Dateikopie: $($entry.Key)\$relative" -Encoding UTF8
                Copy-Item -LiteralPath $original.FullName -Destination $copyPath -Force
                $copyHash = (Get-FileHash -LiteralPath $copyPath -Algorithm SHA256).Hash
            }
            $current = Get-Item -LiteralPath $original.FullName
            if ($current.Length -ne $original.Length -or $current.LastWriteTimeUtc -ne $original.LastWriteTimeUtc -or $sourceHash -ne $copyHash) {
                throw "Datei veraendert oder Hashfehler: $($entry.Key)\$relative"
            }
            $manifest.files += [ordered]@{ path = "$($entry.Key)/$($relative.Replace('\', '/'))"; size = $current.Length; sha256 = $copyHash }
        }
        Add-Content -LiteralPath $attemptLog -Value "VERIFIED: $($entry.Key), $($before.Count) Dateien, SHA256 identisch." -Encoding UTF8
        $after = @(Get-ChildItem -LiteralPath $sourcePath -Recurse -File -Force)
        $copied = @(Get-ChildItem -LiteralPath $targetPath -Recurse -File -Force)
        if ($after.Count -ne $before.Count -or $copied.Count -ne $before.Count) { throw "Dateibestand veraendert: $($entry.Key)" }
        foreach ($original in $before) {
            $current = Get-Item -LiteralPath $original.FullName
            if ($current.Length -ne $original.Length -or $current.LastWriteTimeUtc -ne $original.LastWriteTimeUtc) {
                throw "Quelle waehrend Sicherung veraendert: $($original.FullName)"
            }
        }
    }
    $manifest.complete = $true
    $manifest['verified_at'] = [DateTimeOffset]::Now.ToString('o')
    $manifestTemporary = Join-Path $target 'manifest.pending.json'
    $manifest | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $manifestTemporary -Encoding UTF8
    # Publish only a fully written manifest. The named files above are already verified.
    [IO.File]::Move($manifestTemporary, $manifestFile)
    Set-Content -LiteralPath $failureFile -Value 'COMPLETE: siehe manifest.json; alle aufgefuehrten Dateien SHA256-geprueft.' -Encoding UTF8
    Add-Content -LiteralPath $attemptLog -Value "COMPLETE: $manifestFile" -Encoding UTF8
    Write-Host "Vollstaendig kopiert und geprueft: $manifestFile"
} catch {
    $failure = $_.ToString()
    Add-Content -LiteralPath $attemptLog -Value "FAILED: $failure" -Encoding UTF8
    # A vanished network target must not hide the original transfer failure.
    try {
        Add-Content -LiteralPath $log -Value "FEHLER: $failure" -Encoding UTF8
        Set-Content -LiteralPath $failureFile -Value "INCOMPLETE: $failure" -Encoding UTF8
    } catch { }
    throw
}
