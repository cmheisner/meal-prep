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
& $python -m uvicorn server.app:app --host 0.0.0.0 --port $port >> (Join-Path $root "data\server.log") 2>&1
