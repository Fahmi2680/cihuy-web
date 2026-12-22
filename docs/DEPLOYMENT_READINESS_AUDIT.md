# DEPLOYMENT READINESS AUDIT — DIMSUM CIHUY WEB → RAILWAY

- Tanggal audit: 20 Desember 2026 (WIB, UTC+7)
- Mode: **STRICT READ-ONLY AUDIT**
- Repository: `<repo>`
- Target: deployment produksi Railway, bukan UAT lokal
- Kelasifikasi akhir: **NOT READY untuk Railway production sebagai-kondisi-aktual**
- Keputusan UAT Owner terisolasi: **GO** sesuai `docs/HIGH02_READINESS_REMEDIATION.md` (jangan dicampur dengan keputusan deployment Railway)
- Yang tidak dilakukan: tidak mengubah kode, konfigurasi, database, backup, media, skrip startup, build, deploy, membuat volume, menghentikan/restart server, commit/push/merge/amend. Database operasional tidak dibuka/diubah. Database testing tidak dibuka untuk audit ini.

Catatan: audit membaca working tree aktual, termasuk perubahan yang belum di-commit. Tidak ada nilai secret, password, token, atau cookie dicatat di laporan ini. Kredensial fixture sintetis yang tercantum di README tidak dipakai dan tidak dicetak ulang.

---

## 1. Ringkasan eksekutif

Aplikasi memiliki arsitektur yang jelas: frontend React + TypeScript + Vite, backend Python stdlib `ThreadingHTTPServer`, SQLite, dan file media di sisi server. Desain arsitekturnya mengandalkan **same-origin via reverse proxy**, tanpa CORS, dengan cookie HttpOnly dan CSRF. Logika bisnis, RBAC, CSRF, upload, backup, dan restore sudah banyak diuji di repo.

Namun untuk Railway production, ada tiga blocker sebenarnya:

1. **Tidak ada entrypoint production yang utuh.** Backend memaksa bind `127.0.0.1`, tidak membaca `PORT`, tidak menyajikan `dist/` frontend, dan tidak ada Dockerfile/Procfile/Railway config. Frontend production hanya `dist`; `vite preview` bukan server production dan tidak punya proxy `/api`. Dengan arsitektur dua service Railway, origin berbeda dan login akan gagal karena `Origin` tidak diizinkan; dengan satu service, belum ada cara menjalankan static frontend + API sebagai satu proses/proxy.
2. **Path database produksi ditolak oleh validator.** `backend/database.py` hanya mengizinkan root `.local/dev`, `.local/test`, `.local/uat`, `.local/demo`, dan `.local/testing`, serta menolak fragmen path `production`. Volume Railway biasa (`/data/...` atau serupa) akan membuat backend gagal closed saat startup. Ini bukan konfigurasi opsional; tanpa kode/konfigurasi produksi, aplikasi tidak akan start dengan volume Railway.
3. **Restore/verifikasi backup tidak lengkap untuk bukti QRIS.** Backup membuat `photos/` QRIS dan memverifikasi setiap baris `qr_payment_evidence` terhadap `photos/`, tetapi `restore_backup` hanya menyalin/verifikasi `product_photos`, bukan `photos/`. `verify_backup` juga tidak memanggil verifikasi QRIS dan tidak membandingkan `counts`/manifest secara menyeluruh. Akibatnya rollback ke target isolasi dapat menyatakan success meski bukti QRIS hilang, dan tombol “verify” dapat memakai backup yang belum lengkap. Ini menyerang persyaratan utama: mempertahankan bukti QRIS.

Kesimpulan: **NO-GO untuk deploy Railway produksi sekarang**. UAT Owner di lingkungan testing terisolasi tetap boleh berdasarkan evidence HIGH-02, tetapi testing DB tidak boleh dijadikan production, dan deployment Railway belum boleh dilakukan sebelum P0 ditutup dan diuji ulang.

---

## 2. Cakupan, metode, dan batas

### 2.1 Cakupan

- Arsitektur frontend/backend, routing API, base URL, build, startup, port, health.
- SQLite: path, env/argumen, default, hardcoded path, migrasi v7, WAL/journal, FK, concurrency, Linux.
- Inventaris persistent storage: DB, WAL/SHM/journal, foto produk, bukti QRIS, foto transaksi (tidak ada terpisah), backup DB/manifest/foto, logs, temp/derived.
- Environment variable dan secrets: tanpa mencetak nilai.
- Keamanan production: HTTPS/secure cookie, session rotation, CSRF, RBAC, rate limit, upload/MIME/magic, ukuran, path traversal, akses file, backup/restore auth, default account.
- Kompatibilitas Railway/Linux: requirements, Python/Node, build/start, case-sensitive, path Windows, native deps, SQLite locking, volume, single/replica, graceful shutdown.
- Rencana deployment, checklist, rollback, estimasi, dan keputusan.

### 2.2 Metode

- Membaca kode backend, frontend, skrip startup, requirements, dokumentasi arsitektur, dan evidence existing.
- Menelusuri semua path yang dihasilkan backend: DB, foto, backup, temp, log.
- Menelusuri env/argumen dan perilaku default.
- Memeriksa build scripts dan file deployment config yang ada/tidak ada.
- Tidak membuka/mengubah database operasional; tidak menjalankan migrasi; tidak build/deploy; tidak menghentikan server.

### 2.3 Batas audit

- Audit statis/konfigurasi; tidak ada deploy nyata ke Railway, mount volume, uji HTTPS, load/concurrency, atau UAT browser ulang.
- Evidence test existing tidak diulang karena ini read-only; hasil docs F7/F8 tidak menutup gap arsitektur/restore di laporan ini.
- Tidak ada pengujian dengan data produksi asli atau data UAT nyata.
- Tidak ada penilaian biaya/lingkungan Railway aktual; ini kesiapan kode/konfigurasi, bukan ketersediaan layanan.

---

## 3. A. Audit arsitektur

### 3.1 Struktur aktual

| Area | Aktual | Catatan |
|---|---|---|
| Frontend | React 19 + TypeScript + Vite di `frontend/` | `npm run build` = `tsc -b && vite build`; output `dist/` default |
| Backend | Python stdlib `http.server.ThreadingHTTPServer` di `backend/server.py` | tidak ada framework web; modul `f5`, `f6`, `f8`, `inventory`, `dashboard`, `rbac`, `auth`, `csrf`, `schema`, `database` |
| Schema | SQL assets di `backend/schema_assets/`; migrasi v7 di `backend/schema.py` | assets juga di-track Git |
| API | `/api/<operation>`; GET untuk foto/session/csrf; POST untuk mutasi/read dashboard | unknown operation ditolak default |
| Persistence | SQLite + `photos/`, `product_photos/`, `backup/` di parent DB | tidak ada object storage/cloud |
| Deployment | Tidak ada `Dockerfile`, `Procfile`, `railway.json`, `nixpacks.toml`, `render.yaml` | tidak ada config Railway di repo |
| Runtime lokal | `start-backend.ps1`, `start-demo.ps1`, `start-testing.ps1`, `start-uat.ps1`, `start-frontend.ps1` | skrip Windows/dev/UAT, bukan production entrypoint |

Kode backend memakai dependensi runtime hanya Pillow dan ReportLab untuk F8; sisanya stdlib. `backend/requirements.txt` memakai `Pillow>=10.0.0,<11` dan `reportlab>=4.0.0,<5`. `requirements-test.txt` menambahkan pytest/PyMuPDF untuk test. Tidak ada `pyproject.toml`/pin Python di repo.

### 3.2 API routing dan komunikasi frontend

- Frontend memakai base relatif: `frontend/src/api/client.ts:5` `const API_BASE = '/api'`; request di `:129`.
- Vite dev server mem-proxy `/api` ke `CIHUY_BACKEND_TARGET` atau default `http://127.0.0.1:8780` (`frontend/vite.config.ts:13-21`).
- Build production tidak menuliskan URL backend absolut. Karena itu frontend dan backend **harus berada di origin yang sama** di production, dengan proxy/static server yang meneruskan `/api` ke backend.
- `frontend/.env` untracked hanya berisi `VITE_BACKEND_TARGET`; aplikasi tidak membaca variabel itu untuk base API, dan `vite.config.ts` membaca `CIHUY_BACKEND_TARGET`, bukan `VITE_BACKEND_TARGET`. Jangan jadikan `.env` dev sebagai bukti konfigurasi production.
- Default `ALLOWED_ORIGINS` hanya `http://localhost:5173,http://127.0.0.1:5173` (`backend/server.py:109-112`). Production same-origin harus memakai `CIHUY_ALLOWED_ORIGINS` dengan origin HTTPS eksplisit. Jika frontend dan backend dua service Railway dengan origin berbeda, login/POST akan mendapat `403 invalid_origin` karena tidak ada CORS.
- `do_OPTIONS` hanya `204` tanpa header CORS (`backend/server.py:3340-3345`). Arsitektur memang same-origin; CORS bukan solusi deployment tanpa perubahan kode.

### 3.3 Build, startup, port, dan health

| Aspek | Aktual | Risiko untuk Railway |
|---|---|---|
| Build frontend | `npm run build` → `dist/` | build harus dijalankan; `dist` tidak disajikan oleh backend |
| Static frontend | tidak ada server static di backend | Railway/ reverse proxy harus menyajikan `dist` dan deep-link SPA fallback |
| Preview | `npm run preview` / `vite preview` | bukan production; `preview.proxy` tidak dikonfigurasi; `/api` bisa 404 |
| Backend bind | `ThreadingHTTPServer(("127.0.0.1", port), API)` (`backend/server.py:3672`) | tidak bisa diakses langsung dari internet; butuh reverse proxy loopback di host/container yang sama |
| Port | `--port` / `CIHUY_BACKEND_PORT`, default `8780` (`backend/server.py:68,100,3681`) | Railway menyuntikkan `PORT`; backend tidak membaca `PORT`, jadi start command harus memetakan `PORT` atau memakai port tetap di balik proxy |
| Host | tidak ada opsi `--host` | tidak bisa bind `0.0.0.0`; jika satu service tanpa proxy, service tidak reachable |
| DB | `--db` required; `CIHUY_DB_PATH` fallback | tanpa path eksplisit, gagal closed |
| Health | tidak ada `/api/health`; `/api/session` dan `/api/csrf-token` bukan health penuh | provider/load balancer butuh endpoint readiness; `/api/csrf-token` 200 anonim hanya membuktikan HTTP, bukan DB/media/migrasi |
| Logging | `log_message` diredam (`backend/server.py:3347`) | tidak ada access/error log aplikasi; stdout/stderr process saja |
| Graceful shutdown | hanya `KeyboardInterrupt`; `serve_forever` (`backend/server.py:3690`) | SIGTERM Railway tidak ditangani eksplisit; request in-flight bisa terputus |
| Start command | tidak ada production command; skrip lokal memanggil `python -m backend.server --port ... --db ...` | Railway perlu build/start eksplisit; satu service harus menjalankan proxy + backend + static atau kode harus menyajikan keduanya |

Diagram deployment aktual/desain:

```
Browser
  │ HTTPS (domain Railway/custom domain)
  ▼
Reverse proxy / single origin
  ├── static dist/ (SPA fallback)
  └── /api/* ──► Python backend 127.0.0.1:8780 (loopback)
                    │
                    ├── SQLite (persistent volume)
                    ├── photos/ (QRIS evidence)
                    ├── product_photos/ (product images)
                    └── backup/ (app backup + manifest)
```

Untuk Railway, gambar ini hanya sah jika ada satu origin/proxy yang menjalankan ketiga tahap, atau backend meminta/static serve dan proxy dengan benar. Dua service Railway tanpa reverse proxy/path routing menghasilkan origin berbeda dan tidak memenuhi desain current.

### 3.4 Kesimpulan A

Arsitektur kode dan desain same-origin konsisten, tetapi **deployment artifact production belum ada**. Kebutuhan P0: entrypoint static+API/proxy, pemetaan `PORT`, binding/proxy yang benar, health/readiness, dan config build/start yang dapat diuji. Ini blocker karena tanpa itu aplikasi tidak bisa dilayani di Railway dengan arsitektur current.

---

## 4. B. Audit database SQLite

### 4.1 Lokasi, default, dan environment

`backend/database.py`:

- `REPO_ROOT` dan `ANDROID_REPO` dikodekan; `ANDROID_REPO` memakai path literal Windows the sibling `<repo>/../cihuy-android` checkout, dan `ANDROID_OPERATIONAL_DB` di `:35`.
- `FORBIDDEN_PATH_FRAGMENTS` mencakup `cihuy-android`, `plaju-central.sqlite`, `operational`, `production` (`:44-50`).
- `APPROVED_ROOTS` hanya:
  - `<repo>/.local/dev`
  - `<repo>/.local/test`
  - `<repo>/.local/uat`
  - `<repo>/.local/demo`
  - `<repo>/.local/testing`
  (`:52-60`).
- `resolve_database_path` (`:90-157`) memakai `CIHUY_DB_PATH` atau argumen eksplisit; **tidak ada default fallback**. Menolak path traversal, symlink, Android repo, operational DB, fragmen dilarang, dan path di luar approved roots.
- `connect`/`connect_validated` (`:180-210`) membuka SQLite dengan `foreign_keys=on`, `timeout=5`, `row_factory=Row`.

Konsekuensi Railway:

- `CIHUY_DB_PATH=/data/cihuy.sqlite` atau volume `/data/...` **ditolak** karena di luar approved roots. Path dengan komponen `production` juga ditolak.
- `DEFAULT_DEV_DB` hanya konstanta `:208-210`; tidak dipakai sebagai fallback. `--db` wajib di start command.
- Environment variable path didukung (`CIHUY_DB_PATH`), tetapi validate path, bukan sekadar path string. Menambah root production / mengizinkan volume adalah perubahan kode/konfigurasi yang harus direview dan diuji.
- Path relatif resolve terhadap CWD process; untuk volume sebaiknya absolute path, dan pastikan CWD stabil.

### 4.2 Migrasi schema v7

- `backend/server.py:3666-3672` memanggil `initialize_database(resolved, schema_version=7)` sebelum bind.
- `backend/schema.py:1548-1590`: `initialize_database` memvalidasi path, memastikan parent ada, memanggil `_copy_schema_assets`, lalu `upgrade(d, ASSETS_DIR, schema_version)`.
- `upgrade` (`:273-330`) membuka `BEGIN IMMEDIATE`; jika `user_version=7`, ia memanggil `_apply_f6_extension` dan `_validate_f6` idempoten dan langsung return; jika versi lain, migrasi bertahap dan transaksional. Kesalahan rollback seluruh migrasi.
- `_copy_schema_assets` (`:1579-1588`) mencoba menyalin dari sibling `<repo>/../cihuy-android/app/src/main/assets`; jika sumber tidak ada dan dst sudah ada, tidak menulis. `backend/schema_assets` ada dan di-track, sehingga saat ini startup memakai assets yang sudah ada. Jika build/image tidak memuat `backend/schema_assets`, startup/migrasi gagal.
- Fixtures owner/kasir sintetis hanya diinsert jika `CIHUY_DEV_MODE=true` atau `CIHUY_TEST_MODE=true` (`schema.py:1586-1589`, `_insert_fixtures`). Dengan keduanya false, tidak ada default account. Ini penting: production harus false, tetapi juga tidak boleh bergantung pada fixture testing.
- Docstring `initialize_database` masih mengatakan “production server uses 6” (`schema.py:1558-1560`), sedangkan server memanggil 7. Ini inkonsistensi dokumentasi, bukan perilaku runtime; catat P2.
- Migrasi otomatis di setiap startup: tidak ada terpisah `migrate` command. Untuk production, backup sebelum deploy dan sebelum perubahan schema; jangan menjalankan startup dengan schema baru pada volume produksi tanpa maintenance/rollback.

### 4.3 WAL/journal, FK, concurrency, Linux

- `connect` hanya `pragma foreign_keys=on` dan `timeout=5`; tidak ada `journal_mode=WAL`, `synchronous=NORMAL/FULL`, `busy_timeout`, atau `wal_autocheckpoint` (`database.py:180-210`). Karena itu WAL/SHM tidak diaktifkan oleh kode; default SQLite berlaku. Jika platform/kode mengaktifkan WAL nanti, `<db>-wal` dan `<db>-shm` harus ikut persisten dan bersama DB.
- Backup memakai SQLite backup API (`src.backup(dst)`) di `f6.py:1240`, dengan `_PHOTO_LOCK`; itu konsisten untuk snapshot DB/media dalam satu proses.
- `f6` dan `server` memakai lock in-process (`f6._PHOTO_LOCK`, `server._SHIFT_MUTATION_LOCK`) untuk foto/backup/shift. Tidak ada lock lintas proses/replica.
- Penjualan/backup/restore memakai `BEGIN IMMEDIATE` di beberapa jalur; SQLite tetap satu writer. Timeout 5 detik; `sqlite3.Error` diterjemahkan ke `503 DB_UNAVAILABLE` (`backend/server.py` catch di `do_POST`), bukan 500/traceback. Karyawan/tok sederhana mungkin aman; lalu lintas tinggi/multi-writer berisiko `database is locked`.
- `foreign_keys=on` per koneksi; tidak ada `PRAGMA foreign_keys` permanen di file DB. Setiap koneksi harus melalui helper ini; kode yang memakai `sqlite3.connect` langsung (misalnya f8 upload) tidak men-set FK, tapi operasi yang dipakai tidak bergantung pada FK untuk validasi utama.
- Linux: Python stdlib + SQLite + Pillow/ReportLab umumnya portable; `zoneinfo` punya fallback WIB (`server.py:76-86`). Namun hardcoded Windows Android/asset paths, path allowlist, dan tidak ada entrypoint production tetap menjadi blocker. SQLite harus di disk lokal/volume yang mendukung locking POSIX; jangan menempatkan DB pada network filesystem yang tidak mendukung locking SQLite. Satu instance/replica.

### 4.4 Kesimpulan B

Kompatibilitas logical SQLite ada, tetapi **deployment path production dan concurrency production belum lolos**. Wajib: tambah root produksi yang disengaja, pakai volume directory berisi DB + media + backup, aktifkan/pertimbangkan WAL + `busy_timeout`/`synchronous` setelah uji, batasi single instance, dan uji migrasi/backup/restore pada salinan. Jangan menyimpulkan testing DB boleh production.

---

## 5. C. Inventaris persistent storage

Semua path media dihitung relatif `Path(db_path).parent` (`f6.py:1043`, `f8.py:82`, `backup_action` `f6.py:1436`). Karena itu volume harus berisi **directory** dengan DB dan sibling media/backup; file DB terisolasi di mount lain akan memutus referensi media.

| File/modul | Lokasi / cara ditentukan | Fungsi | Wajib persistent? | Risiko kehilangan data |
|---|---|---|---|---|
| SQLite database | `CIHUY_DB_PATH` atau `--db`; testing contoh `.local/testing/cihuy-testing-2026.sqlite` | transaksi, stok, shift, katalog, akun/session, QRIS reconciliation, bukti referensi | **Ya, kritis** | hilangnya seluruh transaksi/stok/shift/akun/session; korporat/forensik hilang |
| WAL/SHM | jika WAL aktif: `<db>-wal`, `<db>-shm` | cache/redo journal SQLite | Ya, jika WAL dipakai; kode tidak mengaktifkan WAL | korupsi/kehilangan transaksi belum tercommit; jika tidak WAL, tidak relevan |
| Rollback journal | `<db>-journal` sementara | journal SQLite saat commit | Tidak permanen; transient | recover otomatis; kehilangan kalau proses/disk mati di tengah commit |
| Foto bukti QRIS | `<db parent>/photos/`; `qr_payment_evidence.photo_ref` | bukti QRIS/kombinasi per transaksi | **Ya, kritis** | bukti hilang, rekonsiliasi/forensik tidak lengkap; backup create memverifikasi, restore belum |
| Foto produk | `<db parent>/product_photos/`; `catalog.photo_ref` | foto katalog/POS | **Ya, kritis** | produk tanpa foto/POS tidak menampilkan foto; backup create/restore product photos |
| Foto transaksi terpisah | tidak ada terpisah; bukti QRIS adalah media transaksi | — | N/A (pakai `photos/`) | jika fitur baru menambahkan path, perlu inventaris ulang |
| Backup DB | `<db parent>/backup/cihuy-*.sqlite` | snapshot resmi via backup API | **Ya untuk rollback** | rollback hilang; volume gagal juga menghilangkan backup |
| Backup manifest | `<db parent>/backup/cihuy-*.manifest.json` | hash DB/media, counts, paths, schema | **Ya untuk verifikasi/restore** | verifikasi/restore tidak dapat dipertanggungjawabkan; manifest tidak mencakup QRIS di verify |
| Backup foto QRIS | `<db parent>/backup/photos/` | salinan bukti QRIS | **Ya** | restore target tidak menyalin; backup lama tetap di volume, tapi volume gagal = hilang |
| Backup foto produk | `<db parent>/backup/product_photos/` | salinan foto produk | **Ya** | restore product photos; QRIS tetap bermasalah |
| Logs backend/process | stdout/stderr; skrip lokal `.local/testing/logs/*.log` | diagnostic/ops | Dibutuhkan untuk audit/ops, tetapi log container Railway biasanya ephemeral | hilang jejak error/audit; tanpa rotation/retention |
| Log request/audit aplikasi | tidak ada; `log_message` diredam | audit akses/error | Tidak ada implementasi | jejak request/perpindahan user tidak lengkap; DB punya audit business, bukan log HTTP |
| PDF laporan | dibuat in-memory (`io.BytesIO`) dan dikirim langsung (`f8.py`, `server.py:814-848`) | laporan PDF | Tidak permanen; on-demand | PDF tidak disimpan; unduhan harus ditangkap bila dibutuhkan bukti |
| Target restore | `<db parent>/backup/restore-*.sqlite` + `product_photos` | target isolasi | Ya selama drill/rollback | target tidak lengkap/bisa hilang; jangan dipakai sebagai active tanpa cutover |
| Schema assets | `backend/schema_assets/*.sql` | sumber migrasi | Ya di image/build (bukan data volume) | startup/migrasi gagal jika tidak ada |
| Frontend build `dist/` | `frontend/dist` | static production | Ya di artifact/image, bukan data volume | app tidak layanan jika ephemeral/build hilang; rebuild dari source |
| `.env`/secret | environment/secret manager | konfigurasi | Tidak di volume aplikasi; kelola di platform | konfigurasi salah/secret hilang; jangan commit |
| Kode backend/frontend | repo/image | deploy | Ya di image | rollback/deploy hilang; bukan data bisnis |
| Temp/PDF/orphan file | `/tmp` atau `product_photos` orphan | sementara | Tidak | tidak penting jika on-demand; orphan perlu cleanup |

Kesimpulan C: satu volume directory harus memuat DB, `photos/`, `product_photos/`, dan `backup/` (atau kode harus mendukung path terpisah). Backup di volume yang sama bukan offsite backup; volume gagal = semua hilang. Wajib salinan eksternal terkelola dan uji restore.

---

## 6. D. Environment variable dan secrets

| Variabel | Fungsi | Wajib production? | Catatan |
|---|---|---|---|
| `CIHUY_DB_PATH` | path DB | Ya, eksplisit/absolute | harus di root approved; path volume saat ini ditolak |
| `CIHUY_BACKEND_PORT` | port backend | opsional/start command | Railway `PORT` tidak otomatis terbaca; start command harus memetakan |
| `CIHUY_ALLOWED_ORIGINS` | allowlist Origin untuk state-changing | Ya, origin HTTPS eksplisit | default hanya localhost:5173; tanpa ini login/POST 403 |
| `CIHUY_DEV_MODE` | mode dev; `COOKIE_SECURE = not DEV_MODE`; fixture insertion | **false** | true = cookie tanpa Secure + fixture; jangan dipakai produksi |
| `CIHUY_TEST_MODE` | fixture insertion | **false** | true pada DB fresh bisa membuat owner/kasir fixture; jangan produksi |
| `PORT` (Railway) | port platform | Ya, di-start command | backend tidak membaca `PORT`; perlu `--port $PORT` atau proxy |
| secret/session secret | tidak dipakai | Tidak ada | session token random 32 bytes; DB menyimpan SHA-256 digest, bukan token |
| password/kredensial | fixture README, bukan produksi | Tidak ada di repo | jangan print/commit; production pakai akun nyata/manajemen akun |

- Session secret tidak digunakan; autentikasi berbasis session token random dan digest di tabel `session`. Tidak ada bearer token di JSON. Ini bukan “secret environment”, tetapi kompromi DB backup bisa membuka digest; token acak 32 bytes tidak mudah ditebak.
- Cookie `session_token`: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Max-Age=12 jam`, `Secure` hanya bila `CIHUY_DEV_MODE=false`; tidak ada `__Host-` prefix, tidak ada `Domain`, tidak ada signing. Cookie `csrf_preauth`: HttpOnly/Lax/Path=/, 5 menit, `Secure` kondisional. Set-Cookie di `backend/server.py:258-283`.
- CSRF: pre-auth single-use 5 menit; session-bound token 10 menit; session guard 12 jam; state-changing memerlukan header `X-CSRF-Token` dan Origin valid (`backend/csrf.py`, `backend/server.py:151-159`, `:356-460`, `:629-645`). Tokens dan CSRF yang tersimpan in-memory; restart menginvalidasi CSRF/session guard (session di DB tetap, tetapi client perlu login/refresh).
- CORS: tidak ada; same-origin saja. Ini sesuai desain, tetapi menuntut satu origin.
- Host/port: backend loopback; tidak ada `--host`; Railway perlu proxy/mount.
- DB/photo/backup path: tidak ada env terpisah untuk photo/backup; semuanya turunan parent DB. Produksi harus menyediakan directory volume yang sama.
- Mode prod/dev: `CIHUY_DEV_MODE` memengaruhi Secure cookie dan fixture; `CIHUY_TEST_MODE` fixture. Tidak ada mode “production” eksplisit lain; default false. Pastikan keduanya false dan tidak memakai DB testing/demo.
- Default credentials: fixture sintetis hanya saat mode dev/test; README memuat password fixture; jangan dipakai produksi. Tidak ada bootstrap akun produksi yang otomatis; gunakan akun owner/kasir nyata/provisioning aman.
- Debug: tidak ada Flask debug; error responsumum; traceback/path tidak disentuh ke klien pada jalur yang ditangani. Namun tidak ada logging terstruktur, sehingga debugging production bergantung stdout/stderr/container logs.
- Tidak ada nilai secret/password/token dicatat di laporan ini.

---

## 7. E. Audit keamanan production

| Area | Bukti/kode | Penilaian |
|---|---|---|
| HTTPS/secure cookie | `COOKIE_SECURE = not DEV_MODE` (`server.py:103`); Set-Cookie `:258-283` | Benar bila production memakai HTTPS dan `CIHUY_DEV_MODE=false`. Tidak ada enforcement HTTP→HTTPS, HSTS, CSP, `X-Frame-Options` di backend; reverse proxy/platform wajib |
| Session rotation | login delete session user lalu insert token baru (`auth.py:126-150`); logout revokes; TTL 12 jam | Session fixation dicegah; multi-tab/device lama invalid; multi-replica memerlukan session store bersama |
| CSRF | preauth single-use + session-bound; Origin allowlist; `_check_csrf` | Implemented untuk route yang terjangkau; unknown operation deny default; GET tidak butuh CSRF (read-only) |
| RBAC | `OPERATION_PERMISSIONS` dan `require_role`; owner-only backup/restore, correction, cashier, report, product photo upload/delete (`rbac.py:47-120`) | Server-side; frontend hanya UX. Kasir scope QRIS/history; product photo owner write |
| Rate limit | login 5 gagal/5 menit per username, in-memory (`auth.py:30-39`) | Terbatas; tidak IP, tidak distributed, reset restart; endpoint lain tidak rate-limited. Password brute force multi-username/timing dan DoS tetap risiko |
| Upload validasi | f6/f8: MIME + magic bytes, ukuran 5 MB, dimensi 2048, path regex, random UUID, mode 0600 (`f8.py:130-199,210-297`; `f6.py:934-1090`) | Cukup untuk foto; QRIS mengizinkan JPEG/PNG/PDF; PDF diuji magic tapi tidak di-render di backend. Tidak ada SVG/HTML |
| Path traversal | regex ref + resolve parent + symlink check (`f8.py:85-94`, `f6.py:1115-1125`); restore target isolation (`f6.py:1344-1372`) | Perlu diperhatikan: `verify_backup` menerima `backup_path` dari body owner; owner-only, tapi jalur arbitrary bisa dibaca process. Restore target harus di bawah backup dir dan tidak sama operational |
| Akses file foto | session + query DB; QRIS kasir hanya seller sendiri; product internal dibatasi kasir (`f6.py:1097-1130`, `f8.py:361-394`) | Good; tidak ada static direktori publik; download memakai `nosniff`, `private, no-store` |
| Backup/restore auth | owner-only; target tidak boleh ada, harus di bawah backup dir, dan tidak sama operational (`f6.py:1432-1464`, `:1344-1372`) | Authorization isolation baik, tetapi **restore QRIS tidak disalin/terverifikasi** dan **verify tidak memeriksa QRIS/counts** — blocker rollback |
| Default account/testing | fixtures only dev/test; README fixture | Risiko jika mode salah/DB testing dipakai produksi; production harus false dan akun nyata |
| Tambahan | no CSP/HSTS/frame options, no structured audit log, no rate limit IP, no secret manager, no container hardening | P2 hardening; bukan blocker auth inti, tetapi kesiapan production butuh keputusan |

Catatan: `f6.verify_backup` (`:1321-1341`) memverifikasi SQLite + product photos bila manifest, tetapi **tidak** memanggil `_verify_backup_photos` untuk QRIS dan tidak membandingkan `manifest["counts"]`. `restore_backup` (`:1344-1429`) hanya menyalin `product_photos`; `photos/` QRIS tidak disalin, dan verifikasi target hanya product photos. Ini temuan data/rollback, bukan sekadar dokumentasi.

---

## 8. F. Audit kompatibilitas Railway/Linux

| Item | Aktual | Status / tindakan |
|---|---|---|
| requirements | `backend/requirements.txt`: Pillow, reportlab; test PyMuPDF | Pastikan build Railway menginstal `backend/requirements.txt`; README menyebut “stdlib only/Pillow optional” yang membingungkan; tanpa install, foto 503/PDF gagal |
| Python | no pyproject/runtime pin; kode butuh 3.10+ (union syntax/future annotations); docs 3.14.9 | Pin Python 3.11/3.12/3.13 yang diuji; Railway default bisa berbeda |
| Node | Vite 8; lock memakai `>=20.19 || >=22.12 || >=24`; package.json tanpa engines | Pin Node 22/24; build `npm ci` + `npm run build`; jangan biarkan Node terlalu baru/lama |
| Build command | frontend `npm run build` → dist; backend pip requirements | Tidak ada Dockerfile/Procfile/Railway build command; perlu build eksplisit untuk dua sisi |
| Start command | `python -m backend.server --port ... --db ...`; backend tidak baca `PORT`; bind loopback | P0: start command Railway harus memetakan `PORT`, menjalankan proxy/static, atau memakai satu service; tanpa itu health/route gagal |
| Case-sensitive | sibling `<repo>/../cihuy-android` di database/schema asset copy; path Linux | Di Linux path itu bukan repo Android; asset copy skip; `backend/schema_assets` harus ada di image. Jangan andalkan copy saat runtime |
| Windows paths | `<repo>/../cihuy-android` guard/asset source | Produksi Linux tidak butuh path Android; jika assets hilang, startup fail. Dokumentasikan aset image |
| Native deps | Pillow/ReportLab wheels; SQLite built-in | Umumnya ok; verifikasi platform/arch Railway; PyMuPDF hanya test |
| SQLite locking | local volume, single writer, timeout 5, no WAL | WAL/`busy_timeout`/`synchronous` perlu dipertimbangkan; jangan network FS; one replica |
| Persistent volume | no config; DB/media/backup turunan parent DB | P0: path allowlist + volume directory; `/data` tidak diizinkan; volume harus memuat sibling media/backup |
| Single vs replicas | in-memory CSRF/session guard/rate limit/locks; SQLite single writer | Satu replica wajib; multi-replica akan memecah session/CSRF/rate/backup. Railway `replicas=1`; tidak horizontal scale |
| Graceful shutdown | hanya KeyboardInterrupt; no signal handler | SIGTERM Railway bisa memutus request; tambah handler/drain atau gunakan termination grace + idempotency/retry; uji restart |
| Railway assumptions | volume/backup/HTTPS/log tidak otomatis | Volume bukan backup; logs ephemeral; HTTPS via platform; migration/backup/restore harus manual/prosedur; jangan asumsikan Railway menyelesaikan P0 |

Railway-specific: Railway menyuntikkan `PORT` dan menunggu app listen di `0.0.0.0:$PORT` (atau proxy ke port yang benar). Backend memakai `127.0.0.1` dan `CIHUY_BACKEND_PORT`/`--port`, bukan `PORT`. Jika satu service menjalankan reverse proxy di container yang sama, loopback backend bisa diterima; jika tidak, service tidak reachable. Railway volume terikat satu replica; SQLite tidak aman untuk multi-replica/network FS. Railway tidak otomatis membuat backup offsite, menjalankan migrasi terpisah, atau menyediakan health yang bermakna.

---

## 9. G. Rencana deployment sesuai arsitektur aktual

### 9.1 Target minimum

1. Satu backend Python (single process/replica).
2. Frontend React static `dist`, disajikan di origin yang sama.
3. Reverse proxy/HTTP server production (mis. Caddy/Nginx) yang menyajikan `dist` dan meneruskan `/api` ke backend loopback; atau backend modifikasi untuk menyajikan static + proxy. Tidak ada di repo saat ini.
4. Domain/HTTPS; Secure cookies; `CIHUY_ALLOWED_ORIGINS` eksplisit; no CORS.
5. Persistent volume directory berisi DB, `photos/`, `product_photos/`, `backup/`; path disetujui validator.
6. Environment: dev/test false; DB/media absolute; allowed origin; port mapping; secret manager bila perlu (tidak ada secret app saat ini).
7. Backup sebelum migrasi/deploy; backup resmi aplikasi + salinan eksternal; verifikasi manifest/QRIS/product photos.
8. Health/readiness: HTTP + DB `SELECT 1`, schema version, media path writable, migration state; bukan hanya `/api/csrf-token`.
9. Rollback: previous artifact/volume atau restore isolasi; verifikasi; cutover terkendali.
10. Single replica; no horizontal scale; graceful shutdown/termination grace.

### 9.2 Opsi implementasi

- **Opsi 1 (direkomendasikan, pertahankan same-origin):** satu service Railway/VM dengan reverse proxy (Caddy/Nginx) sebagai process utama, static `dist` dan proxy `/api` ke backend loopback. Butuh start command/process manager yang belum ada; bisa juga modifikasi backend untuk serve static dan proxy, tetapi itu perubahan kode tambahan.
- **Opsi 2 (dua service):** frontend static service + backend service. Ini **tidak** cocok dengan kode saat ini karena base URL `/api` relative dan default origin localhost; butuh `VITE_*`/API base absolut, CORS/allowlist, cookie domain, dan pengujian lintas origin. Tidak direkomendasikan tanpa perubahan arsitektur.
- **Opsi 3 (Railway single service dengan port tunggal):** backend harus menyajikan static dan `/api` di port yang sama; belum ada. Atau reverse proxy sidecar/process manager; butuh image/start command custom.

### 9.3 Alur deployment

1. Preflight: versi commit/hash, requirements, Node/Python, DB path, volume, allowed origin, HTTPS, single replica, backup policy.
2. Backup production: app backup (DB + QRIS + product photos + manifest) ke volume/eksternal; verifikasi DB integrity/FK/version, counts, hash, QRIS/product photos. Jangan pakai backup testing/demo.
3. Build frontend `npm ci && npm run build`; install backend requirements; verifikasi artifact.
4. Siapkan volume/path baru atau cutover; pastikan parent DB sama dengan media/backup.
5. Migrasi/start: `initialize_database` v7 otomatis; jika schema baru, jalankan pada salinan dulu; verifikasi integrity/FK/version/counts; smoke.
6. Start backend dengan port/proxy yang benar; health/readiness; cek login Owner/Kasir, shift, POS, QRIS upload/download, product photo, backup/restore isolasi, PDF.
7. Cutover pelan; monitor error 503/403/409, latensi, disk, integrity; jalankan smoke regression dan UAT terkait.
8. Simpan artefak/backup/log; jangan hapus backup lama; definisikan retensi.

Jangan: menjadikan testing DB production; memakai seed testing/demo; deploy dua replica; menempatkan DB di network FS; restore langsung ke operational tanpa maintenance; mengandalkan `vite preview`; mengandalkan `/api/csrf-token` sebagai health penuh.

### 9.4 Checklist deployment

- [ ] Commit/hash dan artifact dikunci; tidak ada perubahan tak ter-review.
- [ ] `backend/requirements.txt` terpasaw; Pillow/ReportLab versi sesuai; test deps tidak di production image.
- [ ] Node/Python pinned; build reproducible `npm ci && npm run build`.
- [ ] Entrypoint static+API/proxy teruji; deep-link SPA fallback; `/api` proxied; `/api/health`/readiness.
- [ ] `PORT`/`0.0.0.0`/loopback/proxy konsisten; HTTPS; Secure cookies; allowed origin.
- [ ] Volume directory berisi DB + `photos/` + `product_photos/` + `backup/`; path approved; permission/size; tidak network FS.
- [ ] Backup sebelum deploy; manifest/QRIS/product photos verifikasi; salinan eksternal.
- [ ] Migrasi v7 idempotent/terbackup; integrity/FK/version/counts; fixtures false.
- [ ] Smoke login Owner/Kasir, shift, POS, QRIS, product photo, PDF, backup list/verify/restore isolasi.
- [ ] Restart/persistensi; graceful shutdown; rollback drill; logs/monitoring.
- [ ] Single replica; no horizontal scale; disk/retention/offsite.
- [ ] Rollback plan dan owner authorization; old artifact/volume tetap.

### 9.5 Rollback plan

1. Hentikan deploy/start baru bila gagal; pertahankan volume/artefak lama.
2. Jika schema/code kembali konsisten dengan artifact lama: mulai artifact lama dengan volume lama/read-only; jangan jalankan migration ke belakang.
3. Jika data/schema perlu kembali: gunakan backup resmi; restore ke **target isolasi** (bukan langsung operational), verifikasi DB integrity/FK/version/counts, QRIS (83/15 dalam fixture), product photos, manifest, smoke, lalu cutover dengan otorisasi maintenance.
4. Karena `restore_backup` belum menyalin/terverifikasi QRIS, rollback produksi tidak boleh mengandalkan fungsi restore ini sebelum diperbaiki. Alternatif: restore DB + salin manual `photos`/`product_photos` sesuai manifest, verifikasi semua referensi; catat sebagai prosedur darurat.
5. Jangan hapus backup lama; jangan overwrite operational tanpa jendela maintenance; utamakan target isolasi lalu cutover.
6. Ukur RPO/RTO aktual dari drill; saat ini belum ada keputusan resmi. Usulan untuk satu cabang: RPO ≤15 menit dengan backup interval dan offsite, RTO ≤4 jam; wajib disetujui Owner dan diuji.

---

## 10. H. Penilaian akhir

### 10.1 Klasifikasi

**NOT READY untuk Railway production deployment sebagai-kondisi-aktual.** Bukan karena logika bisnis/autentikasi terbukti gagal, tetapi karena arsitektur deployment, path DB, dan restore/verifikasi QRIS belum memenuhi kriteria data/produksi.

UAT Owner di lingkungan testing terisolasi: **GO** sesuai HIGH-02, dengan syarat environment testing masih sehat dan tidak dipakai sebagai production. Railway production: **NO-GO**.

### 10.2 Blocker P0

| ID | Temuan | Dampak | Perbaikan minimal | Bukti |
|---|---|---|---|---|
| P0-1 | Tidak ada entrypoint production: backend `127.0.0.1`, tidak baca `PORT`, tidak serve `dist`, no proxy/static, no Railway config | Service tidak reachable/health gagal; dua service origin berbeda login 403 | Tambah production entrypoint/proxy/static; petakan `PORT`; uji HTTPS/same-origin/deep-link | `server.py:3672,3681,3690`; `vite.config.ts:13-21`; no Dockerfile/Procfile/Railway |
| P0-2 | DB path allowlist hanya `.local/dev/test/uat/demo/testing`; tolak fragmen `production`; volume `/data` ditolak | Backend gagal closed saat startup; tidak bisa pakai volume Railway | Tambah root produksi/izinkan volume directory; uji path/permission/migrasi | `database.py:44-157`; `server.py:3666-3672` |
| P0-3 | Restore/verify QRIS tidak lengkap: restore hanya product photos; verify tidak memverifikasi QRIS/counts | Rollback bisa success dengan bukti QRIS hilang; “verify” menyesatkan | Perbaiki `restore_backup`/`verify_backup`: salin/verifikasi `photos/`, bandingkan counts/manifest; uji 83 QRIS/15 foto | `f6.py:1211-1341,1344-1429` |

Jika P0-1/P0-2 diselesaikan dengan reverse proxy di container yang sama dan path produksi yang disengaja, P0-3 tetap blocker karena persyaratan bukti QRIS/rollback.

### 10.3 Blocker P1

| ID | Temuan | Dampak | Perbaikan |
|---|---|---|---|
| P1-1 | Tidak ada health/readiness bermakna; `/api/csrf-token` hanya HTTP | Probe salah/startup dianggap ready sebelum DB/media siap | Tambah `/api/health`/readiness: DB `SELECT 1`, version, media writable, migration state; jangan bocor path |
| P1-2 | WAL/busy_timeout/synchronous tidak dikonfigurasi; timeout 5; single writer | `database is locked`/503 pada lalu lintas/recovery; tuning perlu uji | Pertimbangkan WAL + busy_timeout/synchronous; uji concurrency; tetap single writer/replica |
| P1-3 | Graceful shutdown tidak ada | SIGTERM memutus request/in-flight | Tangani SIGTERM/SIGINT, drain, stop accept; uji restart/terminate |
| P1-4 | Dependency/README tidak sinkron; requirements mungkin tidak diinstall | PDF/foto gagal di production | Build command install `backend/requirements.txt`; perbaiki README; pin versi |
| P1-5 | `verify_backup` tidak cek manifest counts/QRIS; `restore` target bisa tidak lengkap | Verifikasi menyesatkan | Verifikasi lengkap QRIS/product/counts/hash; gagal closed |
| P1-6 | Logs app di-redam; container logs ephemeral; tanpa rotation/retention | Jejak audit/error hilang | Structured logs, request id, error tracking, retention, rotation |
| P1-7 | Security headers belum lengkap (CSP/HSTS/frame) | Browser hardening kurang | Tambah header di proxy/backend; HSTS setelah HTTPS validated; CSP sesuai app |
| P1-8 | Rate limit in-memory per username; reset restart; tanpa IP/other endpoints | Brute force/DoS terbatas; tidak konsisten replika | Rate limit persistent/IP+account, uji; batasi endpoint penting |
| P1-9 | Hardcoded Windows Android/asset paths; assets harus ada di image | Linux portability/startup jika assets hilang | Path kode sekarang relatif (`<repo>/../cihuy-android`); aset/image masih perlu diuji di Linux |
| P1-10 | `verify_backup` menerima path arbitrary owner-only; restore target path owner-controlled | Risiko operasional/information exposure jika owner compromised/ salah input | Batasi ke backup dir/whitelist; validasi path/manifest; uji |
| P1-11 | Default fixture risk jika mode dev/test true; production bootstrap tidak jelas | Akun fixture/akses tidak sengaja | Pastikan false; provisioning nyata; uji mode; jangan pakai testing DB |
| P1-12 | Backup offsite/retention/RPO/RTO belum ada | Volume gagal = semua hilang; tidak ada DR | Backup eksternal, retensi, uji restore, definisi RPO/RTO |
| P1-13 | Single replica/in-memory state; no horizontal scale | Jika Railway scale, session/CSRF/rate/backup rusak | Kunci replicas=1; dokumentasi; jika multi, session/CSRF/store bersama dan DB shared design |
| P1-14 | `PORT` tidak dibaca; start command Railway perlu mapping | Container bound port salah/health gagal | Start command `--port $PORT` atau proxy; uji platform |

### 10.4 Risiko P2 / rekomendasi

- CSP/HSTS/frame headers, cookie `__Host-` (setelah HTTPS), no-store/cache untuk foto, PDF security, dependency update/PyMuPDF test only.
- Encryption at rest/volume, secret manager, non-root/container hardening, resource limits, logging PII.
- Orphan cleanup, PDF logo dependency (`frontend/src/assets/logo.jpg`), PDF in-memory (good) but unduhan tidak disimpan.
- Dokumentasi tidak sinkron: `schema.py` docstring “production uses 6” vs 7; `database.py` docstring approved roots vs actual; README stdlib/optional vs requirements; docstring default port 8775 vs 8780; `frontend/.env` `VITE_BACKEND_TARGET` vs `CIHUY_BACKEND_TARGET`.
- Test artifacts/evidence ignored; jangan commit DB/backup/media/log/build.

### 10.5 Estimasi dan kelayakan sebelum UAT 08.00 WIB

- P0-1/P0-2/P0-3: perubahan kode/konfigurasi + uji integrasi/restore drill; estimasi kasar **2–4 engineer-days**, tergantung pendekatan proxy/static dan scope test.
- P1 penting (health, graceful shutdown, dependency/build, logging, security headers, rate limit, backup offsite): **1–2 engineer-days**; beberapa bisa config/ops.
- Uji deployment dril, backup/restore 83 QRIS/15 foto, smoke UAT, review: **1–2 hari**.
- Total realistis sekitar **4–8 engineer-days** (bukan jam), dengan review/approval; bisa lebih pendek jika P0 sudah ada di branch dan hanya perlu verifikasi, tapi tidak dapat dinyatakan dari repo ini.
- **Realistis sebelum UAT 08.00 WIB?** Untuk Railway production: **tidak**, kecuali tim sudah punya P0 di branch siap, kompres pengecekan, dan menyetujui risiko/rollback; belum terbukti. Untuk UAT Owner di environment testing terisolasi: **ya**, sesuai HIGH-02, asalkan environment/evidence masih valid; UAT bukan pengganti remediation Railway.
- Jangan menggunakan tenggat UAT sebagai alasan memakai testing DB atau bypass P0.

---

## 11. I. Dokumentasi dan keputusan

File yang dibuat: `docs/DEPLOYMENT_READINESS_AUDIT.md` (laporan ini). Tidak ada perubahan kode/konfigurasi/database/backup/media/skrip build/deploy. Tidak ada commit/push/merge/amend.

### 11.1 Kesimpulan

- **Railway production deployment: NO-GO / NOT READY.**
- **UAT Owner terisolasi: GO** berdasarkan HIGH-02, dengan catatan environment testing masih valid dan tidak dipakai production.
- **Testing DB tidak boleh jadi production**; fixture akun, data UAT, path allowlist, dan backup testing bukan produksi.
- P0 wajib ditutup: entrypoint production/`PORT`/static+proxy, path DB produksi, restore/verifikasi QRIS. Setelah itu lakukan deployment drill dan smoke; jangan deploy sebelum P0 dan rollback uji lulus.

### 11.2 Rekomendasi urutan

1. Tutup P0-1/P0-2 dengan desain single origin + volume path disengaja; uji build/start/health/login.
2. Tutup P0-3 pada `f6.restore_backup`/`verify_backup`: salin/verifikasi QRIS, counts, manifest; uji dengan fixture 83 QRIS/15 foto dan kasus file hilang.
3. Tambah P1 critical: health/readiness, graceful shutdown, dependency/build, logging, security headers, backup offsite/retention, single replica/port mapping.
4. Jalankan deployment drill di lingkungan mirror (bukan production): build, backup, migrate/start, smoke, restart, restore isolasi, rollback.
5. Uji ulang regression yang relevan (backend/F6/F8, auth/CSRF/RBAC, upload, backup) dan UAT terkait.
6. Baru pertimbangkan Railway production dengan owner approval dan rollback teruji.

### 11.3 Batas dan lanjutan

- Audit ini tidak membuktikan performa/load, keamanan jaringan Railway, atau DR nyata. Perlu uji platform, volume, HTTPS, backup/restore di salinan, dan monitoring.
- Jika ada perubahan kode/konfigurasi setelah audit, ulangi bagian yang berpengaruh; jangan anggap laporan ini tetap valid untuk build yang berbeda.
- Laporan ini sengaja tidak mencetak secret/password; nilai kredensial tetap dikelola di platform/secret manager.