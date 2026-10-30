# Starts a PUBLIC, restricted copy of the studio and a temporary Cloudflare link to it.
#   - separate ports from the local studio (backend 8100, web 3100), so your normal copy is untouched
#   - PUBLIC_MODE=1: no Google voices (your key is never used), no URL import / file upload, per-visitor rate limits
#   - only the web server is exposed; the backend stays on 127.0.0.1
# The link works while this PC is on and the processes keep running. Stop with stop_public.ps1.
param(
  [int]$BackendPort = 8100,
  [int]$FrontendPort = 3100,
  [switch]$NoTunnel,
  [switch]$Rebuild
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { $py = (Get-Command py -ErrorAction SilentlyContinue).Source }
if (-not $py) { throw "Python was not found on PATH. Install Python 3.11+ and tick Add python.exe to PATH." }
$cf = Join-Path $PSScriptRoot "bin\cloudflared-windows-amd64.exe"
$logs = Join-Path $PSScriptRoot "logs"
New-Item -ItemType Directory -Force $logs, (Join-Path $root "backend\outputs_public") | Out-Null

function Test-PortBusy([int]$Port) { [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue) }
foreach ($p in @($BackendPort, $FrontendPort)) {
  if (Test-PortBusy $p) { throw "Port $p is already in use. Run stop_public.ps1 first (or pick other ports)." }
}

$distDir = ".next-public"
$built = Test-Path (Join-Path $root "frontend\$distDir\BUILD_ID")
if ($Rebuild -or -not $built) {
  Write-Host "Building the public web build (takes about a minute)..."
  $env:NEXT_DIST_DIR = $distDir; $env:NEXT_PUBLIC_SAME_ORIGIN = "1"
  $env:BACKEND_URL = "http://127.0.0.1:$BackendPort"; $env:NEXT_TELEMETRY_DISABLED = "1"
  Push-Location (Join-Path $root "frontend")
  try { & npx next build; if ($LASTEXITCODE -ne 0) { throw "next build failed" } } finally { Pop-Location }
}

# Backend: public mode on, Google key neutralised even if present in .env
$env:PUBLIC_MODE = "1"
$env:OUTPUT_DIR = Join-Path $root "backend\outputs_public"
$env:FRONTEND_ORIGIN = "http://127.0.0.1:$FrontendPort"
Start-Process -FilePath $py -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", $BackendPort `
  -WorkingDirectory (Join-Path $root "backend") -WindowStyle Hidden `
  -RedirectStandardOutput (Join-Path $logs "backend.out.log") -RedirectStandardError (Join-Path $logs "backend.err.log")

# Web server (production mode), forwarding /api/* to the backend
$env:NEXT_DIST_DIR = $distDir; $env:NEXT_PUBLIC_SAME_ORIGIN = "1"
$env:BACKEND_URL = "http://127.0.0.1:$BackendPort"; $env:NEXT_TELEMETRY_DISABLED = "1"
Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npx next start -H 127.0.0.1 -p $FrontendPort" `
  -WorkingDirectory (Join-Path $root "frontend") -WindowStyle Hidden `
  -RedirectStandardOutput (Join-Path $logs "web.out.log") -RedirectStandardError (Join-Path $logs "web.err.log")

$ready = $false
for ($i = 0; $i -lt 40 -and -not $ready; $i++) {
  Start-Sleep 1
  try { $ready = (Invoke-RestMethod "http://127.0.0.1:$FrontendPort/api/health" -TimeoutSec 3).status -eq "ok" } catch { }
}
if (-not $ready) { throw "The public copy did not start. See $logs" }
Write-Host "Public copy is running locally: http://127.0.0.1:$FrontendPort"

if ($NoTunnel) { Write-Host "(-NoTunnel: no public link created)"; return }
if (-not (Test-Path $cf)) { throw "cloudflared not found at $cf" }
$tlog = Join-Path $logs "tunnel.err.log"
Remove-Item $tlog -ErrorAction SilentlyContinue
Start-Process -FilePath $cf -ArgumentList "tunnel", "--url", "http://127.0.0.1:$FrontendPort", "--no-autoupdate" `
  -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs "tunnel.out.log") -RedirectStandardError $tlog
$url = $null
for ($i = 0; $i -lt 40 -and -not $url; $i++) {
  Start-Sleep 1
  $t = Get-Content $tlog -Raw -ErrorAction SilentlyContinue
  if ($t -match 'https://[a-z0-9-]+\.trycloudflare\.com') { $url = $Matches[0] }
}
if (-not $url) { throw "No public link was created. See $tlog" }
Set-Content -Path (Join-Path $PSScriptRoot "public_url.txt") -Value $url -Encoding utf8
Write-Host ""
Write-Host "PUBLIC LINK: $url"
Write-Host "(saved in scripts\public_url.txt; a new link is created every time you start)"
