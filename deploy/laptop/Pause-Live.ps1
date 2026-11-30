#Requires -Version 5.1
$ErrorActionPreference='Stop'
$twinRoot=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { & (Join-Path $twinRoot 'history/Stop-History.ps1'); return }
& docker info --format '{{.ServerVersion}}' | Out-Null
if ($LASTEXITCODE -ne 0) { & (Join-Path $twinRoot 'history/Stop-History.ps1'); Write-Host 'Docker is already stopped.'; return }
$verified=@()
foreach ($entry in @(@{Project='docker';Config='ditto/deployment/docker/docker-compose.yml'},@{Project='smartbin-twin';Config='mqtt/compose.yml'})) {
    $expected=[IO.Path]::GetFullPath((Join-Path $twinRoot $entry.Config)).Replace('\','/').ToLowerInvariant()
    $ids=@(& docker ps -q --filter "label=com.docker.compose.project=$($entry.Project)")
    foreach ($containerId in $ids) {
        if (-not $containerId) { continue }
        $metadata=(& docker inspect $containerId | ConvertFrom-Json)[0]
        $actual=[string]$metadata.Config.Labels.'com.docker.compose.project.config_files'
        if ($actual.Replace('\','/').ToLowerInvariant() -ne $expected) { throw "Project $($entry.Project) belongs to another folder; its containers were left alone." }
        $verified+=$containerId
    }
}
& (Join-Path $twinRoot 'history/Stop-History.ps1')
if ($verified.Count) {
    & docker stop @verified | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Some verified demo containers did not stop.' }
}
Write-Host 'The verified live demo containers are stopped. Volumes and live database history are preserved.'
Write-Host 'Resume the live demo with Start-DigitalTwin.ps1 -WithHistory.'
