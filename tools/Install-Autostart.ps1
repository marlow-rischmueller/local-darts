[CmdletBinding(SupportsShouldProcess)]
param(
    [switch]$Remove,
    [string]$StartupDir = [Environment]::GetFolderPath('Startup')
)
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$shortcut = Join-Path $StartupDir 'LocalDarts.lnk'
if ($Remove) {
    if ((Test-Path -LiteralPath $shortcut -PathType Leaf) -and $PSCmdlet.ShouldProcess($shortcut, 'Verknuepfung entfernen')) {
        Remove-Item -LiteralPath $shortcut
        Write-Host "Entfernt: $shortcut"
    }
    return
}
$startScript = Join-Path $projectRoot 'tools\Start-Live501.ps1'
$powershellExe = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Minimized -File `"$startScript`" -Live -OpenBrowser"
if ($PSCmdlet.ShouldProcess($shortcut, 'Verknuepfung anlegen')) {
    if (-not (Test-Path -LiteralPath $StartupDir -PathType Container)) {
        New-Item -ItemType Directory -Path $StartupDir | Out-Null
    }
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcut)
    $link.TargetPath = $powershellExe
    $link.Arguments = $arguments
    $link.WorkingDirectory = $projectRoot
    $link.WindowStyle = 7
    $link.Description = 'LocalDarts Autostart'
    $link.Save()
    Write-Host "Angelegt: $shortcut"
}
