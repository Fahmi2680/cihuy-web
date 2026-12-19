# Script pembangun backend UAT untuk F3.
# Dipanggil langsung: .\start-backend.ps1 [-Database <path>] [-InitDatabase]
# Atau oleh .\start-uat.ps1 untuk membuka backend di terminal terpisah.
# Tidak mengubah execution policy sistem, tidak menginstal dependensi, dan tidak
# pernah me-reset atau menimpa database yang sudah ada.

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ConfigPath = Join-Path $RepoRoot '.f3-uat.config.json'
$DatabaseDir = Join-Path $RepoRoot '.local\uat'
$TestDatabaseDir = Join-Path $RepoRoot '.local\test'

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

function Find-Python {
  foreach ($name in @('python3', 'python')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd -and $cmd.Source) { return $cmd.Source }
  }
  return $null
}

function Read-Config {
  if (-not (Test-Path $ConfigPath)) { return $null }
  try {
    return Get-Content $ConfigPath -Raw | ConvertFrom-Json
  } catch {
    Write-Err "File konfigurasi tidak valid: $ConfigPath"
    exit 1
  }
}

$database = $null
$initDatabase = $false
$UatBackendPort = 0
$allowedOrigins = $null
$i = 0
while ($i -lt $args.Count) {
  switch ($args[$i]) {
    '-Database' { $i++; if ($i -ge $args.Count) { Write-Err '-Database memeriksa nilai path'; exit 1 }; $database = $args[$i] }
    '-InitDatabase' { $initDatabase = $true }
    '-Port' { $i++; if ($i -ge $args.Count) { Write-Err '-Port memeriksa nilai angka'; exit 1 }; $UatBackendPort = [int]$args[$i] }
    '-AllowedOrigins' { $i++; if ($i -ge $args.Count) { Write-Err '-AllowedOrigins memeriksa nilai daftar'; exit 1 }; $allowedOrigins = $args[$i] }
    default { Write-Err "Argumen tidak dikenali: $($args[$i])"; exit 1 }
  }
  $i++
}

if ($UatBackendPort -le 0) {
  $config = Read-Config
  if ($config -and $config.backendPort) { $UatBackendPort = [int]$config.backendPort } else { $UatBackendPort = 8781 }
}
if (-not $allowedOrigins) {
  $config = Read-Config
  if ($config -and $config.allowedOrigins) { $allowedOrigins = [string]$config.allowedOrigins }
}
if (-not $allowedOrigins) { $allowedOrigins = 'http://localhost:5174,http://127.0.0.1:5174' }

$python = Find-Python
if (-not $python) { Write-Err "Python tidak ditemukan. Pasang Python 3.10+ dan jalankan ulang."; exit 1 }
Write-Info "Python: $python"

if (-not $database) {
  $config = Read-Config
  if ($config -and $config.uatDatabase) { $database = [string]$config.uatDatabase }
}
if (-not $database) {
  Write-Err "Belum ada database UAT terpilih."
  Write-Err "Jalankan .\start-uat.ps1 -InitDatabase untuk membuat database sintetis UAT baru,"
  Write-Err "atau .\start-uat.ps1 untuk memilih database UAT yang ada."
  exit 1
}

$resolved = [System.IO.Path]::GetFullPath($database)
$leaf = [System.IO.Path]::GetFileName($resolved)
$approved = $false
foreach ($root in @($DatabaseDir, $TestDatabaseDir)) {
  $rootFull = [System.IO.Path]::GetFullPath($root).TrimEnd('\', '/') + '\'
  if ($resolved.StartsWith($rootFull, [System.StringComparison]::OrdinalIgnoreCase)) {
    if ($root -eq $TestDatabaseDir) {
      $approved = (($leaf -like 'f3-uat-*.sqlite') -or ($leaf -like 'f3-uat-*.db'))
    } else {
      $approved = (($leaf -like '*.sqlite') -or ($leaf -like '*.db'))
    }
    break
  }
}
if (-not $approved) {
  Write-Err "Path database harus berada di .local/uat/*.sqlite atau database UAT manual .local/test/f3-uat-*.sqlite: $resolved"
  exit 1
}

if (Test-Path $resolved) {
  if ((Get-Item $resolved).Length -le 0 -and -not $initDatabase) {
    Write-Err "Database kosong, bukan UAT yang valid: $resolved"
    exit 1
  }
  Write-Info "Memakai database UAT: $resolved"
} elseif ($initDatabase) {
  Write-Info "Membuat database UAT baru: $resolved"
} else {
  Write-Err "Database UAT tidak ditemukan: $resolved"
  Write-Err "Buat database baru secara eksplisit dengan -InitDatabase."
  exit 1
}

if (-not (Test-PortFree $UatBackendPort)) {
  Write-Err "Port $UatBackendPort sedang digunakan oleh proses lain. Tidak mematikan proses tersebut."
  Write-PortOwner $UatBackendPort
  exit 1
}

$env:CIHUY_DB_PATH = $resolved
$env:CIHUY_BACKEND_PORT = [string]$UatBackendPort
$env:CIHUY_DEV_MODE = 'true'
$env:CIHUY_TEST_MODE = 'false'
$env:CIHUY_ALLOWED_ORIGINS = $allowedOrigins

Write-Info "Backend UAT di http://127.0.0.1:$UatBackendPort"
Write-Info "Database: $resolved"
Write-Info "Tekan Ctrl+C untuk menghentikan backend."
Set-Location $RepoRoot
& $python -m backend.server --port $UatBackendPort --db $resolved
exit $LASTEXITCODE
