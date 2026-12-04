#Requires -Version 5.1
<#
.SYNOPSIS
    One-command launcher for Industrial Twin Engine (Local Streamlit Mode or Full 7-Layer Docker Mode).
.DESCRIPTION
    Strictly self-contained inside industrial_twin_engine/.
    Does not touch or interfere with any legacy SmartBin files or ports.
.EXAMPLE
    .\Start-IndustrialTwin.ps1
    Launches each Streamlit screen on its own local port (zero Docker needed):
      Overview   -> http://127.0.0.1:8501
      Onboarding -> http://127.0.0.1:8502
      Telemetry  -> http://127.0.0.1:8503
      Operations -> http://127.0.0.1:8504
.EXAMPLE
    .\Start-IndustrialTwin.ps1 -SinglePort
    Launches the legacy single-port unified router on http://127.0.0.1:8501.
.EXAMPLE
    .\Start-IndustrialTwin.ps1 -Docker
    Starts Mosquitto MQTT (:1885), TimescaleDB (:5433), Jena Fuseki/GraphDB (:3030),
    FastAPI (:8085), Live MQTT Listener, and all 4 Streamlit UI services (:8501-:8504) in Docker.
.EXAMPLE
    .\Start-IndustrialTwin.ps1 -Docker -WithDitto
    Starts the full 7-layer stack including Eclipse Ditto (:8095).
.EXAMPLE
    .\Start-IndustrialTwin.ps1 -Stop
    Stops all local Streamlit servers (if running) and/or Docker Compose stack.
#>
[CmdletBinding()]
param(
    [switch]$Docker,
    [switch]$WithDitto,
    [switch]$Stop,
    [ValidateRange(1024, 65532)][int]$Port = 8501,
    [switch]$Foreground,
    [switch]$SinglePort,
    [ValidateSet('All', 'Overview', 'Onboarding', 'Telemetry', 'Operations')][string]$App = 'All'
)

$ErrorActionPreference = 'Stop'
$engineRoot = $PSScriptRoot
$runtimeDir = Join-Path $engineRoot '.runtime'
$pidFile = Join-Path $runtimeDir 'streamlit.pid'
$composeFile = Join-Path $engineRoot 'docker\docker-compose.yml'

New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null

function Stop-LocalStreamlit {
    $pidFiles = @()
    if (Test-Path -LiteralPath $pidFile) {
        $pidFiles += Get-Item -LiteralPath $pidFile
    }
    $pidFiles += Get-ChildItem -Path $runtimeDir -Filter 'streamlit-*.pid' -ErrorAction SilentlyContinue

    foreach ($file in $pidFiles) {
        $savedPid = (Get-Content -LiteralPath $file.FullName -ErrorAction SilentlyContinue | Select-Object -First 1)
        if ($savedPid -and ($savedPid -as [int])) {
            $proc = Get-Process -Id ([int]$savedPid) -ErrorAction SilentlyContinue
            if ($proc) {
                Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
                Write-Host "Stopped local Streamlit process ($($file.BaseName), PID $savedPid)." -ForegroundColor Yellow
            }
        }
        Remove-Item -LiteralPath $file.FullName -Force -ErrorAction SilentlyContinue
    }
}

if ($Stop) {
    Stop-LocalStreamlit
    if (Get-Command docker -ErrorAction SilentlyContinue) {
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = 'Continue'
        try {
            & docker info --format '{{.ServerVersion}}' 2>$null | Out-Null
            if ($LASTEXITCODE -eq 0) {
                & docker compose -f $composeFile --profile ditto down 2>$null
                if ($LASTEXITCODE -eq 0) {
                    Write-Host 'Stopped Industrial Twin Engine Docker containers.' -ForegroundColor Yellow
                }
            }
        } finally {
            $ErrorActionPreference = $prevEap
        }
    }
    return
}

if ($Docker) {
    & docker info --format '{{.ServerVersion}}' | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw 'Start Docker Desktop and wait until its engine is ready, then re-run this script.'
    }

    $composeArgs = @('compose', '-f', $composeFile)
    if ($WithDitto) {
        $composeArgs += @('--profile', 'ditto')
    }
    $composeArgs += @('up', '-d', '--build')

    Write-Host 'Starting Industrial Twin Engine Docker stack...' -ForegroundColor Cyan
    & docker @composeArgs
    if ($LASTEXITCODE -ne 0) {
        throw 'Docker Compose failed to start Industrial Twin Engine.'
    }

    # Wait for Streamlit UI & API readiness
    $deadline = (Get-Date).AddMinutes(3)
    $apiReady = $false
    do {
        try {
            $resp = Invoke-RestMethod 'http://127.0.0.1:8085/api/health' -TimeoutSec 3
            if ($resp.status -eq 'ok') { $apiReady = $true }
        } catch {}
        if (-not $apiReady) { Start-Sleep -Seconds 2 }
    } while (-not $apiReady -and (Get-Date) -lt $deadline)

    if ($WithDitto) {
        Write-Host 'Waiting for Eclipse Ditto gateway on http://127.0.0.1:8095/health ...' -ForegroundColor Cyan
        $dittoReady = $false
        $dittoDeadline = (Get-Date).AddMinutes(3)
        do {
            try {
                $dHealth = Invoke-RestMethod 'http://127.0.0.1:8095/health' -TimeoutSec 4
                if ($dHealth.status -eq 'UP') { $dittoReady = $true }
            } catch {}
            if (-not $dittoReady) { Start-Sleep -Seconds 3 }
        } while (-not $dittoReady -and (Get-Date) -lt $dittoDeadline)
        if (-not $dittoReady) {
            Write-Warning 'Eclipse Ditto is still warming up on :8095. Check `docker compose -f docker/docker-compose.yml ps`.'
        }
    }

    Write-Host ''
    Write-Host '=== Industrial Twin Engine (Docker Stack Running) ===' -ForegroundColor Green
    Write-Host 'Overview                 : http://127.0.0.1:8501/'
    Write-Host '1. Onboarding            : http://127.0.0.1:8502/'
    Write-Host '2. Telemetry             : http://127.0.0.1:8503/'
    Write-Host '3. Operations            : http://127.0.0.1:8504/'
    Write-Host 'FastAPI REST API         : http://127.0.0.1:8085/docs'
    Write-Host 'Mosquitto MQTT Broker    : mqtt://127.0.0.1:1885'
    Write-Host 'TimescaleDB (PostgreSQL) : 127.0.0.1:5433 (db=industrial_twins)'
    Write-Host 'GraphDB (Jena Fuseki)    : http://127.0.0.1:3030/'
    if ($WithDitto) {
        Write-Host 'Eclipse Ditto Gateway    : http://127.0.0.1:8095/'
    }
    Write-Host 'Stop everything anytime  : .\Start-IndustrialTwin.ps1 -Stop'
    return
}

# ---------------------------------------------------------------------------
# Local Mode (Zero Docker Required — Isolated Python .venv + Streamlit)
# ---------------------------------------------------------------------------
$venvPython = Join-Path $engineRoot '.venv\Scripts\python.exe'
$venvStreamlit = Join-Path $engineRoot '.venv\Scripts\streamlit.exe'

if (-not (Test-Path -LiteralPath $venvPython)) {
    Write-Host 'Creating isolated virtual environment (.venv)...' -ForegroundColor Cyan
    & python -m venv (Join-Path $engineRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Failed to create Python virtual environment.' }
}

if (-not (Test-Path -LiteralPath $venvStreamlit)) {
    Write-Host 'Installing Industrial Twin Engine dependencies into .venv...' -ForegroundColor Cyan
    & $venvPython -m pip install --upgrade pip setuptools wheel
    & $venvPython -m pip install -e "$engineRoot[dev]" --no-build-isolation
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed.' }
}

$appScript = Join-Path $engineRoot 'streamlit_app\app.py'

$overviewPort = $Port
$onboardingPort = $Port + 1
$telemetryPort = $Port + 2
$operationsPort = $Port + 3

$env:ITE_UI_HOST = '127.0.0.1'
$env:ITE_OVERVIEW_PORT = "$overviewPort"
$env:ITE_ONBOARDING_PORT = "$onboardingPort"
$env:ITE_TELEMETRY_PORT = "$telemetryPort"
$env:ITE_OPERATIONS_PORT = "$operationsPort"

$services = @(
    @{ Key = 'overview';   Name = 'Overview';   Script = (Join-Path $engineRoot 'streamlit_app\views\overview.py');                        Port = $overviewPort }
    @{ Key = 'onboarding'; Name = 'Onboarding'; Script = (Join-Path $engineRoot 'streamlit_app\pages\1_Onboarding_Studio.py');             Port = $onboardingPort }
    @{ Key = 'telemetry';  Name = 'Telemetry';  Script = (Join-Path $engineRoot 'streamlit_app\pages\2_Telemetry_Simulator.py');           Port = $telemetryPort }
    @{ Key = 'operations'; Name = 'Operations'; Script = (Join-Path $engineRoot 'streamlit_app\pages\3_Live_Operations_Dashboard.py');     Port = $operationsPort }
)

if ($SinglePort) {
    if ($Foreground) {
        Write-Host "Starting unified Streamlit router in foreground on http://127.0.0.1:$Port/ ..." -ForegroundColor Cyan
        & $venvStreamlit run $appScript --server.address=127.0.0.1 --server.port=$Port
        return
    }

    $existing = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
    if ($existing) {
        Write-Host "Streamlit is already listening on http://127.0.0.1:$Port/" -ForegroundColor Green
        return
    }

    $outLog = Join-Path $runtimeDir 'streamlit.out.log'
    $errLog = Join-Path $runtimeDir 'streamlit.err.log'
    $streamlitArgs = "run `"$appScript`" --server.address=127.0.0.1 --server.port=$Port --server.headless=true"
    $proc = Start-Process -FilePath $venvStreamlit `
        -ArgumentList $streamlitArgs `
        -WorkingDirectory $engineRoot `
        -WindowStyle Hidden `
        -PassThru `
        -RedirectStandardOutput $outLog `
        -RedirectStandardError $errLog

    Set-Content -LiteralPath $pidFile -Value $proc.Id

    $ready = $false
    for ($i = 0; $i -lt 40; $i++) {
        try {
            $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$Port/_stcore/health" -TimeoutSec 2 -UseBasicParsing
            if ($resp.StatusCode -eq 200) { $ready = $true; break }
        } catch {}
        Start-Sleep -Milliseconds 500
    }

    if (-not $ready) {
        throw "Streamlit did not become ready on port $Port. Check $errLog."
    }

    Write-Host ''
    Write-Host '=== Industrial Twin Engine (Single-Port Mode Running) ===' -ForegroundColor Green
    Write-Host "Overview                 : http://127.0.0.1:$Port/"
    Write-Host "1. Onboarding            : http://127.0.0.1:$Port/onboarding"
    Write-Host "2. Telemetry             : http://127.0.0.1:$Port/telemetry"
    Write-Host "3. Operations            : http://127.0.0.1:$Port/operations"
    Write-Host 'Stop server anytime      : .\Start-IndustrialTwin.ps1 -Stop'
    return
}

$selectedServices = if ($App -eq 'All') {
    $services
} else {
    @($services | Where-Object { $_.Name -eq $App })
}

if ($Foreground) {
    $fg = $selectedServices[0]
    Write-Host "Starting $($fg.Name) in foreground on http://127.0.0.1:$($fg.Port)/ ..." -ForegroundColor Cyan
    & $venvStreamlit run $fg.Script --server.address=127.0.0.1 --server.port=$($fg.Port) --client.showSidebarNavigation=false
    return
}

$launched = @()
foreach ($svc in $selectedServices) {
    $existing = Get-NetTCPConnection -State Listen -LocalPort $svc.Port -ErrorAction SilentlyContinue
    if ($existing) {
        Write-Host "$($svc.Name) is already listening on http://127.0.0.1:$($svc.Port)/" -ForegroundColor DarkGreen
        continue
    }

    $svcPidFile = Join-Path $runtimeDir "streamlit-$($svc.Key).pid"
    $outLog = Join-Path $runtimeDir "streamlit-$($svc.Key).out.log"
    $errLog = Join-Path $runtimeDir "streamlit-$($svc.Key).err.log"
    $streamlitArgs = "run `"$($svc.Script)`" --server.address=127.0.0.1 --server.port=$($svc.Port) --server.headless=true --client.showSidebarNavigation=false"

    $proc = Start-Process -FilePath $venvStreamlit `
        -ArgumentList $streamlitArgs `
        -WorkingDirectory $engineRoot `
        -WindowStyle Hidden `
        -PassThru `
        -RedirectStandardOutput $outLog `
        -RedirectStandardError $errLog

    Set-Content -LiteralPath $svcPidFile -Value $proc.Id
    $launched += @{ Service = $svc; ErrLog = $errLog; Ready = $false }
}

if ($launched.Count -gt 0) {
    for ($i = 0; $i -lt 50; $i++) {
        $allReady = $true
        foreach ($item in $launched) {
            if ($item.Ready) { continue }
            try {
                $resp = Invoke-WebRequest -Uri "http://127.0.0.1:$($item.Service.Port)/_stcore/health" -TimeoutSec 2 -UseBasicParsing
                if ($resp.StatusCode -eq 200) {
                    $item.Ready = $true
                } else {
                    $allReady = $false
                }
            } catch {
                $allReady = $false
            }
        }
        if ($allReady) { break }
        Start-Sleep -Milliseconds 500
    }

    $failed = @($launched | Where-Object { -not $_.Ready })
    if ($failed.Count -gt 0) {
        $details = ($failed | ForEach-Object { "$($_.Service.Name) (:$($_.Service.Port)) -> $($_.ErrLog)" }) -join '; '
        throw "Streamlit service(s) did not become ready: $details"
    }
}

Write-Host ''
Write-Host '=== Industrial Twin Engine (Local Multi-Port Mode Running) ===' -ForegroundColor Green
foreach ($svc in $selectedServices) {
    Write-Host ("{0,-24} : http://127.0.0.1:{1}/" -f $svc.Name, $svc.Port)
}
Write-Host 'Tip: Open Telemetry and Operations side-by-side on their own ports!'
Write-Host 'Stop all servers anytime : .\Start-IndustrialTwin.ps1 -Stop'
