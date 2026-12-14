# run_api.ps1 - Starts the Meal Prep API with output appended to data\server.log.
# Same pattern as SmartCamper's _api_service_wrapper.ps1. Run by the MealPrepAPI task.
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root
New-Item -ItemType Directory -Force -Path (Join-Path $root "data") | Out-Null
$python = Join-Path $root "venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }
$port = "8770"
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    $m = Select-String -Path $envFile -Pattern '^\s*PORT\s*=\s*(\d+)' | Select-Object -First 1
    if ($m) { $port = $m.Matches[0].Groups[1].Value }
}
# Stopping the scheduled task may leave this wrapper or uvicorn running, so an old server can keep the
# port and the new one fails to bind. Stop any earlier copy before starting (wrapper first, or its
# loop would start the server again).
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
    Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -like "*-File*$PSCommandPath*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like "*uvicorn server.app:app*--port $port*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1
# Task Scheduler's restart-on-failure doesn't see uvicorn exiting, so restart it here.
$log = Join-Path $root "data\server.log"
while ($true) {
    & $python -m uvicorn server.app:app --host 0.0.0.0 --port $port >> $log 2>&1
    "$(Get-Date -Format s)  server exited ($LASTEXITCODE); restarting in 10s" >> $log
    Start-Sleep -Seconds 10
}
