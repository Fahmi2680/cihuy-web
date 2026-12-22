# Start/stop the isolated 2026 manual-testing environment.
# Usage:
#   .\start-testing.ps1              -> start backend (8802) and frontend (5195)
#   .\start-testing.ps1 -CheckMode   -> validate database, ports, dependencies
#   .\start-testing.ps1 -Seed        -> force reseed the isolated testing database
#   .\start-testing.ps1 -ResetPassword -> rotate owner/kasir password without wiping data
#   .\start-testing.ps1 -Stop        -> stop processes tracked by this script
# If the testing database is missing (clean checkout), start-testing.ps1 seeds it
# automatically and prints the generated credentials from
# .local/testing/seed-credentials.txt. No password is hardcoded.
# This script never touches .local/demo, .local/uat, or operational ports.

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$TestingDir = Join-Path $RepoRoot '.local\testing'
$DbPath = Join-Path $TestingDir 'cihuy-testing-2026.sqlite'
$PidFile = Join-Path $TestingDir 'testing.pids.json'
$LogDir = Join-Path $TestingDir 'logs'
$BackendPort = 8802
$FrontendPort = 5195
$AllowedOrigins = "http://localhost:$FrontendPort,http://127.0.0.1:$FrontendPort"
$BackendTarget = "http://127.0.0.1:$BackendPort"

function Write-Info($message) { Write-Host $message -ForegroundColor Cyan }
function Write-Warn($message) { Write-Host $message -ForegroundColor Yellow }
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

function Find-Python([switch]$RequirePillow) {
  $candidates = @()
  if ($env:CIHUY_PYTHON) { $candidates += $env:CIHUY_PYTHON }
  foreach ($name in @('python3', 'python')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd -and $cmd.Source) { $candidates += $cmd.Source }
  }
  foreach ($candidate in $candidates) {
    try {
      $version = & $candidate -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
      if ($LASTEXITCODE -ne 0 -or $version -notmatch '^3\.') { continue }
      if ($RequirePillow) {
        & $candidate -c "import PIL" 2>$null
        if ($LASTEXITCODE -ne 0) { continue }
      }
      return $candidate
    } catch { }
  }
  return $null
}

function New-TrackedEntry($Process) {
  $p = Get-Process -Id $Process.Id -ErrorAction SilentlyContinue
  if (-not $p) { return $null }
  return [ordered]@{
    pid = [int]$p.Id
    name = $p.ProcessName
    startTimeUtc = $p.StartTime.ToUniversalTime().ToString('o')
  }
}

function Write-PidFile($BackendEntry, $FrontendEntry) {
  $data = [ordered]@{}
  if ($BackendEntry) { $data['backend'] = $BackendEntry }
  if ($FrontendEntry) { $data['frontend'] = $FrontendEntry }
  [System.IO.File]::WriteAllText($PidFile, ($data | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))
}

function Stop-TrackedProcesses {
  if (-not (Test-Path $PidFile)) { Write-Info "Tidak ada proses testing yang dilacak."; return }
  $data = $null
  try { $data = Get-Content $PidFile -Raw | ConvertFrom-Json } catch { Write-Warn "Gagal membaca PID file."; return }
  foreach ($role in @('backend', 'frontend')) {
    $entry = $data.$role
    if (-not $entry) { continue }
    $procId = [int]$entry.pid
    $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if (-not $proc) { Write-Info "Proses $role PID $procId sudah berhenti."; continue }
    $verified = $false
    try {
      $expectedStart = [datetime]::Parse([string]$entry.startTimeUtc).ToUniversalTime()
      $verified = ($proc.ProcessName -eq [string]$entry.name) -and ($proc.StartTime.ToUniversalTime().Ticks -eq $expectedStart.Ticks)
    } catch { $verified = $false }
    if (-not $verified) {
      Write-Warn "PID $procId untuk $role tidak cocok dengan catatan; dilewati."
      continue
    }
    Write-Info "Menghentikan pohon proses $role PID $procId ($($proc.ProcessName))..."
    try { & taskkill.exe /PID $procId /T /F 2>$null | Out-Null } catch { Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue }
  }
  Start-Sleep -Seconds 2
  foreach ($port in @($BackendPort, $FrontendPort)) {
    if (Test-PortFree $port) { Write-Info "Port $port sudah bebas." } else { Write-Warn "Port $port masih terikat:"; Write-PortOwner $port }
  }
  Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

$stop = ($args -contains '-Stop')
$checkMode = ($args -contains '-CheckMode')
$forceSeed = ($args -contains '-Seed')
$resetPassword = ($args -contains '-ResetPassword')
if ($stop) { Stop-TrackedProcesses; exit 0 }

$python = Find-Python
if (-not $python) { Write-Err "Python tidak ditemukan."; exit 1 }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Write-Err "npm tidak ditemukan."; exit 1 }
if (-not (Test-Path (Join-Path $RepoRoot 'frontend\package.json'))) { Write-Err "Frontend tidak ditemukan."; exit 1 }

$seedScript = Join-Path $RepoRoot 'scripts\seed_testing_2026.py'
if ($resetPassword) {
  if (-not (Test-Path $DbPath)) { Write-Err "Database testing tidak ada: $DbPath"; exit 1 }
  $pythonReset = Find-Python -RequirePillow
  if (-not $pythonReset) { Write-Err "Python dengan Pillow tidak ditemukan untuk reset password. Set CIHUY_PYTHON."; exit 1 }
  if (-not (Test-Path $seedScript)) { Write-Err "Script seed tidak ditemukan: $seedScript"; exit 1 }
  Write-Info "Mereset password owner/kasir tanpa menghapus data testing..."
  & $pythonReset $seedScript --db $DbPath --reset-passwords
  if ($LASTEXITCODE -ne 0) { Write-Err "Reset password gagal."; exit 1 }
  $creds = Join-Path $TestingDir 'seed-credentials.txt'
  if (Test-Path $creds) {
    Write-Info "Kredensial testing dihasilkan (file lokal, bukan hardcoded):"
    Get-Content $creds | ForEach-Object { Write-Info "  $_" }
  }
  exit 0
}

$needsSeed = (-not (Test-Path $DbPath)) -or ($forceSeed -and (Test-Path $DbPath))
if ($needsSeed) {
  if ($forceSeed -and (Test-Path $DbPath)) {
    Write-Warn "Database testing sudah ada. -Seed akan menghapus dan membuat ulang data testing."
    $answer = Read-Host "Ketik RESET untuk menghapus dan membuat ulang database testing"
    if ($answer -cne 'RESET') {
      Write-Err "Dibatalkan; database testing tidak diubah."
      exit 1
    }
  }
  Write-Info "Database testing belum ada atau diminta reseed; men-generate data sintetis..."
  $pythonSeed = Find-Python -RequirePillow
  if (-not $pythonSeed) { Write-Err "Python dengan Pillow tidak ditemukan untuk seed. Set CIHUY_PYTHON."; exit 1 }
  if (-not (Test-Path $seedScript)) { Write-Err "Script seed tidak ditemukan: $seedScript"; exit 1 }
  $seedArgs = @($seedScript, '--db', $DbPath)
  if ($forceSeed) { $seedArgs += '--force' }
  & $pythonSeed @seedArgs
  if ($LASTEXITCODE -ne 0) { Write-Err "Seed database testing gagal."; exit 1 }
  $creds = Join-Path $TestingDir 'seed-credentials.txt'
  if (Test-Path $creds) {
    Write-Info "Kredensial testing dihasilkan (file lokal, bukan hardcoded):"
    Get-Content $creds | ForEach-Object { Write-Info "  $_" }
  }
}
$dbVersion = & $python -c "import sqlite3,sys; d=sqlite3.connect(sys.argv[1]); print(d.execute('pragma user_version').fetchone()[0]); d.close()" $DbPath 2>$null
if ($LASTEXITCODE -ne 0 -or [string]$dbVersion -ne '7') {
  Write-Err "Database testing tidak valid atau bukan schema v7: $DbPath (versi=$dbVersion)"
  exit 1
}
if (-not (Test-PortFree $BackendPort)) { Write-Err "Port $BackendPort sedang digunakan."; Write-PortOwner $BackendPort; exit 1 }
if (-not (Test-PortFree $FrontendPort)) { Write-Err "Port $FrontendPort sedang digunakan."; Write-PortOwner $FrontendPort; exit 1 }
if ($checkMode) {
  Write-Info "CheckMode: database, dependency, dan port testing valid."
  Write-Info "Database: $DbPath"
  Write-Info "Backend: $BackendTarget | Frontend: http://localhost:$FrontendPort"
  exit 0
}

New-Item -ItemType Directory -Force -Path $TestingDir | Out-Null
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$BackendOutLog = Join-Path $LogDir 'backend.out.log'
$BackendErrLog = Join-Path $LogDir 'backend.err.log'
$FrontendOutLog = Join-Path $LogDir 'frontend.out.log'
$FrontendErrLog = Join-Path $LogDir 'frontend.err.log'
Remove-Item $BackendOutLog, $BackendErrLog, $FrontendOutLog, $FrontendErrLog -Force -ErrorAction SilentlyContinue
$env:CIHUY_DB_PATH = $DbPath
$env:CIHUY_BACKEND_PORT = [string]$BackendPort
$env:CIHUY_DEV_MODE = 'false'
$env:CIHUY_TEST_MODE = 'false'
$env:CIHUY_ALLOWED_ORIGINS = $AllowedOrigins

$backendWindow = Start-Process powershell -PassThru -WorkingDirectory $RepoRoot -ArgumentList @(
  '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', "& '$python' -m backend.server --port $BackendPort --db '$DbPath'"
) -RedirectStandardOutput $BackendOutLog -RedirectStandardError $BackendErrLog
$backendEntry = New-TrackedEntry $backendWindow
Write-PidFile $backendEntry $null

Write-Info "Menunggu backend testing di $BackendTarget ..."
$ready = $false
for ($n = 0; $n -lt 60; $n++) {
  try {
    $response = Invoke-WebRequest -Uri "$BackendTarget/api/csrf-token" -Method GET -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
    if ($response.StatusCode -eq 200) { $ready = $true; break }
  } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $ready) {
  Write-Err "Backend testing tidak merespons. Log backend:"
  foreach ($log in @($BackendOutLog, $BackendErrLog)) {
    if (Test-Path $log) { Write-Host "--- $log ---"; Get-Content $log -Tail 40 | ForEach-Object { Write-Host $_ } }
  }
  exit 1
}

$env:CIHUY_BACKEND_TARGET = $BackendTarget
$frontendWindow = Start-Process powershell -PassThru -WorkingDirectory (Join-Path $RepoRoot 'frontend') -ArgumentList @(
  '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', "npm run dev -- --host 0.0.0.0 --port $FrontendPort --strictPort --bypass-lock"
) -RedirectStandardOutput $FrontendOutLog -RedirectStandardError $FrontendErrLog
$frontendEntry = New-TrackedEntry $frontendWindow
Write-PidFile $backendEntry $frontendEntry

Write-Info "Menunggu frontend testing di http://localhost:$FrontendPort ..."
$frontendReady = $false
for ($n = 0; $n -lt 60; $n++) {
  try {
    $front = Invoke-WebRequest -Uri "http://127.0.0.1:$FrontendPort/" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
    if ($front.StatusCode -eq 200) { $frontendReady = $true; break }
  } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $frontendReady) {
  Write-Err "Frontend testing tidak merespons. Log frontend:"
  foreach ($log in @($FrontendOutLog, $FrontendErrLog)) {
    if (Test-Path $log) { Write-Host "--- $log ---"; Get-Content $log -Tail 40 | ForEach-Object { Write-Host $_ } }
  }
  exit 1
}

$proxyReady = $false
for ($n = 0; $n -lt 30; $n++) {
  try {
    $proxied = Invoke-WebRequest -Uri "http://127.0.0.1:$FrontendPort/api/csrf-token" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
    if ($proxied.StatusCode -eq 200) { $proxyReady = $true; break }
  } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $proxyReady) { Write-Err "Proxy API frontend testing tidak merespons."; exit 1 }

Write-Info "Testing siap."
Write-Info "Frontend: http://localhost:$FrontendPort (mobile: http://<IP-PC>:$FrontendPort)"
Write-Info "Backend: $BackendTarget"
Write-Info "Database: $DbPath"
Write-Info "Hentikan dengan: .\start-testing.ps1 -Stop"
Write-Info "Menunggu ...; tekan Ctrl+C untuk menghentikan pemantauan."
try { Wait-Process -Id $backendWindow.Id, $frontendWindow.Id } catch { Write-Warn $_.Exception.Message }
