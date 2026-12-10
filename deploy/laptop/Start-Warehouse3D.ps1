#Requires -Version 5.1
param(
    [switch]$Restart,
    [switch]$Stop,
    [switch]$Developer,
    [string]$MqttHost,
    [ValidateRange(0,65535)][int]$MqttPort,
    [ValidateRange(0,65535)][int]$UdpPort,
    [string]$UdpBind = '127.0.0.1',
    [string]$UdpGateway,
    [switch]$UdpOnly
)
$ErrorActionPreference = 'Stop'
if ($UdpOnly -and (!$UdpPort -or $MqttHost -or $MqttPort)) {
    throw 'UDP-only mode requires -UdpPort and uses no MQTT settings.'
}
if (!$UdpPort -and ($UdpGateway -or $UdpBind -ne '127.0.0.1')) {
    throw 'Provide -UdpPort to configure the UDP listener.'
}
if ($Developer -and ($UdpOnly -or $MqttHost -or $MqttPort)) {
    throw 'The developer publisher requires the local demo broker.'
}
if ($Developer -and (!$env:SMARTBIN_DEVELOPER_PASSWORD -or $env:SMARTBIN_DEVELOPER_PASSWORD.Length -lt 12)) {
    throw 'Set SMARTBIN_DEVELOPER_PASSWORD to at least 12 characters before starting the developer site.'
}
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$runtime = Join-Path $root '.runtime/warehouse-150'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$statePath = Join-Path $runtime 'processes.json'
$state = if (Test-Path $statePath) { Get-Content $statePath -Raw | ConvertFrom-Json } else { [pscustomobject]@{backend=0;dashboard=0;simulator=0} }
$python=Join-Path $root 'backend/.venv/Scripts/python.exe'
$node=(Get-Command node).Source
function Stop-WarehouseProcesses {
    $entries=@(
        @{Name='backend';Exe=$python;Path=(Join-Path $root 'deploy/laptop/warehouse-backend.py')},
        @{Name='dashboard';Exe=$node;Path=(Join-Path $root 'dashboard/server.mjs')},
        @{Name='simulator';Exe=$node;Path=(Join-Path $root 'simulator/server.mjs')}
    )
    $verified=@()
    foreach($entry in $entries) {
        $recorded=$state.($entry.Name)
        if (-not $recorded) { continue }
        $process=Get-CimInstance Win32_Process -Filter "ProcessId=$recorded"
        if (-not $process) { continue }
        if ($process.ExecutablePath -ne $entry.Exe -or -not $process.CommandLine.Contains($entry.Path)) {
            throw "Recorded $($entry.Name) process belongs to another program."
        }
        $children=@(Get-CimInstance Win32_Process -Filter "ParentProcessId=$recorded" | Where-Object {
            $_.Name -eq 'python.exe' -and $_.CommandLine.Contains($entry.Path)
        })
        $verified+=@($children.ProcessId | Where-Object {$_})+@($recorded)
    }
    foreach($processId in $verified) { Stop-Process -Id $processId -ErrorAction SilentlyContinue }
    $state=[pscustomobject]@{backend=0;dashboard=0;simulator=0}
    $state | ConvertTo-Json | Set-Content -LiteralPath $statePath
    return $state
}
if ($Stop) {
    $state = Stop-WarehouseProcesses
    return
}
if (-not (Test-Path $python)) {
    uv venv (Join-Path $root 'backend/.venv') --python 3.12
    if ($LASTEXITCODE -ne 0) { throw 'Python environment setup failed.' }
    uv pip install --python $python -r (Join-Path $root 'backend/requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Python dependency setup failed.' }
}
if ($Developer -and -not (Test-Path (Join-Path $root 'simulator/node_modules/mqtt'))) {
    npm.cmd ci --prefix (Join-Path $root 'simulator')
    if ($LASTEXITCODE -ne 0) { throw 'Simulator dependency setup failed.' }
}
$useLocalBroker = !$UdpOnly -and !$MqttHost -and !$MqttPort
if ($useLocalBroker) {
    $brokerIds=@(docker ps -q --filter 'label=com.docker.compose.project=smartbin-twin' --filter 'label=com.docker.compose.service=mqtt')
    if ($LASTEXITCODE -ne 0) { throw 'Start Docker Desktop and wait for Docker to be ready.' }
    if (-not $brokerIds.Count) {
        docker compose -f (Join-Path $root 'mqtt/compose.yml') up -d mqtt
        if ($LASTEXITCODE -ne 0) { throw 'Could not start the local SmartBin MQTT broker.' }
    }
    $port = (docker port smartbin-twin-mqtt-1 1883/tcp | Out-String).Trim()
    if ($port -ne '127.0.0.1:1884') { throw 'Expected the demo broker on loopback port 1884.' }
    $env:MQTT_HOST = '127.0.0.1'
    $env:MQTT_PORT = '1884'
    $env:MQTT_USERNAME = $null
    $env:MQTT_PASSWORD = $null
    $env:MQTT_TLS = $null
} elseif (!$UdpOnly) {
    $env:MQTT_HOST = if ($MqttHost) { $MqttHost } else { '127.0.0.1' }
    $env:MQTT_PORT = if ($MqttPort) { "$MqttPort" } elseif ($env:MQTT_TLS -eq '1') { '8883' } else { '1883' }
}

$env:SMARTBIN_CONFIG=Join-Path $runtime 'bins.json'
$env:SMARTBIN_DB=Join-Path $runtime 'history.sqlite3'
$env:MQTT_BROKER_URL='mqtt://127.0.0.1:1884'
$env:SMARTBIN_MQTT_ENABLED=if ($UdpOnly) { '0' } else { '1' }
$env:SMARTBIN_UDP_BIND=$UdpBind
$env:SMARTBIN_UDP_PORT="$UdpPort"
$env:SMARTBIN_UDP_GATEWAY=$UdpGateway
$env:SMARTBIN_BIND_HOST='127.0.0.1'
$env:SMARTBIN_API_URL='http://127.0.0.1:4334'
$env:SMARTBIN_SIMULATOR_FLEET_URL='http://127.0.0.1:4334/api/fleet'
$env:DASHBOARD_PORT='4331'
$env:SMARTBIN_INDUSTRIAL_HOME='1'
$env:PORT='4338'
$env:SMARTBIN_INVENTORY_DIR=Join-Path $runtime 'inventory'
& $node (Join-Path $root 'deploy/laptop/warehouse-config.mjs') $env:SMARTBIN_CONFIG
if ($LASTEXITCODE -ne 0) { throw 'Warehouse configuration preparation failed.' }
if ($Restart) { $state = Stop-WarehouseProcesses }
function Start-ServiceProcess($name,$exe,$path,$port,$endpoint) {
    $recorded=$state.$name
    $process=if ($recorded) { Get-CimInstance Win32_Process -Filter "ProcessId=$recorded" }
    $owned=$process -and $process.ExecutablePath -eq $exe -and $process.CommandLine.Contains($path)
    if (-not $owned) {
        if (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue) {
            throw "Port $port is already occupied."
        }
        $started=Start-Process -FilePath $exe -ArgumentList ('"'+$path+'"') -WorkingDirectory $root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtime "$name.out.log") -RedirectStandardError (Join-Path $runtime "$name.err.log")
        $state.$name=$started.Id
        $state | ConvertTo-Json | Set-Content -LiteralPath $statePath
    }
    for ($attempt=0; $attempt -lt 24; $attempt++) {
        try {
            $response=Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri "http://127.0.0.1:${port}/$endpoint"
            if ($response.StatusCode -eq 200) {return}
        } catch {}
        Start-Sleep -Milliseconds 500
    }
    throw "$name did not become ready. See $runtime/$name.err.log."
}
Start-ServiceProcess 'backend' $python (Join-Path $root 'deploy/laptop/warehouse-backend.py') 4334 'health'
$ingestion = (Invoke-RestMethod -Uri 'http://127.0.0.1:4334/health' -TimeoutSec 3).ingestion
if (!$ingestion -or $ingestion.udp.enabled -ne [bool]$UdpPort -or $ingestion.mqtt.enabled -ne (!$UdpOnly) -or
    ($UdpPort -and ($ingestion.udp.bind -ne $UdpBind -or $ingestion.udp.port -ne $UdpPort -or
        [string]$ingestion.udp.gateway -ne [string]$env:SMARTBIN_UDP_GATEWAY)) -or
    (!$UdpOnly -and ($ingestion.mqtt.host -ne $env:MQTT_HOST -or $ingestion.mqtt.port -ne [int]$env:MQTT_PORT -or
        $ingestion.mqtt.tls -ne ($env:MQTT_TLS -eq '1')))) {
    throw 'The collector is running with different settings. Run this command again with -Restart.'
}
Start-ServiceProcess 'dashboard' $node (Join-Path $root 'dashboard/server.mjs') 4331 'industrial-start'
if($Developer) {
    $env:SMARTBIN_INDUSTRIAL_DEVELOPER='1'
    Start-ServiceProcess 'simulator' $node (Join-Path $root 'simulator/server.mjs') 4338 'health'
    Write-Host 'Developer site: http://127.0.0.1:4338/'
}
if (!$UdpOnly) { Write-Host "MQTT broker: ${env:MQTT_HOST}:${env:MQTT_PORT}" }
if ($UdpPort) { Write-Host "UDP listener: ${UdpBind}:${UdpPort}" }
Write-Host 'Warehouse setup: http://127.0.0.1:4331/'
