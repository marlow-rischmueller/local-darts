# Volle Testsuite speicherschonend: jede Testdatei in eigenem pytest-Prozess, seriell.
# Grund: Ein einzelner pytest-Prozess ueber die ganze Vision-Suite waechst ueber die Laufzeit und wird bei knappem
# Arbeitsspeicher abgebrochen (zuletzt 12.12.2026 bei 58 %). Je Datei gibt der Prozess seinen Speicher am Ende frei.
# Aufruf:  powershell -NoProfile -ExecutionPolicy Bypass -File tools\Test-Suite.ps1 [-Bereich vision|app|node|alle]
#          [-Ausgabe .local\verify-<name>] [-Marker "not browser"] [-MinFreiMB 6000]
#          [-Datei test_calib*.py]  (Auswahl, Standard alle test_*.py)
# Ergebnis: <Ausgabe>\summary.txt (je Datei eine Zeile + Summen aus JUnit), Logs und JUnit je Datei.
[CmdletBinding()]
param(
  [ValidateSet('vision', 'app', 'node', 'alle')][string]$Bereich = 'alle',
  [string]$Ausgabe,
  [string]$Marker,
  [int]$MinFreiMB = 6000,
  [int]$MaxWarteMin = 30,
  [string]$Datei = 'test_*.py'
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
if (-not $Ausgabe) { $Ausgabe = Join-Path $repo ".local\verify-suite-$stamp" }
New-Item -ItemType Directory -Force $Ausgabe | Out-Null
$Ausgabe = (Resolve-Path $Ausgabe).Path
$summary = Join-Path $Ausgabe 'summary.txt'

# Eigener TEMP fuer diesen Lauf; wird am Ende geloescht (kein --basetemp je Datei, sonst waechst der Temp-Ordner).
$tmp = Join-Path ([IO.Path]::GetTempPath()) "ld-suite-$stamp"
New-Item -ItemType Directory -Force $tmp | Out-Null
$env:TEMP = $tmp; $env:TMP = $tmp
$env:PYTHONIOENCODING = 'utf-8'
if (-not $env:LOCALDARTS_TEST_DATA) { $env:LOCALDARTS_TEST_DATA = Join-Path $repo '.local' }
if (-not $env:LOCALDARTS_LIVE501_DATA) { $env:LOCALDARTS_LIVE501_DATA = Join-Path $env:USERPROFILE 'LocalDartsData\live501' }

function Write-Summary([string]$text) { Add-Content -LiteralPath $summary -Value $text -Encoding UTF8; Write-Host $text }
function Get-FreiMB { [int]((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1024) }
function Wait-Speicher {
  $ende = (Get-Date).AddMinutes($MaxWarteMin)
  while ((Get-FreiMB) -lt $MinFreiMB -and (Get-Date) -lt $ende) { Start-Sleep -Seconds 20 }
  Get-FreiMB
}

$summe = @{}
function Invoke-PytestJeDatei([string]$name) {
  $dir = Join-Path $repo $name
  $py = Join-Path $dir '.venv\Scripts\python.exe'
  $dateien = Get-ChildItem (Join-Path $dir 'tests') -Recurse -File -Filter $Datei | Sort-Object FullName
  $s = @{ tests = 0; failures = 0; errors = 0; skipped = 0; dateien = 0; rot = @() }
  Push-Location $dir
  try {
    foreach ($f in $dateien) {
      $rel = $f.FullName.Substring($dir.Length + 1)
      $key = ($rel -replace '[\\/]', '_')
      $frei = Wait-Speicher
      $log = Join-Path $Ausgabe "$name-$key.txt"
      $junit = Join-Path $Ausgabe "junit-$name-$key.xml"
      $cmd = "`"$py`" -m pytest `"$rel`" -q --tb=short -p no:cacheprovider `"--junitxml=$junit`""
      if ($Marker) { $cmd += " -m `"$Marker`"" }
      $t0 = Get-Date
      # Ueber cmd umleiten: PowerShell 5.1 macht aus stderr nativer Programme sonst Fehlerobjekte.
      cmd /d /c "$cmd > `"$log`" 2>&1"
      $rc = $LASTEXITCODE
      $dauer = [int]((Get-Date) - $t0).TotalSeconds
      $letzte = (Get-Content -LiteralPath $log -Tail 1 -ErrorAction SilentlyContinue)
      Write-Summary ("{0}/{1} rc={2} {3}s frei={4}MB : {5}" -f $name, $rel, $rc, $dauer, $frei, $letzte)
      $s.dateien++
      if (Test-Path -LiteralPath $junit) {
        [xml]$x = Get-Content -LiteralPath $junit -Raw -Encoding UTF8
        foreach ($ts in $x.SelectNodes('//testsuite')) {
          foreach ($k in 'tests', 'failures', 'errors', 'skipped') { $s[$k] += [int]$ts.GetAttribute($k) }
        }
      }
      # rc 5 = keine Tests gesammelt (z. B. Hilfsdatei oder alle per Marker abgewaehlt) - kein Fehler.
      if ($rc -ne 0 -and $rc -ne 5) { $s.rot += $rel }
    }
  } finally { Pop-Location }
  $summe[$name] = $s
  Write-Summary ("== {0}: {1} Dateien, {2} Tests, {3} fehlgeschlagen, {4} Fehler, {5} uebersprungen; rote Dateien: {6}" -f `
      $name, $s.dateien, $s.tests, $s.failures, $s.errors, $s.skipped, ($(if ($s.rot) { $s.rot -join ', ' } else { 'keine' })))
}

Write-Summary ("start {0} HEAD {1} Bereich={2} Marker={3}" -f (Get-Date -Format s), (git -C $repo rev-parse --short HEAD), $Bereich, $Marker)
$gesamtRot = $false
try {
  if ($Bereich -in 'vision', 'alle') { Invoke-PytestJeDatei 'vision'; if ($summe.vision.rot) { $gesamtRot = $true } }
  if ($Bereich -in 'app', 'alle') {
    $env:PYTHONPATH = (Join-Path $repo 'app\src') + ';' + (Join-Path $repo 'vision\src')
    Invoke-PytestJeDatei 'app'; if ($summe.app.rot) { $gesamtRot = $true }
  }
  if ($Bereich -in 'node', 'alle') {
    Push-Location (Join-Path $repo 'app')
    try {
      $nodeLog = Join-Path $Ausgabe 'node.txt'
      $uiTests = (Get-ChildItem 'tests\ui' -Filter '*.test.mjs' | ForEach-Object { "`"tests\ui\$($_.Name)`"" }) -join ' '
      cmd /d /c "node --test $uiTests > `"$nodeLog`" 2>&1"
      $rc = $LASTEXITCODE
      $zeilen = (Select-String -LiteralPath $nodeLog -Pattern '^\S+ (pass|fail) \d+' | ForEach-Object { $_.Line }) -join ' '
      Write-Summary "== node rc=$rc : $zeilen"
      if ($rc -ne 0) { $gesamtRot = $true }
    } finally { Pop-Location }
  }
} finally {
  Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
  Write-Summary ("ende {0}; Temp geloescht={1}" -f (Get-Date -Format s), (-not (Test-Path -LiteralPath $tmp)))
}
if ($gesamtRot) { exit 1 } else { exit 0 }
