# Menuju UAT F3 dengan satu perintah: .\start-uat.ps1
#
# Pilih database:
#   .\start-uat.ps1                       -> daftar database UAT, minta pilihan eksplisit
#   .\start-uat.ps1 -Database <path>       -> pakai database UAT eksplisit (.local/uat, atau manual .local/test/f3-uat-*.sqlite)
#   .\start-uat.ps1 -ImportDatabase <path> -> impor salinan aman dari database manual ke .local/uat (asli tidak diubah)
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
$TestDatabaseDir = Join-Path $RepoRoot '.local\test'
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
  foreach ($name in @('python3', 'python')) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cmd -and $cmd.Source) { return $cmd.Source }
  }
  return $null
}

function Test-ApprovedUatDatabasePath([string]$Path) {
  if (-not $Path) { return $false }
  try {
    $resolved = [System.IO.Path]::GetFullPath($Path)
    $leaf = [System.IO.Path]::GetFileName($resolved)
    foreach ($root in @($DatabaseDir, $TestDatabaseDir)) {
      $rootFull = [System.IO.Path]::GetFullPath($root).TrimEnd('\', '/') + '\'
      if ($resolved.StartsWith($rootFull, [System.StringComparison]::OrdinalIgnoreCase)) {
        if ($root -eq $TestDatabaseDir) {
          # Hanya database UAT manual lama, bukan database regresi otomatis di .local/test.
          return (($leaf -like 'f3-uat-*.sqlite') -or ($leaf -like 'f3-uat-*.db'))
        }
        return (($leaf -like '*.sqlite') -or ($leaf -like '*.db'))
      }
    }
    return $false
  } catch {
    return $false
  }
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
  $json = $data | ConvertTo-Json -Depth 4
  [System.IO.File]::WriteAllText($PidFile, $json, (New-Object System.Text.UTF8Encoding($false)))
}

function Stop-TrackedProcesses {
  if (-not (Test-Path $PidFile)) { Write-Info "Tidak ada proses UAT yang dilacak."; return }
  $data = $null
  try {
    $data = Get-Content $PidFile -Raw | ConvertFrom-Json
  } catch {
    Write-Warn "Gagal membaca file PID: $($_.Exception.Message)"
    return
  }
  $portsToCheck = @()
  if (Test-Path $ConfigPath) {
    try {
      $cfg = Get-Content $ConfigPath -Raw | ConvertFrom-Json
      if ($cfg.backendPort) { $portsToCheck += [int]$cfg.backendPort }
      if ($cfg.frontendPort) { $portsToCheck += [int]$cfg.frontendPort }
    } catch { }
  }
  if ($portsToCheck.Count -eq 0) { $portsToCheck = @(8781, 5174) }
  foreach ($role in @('backend', 'frontend')) {
    $entry = $data.$role
    if (-not $entry) { continue }
    if ($entry -is [int] -or $entry -is [long]) {
      Write-Warn "Entri PID lama $role ($entry) tidak terverifikasi identitas; tidak dihentikan. Tutup terminal jendela proses itu secara manual."
      continue
    }
    $procId = [int]$entry.pid
    $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if (-not $proc) { Write-Info "Proses $role PID $procId sudah berhenti."; continue }
    $verified = $false
    try {
      $expectedStart = [datetime]::Parse([string]$entry.startTimeUtc).ToUniversalTime()
      $verified = ($proc.ProcessName -eq [string]$entry.name) -and ($proc.StartTime.ToUniversalTime().Ticks -eq $expectedStart.Ticks)
    } catch {
      $verified = $false
    }
    if (-not $verified) {
      Write-Warn "PID $procId untuk $role tidak cocok dengan catatan (kemungkinan PID dipakai ulang); dilewati dan tidak dihentikan."
      continue
    }
    Write-Info "Menghentikan pohon proses $role PID $procId ($($proc.ProcessName))..."
    try {
      & taskkill.exe /PID $procId /T /F 2>$null | Out-Null
    } catch {
      Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
    }
  }
  Start-Sleep -Seconds 2
  foreach ($port in ($portsToCheck | Select-Object -Unique)) {
    if (Test-PortFree $port) {
      Write-Info "Port $port sudah bebas."
    } else {
      Write-Warn "Port $port masih terikat (proses lain atau belum berhenti penuh):"
      Write-PortOwner $port
    }
  }
  Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
}

if ($args -contains '-Stop') {
  Stop-TrackedProcesses
  exit 0
}

$initDatabase = $false
$explicitDatabase = $null
$importDatabase = $null
$checkMode = $false
$i = 0
while ($i -lt $args.Count) {
  switch ($args[$i]) {
    '-InitDatabase' { $initDatabase = $true }
    '-Database' { $i++; if ($i -ge $args.Count) { Write-Err '-Database memeriksa nilai path'; exit 1 }; $explicitDatabase = $args[$i] }
    '-ImportDatabase' { $i++; if ($i -ge $args.Count) { Write-Err '-ImportDatabase memeriksa nilai path'; exit 1 }; $importDatabase = $args[$i] }
    '-CheckMode' { $checkMode = $true }
    '-Port' { $i++; if ($i -ge $args.Count) { Write-Err '-Port memeriksa nilai angka'; exit 1 }; $script:UatBackendPort = [int]$args[$i] }
    '-FrontendPort' { $i++; if ($i -ge $args.Count) { Write-Err '-FrontendPort memeriksa nilai angka'; exit 1 }; $script:UatFrontendPort = [int]$args[$i] }
    default { Write-Err "Argumen tidak dikenali: $($args[$i])"; exit 1 }
  }
  $i++
}

if (-not $script:UatBackendPort -or -not $script:UatFrontendPort) {
  $existingConfig = $null
  if (Test-Path $ConfigPath) {
    try { $existingConfig = Get-Content $ConfigPath -Raw | ConvertFrom-Json } catch { }
  }
  if (-not $script:UatBackendPort) {
    if ($existingConfig -and $existingConfig.backendPort) { $script:UatBackendPort = [int]$existingConfig.backendPort } else { $script:UatBackendPort = 8781 }
  }
  if (-not $script:UatFrontendPort) {
    if ($existingConfig -and $existingConfig.frontendPort) { $script:UatFrontendPort = [int]$existingConfig.frontendPort } else { $script:UatFrontendPort = 5174 }
  }
}

$python = Find-Python
if (-not $python) { Write-Err "Python tidak ditemukan. Pasang Python 3.10+ dan jalankan ulang."; exit 1 }
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Write-Err "npm tidak ditemukan. Pastikan Node.js terpasang dan ada di PATH."; exit 1 }
if (-not (Test-Path (Join-Path $RepoRoot 'frontend\package.json'))) { Write-Err "Proyek frontend tidak ditemukan di $RepoRoot\frontend"; exit 1 }
Write-Info "Python: $python"

New-Item -ItemType Directory -Force -Path $DatabaseDir | Out-Null

# Pilih database: impor eksplisit lebih dulu, lalu -Database, lalu konfigurasi, lalu daftar .local/uat.
$database = $null
if ($importDatabase) {
  if ($explicitDatabase) { Write-Err '-Database dan -ImportDatabase tidak dapat dipakai bersamaan.'; exit 1 }
  if (-not (Test-ApprovedUatDatabasePath $importDatabase)) {
    Write-Err "Path impor harus database UAT manual yang disetujui (.local/uat/*.sqlite atau .local/test/f3-uat-*.sqlite): $importDatabase"
    exit 1
  }
  $importSource = [System.IO.Path]::GetFullPath($importDatabase)
  if (-not (Test-Path $importSource)) { Write-Err "Database sumber impor tidak ditemukan: $importSource"; exit 1 }
  $importDest = Join-Path $DatabaseDir ('f3-uat-imported-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.sqlite')
  if (Test-Path $importDest) { Write-Err "Tujuan impor sudah ada, tidak menimpa: $importDest"; exit 1 }
  $env:CIHUY_IMPORT_SRC = $importSource
  $env:CIHUY_IMPORT_DST = $importDest
  $importScript = Join-Path $DatabaseDir '_import_db.py'
  $importCode = @'
import os, sqlite3
src = sqlite3.connect("file:" + os.environ["CIHUY_IMPORT_SRC"].replace("\\", "/") + "?mode=ro", uri=True)
dst = sqlite3.connect(os.environ["CIHUY_IMPORT_DST"])
try:
    src.backup(dst)
    dst.commit()
    print(dst.execute("pragma integrity_check").fetchone()[0])
finally:
    dst.close()
    src.close()
'@
  [System.IO.File]::WriteAllText($importScript, $importCode, (New-Object System.Text.UTF8Encoding($false)))
  $importOut = & $python $importScript
  if ($LASTEXITCODE -ne 0 -or (($importOut | Select-Object -Last 1) -ne 'ok')) {
    Remove-Item $importDest -Force -ErrorAction SilentlyContinue
    Write-Err "Impor database gagal (integrity_check tidak ok). Asli tidak diubah."
    exit 1
  }
  Write-Info "Impor database UAT selesai: $importSource -> $importDest (asli tidak diubah)"
  $database = $importDest
} elseif ($explicitDatabase) {
  $database = $explicitDatabase
}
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
      Write-Err "Belum ada database UAT di .local/uat. Buat yang baru secara eksplisit:"
      Write-Err "  .\start-uat.ps1 -InitDatabase"
      Write-Err "Atau lanjutkan database manual lama secara eksplisit:"
      Write-Err "  .\start-uat.ps1 -Database .local\test\f3-uat-<nama>.sqlite"
      Write-Err "  .\start-uat.ps1 -ImportDatabase .local\test\f3-uat-<nama>.sqlite"
      exit 1
    }
    $database = Join-Path $DatabaseDir ('uat-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.sqlite')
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

if (-not (Test-ApprovedUatDatabasePath $database)) {
  Write-Err "Path database harus berada di .local/uat/*.sqlite atau database UAT manual .local/test/f3-uat-*.sqlite: $database"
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
# Allowed origins diturunkan dari port frontend yang benar-benar dipilih.
$allowedOrigins = "http://localhost:$($script:UatFrontendPort),http://127.0.0.1:$($script:UatFrontendPort)"
$config = [ordered]@{
  uatDatabase = $resolvedDb
  backendPort = $script:UatBackendPort
  frontendPort = $script:UatFrontendPort
  backendTarget = "http://127.0.0.1:$($script:UatBackendPort)"
  allowedOrigins = $allowedOrigins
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

$backendArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $RepoRoot 'start-backend.ps1'), '-Database', $resolvedDb, '-Port', $script:UatBackendPort, '-AllowedOrigins', $allowedOrigins)
if ($initDatabase) { $backendArgs += '-InitDatabase' }
$backendWindow = Start-Process powershell -ArgumentList $backendArgs -PassThru
$backendEntry = New-TrackedEntry $backendWindow
try {
  Write-PidFile $backendEntry $null
} catch {
  Write-Warn "Gagal menulis file PID backend; mode -Stop tidak dapat menghentikan proses ini: $($_.Exception.Message)"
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

$frontendWindow = Start-Process powershell -ArgumentList @(
  '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $RepoRoot 'start-frontend.ps1')
) -PassThru
$frontendEntry = New-TrackedEntry $frontendWindow
try {
  Write-PidFile $backendEntry $frontendEntry
} catch {
  Write-Warn "Gagal memperbarui file PID frontend; mode -Stop tidak dapat menghentikan frontend ini: $($_.Exception.Message)"
}

Write-Info "Menunggu frontend siap di http://127.0.0.1:$($script:UatFrontendPort) ..."
$frontendReady = $false
for ($n = 0; $n -lt 60; $n++) {
  try {
    $front = Invoke-WebRequest -Uri "http://127.0.0.1:$($script:UatFrontendPort)/" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
    if ($front.StatusCode -eq 200) { $frontendReady = $true; break }
  } catch {
    Start-Sleep -Milliseconds 500
  }
}
if (-not $frontendReady) {
  Write-Err "Frontend tidak merespons dalam 30 detik. Cek terminal frontend; backend dibiarkan berjalan untuk diagnosis dan dapat dihentikan dengan .\start-uat.ps1 -Stop."
  exit 1
}
$proxyReady = $false
for ($n = 0; $n -lt 20; $n++) {
  try {
    $proxied = Invoke-WebRequest -Uri "http://127.0.0.1:$($script:UatFrontendPort)/api/csrf-token" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
    if ($proxied.StatusCode -eq 200) { $proxyReady = $true; break }
  } catch {
    Start-Sleep -Milliseconds 500
  }
}
if (-not $proxyReady) {
  Write-Err "Frontend berjalan tetapi proxy API ke backend belum merespons. Cek target backend frontend; proses dibiarkan berjalan untuk diagnosis dan dapat dihentikan dengan .\start-uat.ps1 -Stop."
  exit 1
}
Write-Info "Frontend siap dan proxy API merespons."

Write-Info "Frontend: http://localhost:$($script:UatFrontendPort)"
Write-Info "Database: $resolvedDb"
Write-Info "Tutup kedua terminal atau jalankan .\start-uat.ps1 -Stop untuk menghentikan."
Write-Info "Menunggu ...; tekan Ctrl+C untuk menghentikan proses yang dipantau."
try {
  Wait-Process -Id $backendWindow.Id, $frontendWindow.Id
} catch {
  Write-Warn "Proses berhenti atau tidak dapat dipantau: $($_.Exception.Message)"
}
Write-Info "Pemantauan berhenti. File PID dipertahankan agar proses yang masih berjalan dapat dihentikan dengan .\start-uat.ps1 -Stop."
