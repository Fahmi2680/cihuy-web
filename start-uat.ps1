# Menuju UAT F3 dengan satu perintah: .\start-uat.ps1
#
# Pilih database:
#   .\start-uat.ps1                       -> daftar database UAT, minta pilihan eksplisit
#   .\start-uat.ps1 -Database <path>       -> pakai database tertentu
#   .\start-uat.ps1 -InitDatabase          -> buat database UAT sintetis baru (eksplisit)
#   .\start-uat.ps1 -CheckMode             -> verifikasi konfigurasi tanpa membuka server
#   .\start-uat.ps1 -Stop                 -> hentikan proses yang dilacak skrip ini
#
# Keamanan: tidak me-reset/menghapus/menimpa database yang ada; tidak mematikan
# proses lain; tidak mengubah execution policy sistem; tidak menginstal dependensi.

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ConfigPath = Join-Path $RepoRoot '.f3-uat.config.json'
$DatabaseDir = Join-Path $RepoRoot '.local\uat'
$PidFile = Join-Path $DatabaseDir 'f3-uat.pids.json'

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
  foreach ($name in @('python', 'python3')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd -and $cmd.Source) { return $cmd.Source }
  }
  return $null
}

function Test-UatDatabasePath([string]$Path) {
  if (-not $Path) { return $false }
  try {
    $resolved = [System.IO.Path]::GetFullPath($Path)
    $approvedRoot = [System.IO.Path]::GetFullPath($DatabaseDir)
    return $resolved.StartsWith($approvedRoot, [System.StringComparison]::OrdinalIgnoreCase)
  } catch {
    return $false
  }
}

function Stop-TrackedProcesses {
  if (-not (Test-Path $PidFile)) { Write-Info "Tidak ada proses UAT yang dilacak."; return }
  try {
    $pids = Get-Content $PidFile -Raw | ConvertFrom-Json
    foreach ($procId in @($pids.backend, $pids.frontend)) {
      if ($procId) {
        $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
        if ($proc) { Stop-Process -Id $procId -ErrorAction SilentlyContinue; Write-Info "Menghentikan proses PID $procId." }
      }
    }
    Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
  } catch {
    Write-Warn "Gagal membaca file PID: $($_.Exception.Message)"
  }
}

if ($args -contains '-Stop') {
  Stop-TrackedProcesses
  exit 0
}

$initDatabase = $false
$explicitDatabase = $null
$checkMode = $false
$i = 0
while ($i -lt $args.Count) {
  switch ($args[$i]) {
    '-InitDatabase' { $initDatabase = $true }
    '-Database' { $i++; if ($i -ge $args.Count) { Write-Err '-Database memeriksa nilai path'; exit 1 }; $explicitDatabase = $args[$i] }
    '-CheckMode' { $checkMode = $true }
    '-Port' { $i++; if ($i -ge $args.Count) { Write-Err '-Port memeriksa nilai angka'; exit 1 }; $script:UatBackendPort = [int]$args[$i] }
    '-FrontendPort' { $i++; if ($i -ge $args.Count) { Write-Err '-FrontendPort memeriksa nilai angka'; exit 1 }; $script:UatFrontendPort = [int]$args[$i] }
    default { Write-Err "Argumen tidak dikenali: $($args[$i])"; exit 1 }
  }
  $i++
}

if (-not $script:UatBackendPort) { $script:UatBackendPort = 8781 }
if (-not $script:UatFrontendPort) { $script:UatFrontendPort = 5174 }

$python = Find-Python
if (-not $python) { Write-Err "Python tidak ditemukan. Pasang Python 3.10+ dan jalankan ulang."; exit 1 }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Write-Err "npm tidak ditemukan. Pastikan Node.js terpasang dan ada di PATH."; exit 1 }
if (-not (Test-Path (Join-Path $RepoRoot 'frontend\package.json'))) { Write-Err "Proyek frontend tidak ditemukan di $RepoRoot\frontend"; exit 1 }
Write-Info "Python: $python"

New-Item -ItemType Directory -Force -Path $DatabaseDir | Out-Null

# Pilih database: eksplisit lebih dulu, lalu konfigurasi, lalu daftar yang ada.
$database = $explicitDatabase
if (-not $database) {
  if (Test-Path $ConfigPath) {
    try {
      $config = Get-Content $ConfigPath -Raw | ConvertFrom-Json
      if ($config.uatDatabase) { $database = [string]$config.uatDatabase }
    } catch {
      Write-Err "File konfigurasi tidak valid: $ConfigPath"
      exit 1
    }
  }
}
if (-not $database) {
  $existing = Get-ChildItem -Path $DatabaseDir -Filter *.sqlite -File -ErrorAction SilentlyContinue |
    Sort-Object Name
  if ($existing.Count -eq 0) {
    if (-not $initDatabase) {
      Write-Err "Belum ada database UAT. Buat yang baru secara eksplisit:"
      Write-Err "  .\start-uat.ps1 -InitDatabase"
      exit 1
    }
    $database = Join-Path $DatabaseDir ('uat-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.sqlite')
    New-Item -ItemType File -Path $database -Force | Out-Null
    Write-Info "Membuat database UAT baru: $database"
  } elseif ($existing.Count -eq 1) {
    $database = $existing[0].FullName
    Write-Info "Memakai database UAT yang ada: $database"
  } else {
    Write-Err "Terdapat lebih dari satu database UAT. Pilih satu secara eksplisit (tidak memilih yang terbaru otomatis):"
    for ($k = 0; $k -lt $existing.Count; $k++) {
      Write-Host ("  [{0}] {1}" -f ($k + 1), $existing[$k].FullName)
    }
    $choice = Read-Host "Masukkan nomor database (1-$($existing.Count))"
    $index = 0
    if ([int]::TryParse($choice, [ref]$index) -and $index -ge 1 -and $index -le $existing.Count) {
      $database = $existing[$index - 1].FullName
    } else {
      Write-Err "Pilihan tidak valid."
      exit 1
    }
  }
}

if (-not (Test-UatDatabasePath $database)) {
  Write-Err "Path database harus berada di bawah $DatabaseDir"
  exit 1
}
$resolvedDb = [System.IO.Path]::GetFullPath($database)
if ((Test-Path $resolvedDb) -and (Get-Item $resolvedDb).Length -le 0 -and -not $initDatabase) {
  Write-Err "Database kosong, bukan UAT yang valid: $resolvedDb"
  exit 1
}
if (-not (Test-Path $resolvedDb)) {
  if (-not $initDatabase) {
    Write-Err "Database tidak ditemukan: $resolvedDb"
    Write-Err "Gunakan -InitDatabase untuk membuat database UAT baru."
    exit 1
  }
}
# Penyiapan skema/seed dilakukan oleh backend saat start, bukan dibuat kosong di sini.

# Simpan pilihan untuk skrip backend/frontend (file ini diabaikan Git).
$config = [ordered]@{
  uatDatabase = $resolvedDb
  backendPort = $script:UatBackendPort
  frontendPort = $script:UatFrontendPort
  backendTarget = "http://127.0.0.1:$($script:UatBackendPort)"
}
[System.IO.File]::WriteAllText($ConfigPath, ($config | ConvertTo-Json), (New-Object System.Text.UTF8Encoding($false)))
Write-Info "Konfigurasi disimpan: $ConfigPath"

if (-not (Test-PortFree $script:UatBackendPort)) {
  Write-Err "Port $($script:UatBackendPort) sedang digunakan. Tidak mematikan proses lain."
  Write-PortOwner $script:UatBackendPort
  exit 1
}
if (-not (Test-PortFree $script:UatFrontendPort)) {
  Write-Err "Port $($script:UatFrontendPort) sedang digunakan. Tidak mematikan proses lain."
  Write-PortOwner $script:UatFrontendPort
  exit 1
}
if ($checkMode) {
  Write-Info "CheckMode: konfigurasi, dependensi, port, dan database valid."
  exit 0
}

$backendArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $RepoRoot 'start-backend.ps1'), '-Database', $resolvedDb, '-Port', $script:UatBackendPort)
if ($initDatabase) { $backendArgs += '-InitDatabase' }
$backendWindow = Start-Process powershell -ArgumentList $backendArgs -PassThru
$frontendWindow = Start-Process powershell -ArgumentList @(
  '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $RepoRoot 'start-frontend.ps1')
) -PassThru
try {
  $pidJson = @{ backend = $backendWindow.Id; frontend = $frontendWindow.Id } | ConvertTo-Json
  [System.IO.File]::WriteAllText($PidFile, $pidJson, (New-Object System.Text.UTF8Encoding($false)))
} catch {
  Write-Warn "Gagal menulis file PID; mode -Stop tidak dapat menghentikan proses ini: $($_.Exception.Message)"
}

Write-Info "Menunggu backend siap di http://127.0.0.1:$($script:UatBackendPort) ..."
$ready = $false
for ($n = 0; $n -lt 60; $n++) {
  try {
    $response = Invoke-WebRequest -Uri "http://127.0.0.1:$($script:UatBackendPort)/api/csrf-token" -Method GET -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
    if ($response.StatusCode -eq 200) { $ready = $true; break }
  } catch {
    Start-Sleep -Milliseconds 500
  }
}
if (-not $ready) {
  Write-Err "Backend tidak merespons dalam 30 detik. Cek terminal backend; skrip ini tidak menutup prosesnya."
  exit 1
}

Write-Info "Backend siap: http://127.0.0.1:$($script:UatBackendPort)"
Write-Info "Frontend: http://localhost:$($script:UatFrontendPort)"
Write-Info "Database: $resolvedDb"
Write-Info "Tutup kedua terminal atau jalankan .\start-uat.ps1 -Stop untuk menghentikan."
Write-Info "Menunggu ...; tekan Ctrl+C untuk menghentikan proses yang dipantau."
try {
  Wait-Process -Id $backendWindow.Id, $frontendWindow.Id
} catch {
  Write-Warn "Proses berhenti atau tidak dapat dipantau: $($_.Exception.Message)"
} finally {
  Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}
