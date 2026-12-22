# Production Environment Reference

Untuk production entrypoint P0-1 (`backend/production.py`, Docker/entrypoint). Tidak ada secret/password di dokumen ini; sesi/CSRF menggunakan mekanisme existing di database.

## 1. Variabel lingkungan

| Variabel | Wajib | Default | Keterangan |
|---|---|---|---|
| `PORT` | Railway/container | `8080` | Port publik/listen; production.py membaca `PORT`, lalu `CIHUY_BACKEND_PORT`, lalu 8080. Railway menyuntikkan `PORT`. |
| `BIND_HOST` | Tidak | `0.0.0.0` | Host bind; Railway/container pakai `0.0.0.0`. Untuk local loopback, override `127.0.0.1`. |
| `CIHUY_DB_PATH` | Ya | — | Path SQLite absolut/relatif yang lolos `resolve_database_path`. `--db` juga bisa; `--db` dipakai bila ada. Tidak ada fallback implicit. |
| `CIHUY_DATA_ROOT` | Produksi | `/data` (Docker/entrypoint) | Root mount produksi yang eksplisit. DB dan media harus di bawah root ini. Di direct `backend.production`, set variabel ini atau pakai `--data-root`; tanpa root, hanya approved root development/test/UAT/demo/testing yang diterima. |
| `CIHUY_STATIC_DIR` | Tidak | `<repo>/frontend/dist` (Docker: `/app/frontend/dist`) | Directory hasil build Vite; harus berisi `index.html`. |
| `CIHUY_ALLOWED_ORIGINS` | Ya | — | Daftar origin HTTP yang dipisahkan koma untuk validasi origin state-changing. Production.py menolak bila kosong; gunakan origin eksplisit, tanpa wildcard/trailing slash/path. |
| `CIHUY_DEV_MODE` | Ya (false) | `false` | Jika `true`, schema dapat menyisipkan fixture dan production entry **menolak** start. |
| `CIHUY_TEST_MODE` | Ya (false) | `false` | Sama seperti dev; true ditolak oleh production entry. |
| `CIHUY_BACKEND_PORT` | Tidak | 8765 (server existing) | Fallback port di production.py jika `PORT` kosong. Di Railway, pakai `PORT`. |
| `PYTHONUNBUFFERED` | Tidak | set di Docker | Log Python langsung ke stdout/stderr. |
| `PYTHONDONTWRITEBYTECODE` | Tidak | set di Docker | Hindari `__pycache__` di image/read-only volume. |

Catatan: `CIHUY_DEV_MODE`/`CIHUY_TEST_MODE` juga dipakai `schema.initialize_database` untuk menyisipkan fixture. Production entrypoint menolak keduanya true. Jangan menonaktifkan guard ini untuk “mempercepat” deployment.

## 2. Mode dan perilaku

- **Local development**: Vite dev server + backend existing (bind loopback, `CIHUY_DEV_MODE` sesuai kebutuhan). Bukan production.
- **Test**: DB sementara di `.local/test/`, fixture hanya jika dev/test true; test tidak memakai UAT/operasional.
- **Production**: Docker/entrypoint, `false/false`, `CIHUY_ALLOWED_ORIGINS` eksplisit, `CIHUY_DATA_ROOT` eksplisit (default `/data` di Docker), DB production di bawah root tersebut, static `dist`, satu instance, HTTPS di platform (Railway), `Secure` cookie aktif.
- Production entrypoint menolak:
  - `CIHUY_DEV_MODE=true` atau `CIHUY_TEST_MODE=true` (exit 2).
  - `CIHUY_ALLOWED_ORIGINS` kosong.
  - `CIHUY_DB_PATH`/`--db` kosong.
  - DB di luar `CIHUY_DATA_ROOT` (production), path traversal/symlink, fragment operational/production, atau Android.
  - `frontend/dist/index.html` tidak ada.
  - Root data belum ada, media/backup/storage/static tidak siap, atau inisialisasi/migrasi gagal.

## 3. Database dan path persisten

- Schema target: **v7** (`PRAGMA user_version=7`). Startup memanggil `initialize_database(..., schema_version=7)`; health memeriksa versi, `PRAGMA integrity_check`, dan mode WAL.
- Production memakai root mount eksplisit `CIHUY_DATA_ROOT` (Docker/entrypoint default `/data`) atau `--data-root`. Database dan media harus berada di bawah root tersebut. Railway target:
  - DB: `/data/cihuy.sqlite`
  - Foto transaksi: `/data/photos/`
  - Foto produk: `/data/product_photos/`
  - Backup: `/data/backup/`
- Tanpa `CIHUY_DATA_ROOT`/`--data-root`, `resolve_database_path` mempertahankan approved root development/testing/UAT/demo/testing di repo (`.local/dev`, `.local/test`, `.local/uat`, `.local/demo`, `.local/testing`). Ini untuk dev/test/UAT/demo, bukan production.
- Production menolak DB di luar root, path traversal (`..`), symlink apa pun di komponen path, fragment `operational`/`production` relatif root, serta Android/operational database. Testing/UAT/dev tidak boleh dipakai sebagai DB production; mode dev/test true juga ditolak production entrypoint.
- Root data harus absolut dan bukan `/`, tidak boleh mengandung Android repository/operational DB, dan harus ada sebelum startup. Missing volume gagal closed; startup tidak membuat root/database baru dari path yang salah.
- WAL/SHM: koneksi read/write memakai `busy_timeout=5000` dan `journal_mode=WAL`; WAL/SHM berada di direktori DB. Jika volume/filesystem tidak mendukung WAL, startup/health gagal closed (tidak otomatis pakai journal lain).
- Direktori runtime `photos/`, `product_photos/`, `backup/` di bawah induk DB; dibuat bila perlu, ditolak bila symlink, dan diverifikasi writable dengan file temporary sebelum DB dibuka/dibuat. Health memverifikasi ketiganya writable, plus db parent.
- Jangan letakkan DB, WAL/SHM, backup, foto, atau media di `frontend/dist` atau root statik. Static root hanya `dist`.
- Existing database tidak di-reset/destruktif; v7 idempotent. Single instance only; multi-replica SQLite tidak didukung.

## 4. Static/API/routing

- Satu origin, satu port: `/` dan deep-link React (`/owner/dashboard`, `/pos`, dll) disajikan `dist/index.html`; `/api/*` ke handler existing.
- `/api/health` public/read-only; `/api/unknown` 404 JSON; unknown asset 404; SPA fallback tidak mengambil alih `/api`.
- Static root allowlist: dotfile/segment titik ditolak, path harus di bawah root setelah resolve, symlink keluar root ditolak, tidak ada directory listing.
- MIME dan cache: HTML/non-asset `no-cache`; `/assets/*` `immutable` (berlaku untuk file hashed Vite); header `nosniff`, `no-referrer`, `X-Frame-Options: DENY`.
- Tidak ada CORS ditambahkan; same-origin. `OPTIONS` tidak menjadi pintas CORS.
- Error statis 404 JSON; tidak membocorkan traceback/path.

## 5. Cookie, sesi, CSRF

- Nama cookie sesi existing: `session_token`; preauth: `csrf_preauth`; `HttpOnly`, `SameSite=Lax`, `Path=/`.
- `Secure` ditambahkan saat `CIHUY_DEV_MODE=false` (production HTTPS). Di HTTP local dev, Secure dapat tidak ada; jangan pakai HTTP lokal untuk mengklaim production cookie.
- Sesi rotate pada login; CSRF preauth untuk login dan session-bound untuk mutasi; stale/cross-context ditolak oleh existing logic.
- Tidak ada bearer token/session secret di response; log tidak mencatat cookie/header.

## 6. Health/logging

`GET /api/health`:

- Membuka DB read-write (`mode=rw`) untuk memastikan volume writable, lalu
  `PRAGMA integrity_check` (bukan hanya quick_check), `PRAGMA user_version=7`,
  dan `PRAGMA journal_mode` harus `wal`.
- Membuat file temporary di db parent dan di `photos/`, `product_photos/`,
  `backup/` untuk membuktikan writable; symlink media ditolak.
- Static `index.html` harus ada dan readable.
- 200 `{ok:true, checks:{database,schema,wal,media,storage,static}, schema_version:7}`;
  503 bila salah satu false. Response tidak berisi path, kredensial, atau data.
- Health tidak menjalankan migrasi dan tidak membuat database baru; jika DB
  hilang, health 503 (startup yang sah akan membuat DB hanya di root valid).

Logging: stdout/stderr; startup/listen, shutdown, request method/path tanpa query string/status/size. Tidak ada cookie/authorization/token. Error startup ke stderr; production guard exit 2.

## 7. Contoh lokal production (path uji, bukan produksi)

```bash
cd <repo>
export CIHUY_DEV_MODE=false
export CIHUY_TEST_MODE=false
export CIHUY_DATA_ROOT="$PWD/.local/test/p02-runtime"
export CIHUY_DB_PATH="$CIHUY_DATA_ROOT/cihuy.sqlite"
export CIHUY_STATIC_DIR="$PWD/frontend/dist"
export CIHUY_ALLOWED_ORIGINS="http://127.0.0.1:8080"
export PORT=8080
python -m backend.production --host 127.0.0.1 --port 8080
```

`CIHUY_DATA_ROOT` bersifat eksplisit dan harus absolut di production; contoh
relatif hanya untuk drill lokal. DB contoh harus bersih/schema v7; jangan pakai
DB operasional. Build frontend dulu (`npm run build`) bila `dist` belum ada.

Docker dengan volume `/data` (target Railway):

```bash
docker build -t cihuy-p02:test .
docker run --rm -p 8080:8080 \
  -e PORT=8080 \
  -e CIHUY_DATA_ROOT=/data \
  -e CIHUY_DB_PATH=/data/cihuy.sqlite \
  -e CIHUY_STATIC_DIR=/app/frontend/dist \
  -e CIHUY_ALLOWED_ORIGINS=http://localhost:8080 \
  -e CIHUY_DEV_MODE=false \
  -e CIHUY_TEST_MODE=false \
  -v "$PWD/.local/test/p02-volume:/data" \
  cihuy-p02:test
```

Container akan membuat `/data/photos`, `/data/product_photos`, dan
`/data/backup` bila belum ada. Smoke P0-1 lama memakai `/app/.local/test`
ephemeral; itu bukan target volume dan tidak untuk data produksi.

P0-3 menyimpan backup sebagai `backup/<backup_id>/` dengan
`manifest.json`, `restore.sqlite`, `photos/` (QRIS), dan
`product_photos/` (foto produk). `/api/backup/verify` memvalidasi manifest
v2, SHA-256 database/file, `integrity_check`, `foreign_key_check`, jumlah
record, serta keberadaan semua media. `/api/backup/restore` memverifikasi
dulu, memulihkan ke staging, memverifikasi ulang, lalu mengganti media; jika
gagal atau overwrite, hasil yang berjalan di-rollback ke kondisi target
sebelumnya. Backup lama (manifest v1 tanpa field v2) tetap diverifikasi
secara kompatibel dan ditandai `legacy_compatible`.

Untuk Railway: biarkan `PORT` dari platform, set origin HTTPS, `CIHUY_DATA_ROOT=/data`,
`CIHUY_DB_PATH=/data/cihuy.sqlite`, dan mount volume di `/data`; jangan hard-code
8080. P0-3 sudah diimplementasikan, tetapi drill restore/cutover Railway
produksi belum dijalankan.

## 8. Fail cepat / diagnosis

| Gejala | Kemungkinan | Tindakan |
|---|---|---|
| exit 2 “production configuration rejected” | dev/test true atau allowed origins kosong | set false/falsish dan origin eksplisit |
| “CIHUY_DB_PATH ... required” | env/argumen kurang | set path valid; tidak pakai fallback |
| startup gagal resolve/init DB | DB di luar `CIHUY_DATA_ROOT`, traversal/symlink, fragment, Android, root belum ada, atau schema rusak | periksa root/path; jangan pakai DB testing/UAT/operasional |
| startup gagal “runtime storage not writable” | media/backup/db parent tidak writable atau symlink | periksa permission/pemilik volume; jangan jalankan sebagai root jika volume bukan miliknya |
| health 503 | DB/read-write/schema/WAL/media/storage/static | periksa masing-masing check; jangan mutasi data untuk “memperbaiki” |
| static 404 | dist belum build/`CIHUY_STATIC_DIR` salah | `npm run build`, set path |
| deep-link 404 | fallback tidak aktif/static index hilang | pastikan `dist/index.html` dan route non-asset |
| port in use | `PORT` bentuk/process lain | pilih port/hentikan proses; jangan banyak instance satu DB |
| container berhenti | entrypoint/DB/permission/image | baca log stderr; cek volume/permission/build |

## 9. Daftar periksa production

- [ ] `CIHUY_DEV_MODE=false`, `CIHUY_TEST_MODE=false`.
- [ ] `CIHUY_ALLOWED_ORIGINS` eksplisit dan benar (HTTPS).
- [ ] `CIHUY_DATA_ROOT=/data` (atau root volume eksplisit) dan `CIHUY_DB_PATH=/data/cihuy.sqlite`.
- [ ] DB di bawah root; tidak ada path testing/UAT/operasional; root absolute, bukan `/`.
- [ ] `photos/`, `product_photos/`, `backup/` ada/terbaca/tulis, bukan symlink; permission sesuai user container.
- [ ] `/api/health` 200 dengan `database`, `schema`, `wal`, `media`, `storage`, `static` semua true.
- [ ] Static `dist` dari build production; logo PDF tersedia.
- [x] Backup v2 mencakup database, manifest, QRIS (`photos/`), dan foto produk (`product_photos/`); verify mendeteksi file hilang/rusak/checksum/manifest rusak.
- [x] Restore memverifikasi, staging, verifikasi ulang, dan rollback; legacy manifest v1 tetap kompatibel.
- [ ] Drill restore/cutover pada Railway produksi dengan backup verifikasi — belum dijalankan.
- [ ] Backup eksternal tersedia; backup QRIS/product photo ikut terverifikasi (P0-3 status jelas).
- [ ] `/api/health` 200 semua true; deep-link/API 404 benar.
- [ ] Login Owner/Kasir, CSRF/RBAC di DB uji; production tanpa fixture.
- [ ] `SIGTERM` graceful exit 0; no orphan/port leak.
- [ ] Tidak ada secret/password/fixture di repo/image; no dev/test mode.