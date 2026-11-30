#Requires -Version 5.1
$ErrorActionPreference='Stop'
$twinRoot=Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$pidFile=Join-Path $twinRoot '.runtime/laptop/service.pid'
if (-not (Test-Path -LiteralPath $pidFile)) { Write-Host 'No laptop service PID is recorded.'; return }
$serviceProcessId=[int](Get-Content -LiteralPath $pidFile)
$process=Get-CimInstance Win32_Process -Filter "ProcessId=$serviceProcessId"
if ($process) {
    $python=(Resolve-Path -LiteralPath (Join-Path $twinRoot 'history/.venv/Scripts/python.exe')).ProviderPath
    if ($process.ExecutablePath -ne $python -or $process.CommandLine -notmatch '-m\s+twin_history' -or $process.CommandLine -notmatch '--no-collect' -or $process.CommandLine -notlike ('*'+$twinRoot+'*')) { throw 'The recorded PID is not this project laptop service; it was left running.' }
    # Windows venv launchers can spawn the actual Python interpreter as a child.
    $consoleHost=Join-Path $env:WINDIR 'System32/conhost.exe'
    $children=@(Get-CimInstance Win32_Process -Filter "ParentProcessId=$serviceProcessId" | Where-Object { $_.ExecutablePath -ne $consoleHost })
    foreach ($child in $children) {
        if ($child.Name -ne 'python.exe' -or $child.CommandLine -notmatch '-m\s+twin_history' -or $child.CommandLine -notmatch '--no-collect' -or $child.CommandLine -notlike ('*'+$twinRoot+'*')) { throw 'An unexpected child process was found; the service was left running.' }
    }
    foreach ($child in $children) { Stop-Process -Id $child.ProcessId -ErrorAction SilentlyContinue }
    Stop-Process -Id $serviceProcessId -ErrorAction SilentlyContinue
}
Remove-Item -LiteralPath $pidFile
Write-Host 'Laptop service stopped; generated data and model results were preserved.'
