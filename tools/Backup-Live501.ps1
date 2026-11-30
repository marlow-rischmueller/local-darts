[CmdletBinding()]
param(
    [switch]$Transfer,
    [switch]$Verify,
    [string]$Destination = '',
    [string]$DataRoot = '',
    [string]$ExtractGeneration = '',
    [string]$ExtractTo = ''
)
$ErrorActionPreference = 'Stop'
if (-not $DataRoot) {
    $DataRoot = if ($env:LOCALDARTS_DATA_DIR) { $env:LOCALDARTS_DATA_DIR } else { Join-Path $env:USERPROFILE 'LocalDartsData' }
}
if ($Transfer -and $Verify) { throw '-Transfer und -Verify sind getrennte Laeufe.' }
if (($ExtractGeneration -or $ExtractTo) -and (-not $Verify -or -not $ExtractGeneration -or -not $ExtractTo)) {
    throw 'Extraktion erfordert -Verify, -ExtractGeneration und -ExtractTo.'
}
if (-not ($Transfer -or $Verify)) {
    Write-Host "PLAN: Datenstamm $DataRoot, Ziel $Destination"
    Write-Host 'Netzwerkzugriff vorab ankuendigen. Ziel beim manuellen Aufruf von -Transfer oder -Verify angeben.'
    exit 0
}
if (-not $Destination) { throw '-Destination ist fuer -Transfer oder -Verify erforderlich.' }

$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$python = Join-Path $projectRoot 'app\.venv\Scripts\python.exe'
$mode = if ($Transfer) { 'transfer' } else { 'verify' }
$arguments = @('-m', 'localdarts.storage.transfer', $mode, '--data-root', $DataRoot, '--destination', $Destination)
if ($ExtractGeneration) {
    $arguments += @('--extract-generation', $ExtractGeneration, '--extract-to', $ExtractTo)
}
$oldPythonPath = $env:PYTHONPATH
$oldEncoding = $env:PYTHONIOENCODING
try {
    $env:PYTHONPATH = Join-Path $projectRoot 'app\src'
    $env:PYTHONIOENCODING = 'utf-8'
    # Python reports verification failures on stderr with a nonzero exit code.
    $ErrorActionPreference = 'Continue'
    & $python @arguments
    $result = $LASTEXITCODE
} finally {
    $env:PYTHONPATH = $oldPythonPath
    $env:PYTHONIOENCODING = $oldEncoding
}
exit $result
