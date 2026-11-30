[CmdletBinding(SupportsShouldProcess)]
param(
    [ValidateSet('Desktop', 'Autostart')]
    [string]$Ziel = 'Desktop',
    [switch]$Remove,
    [string]$ZielDir,
    [string]$InstallRoot = ''
)
$ErrorActionPreference = 'Stop'
if (-not $ZielDir) {
    $folder = if ($Ziel -eq 'Autostart') { 'Startup' } else { 'DesktopDirectory' }
    $ZielDir = [Environment]::GetFolderPath($folder)
}
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$shortcut = Join-Path $ZielDir 'LocalDarts.lnk'
if ($Remove) {
    if ((Test-Path -LiteralPath $shortcut -PathType Leaf) -and $PSCmdlet.ShouldProcess($shortcut, 'Verknuepfung entfernen')) {
        Remove-Item -LiteralPath $shortcut
        Write-Host "Entfernt: $shortcut"
    }
    return
}
. (Join-Path $PSScriptRoot 'LocalDarts.Common.ps1')
$current = Join-Path (Get-LocalDartsInstallRoot $InstallRoot) 'current'
if (Test-Path -LiteralPath $current -PathType Container) {
    $projectRoot = $current
}
$startScript = Join-Path $projectRoot 'tools\Start-Live501.ps1'
$powershellExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File `"$startScript`" -Live -OpenBrowser"
if ($projectRoot -eq $current) {
    $arguments += ' -InstallRoot "{0}"' -f (Split-Path -Parent $current)
}
if ($PSCmdlet.ShouldProcess($shortcut, 'Verknuepfung anlegen')) {
    if (-not (Test-Path -LiteralPath $ZielDir -PathType Container)) {
        New-Item -ItemType Directory -Path $ZielDir | Out-Null
    }
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
    $link.TargetPath = $powershellExe
    $link.Arguments = $arguments
    $link.WorkingDirectory = $projectRoot
    $link.WindowStyle = 7
    $link.Description = 'LocalDarts'
    $link.Save()
    Write-Host "Angelegt: $shortcut"
}
