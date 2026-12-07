<#
.SYNOPSIS
    One-command local launcher for CodeSense: installs deps, starts backend + frontend,
    waits for health, and prints URLs. Use -Stop to shut everything down.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\run-local.ps1
    powershell -ExecutionPolicy Bypass -File .\run-local.ps1 -Test
    powershell -ExecutionPolicy Bypass -File .\run-local.ps1 -Stop
#>
[CmdletBinding()]
param(
    [switch]$Stop,
    [switch]$Test,
    [switch]$SkipInstall,
    [int]$BackendPort = 8000,
    [int]$FrontendPort = 5173,
    [string]$LlmModel = "lfm3:latest",
    [string]$OllamaBaseUrl = "http://localhost:11434"
)

$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$RunDir = Join-Path $Root ".local"
$BackendPid = Join-Path $RunDir "backend.pid"
$FrontendPid = Join-Path $RunDir "frontend.pid"
$BackendOut = Join-Path $RunDir "backend.log"
$BackendErr = Join-Path $RunDir "backend.err"
$FrontendOut = Join-Path $RunDir "frontend.log"
$FrontendErr = Join-Path $RunDir "frontend.err"

function Step($message) { Write-Host "==> $message" -ForegroundColor Cyan }
function Note($message) { Write-Host "    $message" -ForegroundColor Gray }
function Warn($message) { Write-Host "WARNING: $message" -ForegroundColor Yellow }

function Stop-ManagedProcess($pidFile, $label) {
    if (-not (Test-Path $pidFile)) { return }
    $procId = (Get-Content $pidFile -Raw).Trim()
    if (-not $procId) { return }
    if (Get-Process -Id $procId -ErrorAction SilentlyContinue) {
        Step "Stopping $label (PID $procId) and its children"
        & taskkill.exe /PID $procId /T /F 2>$null | Out-Null
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

function Wait-ForHealth($url, [int]$timeoutSec = 60) {
    $deadline = (Get-Date).AddSeconds($timeoutSec)
    while ((Get-Date) -lt $deadline) {
        # curl.exe honours --max-time; Invoke-WebRequest can hang on localhost probes.
        $code = & curl.exe -s -o NUL -w "%{http_code}" --max-time 3 $url 2>$null
        if ($code -eq "200") { return $true }
        Start-Sleep -Seconds 2
    }
    return $false
}

New-Item -ItemType Directory -Path $RunDir -Force | Out-Null

if ($Stop) {
    Stop-ManagedProcess $BackendPid "backend"
    Stop-ManagedProcess $FrontendPid "frontend"
    # npm.cmd can exit while its Vite child keeps the port: sweep listeners too.
    foreach ($entry in @(@($BackendPort, "backend"), @($FrontendPort, "frontend"))) {
        $port = [int]$entry[0]; $label = [string]$entry[1]
        $listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
        foreach ($listener in $listeners) {
            $owner = $listener.OwningProcess
            if ($owner -and (Get-Process -Id $owner -ErrorAction SilentlyContinue)) {
                Step "Stopping stray $label listener on port $port (PID $owner)"
                & taskkill.exe /PID $owner /T /F 2>$null | Out-Null
            }
        }
    }
    Remove-Item $BackendPid, $FrontendPid -Force -ErrorAction SilentlyContinue
    Write-Host "CodeSense local services stopped." -ForegroundColor Green
    return
}

# --- prerequisites -----------------------------------------------------------
$uvCmd = Get-Command uv -ErrorAction SilentlyContinue
if (-not $uvCmd) { throw "uv not found on PATH. Install it: https://docs.astral.sh/uv/getting-started/installation/" }
# Start-Process cannot launch npm.ps1; npm.cmd is the Win32 entry point.
$npmCmd = Get-Command npm.cmd -ErrorAction SilentlyContinue
if (-not $npmCmd) { $npmCmd = Get-Command npm -ErrorAction SilentlyContinue }
if (-not $npmCmd) { throw "npm not found on PATH. Install Node.js 20+: https://nodejs.org/" }
Step "Found uv: $($uvCmd.Source)"
Step "Found npm: $($npmCmd.Source)"

# Ports must be free so we never attach to somebody else's process.
foreach ($entry in @(@($BackendPort, "backend"), @($FrontendPort, "frontend"))) {
    $port = [int]$entry[0]; $label = [string]$entry[1]
    $inUse = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if ($inUse) { throw "Port $port is already in use by PID $($inUse[0].OwningProcess). Run with -Stop first." }
}
Step "Ports $BackendPort and $FrontendPort are free"

# .env is never committed; bootstrap it from the example for new teammates.
$envFile = Join-Path $Root ".env"
$envExample = Join-Path $Root ".env.example"
if (-not (Test-Path $envFile) -and (Test-Path $envExample)) {
    Copy-Item $envExample $envFile
    Warn "Created .env from .env.example - add your LLM_API_KEY before using /api/chat."
}

# --- dependencies ------------------------------------------------------------
if (-not $SkipInstall) {
    Step "Installing backend dependencies (uv sync)"
    Push-Location $BackendDir
    try { & $uvCmd.Source sync } finally { Pop-Location }

    if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
        Step "Installing frontend dependencies (npm install)"
        Push-Location $FrontendDir
        try { & $npmCmd.Source install } finally { Pop-Location }
    } else {
        Note "frontend/node_modules exists - skipping npm install"
    }
} else {
    Note "Skipping dependency install (-SkipInstall)"
}

# --- start services ----------------------------------------------------------
Step "Configuring local Ollama LLM ($LlmModel via $OllamaBaseUrl/v1)"
$env:LLM_PROVIDER = "openai_compatible"
$env:LLM_BASE_URL = "$OllamaBaseUrl/v1"
$env:LLM_API_KEY = "ollama"
$env:LLM_MODEL = $LlmModel
$env:VISION_MODEL = $LlmModel
$env:OLLAMA_BASE_URL = $OllamaBaseUrl

Step "Starting backend on port $BackendPort"
$backend = Start-Process -FilePath $uvCmd.Source `
    -ArgumentList @("run", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$BackendPort") `
    -WorkingDirectory $BackendDir -WindowStyle Hidden `
    -RedirectStandardOutput $BackendOut -RedirectStandardError $BackendErr -PassThru
$backend.Id | Set-Content $BackendPid

Step "Starting frontend on port $FrontendPort"
$frontend = Start-Process -FilePath $npmCmd.Source `
    -ArgumentList @("run", "dev", "--", "--host", "127.0.0.1", "--port", "$FrontendPort") `
    -WorkingDirectory $FrontendDir -WindowStyle Hidden `
    -RedirectStandardOutput $FrontendOut -RedirectStandardError $FrontendErr -PassThru
$frontend.Id | Set-Content $FrontendPid

# --- health checks -----------------------------------------------------------
Step "Waiting for backend health"
if (-not (Wait-ForHealth "http://127.0.0.1:$BackendPort/health")) {
    Get-Content $BackendErr -Tail 30
    throw "Backend did not become healthy. See $BackendErr"
}
Step "Waiting for frontend"
if (-not (Wait-ForHealth "http://127.0.0.1:$FrontendPort/")) {
    Get-Content $FrontendErr -Tail 30
    throw "Frontend did not come up. See $FrontendErr"
}

# --- optional smoke test -----------------------------------------------------
if ($Test) {
    Step "Running backend pytest suite"
    Push-Location $BackendDir
    try { & $uvCmd.Source run python -m pytest ..\tests -q --durations=10 } finally { Pop-Location }
}

# --- advisory checks ---------------------------------------------------------
foreach ($entry in @(@(11434, "Ollama (embeddings/VLM)"), @(6333, "Qdrant server"))) {
    $port = [int]$entry[0]; $label = [string]$entry[1]
    if (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
        Warn "$label is not listening on $port. CodeSense falls back to local Qdrant; embeddings will fail without Ollama."
    }
}

Write-Host ""
Write-Host "CodeSense is up:" -ForegroundColor Green
Write-Host "  Frontend  http://localhost:$FrontendPort" -ForegroundColor Green
Write-Host "  API       http://localhost:$BackendPort" -ForegroundColor Green
Write-Host "  API docs  http://localhost:$BackendPort/docs" -ForegroundColor Green
Write-Host "  LLM       $LlmModel via $OllamaBaseUrl/v1" -ForegroundColor Green
Write-Host "  Logs      $RunDir\*.log, $RunDir\*.err"
Write-Host "  Stop with: powershell -ExecutionPolicy Bypass -File .\run-local.ps1 -Stop" -ForegroundColor Green
