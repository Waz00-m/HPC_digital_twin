#Requires -Version 5.1
[CmdletBinding()]
param([ValidateRange(1024,65535)][int]$Port=4323, [switch]$PauseLive)
$ErrorActionPreference='Stop'
$twinRoot=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$historyRoot=Join-Path $twinRoot 'history'
$python=Join-Path $historyRoot '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Prepare history/.venv with Python 3.11+ first; no extra pip packages are needed.' }
if ($PauseLive) { & (Join-Path $PSScriptRoot 'Pause-Live.ps1') }
$runtime=Join-Path $twinRoot '.runtime/laptop'
New-Item -ItemType Directory -Path $runtime -Force | Out-Null
$listener=Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue
if ($listener) {
    $health=Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 5
    $databasePath=[IO.Path]::GetFullPath([string]$health.database_file)
    $runtimePrefix=[IO.Path]::GetFullPath($runtime).TrimEnd('\','/')+[IO.Path]::DirectorySeparatorChar
    if ($health.service -ne 'smartbin-thing-history' -or $health.input_kind -ne 'synthetic-offline' -or $health.collector -or -not $databasePath.StartsWith($runtimePrefix,[StringComparison]::OrdinalIgnoreCase)) { throw "Port $Port is used by another service." }
    Write-Host "Laptop mode is already running: http://127.0.0.1:$Port/api/metrics"
    return
}
Push-Location $historyRoot
try {
    $raw=& $python -m twin_history.scale run --profile laptop
    if ($LASTEXITCODE -ne 0) { throw 'Laptop dataset/check failed. Read the error above.' }
    $result=($raw -join "`n") | ConvertFrom-Json
    $database=$result.database
    Set-Content -LiteralPath (Join-Path $runtime 'latest.json') -Value ($result | ConvertTo-Json -Depth 100) -Encoding UTF8
    $arguments=@('-m','twin_history','--db',('"'+$database+'"'),'serve','--no-collect','--port',"$Port")
    $process=Start-Process -FilePath $python -ArgumentList $arguments -WorkingDirectory $historyRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $runtime 'service.out.log') -RedirectStandardError (Join-Path $runtime 'service.err.log')
    Set-Content -LiteralPath (Join-Path $runtime 'service.pid') -Value $process.Id
} finally { Pop-Location }
for ($attempt=0; $attempt -lt 20; $attempt++) {
    try { $health=Invoke-RestMethod "http://127.0.0.1:$Port/health" -TimeoutSec 2; if ($health.input_kind -eq 'synthetic-offline') { break } } catch {}
    Start-Sleep -Milliseconds 500
}
if (-not $health -or $health.input_kind -ne 'synthetic-offline') { throw 'Laptop service did not become ready; inspect .runtime/laptop/service.err.log.' }
Write-Host "Laptop mode: http://127.0.0.1:$Port/api/samples"
Write-Host "Results: $($result.model_jobs.result_directory)"
Write-Host 'This isolated synthetic dataset does not update physical bins or the live Ditto database.'
