# Script frontend UAT untuk F3.
# Dipanggil langsung: .\start-frontend.ps1
# Atau oleh .\start-uat.ps1 untuk membuka frontend di terminal terpisah.
# Menggunakan target backend UAT dan port 5174 (bukan 5173 pengembangan).

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ConfigPath = Join-Path $RepoRoot '.f3-uat.config.json'
$FrontendDir = Join-Path $RepoRoot 'frontend'

function Write-Info($message) { Write-Host $message -ForegroundColor Cyan }
function Write-Err($message) { Write-Host $message -ForegroundColor Red }

function Test-PortFree([int]$Port) {
  $listener = $null
  try {
    $listener = [System.Net.Sockets.TcpListener]::new([System.Net.IPAddress]::Loopback, $Port)
    $listener.Start()
    return $true
  } catch {
    return $false
  } finally {
    if ($listener) { $listener.Stop() }
  }
}


function Write-PortOwner([int]$Port) {
  try {
    $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
      $p = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
      if ($p) { Write-Host "  Pemilik port $Port`: PID $($p.Id), $($p.ProcessName), $($p.Path)" -ForegroundColor DarkYellow }
    }
  } catch {
    Write-Host "  (pemilik port $Port tidak dapat dibaca)" -ForegroundColor DarkYellow
  }
}

$frontendPort = 5174
$backendTarget = 'http://127.0.0.1:8781'
if (Test-Path $ConfigPath) {
  try {
    $config = Get-Content $ConfigPath -Raw | ConvertFrom-Json
    if ($config.frontendPort) { $frontendPort = [int]$config.frontendPort }
    if ($config.backendTarget) { $backendTarget = [string]$config.backendTarget }
  } catch {
    Write-Err "File konfigurasi tidak valid: $ConfigPath"
    exit 1
  }
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
  Write-Err "npm tidak ditemukan. Pastikan Node.js terpasang dan ada di PATH."
  exit 1
}
if (-not (Test-Path (Join-Path $FrontendDir 'package.json'))) {
  Write-Err "Frontend tidak ditemukan di $FrontendDir"
  exit 1
}
if (-not (Test-PortFree $frontendPort)) {
  Write-Err "Port $frontendPort sedang digunakan oleh proses lain. Tidak mematikan proses tersebut."
  Write-PortOwner $frontendPort
  exit 1
}

$env:CIHUY_BACKEND_TARGET = $backendTarget
Write-Info "Frontend UAT di http://localhost:$frontendPort"
Write-Info "Backend target: $backendTarget"
Write-Info "Tekan Ctrl+C untuk menghentikan frontend."
Set-Location $FrontendDir
# Vite menahan lock per-proyek; UAT boleh berjalan bersama server dev biasa
# pada port lain, sehingga lock dilewati untuk instans UAT.
& npm run dev -- --host 0.0.0.0 --port $frontendPort --strictPort --bypass-lock
exit $LASTEXITCODE
