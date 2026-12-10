# install.ps1 - One-time setup of the Meal Prep server on the Windows PC.
# Run from an ADMIN PowerShell in the repo folder:
#     powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
#
# Creates three scheduled tasks (same approach as SmartCamperAPI):
#   MealPrepAPI     - the FastAPI server on port 8770, at logon, restarts on failure
#   MealPrepTunnel  - cloudflared quick tunnel + Gist URL publisher, at logon
#   MealPrepBackup  - nightly 3:15 AM backup, uploaded to Google Drive with rclone (setup_drive.ps1)
# Tasks run in your logged-in session (so they can see the Google Drive folder).

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root

$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $python) { throw "Python not found on PATH. Install Python 3.10+ first." }

Write-Host "==> Creating venv and installing Python packages"
if (-not (Test-Path venv\Scripts\python.exe)) { & $python -m venv venv }
$venvPy = Join-Path $root "venv\Scripts\python.exe"
& $venvPy -m pip install -q --upgrade pip
& $venvPy -m pip install -q -r server\requirements.txt

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    $key = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')  # 64 random hex chars
    (Get-Content .env) -replace '^API_KEY=.*', "API_KEY=$key" | Set-Content .env
    Write-Host "==> Created .env with a new API key. Edit it now: set GIST_ID, GITHUB_TOKEN (and GDRIVE_CLIENT_ID/SECRET for backups)." -ForegroundColor Yellow
    notepad .env
    Read-Host "Press Enter when .env is saved"
}

if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue) -and -not (Test-Path "C:\Program Files (x86)\cloudflared\cloudflared.exe")) {
    Write-Host "==> Installing cloudflared"
    winget install --id Cloudflare.cloudflared -e --accept-source-agreements --accept-package-agreements
}
$rcloneHit = (Get-Command rclone -ErrorAction SilentlyContinue) -or (Test-Path "C:\Program Files\WinGet\Packages\Rclone.Rclone_*") -or (Test-Path "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Rclone.Rclone_*")
if (-not $rcloneHit) {
    Write-Host "==> Installing rclone (Google Drive backup)"
    # From an admin shell winget refuses per-user installs, so install machine-wide.
    winget install --id Rclone.Rclone -e --scope machine --accept-source-agreements --accept-package-agreements
}

$user = "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -StartWhenAvailable
# Interactive: runs in your logged-in session so it can see the Google Drive (G:) folder.
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

function Register($name, $action, $trigger) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $principal | Out-Null
    Write-Host "    registered $name" -ForegroundColor Green
}

Write-Host "==> Registering scheduled tasks"
# conhost --headless: no console window. With Windows Terminal as the default terminal (Windows 11),
# -WindowStyle Hidden is ignored and an empty window stays open; closing it stops the task.
$api = New-ScheduledTaskAction -Execute "conhost.exe" -Argument "--headless powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$root\scripts\windows\run_api.ps1`"" -WorkingDirectory $root
Register "MealPrepAPI" $api (New-ScheduledTaskTrigger -AtLogOn -User $user)

$tun = New-ScheduledTaskAction -Execute "conhost.exe" -Argument "--headless powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$root\scripts\windows\tunnel.ps1`"" -WorkingDirectory $root
Register "MealPrepTunnel" $tun (New-ScheduledTaskTrigger -AtLogOn -User $user)

$bak = New-ScheduledTaskAction -Execute "conhost.exe" -Argument "--headless `"$venvPy`" server\backup.py" -WorkingDirectory $root
Register "MealPrepBackup" $bak (New-ScheduledTaskTrigger -Daily -At 3:15am)

Start-ScheduledTask -TaskName MealPrepAPI
Start-ScheduledTask -TaskName MealPrepTunnel
Start-Sleep -Seconds 6
try { Invoke-RestMethod http://localhost:8770/health | Out-Null; Write-Host "==> API is up: http://localhost:8770/app/" -ForegroundColor Green }
catch { Write-Host "==> API did not answer yet; check Task Scheduler > MealPrepAPI" -ForegroundColor Yellow }
Write-Host "Logs: data\server.log (API), data\tunnel.log (public URL appears within ~30s), data\backup.log"
Write-Host "Google Drive backup: fill GDRIVE_CLIENT_ID/SECRET in .env, then run scripts\windows\setup_drive.ps1"
