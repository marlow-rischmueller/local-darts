[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$DataRoot = (Join-Path $env:USERPROFILE 'LocalDartsData\live501'),
    [string]$OutDir = (Join-Path $env:USERPROFILE 'Desktop'),
    [string]$CalibrationDir = (Join-Path $env:USERPROFILE 'LocalDartsData\calibration\2026-11-06_abend'),
    [int]$Runs = 5
)
# Diagnose-Export (F3.7c, OPS-005): ZIP mit Logs, Lauf-Textdateien, Versionen, Kalibrier-Hashes.
# Liest Daten nur; keine Bilder, Datenbanken, Bestaetigungen oder Einstellungen. Windows PowerShell 5.1.
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
. (Join-Path $PSScriptRoot 'LocalDarts.Common.ps1')
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$maxBytes = 200MB
if ($env:LOCALDARTS_DIAG_MAX_BYTES) { $maxBytes = [int64]$env:LOCALDARTS_DIAG_MAX_BYTES }

$entries = New-DiagnoseEntries -ProjectRoot $projectRoot -DataRoot $DataRoot -CalibrationDir $CalibrationDir -Runs $Runs
$total = [int64]0
foreach ($e in $entries) { $total += $e.Bytes.Length }
if ($total -gt $maxBytes) {
    throw "Diagnose-Export zu gross ($total Bytes, Grenze $maxBytes Bytes). Abbruch, nichts geschrieben."
}

$manifest = [ordered]@{
    created = (Get-Date).ToString('o')
    entries = @($entries | ForEach-Object { [ordered]@{ path = $_.Name; size = $_.Bytes.Length; sha256 = Get-BytesSha256 $_.Bytes } })
}
$manifestBytes = ConvertTo-Utf8Bytes ($manifest | ConvertTo-Json -Depth 5)

$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$zipPath = Join-Path $OutDir "localdarts-diagnose-$stamp.zip"
if ($PSCmdlet.ShouldProcess($zipPath, "Diagnose-ZIP erzeugen ($($entries.Count + 1) Eintraege, $total Bytes)")) {
    if (-not (Test-Path -LiteralPath $OutDir -PathType Container)) {
        New-Item -ItemType Directory -Path $OutDir | Out-Null
    }
    $tmp = "$zipPath.tmp"
    $stream = [System.IO.File]::Open($tmp, [System.IO.FileMode]::Create)
    try {
        $zip = New-Object System.IO.Compression.ZipArchive($stream, [System.IO.Compression.ZipArchiveMode]::Create)
        try {
            foreach ($e in (@($entries) + @([pscustomobject]@{ Name = 'manifest.json'; Bytes = $manifestBytes }))) {
                $entry = $zip.CreateEntry($e.Name)
                $out = $entry.Open()
                try { $out.Write($e.Bytes, 0, $e.Bytes.Length) } finally { $out.Dispose() }
            }
        } finally { $zip.Dispose() }
    } finally { $stream.Dispose() }
    Move-Item -LiteralPath $tmp -Destination $zipPath
    Write-Host "Diagnose-Export: $zipPath"
}
