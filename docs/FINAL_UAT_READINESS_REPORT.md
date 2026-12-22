# Laporan Final UAT Environment Readiness — Dimsum Cihuy Web

Waktu pemeriksaan: 2026-12-20 16:21–16:28 WIB; addendum HIGH-01/HIGH-02 17:07–17:24 WIB
Target handover: Owner, 21 Desember 2026 pukul 08.00 WIB
Mode: audit read-only awal; HIGH-01 restart terkontrol dan HIGH-02 backup/verifikasi adalah remediation yang disetujui. Tidak ada reset/reseed, database baru, perubahan schema, restore ke aktif, atau commit/push/merge.
Lokasi repo: `<repo>`

## Ringkasan Keputusan

Status kesiapan akhir: **SIAP / GO untuk UAT Owner** setelah HIGH-01 dan HIGH-02.

Audit awal 16:21 menemukan dua blocker High: backend testing stale dan backup terbaru tidak memuat foto produk ID #15. Keduanya telah ditutup:
1. HIGH-01 me-restart backend testing (PID 18888, start 17:07:04 WIB) setelah `backend/server.py` mtime 15:38:03 WIB, lalu memverifikasi login Owner/Kasir, tab katalog, modal Edit, validasi duplikat, dan POS tanpa ID 15/16/17.
2. HIGH-02 membuat backup baru `cihuy-20261220T102156240759Z` pada 17:21:56 WIB melalui aplikasi, memuat 83 QRIS dan 15 foto produk, memverifikasi manifest/integrity/FK/SHA/counts, dan memastikan data bisnis/media tidak berubah.

## Matriks Pemeriksaan

| No | Pemeriksaan | Status | Bukti aktual | Temuan |
|---|---|---|---|---|
| 1 | Backend testing berjalan pada 127.0.0.1:8802 | PASS | `Get-NetTCPConnection`/`netstat`: listener `127.0.0.1:8802` PID 12956. Command line: `python -m backend.server --port 8802 --db <repo>/.local/testing/cihuy-testing-2026.sqlite`. `GET http://127.0.0.1:8802/api/csrf-token` HTTP 200 JSON. | Tidak ada konflik port. Proses memakai Python 3.14.9 dari tool Hermes, bukan Python 3.12 sistem. |
| 2 | Frontend testing berjalan pada localhost:5195 | PASS | Listener `0.0.0.0:5195` PID 4112, command line `vite --host 0.0.0.0 --port 5195 --strictPort --bypass-lock`. `GET http://localhost:5195/` HTTP 200 `text/html`. `GET http://localhost:5195/api/csrf-token` HTTP 200 JSON. | Frontend terbuka di `0.0.0.0`, bukan hanya localhost; ini membuka akses LAN. Jika memang untuk HP/LAN sesuai guide, catat sebagai eksposur yang disengaja; jika tidak, batasi bind ke loopback. |
| 3 | Health check backend dan frontend | PASS | Backend `/api/csrf-token` HTTP 200 `application/json`; frontend root HTTP 200 `text/html`; proxy frontend `/api/csrf-token` HTTP 200. | Tidak ada endpoint `/api/health` khusus; `GET /api/health` mengembalikan 404 di backend dan frontend. Liveness check memakai `/api/csrf-token` sesuai skrip `start-testing.ps1`. |
| 4 | Database aktif benar-benar `.local/testing/cihuy-testing-2026.sqlite` | PASS | Command line proses backend PID 12956 menunjuk path tersebut; log startup backend juga menulis path yang sama. File ada: 6.656.000 byte, mtime 2026-12-20 15:23:03 WIB. | Tidak ada database lain yang dipakai proses 8802. |
| 5 | `PRAGMA integrity_check` = ok | PASS | Query read-only `mode=ro`: `PRAGMA integrity_check` mengembalikan `[('ok',)]`. | Tidak ada temuan. |
| 6 | `PRAGMA foreign_key_check` kosong | PASS | Query read-only: `PRAGMA foreign_key_check` mengembalikan `[]`. | Tidak ada temuan. |
| 7 | Schema version = 7 | PASS | Query read-only: `PRAGMA user_version` = `7`; `PRAGMA journal_mode` = `delete`. | Tidak ada temuan. |
| 8 | Akun Owner dan Kasir tersedia dan bisa login | PASS | Tabel `cashier`: `owner` role `owner` `is_active=1`; `kasir` role `kasir` `is_active=1`. Hash PBKDF2-SHA256 kedua akun cocok dengan kredensial testing terdokumentasi (kata sandi tidak dicetak). `session` berisi sesi auth testing. | Setelah HIGH-01, login Owner dan Kasir diverifikasi melalui browser ke port testing; efek samping hanya baris session, data bisnis tidak berubah. |
| 9 | Katalog ID #0 aktif, ID #15 dan #16 nonaktif | PASS | Read-only `catalog`: ID 0 `Dimsum Mentai`, `paket`, `shared_pool`, `is_active=1`; ID 15 `Dimsum Mentai`, `eceran`, `shared_pool`, `is_active=0`; ID 16 `Dimsum Mentai`, `paket`, `shared_pool`, `is_active=0`. Total 18 baris: 15 aktif, 3 nonaktif (ID 15, 16, 17). Grup nama duplikat `dimsum mentai` = ID 0, 15, 16 (warisan BUG-UAT-002). | ID 17 juga nonaktif; tidak ada produk yang dihapus. Jangan menghapus ID 15/16 karena masih dirujuk sebagai baris historis. |
| 10 | POS tidak menampilkan produk nonaktif | PASS | `backend/server.py` `_handle_catalog` action `list` untuk kasir memakai `where c.is_active=1 and c.price>0 ...`; `frontend/src/features/cashier/PosPage.tsx` menolak `is_active !== 1`, `is_internal`, dan `can_sell === false`. Query read-only yang mereplikasi daftar kasir menghasilkan 14 ID: `[0,1,2,3,4,6,7,8,9,10,11,12,13,14]`; ID 15, 16, 17 tidak ada. Semua paket `shared_pool` aktif memiliki komposisi kanonik. | HIGH-01/HIGH-02 memverifikasi lewat browser: POS Kasir 14 kartu, exact `Dimsum Mentai Rp22.000 / pcs Paket` 1, `Dimsum Biasa` 0, API IDs `0–4,6–14` tanpa 15/16/17, tidak ada `/api/sale`. Bukti E2E fixture sebelumnya: `catalog-ux.spec.ts` 3/3 PASS. |
| 11 | Bukti QRIS dan foto produk masih dapat diakses | PASS | QRIS: 83 baris `qr_payment_evidence`; 0 file hilang, 0 size mismatch, 0 SHA-256 mismatch, 0 content type tidak valid; direktori `photos/` berisi 83 file. Foto produk: 15 baris `catalog.photo_ref`; 0 file hilang, 0 magic byte salah; direktori `product_photos/` berisi 15 file. Uji domain read-only dengan konteks owner: `f6.photo_download` mengembalikan `application/pdf` 72.954 byte; `f8.product_photo_download` mengembalikan `image/png` 2.802 byte. | Backup HIGH-02 memuat 15 foto produk; lihat baris #12. Login Owner dan Kasir telah diverifikasi melalui browser setelah restart; penulisan session adalah efek auth yang diizinkan. |
| 12 | Backup terbaru tersedia | PASS | Backup baru HIGH-02: `.local/testing/backups/cihuy-20261220T102156240759Z.sqlite` (6.656.000 byte) + manifest, dibuat 17:21:56 WIB melalui aplikasi oleh Owner. Manifest `created_at=2026-12-20T10:21:56Z`; SHA-256 DB `f4ea186f...2a86` cocok; `integrity_check=ok`; `foreign_key_check` kosong; `user_version=7`; counts sale 4187, correction 51, stock_discrepancy 33, qr_reconciliation 12, qr_payment_evidence 83; photos 83/83; product_photos 15/15; hash manifest `ee6f9975...1f63636`. Backup lama 4 tetap ada; total daftar 5. | Backup ini dibuat setelah HIGH-01 dan memuat 15 foto produk; tidak ada file hilang/mismatch. Restore ke DB aktif tidak dijalankan. |
| 13 | Tidak ada proses server ganda atau port conflict | PASS | Audit awal: `127.0.0.1:8802` PID 12956 dan `0.0.0.0:5195` PID 4112. Setelah HIGH-01: backend PID 18888 (start 17:07:04 WIB) dan frontend PID 18200 (start 17:07:06 WIB); satu listener per port. Proses terkait satu python3 backend, satu node Vite, dan wrapper start-testing; tidak ada listener ganda/port conflict. | `testing.pids.json` mencatat PID wrapper powershell, bukan child python/node; skrip stop memakai process tree. Tidak ada duplikasi proses. |
| 14 | Working tree dan perubahan Catalog UX terbaru tersedia | PASS (runtime) / source belum commit | Branch `feature/f7`; HEAD `009b8684f5df015ba4a1678320228e817269e0e1`; working tree dirty: 72 modified + 17 untracked. `CatalogPage.tsx` diff 379 baris; `CatalogPage.test.tsx` diff 271 baris; `catalog-ux.spec.ts` untracked. Vite menyajikan modul terbaru. Setelah HIGH-01 backend PID 18888 start 17:07:04 WIB, lebih baru dari `backend/server.py` mtime 15:38:03 WIB; proses aktif memuat file terbaru. | Runtime backend sudah diperbarui dan diverifikasi. Perubahan belum di-commit sesuai instruksi; working tree tetap dirty. |

## Temuan dan Status Tindak Lanjut

### High — Sudah ditutup oleh HIGH-01/HIGH-02
1. **Restart backend testing agar memuat `backend/server.py` terbaru — DONE.**
   - Bukti: PID 12956 start 14:59:19 WIB dan mtime server 15:38:03 WIB pada audit awal; setelah HIGH-01 backend PID 18888 start 17:07:04 WIB, lebih baru dari mtime server.
   - Tindakan: `start-testing.ps1 -Stop` lalu `start-testing.ps1`; health check, login Owner/Kasir, tab katalog, modal Edit, duplikat, dan POS nonaktif divalidasi ulang.

2. **Buat backup baru yang memuat seluruh data/foto terkini — DONE.**
   - Bukti: backup baru `cihuy-20261220T102156240759Z` dibuat 17:21:56 WIB; 83 QRIS dan 15 foto produk; manifest/integrity/FK/SHA/counts verifikasi; backup lama 4 tetap ada.
   - Tindakan: login Owner, Backup & Recovery, tombol Buat backup, verifikasi aplikasi dan read-only.

### Catatan non-blocking / residual
3. **Frontend bind `0.0.0.0:5195`.** Membuka akses LAN; disengaja untuk UAT HP/LAN. Pastikan jaringan tepercaya; bila hanya PC lokal, pertimbangkan bind loopback.
4. **Tidak ada endpoint `/api/health`.** `/api/health` 404; liveness memakai `/api/csrf-token`. Tidak memblokir.
5. **Duty open #731** (`kasir`, opened `2026-12-19 13:43:08`, `closed=NULL`) tetap ada dan tercatat dalam backup. Penutupan shift adalah mutasi dan di luar lingkup HIGH-02; disarankan review Owner/UAT lead sebelum 08.00 WIB. Ini catatan operasional, bukan kegagalan backup/readiness.
6. **Working tree belum bersih.** 72 modified + 17 untracked; perubahan Catalog UX belum di-commit sesuai instruksi. Tidak ada commit/push/merge.
7. **Restore belum diuji.** Tidak diminta dalam HIGH-02 dan berisiko mengubah DB aktif; tidak ada restore ke aktif.

## Bukti dan Integritas Audit

- Audit awal 16:21 read-only: DB mtime `2026-12-20 15:23:03 +0700`, ukuran 6.656.000 byte, tanpa `-journal/-wal/-shm` baru. Setelah HIGH-01/HIGH-02, ukuran DB tetap 6.656.000 byte; mtime berubah karena login/session (`17:23:09 +0700`), tetapi counts/hash bisnis, 83 QRIS, dan 15 foto produk sama dengan preflight.
- Semua query audit awal memakai SQLite URI `mode=ro`; fungsi download foto hanya membaca file/baris. Backup dibuat melalui API aplikasi dengan SQLite backup API, bukan copy manual; verifikasi backup read-only.
- `session` berisi sesi auth testing (owner/kasir); login browser hanya mengubah/mengganti baris session, bukan data bisnis.
- Pemeriksaan git memakai `GIT_OPTIONAL_LOCKS=0 git --no-optional-locks`; `git diff --check` untuk file terkait bersih. Backup, laporan, index screenshot, dan evidence JSON ditambahkan; tidak ada commit/push/merge.
- File bukti: `docs/HIGH02_READINESS_REMEDIATION_REPORT.md`, `docs/HIGH02_PREFLIGHT_EVIDENCE.json`, `docs/SCREENSHOT_DOCUMENTATION_INDEX.md` (entry 26), dan screenshot `08-owner-backup/26-backup-recovery-verified.png`.

## Rekomendasi Akhir

**GO untuk handover UAT Owner 21 Desember 2026 08.00 WIB.** HIGH-01 dan HIGH-02 selesai; backup baru valid dan data/media tidak berubah. Terapkan catatan non-blocking: review duty open #731, pastikan jaringan LAN tepercaya, dan catat bahwa restore tidak diuji. Jangan lakukan reset/reseed atau restore ke database aktif tanpa persetujuan.
