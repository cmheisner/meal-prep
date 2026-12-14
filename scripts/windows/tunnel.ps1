# tunnel.ps1 - Runs a cloudflared quick tunnel to the Meal Prep server and keeps the
# public URL in a GitHub Gist up to date, so the website can always find the PC.
#
# Started when the PC boots by the "MealPrepTunnel" scheduled task (install.ps1).
# Needs in .env:  GIST_ID, GITHUB_TOKEN (classic token with only the "gist" scope)
# Optional:       GIST_FILENAME (default mealprep-url.txt), PORT (8770),
#                 CLOUDFLARED_METRICS_PORT (20243; SmartCamper's tunnel uses 20242)

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$log  = Join-Path $root "data\tunnel.log"
New-Item -ItemType Directory -Force -Path (Join-Path $root "data") | Out-Null

function Log($msg) { "$(Get-Date -Format s)  $msg" | Tee-Object -FilePath $log -Append | Out-Null }

# --- read .env
$envFile = Join-Path $root ".env"
$cfg = @{}
if (Test-Path $envFile) {
    Get-Content $envFile | Where-Object { $_ -match '^\s*([A-Z_]+)\s*=\s*(.*)\s*$' } | ForEach-Object {
        $cfg[$Matches[1]] = $Matches[2].Trim('"').Trim("'")
    }
}
$port        = if ($cfg.PORT) { $cfg.PORT } else { "8770" }
$metricsPort = if ($cfg.CLOUDFLARED_METRICS_PORT) { $cfg.CLOUDFLARED_METRICS_PORT } else { "20243" }
$gistFile    = if ($cfg.GIST_FILENAME) { $cfg.GIST_FILENAME } else { "mealprep-url.txt" }

$cloudflared = (Get-Command cloudflared -ErrorAction SilentlyContinue).Source
if (-not $cloudflared) { $cloudflared = "C:\Program Files (x86)\cloudflared\cloudflared.exe" }
if (-not (Test-Path $cloudflared)) { Log "cloudflared not found. Install: winget install Cloudflare.cloudflared"; exit 1 }

function Publish($url) {
    if (-not $cfg.GIST_ID -or -not $cfg.GITHUB_TOKEN) { Log "GIST_ID/GITHUB_TOKEN missing; URL is $url"; return }
    $body = @{ files = @{ $gistFile = @{ content = $url } } } | ConvertTo-Json -Depth 5
    try {
        Invoke-RestMethod -Method Patch -Uri "https://api.github.com/gists/$($cfg.GIST_ID)" `
            -Headers @{ Authorization = "Bearer $($cfg.GITHUB_TOKEN)"; "User-Agent" = "meal-prep-tunnel"; Accept = "application/vnd.github+json" } `
            -Body $body -ContentType "application/json" | Out-Null
        Log "published $url to gist"
        return $true
    } catch { Log "gist update failed: $($_.Exception.Message)"; return $false }
}

# Stopping the task can leave the old wrapper or cloudflared running; a leftover would keep the
# metrics port and its old address could be published again.
Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
    Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -like "*-File*$PSCommandPath*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Get-CimInstance Win32_Process -Filter "Name='cloudflared.exe'" |
    Where-Object { $_.CommandLine -like "*--metrics localhost:$metricsPort*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 1

while ($true) {
    Log "starting cloudflared -> http://localhost:$port"
    $proc = Start-Process -FilePath $cloudflared -PassThru -WindowStyle Hidden `
        -ArgumentList "tunnel", "--no-autoupdate", "--url", "http://localhost:$port", "--metrics", "localhost:$metricsPort" `
        -RedirectStandardError (Join-Path $root "data\cloudflared.log")
    $published = ""
    while (-not $proc.HasExited) {
        try {
            $h = (Invoke-RestMethod -Uri "http://localhost:$metricsPort/quicktunnel" -TimeoutSec 3).hostname
            if ($h) {
                $url = "https://$h"
                if ($url -ne $published -and (Publish $url)) { $published = $url }
            }
        } catch { }
        Start-Sleep -Seconds 20
    }
    Log "cloudflared exited ($($proc.ExitCode)); restarting in 10s"
    Start-Sleep -Seconds 10
}
