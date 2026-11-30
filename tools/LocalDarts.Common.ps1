# Gemeinsame Funktionen fuer die LocalDarts-Werkzeuge (Dot-Sourcing: . .\LocalDarts.Common.ps1).
# Startet selbst nichts.

function Get-LocalDartsDataRoot {
    if ($env:LOCALDARTS_DATA_DIR) { return $env:LOCALDARTS_DATA_DIR }
    Join-Path $env:USERPROFILE 'LocalDartsData'
}

function Get-LocalDartsInstallRoot {
    param([string]$InstallRoot)
    if (-not $InstallRoot) { $InstallRoot = $env:LOCALDARTS_INSTALL_ROOT }
    if (-not $InstallRoot) { $InstallRoot = Join-Path $env:LOCALAPPDATA 'LocalDarts' }
    $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($InstallRoot)
}

function Get-LiveCalibrationDirectory {
    param([string]$Pointer, [string]$Fallback)
    # Pfad für die lokale Sicherung. Die verbindliche Prüfung vor Kamerazugriff macht der Worker.
    try {
        $selection = Get-Content -LiteralPath $Pointer -Raw -Encoding UTF8 | ConvertFrom-Json
        $name = $selection.dir
        if ($name -is [string] -and $name -match '^[^<>:"/\\|?*\x00-\x1f]+$' -and $name -notmatch '[. ]$') {
            return Join-Path (Split-Path -Parent $Pointer) $name
        }
    } catch {
        # Der Worker erhält den Zeiger auch bei einem Lesefehler und meldet die Sperre.
    }
    return $Fallback
}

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
    # Beim Start per Verknuepfung nutzt -OpenBrowser einen bereits laufenden Server.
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

function Get-LocalDartsLiveProcesses {
    # Module erkennen, unabhaengig von Port, Datenstamm und Worktree.
    Get-CimInstance -ClassName Win32_Process -Filter "Name LIKE 'python%.exe' OR Name = 'py.exe'" |
        Where-Object {
            $command = $_.CommandLine
            $command -match '(?:^|\s)"?-m"?\s+"?localdarts_vision\.live"?(?=\s|$)' -or
            ($command -match '(?:^|\s)"?-m"?\s+"?localdarts\.server"?(?=\s|$)' -and
                $command -match '(?:^|\s)"?--live"?(?=\s|$)')
        }
}

function Remove-OldServerLogs {
    param([string]$LogDir, [int]$Keep = 10)
    if (-not (Test-Path -LiteralPath $LogDir -PathType Container)) { return }
    $old = @(Get-ChildItem -LiteralPath $LogDir -File -Filter 'server-*.log' |
        Sort-Object Name -Descending | Select-Object -Skip $Keep)
    foreach ($file in $old) { Remove-Item -LiteralPath $file.FullName }
}

function Write-LocalDartsConsoleLine {
    param([string]$Message)
    $previousEncoding = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = [Text.Encoding]::UTF8
        [Console]::WriteLine($Message)
    } finally { [Console]::OutputEncoding = $previousEncoding }
}

function Complete-LocalDartsServer {
    param(
        [int]$ExitCode,
        [string]$LogFile,
        [scriptblock]$WaitForKey = {
            if (-not [Console]::IsInputRedirected) { [void][Console]::ReadKey($true) }
        }
    )
    if ($ExitCode -in @(0, 130)) { return }
    try {
        $directory = Split-Path -Parent $LogFile
        if ($directory) { New-Item -ItemType Directory -Force -Path $directory | Out-Null }
        $line = '{0:yyyy-MM-dd HH:mm:ss} Start-Live501 Exitcode {1}' -f (Get-Date), $ExitCode
        [IO.File]::AppendAllText($LogFile, $line + [Environment]::NewLine)
    } catch { [Console]::Error.WriteLine($_.Exception.Message) }
    Write-LocalDartsConsoleLine ('Fehler ' + [char]0x2013 + ' Taste dr' + [char]0x00FC + "cken (Exitcode $ExitCode)")
    & $WaitForKey
}

function Invoke-LocalDartsPythonConsole {
    param([string]$Python, [string[]]$PythonArguments)
    # Das venv-Startprogramm ist ein eigener Prozess und wartet bei CTRL_BREAK nicht
    # zuverlässig auf den Interpreter. Die venv-Konfiguration bleibt für Python aktiv.
    $config = Join-Path (Split-Path -Parent (Split-Path -Parent $Python)) 'pyvenv.cfg'
    $homeEntry = Select-String -LiteralPath $config -Pattern '^home\s*=\s*(.+)$' | Select-Object -First 1
    if (-not $homeEntry) { throw "Python-Pfad fehlt in $config." }
    $basePython = Join-Path $homeEntry.Matches[0].Groups[1].Value.Trim() 'python.exe'
    if (-not ('LocalDartsConsoleProcess' -as [type])) {
        Add-Type -Path (Join-Path $PSScriptRoot 'LocalDarts.ConsoleProcess.cs')
    }
    $bootstrap = Join-Path $PSScriptRoot 'console_python.py'
    $launcher = [LocalDartsConsoleProcess]::new()
    try {
        $launcher.Run($basePython, $Python, (@('-B', '-X', 'utf8', '-u', $bootstrap) + $PythonArguments))
    } finally {
        $launcher.Dispose()
    }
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

# --- Diagnose-Export (F3.7c) -------------------------------------------------

function ConvertTo-Utf8Bytes {
    param([string]$Text)
    (New-Object System.Text.UTF8Encoding($false)).GetBytes($Text)
}

function Get-BytesSha256 {
    param([byte[]]$Bytes)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { ([BitConverter]::ToString($sha.ComputeHash($Bytes)) -replace '-', '').ToLowerInvariant() }
    finally { $sha.Dispose() }
}

function Get-GitInfo {
    param([string]$Repo)
    # Nur fuer Tests: LOCALDARTS_TEST_GIT=missing simuliert fehlendes git.
    if ($env:LOCALDARTS_TEST_GIT -eq 'missing') { return 'git: nicht verfuegbar' }
    try {
        $lines = foreach ($gitArgs in @('rev-parse HEAD', 'rev-parse --abbrev-ref HEAD')) {
            $psi = New-Object System.Diagnostics.ProcessStartInfo
            $psi.FileName = 'git'
            $psi.Arguments = "-C `"$Repo`" $gitArgs"
            $psi.UseShellExecute = $false
            $psi.RedirectStandardOutput = $true
            $psi.RedirectStandardError = $true
            $psi.CreateNoWindow = $true
            $proc = [System.Diagnostics.Process]::Start($psi)
            if (-not $proc.WaitForExit(5000)) { try { $proc.Kill() } catch {}; throw 'Zeitgrenze' }
            if ($proc.ExitCode -ne 0) { throw 'git Fehler' }
            $proc.StandardOutput.ReadToEnd().Trim()
        }
        return "git commit: $($lines[0])`r`ngit branch: $($lines[1])"
    } catch {
        return 'git: nicht verfuegbar'
    }
}

function Get-PythonVersionText {
    param([string]$Label, [string]$PythonExe)
    if (-not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) { return "Python ($Label): nicht vorhanden" }
    try {
        $psi = New-Object System.Diagnostics.ProcessStartInfo
        $psi.FileName = $PythonExe
        $psi.Arguments = '--version'
        $psi.UseShellExecute = $false
        $psi.RedirectStandardOutput = $true
        $psi.RedirectStandardError = $true
        $psi.CreateNoWindow = $true
        $proc = [System.Diagnostics.Process]::Start($psi)
        if (-not $proc.WaitForExit(10000)) { try { $proc.Kill() } catch {}; return "Python ($Label): Zeitgrenze" }
        return "Python ($Label): " + (($proc.StandardOutput.ReadToEnd() + $proc.StandardError.ReadToEnd()).Trim())
    } catch {
        return "Python ($Label): nicht ermittelbar"
    }
}

function New-DiagnoseEntries {
    # Liefert die Liste @{Name; Bytes}. Liest nur; fehlende Ordner werden gemeldet, nicht als Fehler behandelt.
    param([string]$ProjectRoot, [string]$DataRoot, [string]$CalibrationDir, [int]$Runs)
    $list = New-Object System.Collections.ArrayList
    $add = { param($n, $b) [void]$list.Add([pscustomobject]@{ Name = $n; Bytes = $b }) }

    # logs: hoechstens die 10 neuesten server-*.log
    $logDir = Join-Path $DataRoot 'logs'
    if (Test-Path -LiteralPath $logDir -PathType Container) {
        $logs = @(Get-ChildItem -LiteralPath $logDir -File -Filter 'server-*.log' | Sort-Object Name -Descending | Select-Object -First 10)
        foreach ($f in ($logs | Sort-Object Name)) { & $add "logs/$($f.Name)" ([System.IO.File]::ReadAllBytes($f.FullName)) }
    } else { Write-Host "Hinweis: Logordner nicht vorhanden: $logDir" }

    # runs: nur Textdateien, keine Bilder
    $capDir = Join-Path $DataRoot 'captures'
    if (Test-Path -LiteralPath $capDir -PathType Container) {
        $runDirs = @(Get-ChildItem -LiteralPath $capDir -Directory | Sort-Object Name -Descending | Select-Object -First $Runs)
        foreach ($run in ($runDirs | Sort-Object Name)) {
            $files = @()
            foreach ($n in 'run.json', 'events.jsonl') {
                $p = Join-Path $run.FullName $n
                if (Test-Path -LiteralPath $p -PathType Leaf) { $files += Get-Item -LiteralPath $p }
            }
            $files += @(Get-ChildItem -LiteralPath $run.FullName -Recurse -File -Filter 'capture.json' | Sort-Object FullName)
            foreach ($f in $files) {
                $rel = $f.FullName.Substring($run.FullName.Length).TrimStart([char[]]'\/').Replace('\', '/')
                & $add "runs/$($run.Name)/$rel" ([System.IO.File]::ReadAllBytes($f.FullName))
            }
        }
    } else { Write-Host "Hinweis: Aufnahmeordner nicht vorhanden: $capDir" }

    # versions.txt
    $os = [Environment]::OSVersion.VersionString
    $versions = @(
        (Get-GitInfo -Repo $ProjectRoot),
        (Get-PythonVersionText 'app' (Join-Path $ProjectRoot 'app\.venv\Scripts\python.exe')),
        (Get-PythonVersionText 'vision' (Join-Path $ProjectRoot 'vision\.venv\Scripts\python.exe')),
        "Windows: $os"
    ) -join "`r`n"
    & $add 'versions.txt' (ConvertTo-Utf8Bytes ($versions + "`r`n"))

    # calibration.txt: nur Name und SHA256-Liste
    $calName = Split-Path -Leaf $CalibrationDir.TrimEnd('\', '/')
    $calText = "Kalibrierung: $calName`r`n"
    $shaFile = $CalibrationDir.TrimEnd('\', '/') + '.sha256'
    if (Test-Path -LiteralPath $shaFile -PathType Leaf) {
        $calText += "SHA256-Liste:`r`n" + [System.IO.File]::ReadAllText($shaFile)
    } else {
        Write-Host "Hinweis: SHA256-Liste nicht vorhanden: $shaFile"
        $calText += "SHA256-Liste: nicht vorhanden`r`n"
    }
    & $add 'calibration.txt' (ConvertTo-Utf8Bytes $calText)
    return , @($list)
}
