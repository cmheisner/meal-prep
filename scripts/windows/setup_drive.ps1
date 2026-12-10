# setup_drive.ps1 - One-time: connect the nightly backup to Google Drive with rclone,
# the same way the emusync repo does (your own Google OAuth client, an alias for one folder).
#
#   1. Put your OAuth client in .env (Google Cloud > Credentials > your Desktop client; the app
#      must be published "In production" or the sign-in expires after 7 days):
#         GDRIVE_CLIENT_ID=....apps.googleusercontent.com
#         GDRIVE_CLIENT_SECRET=...
#   2. powershell -ExecutionPolicy Bypass -File scripts\windows\setup_drive.ps1
#      A browser opens: sign in to Google and allow access (use your normal browser).
#
# Creates in %APPDATA%\rclone\rclone.conf (never in the repo):
#   gdrive           type drive, scope drive, your client id/secret, token
#   gdrive-mealprep  alias for gdrive:<DRIVE_FOLDER>   (DRIVE_FOLDER default "Meal Prep Backups")
# and sets RCLONE_REMOTE / RCLONE_EXE in .env so server\backup.py uploads there.

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
Set-Location $root

$cfg = @{}
Get-Content .env | Where-Object { $_ -match '^\s*([A-Z_]+)\s*=\s*(.*?)\s*$' } | ForEach-Object { $cfg[$Matches[1]] = $Matches[2].Trim('"').Trim("'") }
$folder = if ($cfg.DRIVE_FOLDER) { $cfg.DRIVE_FOLDER } else { "Meal Prep Backups" }

function Find-Rclone {
    $c = Get-Command rclone -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $hits = @(Get-ChildItem "$env:LOCALAPPDATA\Microsoft\WinGet\Links\rclone.exe",
        "C:\Program Files\WinGet\Packages\Rclone.Rclone_*\rclone-*\rclone.exe",
        "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\Rclone.Rclone_*\rclone-*\rclone.exe" -ErrorAction SilentlyContinue)
    if ($hits) { return $hits[-1].FullName }
}
$rc = Find-Rclone
if (-not $rc) { throw "rclone not found. Run: winget install Rclone.Rclone" }
Write-Host "rclone: $rc"

$remotes = & $rc listremotes
if ($remotes -notcontains "gdrive:") {
    if (-not $cfg.GDRIVE_CLIENT_ID -or -not $cfg.GDRIVE_CLIENT_SECRET) { throw "Set GDRIVE_CLIENT_ID and GDRIVE_CLIENT_SECRET in .env first." }
    Write-Host "==> Creating remote 'gdrive'. A browser opens: sign in and allow access." -ForegroundColor Yellow
    & $rc config create gdrive drive client_id=$($cfg.GDRIVE_CLIENT_ID) client_secret=$($cfg.GDRIVE_CLIENT_SECRET) scope=drive | Out-Null
    if ($LASTEXITCODE) { throw "rclone config create gdrive failed" }
} else { Write-Host "remote 'gdrive' already exists; keeping it" }

& $rc config create gdrive-mealprep alias remote="gdrive:$folder" | Out-Null
& $rc mkdir "gdrive-mealprep:db"
& $rc lsd "gdrive-mealprep:" | Out-Null
if ($LASTEXITCODE) { throw "Cannot list gdrive-mealprep: (check the sign-in)" }
Write-Host "==> Drive folder ready: My Drive\$folder" -ForegroundColor Green

# record the remote and exe in .env (replace or append)
$lines = Get-Content .env
foreach ($kv in @(@('RCLONE_REMOTE', 'gdrive-mealprep:'), @('RCLONE_EXE', $rc))) {
    if ($lines -match "^$($kv[0])=") { $lines = $lines -replace "^$($kv[0])=.*", "$($kv[0])=$($kv[1])" }
    else { $lines += "$($kv[0])=$($kv[1])" }
}
$lines | Set-Content .env -Encoding ascii
Write-Host "==> .env: RCLONE_REMOTE=gdrive-mealprep:  (run the MealPrepBackup task to test)"
