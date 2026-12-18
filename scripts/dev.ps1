<#
.SYNOPSIS
  Arranca Finesba en local con un solo comando: Supabase (si no está), API, worker y web.

.EXAMPLE
  .\scripts\dev.ps1                 # API en 8010, web en 3000
  .\scripts\dev.ps1 -WebPort 3001   # si el 3000 está ocupado

  Ctrl+C para la web y, al salir, también el API y el worker.
#>
param(
    [int]$ApiPort = 8010,  # el 8000 suele estar ocupado (p. ej. por otro proyecto)
    [int]$WebPort = 3000,
    # Límite de demos por visitante y hora; en local todas vienen de tu IP.
    [int]$DemosPerHour = 50
)

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$api = Join-Path $root "apps\api"
$web = Join-Path $root "apps\web"
$python = Join-Path $api ".venv\Scripts\python.exe"

function Test-Port([int]$Port) {
    $client = New-Object Net.Sockets.TcpClient
    try { return $client.ConnectAsync("127.0.0.1", $Port).Wait(500) } catch { return $false } finally { $client.Dispose() }
}

if (-not (Test-Path $python)) { throw "No existe $python. Crea el entorno del API (ver README)." }
foreach ($port in $ApiPort, $WebPort) {
    if (Test-Port $port) { throw "El puerto $port está ocupado. Elige otro con -ApiPort o -WebPort." }
}

if (-not (Test-Port 55321)) {
    Write-Host "Arrancando Supabase local..." -ForegroundColor Cyan
    Push-Location $root
    try { npx supabase start } finally { Pop-Location }
}

$env:DEMO_SIGNUPS_PER_CLIENT_PER_HOUR = "$DemosPerHour"
$started = @()
try {
    Write-Host "Arrancando API (puerto $ApiPort) y worker..." -ForegroundColor Cyan
    $started += Start-Process $python -ArgumentList "-m", "uvicorn", "app.main:app", "--port", "$ApiPort" `
        -WorkingDirectory $api -NoNewWindow -PassThru
    $started += Start-Process $python -ArgumentList "-m", "app.worker" `
        -WorkingDirectory $api -NoNewWindow -PassThru

    $ready = $false
    for ($i = 0; $i -lt 40 -and -not $ready; $i++) {
        Start-Sleep -Milliseconds 500
        try { $ready = (Invoke-WebRequest "http://127.0.0.1:$ApiPort/health/ready" -UseBasicParsing -TimeoutSec 2).StatusCode -eq 200 } catch {}
    }
    if (-not $ready) { throw "El API no responde en el puerto $ApiPort. Revisa los mensajes de arriba." }

    Write-Host "Listo: http://localhost:$WebPort  (Ctrl+C para parar todo)" -ForegroundColor Green
    $env:API_INTERNAL_URL = "http://localhost:$ApiPort"
    Push-Location $web
    try { pnpm dev --port $WebPort } finally { Pop-Location }
}
finally {
    Write-Host "Parando API y worker..." -ForegroundColor Cyan
    foreach ($p in $started) {
        # /T: también los procesos hijos (el python del entorno virtual lanza otro).
        if ($p -and -not $p.HasExited) { taskkill /PID $p.Id /T /F | Out-Null }
    }
}
