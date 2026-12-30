# run_api.ps1 - Starts the Meal Prep API. Its log is data\logs\server-<date>.log, one file a day, each deleted after 30 days
# (server\serve.py writes and deletes them). data\logs\start.txt has what Python itself says when it can't even start; it
# is written over at every start.
# Same pattern as SmartCamper's _api_service_wrapper.ps1. Run by the MealPrepAPI task.
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root
$logs = Join-Path $root "data\logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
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
$start = Join-Path $logs "start.txt"
$cmd = @("-m", "server.serve", "uvicorn", "server.app:app", "--host", "0.0.0.0", "--port", $port)
while ($true) {
    # The catch is for a start.txt that can't be opened: then the server runs without it
    try { & $python $cmd > $start 2>&1 } catch { & $python $cmd *> $null }
    Add-Content -Path (Join-Path $logs "server-$(Get-Date -Format yyyy-MM-dd).log") -Encoding UTF8 -ErrorAction SilentlyContinue `
        -Value "$(Get-Date -Format s)  server exited ($LASTEXITCODE); restarting in 10s"
    Start-Sleep -Seconds 10
}
