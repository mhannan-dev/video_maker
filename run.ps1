<#
.SYNOPSIS
    One launcher for ai-video-maker.

.DESCRIPTION
    .\run.ps1                 Start the web studio (FastAPI + Next.js) at http://localhost:3000
    .\run.ps1 --prod          Same, with a production frontend build (no hot reload)

    Development mode hot-reloads both servers: Next.js Fast Refresh for web\, and
    uvicorn --reload for fast_api\app and fast_api\pipeline. Set WEB_RELOAD=0 to turn
    backend reload off (for example while a long render is running).
    .\run.ps1 cli <args>      Make a video from the terminal (passes <args> to fast_api\main.py)

.EXAMPLE
    .\run.ps1
.EXAMPLE
    .\run.ps1 cli "how volcanoes form" --duration 15
.EXAMPLE
    .\run.ps1 cli "black holes" --format vertical --no-bgm
.EXAMPLE
    .\run.ps1 cli --resume assets\temp\<run-folder>
#>
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'

function Add-FfmpegToPath([bool]$Required) {
    if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { return }
    $ffmpeg = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot '.tools/ffmpeg') -Filter ffmpeg.exe -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($ffmpeg) { $env:PATH = $ffmpeg.DirectoryName + ';' + $env:PATH }
    elseif ($Required) { throw 'FFmpeg not found. Install FFmpeg with ffprobe and libass and add its bin directory to PATH.' }
}

# ---------------------------------------------------------------- CLI mode
if ($args.Count -gt 0 -and $args[0] -eq 'cli') {
    $cliArgs = @($args | Select-Object -Skip 1)
    if (-not (Test-Path -LiteralPath $python)) {
        throw 'Create .venv and install: .\.venv\Scripts\python.exe -m pip install -r fast_api\requirements.txt'
    }
    $wantsHelp = ($cliArgs -contains '--help') -or ($cliArgs -contains '-h')
    if ($cliArgs.Count -eq 0) {
        Write-Host 'Usage: .\run.ps1 cli "<topic>" [--duration 15] [--format vertical] [--no-bgm] | --resume assets\temp\<run>' -ForegroundColor Cyan
        $topic = Read-Host 'Enter a video topic (blank to cancel)'
        if ([string]::IsNullOrWhiteSpace($topic)) { Write-Host 'Cancelled.'; exit 1 }
        $format = Read-Host 'Format: landscape or vertical [landscape]'
        $cliArgs = @($topic.Trim())
        if ($format.Trim() -eq 'vertical') { $cliArgs += @('--format', 'vertical') }
    }
    if (-not $wantsHelp -and -not (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.env'))) {
        throw 'Copy .env.example to .env and fill in DEEPSEEK_API_KEY and PEXELS_API_KEY or PIXABAY_API_KEY.'
    }
    Add-FfmpegToPath $true
    $bgm = Get-ChildItem -LiteralPath (Join-Path $PSScriptRoot 'assets\bgm') -File -ErrorAction SilentlyContinue |
        Where-Object { $_.Extension -in '.mp3', '.wav', '.m4a', '.aac', '.ogg', '.flac' }
    if (-not $wantsHelp -and -not $bgm -and -not ($cliArgs -contains '--bgm') -and -not ($cliArgs -contains '--no-bgm')) {
        Write-Host 'No music in assets\bgm - the video will have voiceover only.' -ForegroundColor Yellow
    }
    # Working directory stays at the repo root so assets\temp\<run> and assets\bgm\<track> resolve.
    & $python (Join-Path $PSScriptRoot 'fast_api\main.py') @cliArgs
    exit $LASTEXITCODE
}

# ---------------------------------------------------------------- Web studio mode
$production = ($args -contains '--prod') -or ($args -contains '-prod')
if (($args -contains '--help') -or ($args -contains '-h')) {
    Write-Host '.\run.ps1 [--prod]          Start the web studio'
    Write-Host '.\run.ps1 cli <args>        Make a video from the terminal (cli --help for options)'
    Write-Host 'Set VIDEO_UI_FAKE_PIPELINE=1 for an offline demo.'
    Write-Host 'Development mode hot-reloads backend and frontend; set WEB_RELOAD=0 to turn backend reload off.'
    return
}
if (-not (Test-Path -LiteralPath $python)) { throw 'Create .venv and install fast_api\requirements.txt and fast_api\requirements-web.txt first.' }
& $python -c 'import fastapi, uvicorn, httpx'
if ($LASTEXITCODE -ne 0) { throw 'Install web dependencies: .\.venv\Scripts\python.exe -m pip install -r fast_api\requirements-web.txt' }
$apiDirectory = Join-Path $PSScriptRoot 'fast_api'
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw 'Install Node.js 20 or newer and npm first.' }
if ([int]((& node --version).TrimStart('v').Split('.')[0]) -lt 20) { throw 'Node.js 20 or newer is required.' }
$fake = $env:VIDEO_UI_FAKE_PIPELINE -eq '1'
if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot '.env')) -and -not $fake) {
    throw 'Copy .env.example to .env and fill your provider keys, or set VIDEO_UI_FAKE_PIPELINE=1.'
}
Add-FfmpegToPath (-not $fake)
$webDirectory = Join-Path $PSScriptRoot 'web'
$npmPath = (Get-Command npm.cmd -ErrorAction Stop).Source
if (-not (Test-Path -LiteralPath (Join-Path $webDirectory 'node_modules'))) {
    Push-Location $webDirectory
    try { & $npmPath ci; if ($LASTEXITCODE -ne 0) { throw 'npm ci failed.' } } finally { Pop-Location }
}
$bindHost = if ($env:WEB_HOST) { $env:WEB_HOST } else { '127.0.0.1' }
$bindPort = if ($env:WEB_PORT) { [int]$env:WEB_PORT } else { 8000 }
$frontendPort = if ($env:WEB_UI_PORT) { [int]$env:WEB_UI_PORT } else { 3000 }
if ($bindHost -notmatch '^[a-zA-Z0-9.:_-]+$' -or $bindPort -lt 1 -or $bindPort -gt 65535) { throw 'Invalid WEB_HOST or WEB_PORT.' }
if ($frontendPort -lt 1 -or $frontendPort -gt 65535) { throw 'Invalid WEB_UI_PORT.' }
if ($production) {
    $env:APP_ENV = 'production'
    $env:AUTH_DEV_QUICKLOGIN_ENABLED = 'false'
    $env:NEXT_PUBLIC_DEV_QUICKLOGIN_ENABLED = 'false'
} elseif (-not $env:APP_ENV) {
    $env:APP_ENV = 'development'
}
$env:WEB_HOST = $bindHost
if (-not $production) {
    if (Test-Path Env:AUTH_DEV_QUICKLOGIN_ENABLED) {
        $quickLoginSetting = $env:AUTH_DEV_QUICKLOGIN_ENABLED
    } else {
        $quickLoginSetting = 'false'
        $envFile = Join-Path $PSScriptRoot '.env'
        if (Test-Path -LiteralPath $envFile) {
            $setting = Get-Content -LiteralPath $envFile |
                Where-Object { $_ -match '^\s*AUTH_DEV_QUICKLOGIN_ENABLED\s*=' } |
                Select-Object -Last 1
            if ($setting -match '^\s*AUTH_DEV_QUICKLOGIN_ENABLED\s*=\s*(.*?)\s*$') {
                $quickLoginSetting = $Matches[1].Trim().Trim('"').Trim("'")
            }
        }
    }
    $quickLoginSetting = $quickLoginSetting.Trim().Trim('"').Trim("'")
    $env:NEXT_PUBLIC_DEV_QUICKLOGIN_ENABLED = if ($quickLoginSetting -match '^(?i:true|1|yes|on)$') { 'true' } else { 'false' }
}
# Free the ports if an old studio from THIS repository still holds them; anything else
# is reported and left alone.
function Stop-ProcessTree([int]$ProcessId) {
    # taskkill writes to stderr when a child has already exited; in Windows PowerShell 5.1
    # that becomes a terminating error under ErrorActionPreference=Stop, even with 2>$null.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & taskkill.exe /PID $ProcessId /T /F 2>&1 | Out-Null } catch { }
    finally { $ErrorActionPreference = $previous; $global:LASTEXITCODE = 0 }
}
$repoPattern = [regex]::Escape($PSScriptRoot)
$webModulesPattern = [regex]::Escape((Join-Path $webDirectory 'node_modules'))
function Test-StudioProcess($process) {
    if (-not $process -or -not $process.CommandLine) { return $false }
    $line = $process.CommandLine
    $isBackend = ($line -match $repoPattern) -and ($line -match 'uvicorn') -and ($line -match 'app\.main:app')
    $isFrontend = ($line -match $webModulesPattern) -and ($line -match '\bnext\b')
    return $isBackend -or $isFrontend
}
function Test-StudioWrapper($process) {
    # Parents that only exist to run a studio server: the venv python shim, `next dev`,
    # and the hidden `npm run dev|start` shell that this launcher starts.
    if (-not $process -or -not $process.CommandLine) { return $false }
    $line = $process.CommandLine
    return (Test-StudioProcess $process) -or
        ($line -match "npm(\.cmd)?'?\s+run\s+(dev|start)\b" -and $line -match '--port\s+\d+') -or
        ($line -match 'multiprocessing' -and $line -match $repoPattern)
}
function Test-StudioOwner($process) {
    # With uvicorn --reload the listening socket can belong to a multiprocessing worker
    # whose command line doesn't name uvicorn, so also check its parents.
    $current = $process
    for ($depth = 0; $depth -lt 4 -and $current; $depth++) {
        if (Test-StudioProcess $current) { return $true }
        if ($current.CommandLine -notmatch 'multiprocessing|python') { return $false }
        $current = Get-CimInstance Win32_Process -Filter "ProcessId=$($current.ParentProcessId)" -ErrorAction SilentlyContinue
    }
    return $false
}
function Get-PortOwners {
    foreach ($port in @($bindPort, $frontendPort)) {
        Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1 | ForEach-Object {
            [pscustomobject]@{
                Port    = $port
                Pid     = $_.OwningProcess
                Process = Get-CimInstance Win32_Process -Filter "ProcessId=$($_.OwningProcess)" -ErrorAction SilentlyContinue
            }
        }
    }
}
$owners = @(Get-PortOwners)
$oldStudio = @($owners | Where-Object { Test-StudioOwner $_.Process })
if ($oldStudio.Count -gt 0) {
    Write-Host 'Stopping an old ai-video-maker studio that is still running:' -ForegroundColor Yellow
    foreach ($owner in $oldStudio) {
        # Stop from the top-most wrapper so `next dev` or the venv shim can't restart the server.
        $top = $owner.Process
        while ($true) {
            $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($top.ParentProcessId)" -ErrorAction SilentlyContinue
            if (-not (Test-StudioWrapper $parent)) { break }
            $top = $parent
        }
        Write-Host "  port $($owner.Port) -> stopping PID $($top.ProcessId) and its children"
        Stop-ProcessTree $top.ProcessId
    }
    $freeWait = [Diagnostics.Stopwatch]::StartNew()
    while ($freeWait.Elapsed.TotalSeconds -lt 15 -and @(Get-PortOwners | Where-Object { Test-StudioOwner $_.Process }).Count -gt 0) {
        Start-Sleep -Milliseconds 500
    }
    $owners = @(Get-PortOwners)
}
$busy = foreach ($owner in $owners) { "  port $($owner.Port) -> PID $($owner.Pid): $($owner.Process.CommandLine)" }
if ($busy) {
    Write-Host 'These ports are in use by another program (not this studio), so they were left alone:' -ForegroundColor Red
    $busy | ForEach-Object { Write-Host $_ }
    $pids = ($busy | ForEach-Object { if ($_ -match 'PID (\d+)') { $Matches[1] } }) -join ', '
    Write-Host "Stop them with:  Stop-Process -Id $pids -Force   (or set WEB_PORT / WEB_UI_PORT)" -ForegroundColor Yellow
    exit 1
}
if (-not $env:API_URL) {
    $proxyHost = if ($bindHost -in @('0.0.0.0', '::')) { '127.0.0.1' } else { $bindHost }
    $env:API_URL = "http://${proxyHost}:$bindPort"
}
& docker info *> $null
if ($LASTEXITCODE -ne 0) { throw 'Docker Desktop is not available. Start Docker Desktop, then rerun .\run.ps1.' }
& docker compose up -d db
if ($LASTEXITCODE -ne 0) { throw 'Could not start PostgreSQL. Check docker compose logs db.' }
$databaseContainer = (& docker compose ps -q db).Trim()
if (-not $databaseContainer) { throw 'PostgreSQL container was not created. Check docker compose ps.' }
$databaseWait = [Diagnostics.Stopwatch]::StartNew()
$databaseHealthy = $false
while ($databaseWait.Elapsed.TotalSeconds -lt 60) {
    $health = (& docker inspect --format '{{.State.Health.Status}}' $databaseContainer 2>$null).Trim()
    if ($LASTEXITCODE -ne 0) { throw 'Could not inspect PostgreSQL health. Check docker compose ps.' }
    if ($health -eq 'healthy') { $databaseHealthy = $true; break }
    $state = (& docker inspect --format '{{.State.Status}}' $databaseContainer 2>$null).Trim()
    if ($LASTEXITCODE -eq 0 -and $state -in @('exited', 'dead')) {
        throw 'PostgreSQL stopped before becoming healthy. Check docker compose logs db.'
    }
    Start-Sleep -Seconds 2
}
if (-not $databaseHealthy) { throw 'PostgreSQL did not become healthy within 60 seconds. Check docker compose logs db.' }
if ($production) {
    Push-Location $webDirectory
    try { & $npmPath run build; if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' } } finally { Pop-Location }
}
$logDirectory = Join-Path $PSScriptRoot '.tools'
$logPrefix = if ($frontendPort -eq 3000) { 'web' } else { "web-$frontendPort" }
New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
$backend = $null
$frontend = $null
try {
    $backendArgs = @('-m', 'uvicorn', 'app.main:app', '--host', $bindHost, '--port', "$bindPort")
    $reload = (-not $production) -and ($env:WEB_RELOAD -ne '0')
    if ($reload) {
        # Watch only backend source; tests, assets, output and web\ never trigger a restart.
        $backendArgs += @('--reload', '--reload-dir', 'app', '--reload-dir', 'pipeline')
    }
    $backend = Start-Process -FilePath $python -ArgumentList $backendArgs -WorkingDirectory $apiDirectory -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory "$logPrefix-backend.log") -RedirectStandardError (Join-Path $logDirectory "$logPrefix-backend.error.log")
    $frontScript = if ($production) { 'start' } else { 'dev' }
    $shellPath = (Get-Process -Id $PID).Path
    $escapedNpm = $npmPath.Replace("'", "''")
    $frontendCommand = "& '$escapedNpm' run $frontScript -- --hostname localhost --port $frontendPort"
    $frontend = Start-Process -FilePath $shellPath -ArgumentList @('-NoLogo', '-NoProfile', '-NonInteractive', '-Command', "`"$frontendCommand`"") -WorkingDirectory $webDirectory -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDirectory "$logPrefix-frontend.log") -RedirectStandardError (Join-Path $logDirectory "$logPrefix-frontend.error.log")
    @{backend = $backend.Id; frontend = $frontend.Id; launcher = $PID } | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $logDirectory "$logPrefix-processes.json")
    Write-Host "ai-video-maker studio: http://localhost:$frontendPort" -ForegroundColor Cyan
    Write-Host "Backend: $env:API_URL   Mode: $(if ($fake) {'offline demo'} else {'real pipeline'})"
    Write-Host "Hot reload: $(if ($production) {'off (production build)'} elseif ($reload) {'backend + frontend'} else {'frontend only (WEB_RELOAD=0)'})"
    Write-Host 'Press Ctrl+C to stop both servers. Logs are in .tools/web-*.log.'
    while ($true) {
        Start-Sleep -Seconds 1
        $backend.Refresh(); $frontend.Refresh()
        if ($backend.HasExited -or $frontend.HasExited) { throw 'A server stopped. Check .tools/web-backend.error.log and .tools/web-frontend.error.log.' }
    }
}
finally {
    foreach ($process in @($frontend, $backend)) {
        if ($null -ne $process) {
            $process.Refresh()
            if (-not $process.HasExited) { Stop-ProcessTree $process.Id }
        }
    }
}
