[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Ref,
    [string]$InstallRoot,
    [string]$RepoRoot
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'LocalDarts.Common.ps1')
. (Join-Path $PSScriptRoot 'LocalDarts.Release.ps1')

$InstallRoot = Get-LocalDartsInstallRoot $InstallRoot
$operation = Open-LocalDartsInstallLock $InstallRoot
try {
    if (Get-LocalDartsCurrentRelease $InstallRoot) {
        throw 'LocalDarts ist bereits installiert. Fuer Versionswechsel Update-LocalDarts.ps1 verwenden.'
    }
    $release = New-LocalDartsRelease $InstallRoot (Get-LocalDartsRepoRoot $RepoRoot) $Ref
    Set-LocalDartsCurrentRelease $InstallRoot $release
    Write-Host "Installiert: $release"
} finally {
    $operation.Dispose()
}
