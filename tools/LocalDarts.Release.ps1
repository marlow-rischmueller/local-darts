# Gemeinsame Implementierung von Install und Update.

function Get-LocalDartsRepoRoot {
    param([string]$RepoRoot)
    if (-not $RepoRoot) {
        $here = (Get-Location).ProviderPath
        $RepoRoot = if (Test-Path -LiteralPath (Join-Path $here '.git')) { $here }
                    else { Join-Path $PSScriptRoot '..' }
    }
    (Resolve-Path -LiteralPath $RepoRoot).Path
}

function Open-LocalDartsInstallLock {
    param([string]$Root)
    New-Item -ItemType Directory -Force -Path $Root | Out-Null
    try {
        [IO.File]::Open((Join-Path $Root 'install.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    } catch {
        throw 'Installationssperre nicht verfuegbar. LocalDarts und andere Installationswerkzeuge beenden.'
    }
}

function Get-LocalDartsCurrentRelease {
    param([string]$Root)
    $current = Get-Item -LiteralPath (Join-Path $Root 'current') -Force -ErrorAction SilentlyContinue
    if (-not $current) { return }
    $target = [string]($current.Target | Select-Object -First 1)
    if ($current.LinkType -ne 'Junction' -or -not $target -or
        (Split-Path -Parent $target) -ne (Join-Path $Root 'releases') -or
        -not (Test-Path -LiteralPath $target -PathType Container) -or
        (Test-Path -LiteralPath (Join-Path $target '.incomplete'))) {
        throw 'current muss auf ein vollstaendiges, lokales Release zeigen.'
    }
    $target
}

function Set-LocalDartsCurrentRelease {
    param([string]$Root, [string]$Release)
    $current = Join-Path $Root 'current'
    $staged = Join-Path $Root ('junction-' + [guid]::NewGuid())
    try {
        New-Item -ItemType Junction -Path $staged -Target $Release | Out-Null
        if (Get-LocalDartsCurrentRelease $Root) {
            if (-not ('LocalDartsJunction' -as [type])) {
                Add-Type -Path (Join-Path $PSScriptRoot 'LocalDarts.Junction.cs')
            }
            [LocalDartsJunction]::Retarget($current, $staged)
        } else {
            [IO.Directory]::Move($staged, $current)
        }
    } finally {
        if (Test-Path -LiteralPath $staged -PathType Container) { [IO.Directory]::Delete($staged) }
    }
}

function Get-LocalDartsRequirementsHash {
    param([string]$Root)
    foreach ($component in 'app', 'vision') {
        $hash = (Get-FileHash -LiteralPath (Join-Path $Root "$component\requirements.txt") -Algorithm SHA256).Hash
        "$component $hash"
    }
}

function Invoke-LocalDartsReleasePython {
    param([string]$Root, [string]$Release, [string]$Component, [string[]]$Arguments)
    $previousPythonPath = $env:PYTHONPATH
    $previousOutputEncoding = [Console]::OutputEncoding
    Push-Location -LiteralPath $Release
    try {
        [Console]::OutputEncoding = [Text.Encoding]::UTF8
        $env:PYTHONPATH = (Join-Path $Release 'app\src') + [IO.Path]::PathSeparator +
            (Join-Path $Release 'vision\src')
        & (Join-Path $Root "venv\$Component\Scripts\python.exe") -B -X utf8 @Arguments
        if ($LASTEXITCODE -ne 0) { throw "LocalDarts Python ($Component) meldet Exitcode $LASTEXITCODE." }
    } finally {
        [Console]::OutputEncoding = $previousOutputEncoding
        $env:PYTHONPATH = $previousPythonPath
        Pop-Location
    }
}

function New-LocalDartsRelease {
    param([string]$Root, [string]$Repo, [string]$Ref)
    $previousLazyFetch = $env:GIT_NO_LAZY_FETCH
    $env:GIT_NO_LAZY_FETCH = '1'
    $archive = Join-Path $Root ("archive-$([guid]::NewGuid()).tar")
    try {
        $commit = & git -C $Repo rev-parse --verify --end-of-options "$Ref^{commit}"
        if ($LASTEXITCODE -ne 0) { throw "Unbekannter Git-Ref: $Ref" }
        $date = & git -C $Repo show -s --format=%cs $commit
        if ($LASTEXITCODE -ne 0) { throw "Commit-Datum nicht lesbar: $commit" }
        $releases = Join-Path $Root 'releases'
        $version = ($date -replace '-', '') + '-' + $commit.Substring(0, 12)
        $release = Join-Path $releases $version
        $incomplete = Join-Path $release '.incomplete'
        if (Test-Path -LiteralPath $incomplete) {
            throw "Release unvollstaendig. Ordner vor erneutem Versuch manuell entfernen: $release"
        }
        $exists = Test-Path -LiteralPath $release -PathType Container
        if (-not $exists) {
            New-Item -ItemType Directory -Force -Path $releases | Out-Null
            $retained = @(Get-ChildItem -LiteralPath $releases -Directory | Where-Object {
                -not (Test-Path -LiteralPath (Join-Path $_.FullName '.incomplete'))
            })
            if ($retained.Count -ge 3) {
                throw 'Bereits drei Releases vorhanden. Ein nicht mehr benoetigtes Release manuell entfernen.'
            }
            New-Item -ItemType Directory -Path $release | Out-Null
            New-Item -ItemType File -Path $incomplete | Out-Null
            & git -C $Repo archive --format=tar "--output=$archive" $commit
            if ($LASTEXITCODE -ne 0) { throw 'git archive fehlgeschlagen.' }
            & (Join-Path $env:SystemRoot 'System32\tar.exe') -xf $archive -C $release
            if ($LASTEXITCODE -ne 0) { throw 'Release-Archiv konnte nicht entpackt werden.' }
        }

        $requirements = @(Get-LocalDartsRequirementsHash $release)
        $hashFile = Join-Path $Root 'venv\requirements.sha256'
        if (Test-Path -LiteralPath $hashFile) {
            if (((Get-Content -LiteralPath $hashFile) -join ',') -cne ($requirements -join ',')) {
                throw 'requirements.txt geaendert. Gemeinsame venvs und requirements.sha256 muessen offline manuell aktualisiert werden.'
            }
        } else {
            if ($exists -or (Get-LocalDartsCurrentRelease $Root) -or
                ((Get-LocalDartsRequirementsHash $Repo) -join ',') -cne ($requirements -join ',')) {
                throw 'requirements.txt der Repo-venvs stimmt nicht mit dem Release ueberein.'
            }
            foreach ($component in 'app', 'vision') {
                $source = Join-Path $Repo "$component\.venv"
                if (-not (Test-Path -LiteralPath (Join-Path $source 'Scripts\python.exe') -PathType Leaf)) {
                    throw "Repo-venv fehlt: $source"
                }
                $destination = Join-Path $Root "venv\$component"
                New-Item -ItemType Directory -Force -Path $destination | Out-Null
                foreach ($entry in Get-ChildItem -LiteralPath $source -Force) {
                    Copy-Item -LiteralPath $entry.FullName -Destination $destination -Recurse -Force
                }
            }
        }
        Invoke-LocalDartsReleasePython $Root $release app @('-m', 'localdarts.server', '--help') | Out-Null
        Invoke-LocalDartsReleasePython $Root $release vision @('-c', 'import localdarts_vision') | Out-Null
        if (-not (Test-Path -LiteralPath $hashFile)) {
            [IO.File]::WriteAllLines($hashFile, [string[]]$requirements)
        }
        if (-not $exists) { Remove-Item -LiteralPath $incomplete }
        $release
    } finally {
        $env:GIT_NO_LAZY_FETCH = $previousLazyFetch
        if (Test-Path -LiteralPath $archive) { Remove-Item -LiteralPath $archive }
    }
}
