# Stops the public copy (ports 8100 / 3100 by default) and the Cloudflare tunnel pointing at it.
# Your normal local studio on ports 8000 / 3000 is not touched, and neither is a tunnel for other ports.
param(
  [int]$BackendPort = 8100,
  [int]$FrontendPort = 3100
)
foreach ($p in @($BackendPort, $FrontendPort)) {
  $owners = Get-NetTCPConnection -State Listen -LocalPort $p -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique
  foreach ($id in $owners) { Stop-Process -Id $id -Force -ErrorAction SilentlyContinue; Write-Host "Stopped process $id on port $p" }
}
# Fallback by command line: the port query can come back empty, so find our own processes by what they run.
Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |
  Where-Object {
    ($_.Name -in @('node.exe', 'cmd.exe') -and $_.CommandLine -like "*start -H 127.0.0.1 -p $FrontendPort*") -or
    ($_.Name -eq 'python.exe' -and $_.CommandLine -match "uvicorn" -and $_.CommandLine -match "--port $BackendPort")
  } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Host "Stopped $($_.Name) $($_.ProcessId) (by command line)" }
$target = "--url http://127.0.0.1:$FrontendPort"
Get-CimInstance Win32_Process -Filter "Name = 'cloudflared-windows-amd64.exe'" -ErrorAction SilentlyContinue |
  Where-Object { $_.CommandLine -like "*$target*" } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force; Write-Host "Stopped tunnel $($_.ProcessId)" }
if ($FrontendPort -eq 3100) { Remove-Item (Join-Path $PSScriptRoot "public_url.txt") -ErrorAction SilentlyContinue }
Write-Host "Public copy on ports $BackendPort/$FrontendPort is off."
