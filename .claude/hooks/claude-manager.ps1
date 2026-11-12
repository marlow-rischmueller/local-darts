# Optionaler Starter fuer interaktive Manager-Sessions (E-36).
# Startet claude im Projektordner mit fester Session-ID. Hat diese Session per /handoff
# eine Nachfolgerin gestartet, oeffnet der Starter sie nach /exit im selben Terminal
# (claude attach). Sonst endet er einfach. Er beendet nie Prozesse.
#
#   powershell -ExecutionPolicy Bypass -File .claude\hooks\claude-manager.ps1 [claude-Optionen]
#   z. B.: ... claude-manager.ps1 --model fable --effort medium

$ErrorActionPreference = 'Stop'
$proj = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $proj
$sid = [guid]::NewGuid().ToString()
Write-Host "claude-manager: Session $sid in $proj"
& claude --session-id $sid @args
$json = & python -I "$proj\.claude\hooks\session_handoff.py" --project-dir "$proj" next-attach --predecessor $sid 2>$null
if ($LASTEXITCODE -eq 0 -and $json) {
    $next = ($json -join "`n" | ConvertFrom-Json).attach
    if ($next) {
        Write-Host "claude-manager: /handoff erkannt, oeffne neue Session $next"
        & claude attach $next
        exit $LASTEXITCODE
    }
}
Write-Host "claude-manager: kein Handoff dieser Session; Ende."
