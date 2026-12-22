# P0-2 — Persistent Volume & Production Database Path

Laporan final P0-2 (Persistent Volume & Production Database Path).

- Branch: `feature/f7`
- HEAD: `009b8684f5df015ba4a1678320228e817269e0e1` (tidak ada commit/push/merge baru)
- Tanggal: 2026-12-20 (WIB)
- Status P0-2: **IMPLEMENTASI + UJI PASS** untuk lingkup path volume/database.
- Status production-ready: **BELUM DIBERKAN**. P0-3 (backup/restore/verifikasi QRIS) belum selesai sesuai batas spesifikasi.
- Deploy Railway: **tidak dijalankan**. Docker di mesin ini tidak tersedia (`docker: command not found`), sehingga image build/container runtime tidak diuji; entrypoint diuji langsung dengan `sh`.
- Data operasional/UAT/testing: tidak diakses, tidak diubah, tidak dipindah. Seluruh test memakai temp directory di `.local/test/`.

## 1. Ringkasan

P0-2 membuat production path pada mount eksplisit aman, membuat SQLite/storage memakai volume yang sama, memperkuat health check, dan menambahkan test/path policy tanpa mengubah business logic POS. `/data/cihuy.sqlite` kini diterima saat production root eksplisit `/data`; path di luar root, traversal, symlink escape, root tidak diizinkan, dan testing DB sebagai production ditolak.

Temuan penting saat verifikasi:

1. `backend.production` sempat memanggil `initialize_database(db_path)` dengan default schema v5, sehingga fresh production startup menghasilkan schema v5 dan health 503. Diperbaiki menjadi `schema_version=SCHEMA_VERSION` (7) di `backend/production.py:367`; ditambah `test_12_fresh_production_startup_uses_schema_v7`.
2. `docker/entrypoint.sh` berakhir dengan CRLF dan gagal saat dijalankan langsung (`set: -`, `$'\r'`, `exec: python not found`). Diubah ke LF; `sh -n` dan validasi entrypoint sekarang lulus.
3. Test order full suite bisa memunculkan path uji di bawah `.local/test` sebagai approved root bila env dev/test tidak dinyatakan false; test P0-2 kini secara eksplisit men-set `CIHUY_DEV_MODE=false`/`CIHUY_TEST_MODE=false` untuk kasus penolakan.
4. Full backend awal sebelum patch test order menampilkan 1 failure/2 error cleanup; run final setelah patch bersih (lihat log).

## 2. Desain yang diterapkan

### 2.1 Production root dan path policy

- `CIHUY_DATA_ROOT` / `--data-root` adalah mount root eksplisit. Docker/entrypoint default `/data`; production direct wajib root (atau approved root dev/test/UAT/demo di mode non-production).
- `backend/database.py:resolve_production_root` (`backend/database.py:127`) dan `resolve_database_path` (`:170`) memeriksa:
  - root absolut, bukan filesystem root (`/`, `<filesystem-root>`), bukan di dalam Android repository/operational DB;
  - containment root → DB; path traversal (`..`) ditolak sebelum `resolve()`;
  - symlink pada setiap komponen path ditolak sebelum `resolve()` (fail-closed, bukan follow lalu cek);
  - fragment forbidden relatif root (`operational`, `production`, Android/operational DB) — mount legit seperti `/mnt/production/data` tidak ditolak karena nama mount sendiri bukan fragment relatif;
  - tanpa root eksplisit, approved roots dev/test/UAT/demo/testing tetap dipakai; dengan root produksi, path di luar root ditolak dan testing DB tidak boleh dipakai sebagai production.
- Media/backup tetap dihitung dari induk DB: `/data/cihuy.sqlite` → `/data/photos/`, `/data/product_photos/`, `/data/backup/`.
- `_ensure_runtime_dirs` (`backend/production.py:277`) membentuk/validasi db parent dan ketiga media sebelum `initialize_database`; symlink media ditolak; temp file nyata membuktikan writable. Ini mencegah DB baru dibuat saat volume/permission buruk.
- Entrypoint (`docker/entrypoint.sh:23`) men-default root `/data`, mengekspor root/db/static, menolak DB di luar root (exit 2), membuat media, lalu `exec` production. Dockerfile (`Dockerfile:17`) men-set `CIHUY_DATA_ROOT=/data` dan chmod entrypoint.

### 2.2 SQLite/WAL/startup/migrasi

- `backend/database.py:connect`/`:connect_validated` memakai `busy_timeout=5000` dan `journal_mode=WAL`; WAL unavailable ditolak closed (`backend/database.py:306`).
- `backend/production.py` kini memanggil `initialize_database(db_path, schema_version=SCHEMA_VERSION)` dengan `SCHEMA_VERSION=7` (`:367`), jadi fresh production menghasilkan v7, bukan v5.
- Existing database tidak di-reset/destruktif; v7 idempotent; startup memvalidasi dan memakai DB existing. Single instance tetap; multi-replica SQLite tidak didukung.
- Startup inisialisasi sebelum bind HTTP; health 503 bila belum siap/invalid, bukan status sehat palsu. (Entrypoint smoke: health 200 v7 setelah startup.)

### 2.3 Health

`GET /api/health` (`backend/production.py:101`) memeriksa:

- database open read-write dan `PRAGMA integrity_check` = ok;
- `PRAGMA user_version` = 7;
- `journal_mode` = wal;
- `photos/`, `product_photos/`, `backup/`, dan db parent writable (temp file), bukan symlink;
- static `index.html` ada/readable.

Response hanya boolean checks + `schema_version`; tidak berisi path/kredensial/data. 200 hanya bila semua true; 503 bila volume/permission/static bermasalah.

### 2.4 Dokumentasi

- `docs/PRODUCTION_ENVIRONMENT_REFERENCE.md`: env `CIHUY_DATA_ROOT`, root policy, health read-write/integrity/WAL, contoh `/data`, checklist.
- `docs/RAILWAY_DEPLOYMENT_GUIDE.md`: volume `/data`, env root/db, drill volume, health, rollback, limitasi P0-3.
- `docs/P0_2_EXECUTION_PLAN.md`: status implemented/verified; audit awal dipertahankan sebagai record.
- `docs/P0_2_PERSISTENT_VOLUME_REPORT.md`: laporan ini.

## 3. Perubahan file

### 3.1 P0-2-specific

| File | Perubahan |
|---|---|
| `backend/database.py` | root eksplisit, containment, traversal/symlink, forbidden fragment, approved roots legacy, WAL/busy_timeout fail-closed |
| `backend/production.py` | `--data-root`/env, validasi root, `_ensure_runtime_dirs` sebelum init, schema v7 eksplisit, health integrity/WAL/writable/static, 503 tanpa path |
| `docker/entrypoint.sh` | default `/data`, guard DB di bawah root, mkdir media, exec production; LF-normalize |
| `Dockerfile` | `CIHUY_DATA_ROOT=/data`, chmod entrypoint |
| `backend/test_p02_persistent_volume.py` | 12 test path/persistensi/WAL/media/backup/permission/roots/fresh v7 |
| `docs/P0_2_EXECUTION_PLAN.md` | plan + status implemented |
| `docs/P0_2_PERSISTENT_VOLUME_REPORT.md` | laporan final |
| `docs/PRODUCTION_ENVIRONMENT_REFERENCE.md` | env/root/health/checklist production |
| `docs/RAILWAY_DEPLOYMENT_GUIDE.md` | volume `/data`, env/drill/health/rollback |

### 3.2 File lain di working tree

Banyak file modified/untracked dari pekerjaan sebelumnya (backend/f5.py, schema.py, server.py, test lain, docs/evidence, frontend, `start-demo.ps1`, dsb.) **tidak diubah oleh P0-2** dan dipertahankan. `backend/production.py`, `Dockerfile`, `docker/entrypoint.sh`, `backend/test_production_entrypoint.py`, `.dockerignore` baru/untracked dari P0-1/P0-2. Tidak ada commit/push/merge/reset.

## 4. Bukti uji

Perintah dijalankan dari `<repo>` dengan Python 3.12 system.

### 4.1 Test P0-2 baru

`python -m unittest backend.test_p02_persistent_volume -v`

Hasil: **12/12 OK** (~6.8 s), 0 skip.

- `test_01` `/data/cihuy.sqlite` diterima dengan root eksplisit.
- `test_02` path di luar mount ditolak; root `/data` dengan DB luar ditolak.
- `test_03` traversal `..` ditolak.
- `test_04` symlink escape (file symlink + resolver mock pada Windows tanpa privilege symlink direktori) ditolak.
- `test_05` root tidak diizinkan dan testing DB sebagai production ditolak.
- `test_06` create/reopen/idempotent startup + dump schema sama.
- `test_07` data marker bertahan setelah restart production.
- `test_08` WAL/SHM/busy_timeout/concurrent.
- `test_09` upload QRIS + product photo, download, delete product photo, restart; QRIS tetap, product 404; backup file sederhana juga bertahan.
- `test_10` startup gagal saat `photos` bukan direktori; health 503 tanpa path internal; recovery 200; POSIX chmod branch hanya bila privelege mengizinkan.
- `test_11` roots dev/test/UAT/demo/testing tetap resolve.
- `test_12` fresh production startup menghasilkan schema v7 dan health 200 semua true.

### 4.2 Full backend

`python -m unittest discover -s backend -t . -p 'test_*.py' -v`

Hasil final: **294 tests OK, 1 skip**, exit 0 (log `.local/test/p02-full-backend5.log`). Run `p02-full-backend3` sebelumnya memiliki 1 ERROR teardown Windows `PermissionError` pada fixture temp (body test lulus); `p02-full-backend4` memakai command tanpa `-t .` sehingga 201 loader error dan bukan hasil produk. Full5 bersih untuk suite, tetapi log masih memuat satu traceback lama di `test_security_cross_user_and_csrf` (`_handle_report_export_pdf` -> `_f6_context` None) yang tidak membuat test gagal; ini pre-existing dan di luar lingkup P0-2, tidak diubah.

### 4.3 Production entrypoint test

`python -m unittest backend.test_production_entrypoint -v`

Hasil: **4 OK, 1 skip** (skip POSIX SIGTERM; Windows `terminate` bukan ekuivalen).

### 4.4 Entrypoint smoke langsung

`sh docker/entrypoint.sh` dengan temp volume/static/dist, health loop:

- `/api/health` **200**: `database/schema/wal/media/storage/static` semua true, `schema_version: 7`.
- direktori `backup`, `cihuy.sqlite`, `photos`, `product_photos` terbentuk di volume.
- DB di luar root → exit **2** dengan `CIHUY_DB_PATH must be below CIHUY_DATA_ROOT`.
- `sh -n docker/entrypoint.sh` lulus; file LF.
- Docker tidak tersedia, sehingga `docker build/run` tidak dijalankan.

### 4.5 Frontend

- `npm run typecheck` → exit 0.
- `npm run lint` → exit 0.
- `npm run test` → **199/199 passed** (run final). Run awal ada 1 flaky `DeliveryPage` timeout (198/199); test isolated 6/6 dan run ulang 199/199; ini flake test harness, bukan perubahan P0-2.
- `npm run build` → exit 0 (Vite build sukses; ada warning chunk >500 kB dan `__dirname` native loader, tidak mengubah hasil).

### 4.6 Bukti persistence

- `test_07`: marker `p02_restart_marker` tersimpan dan terbaca setelah restart process production.
- `test_09`: QRIS bytes dan product PNG di-upload ke `/data/photos` dan `/data/product_photos`, didownload identik, product photo dihapus (404), QRIS tetap; backup file di `/data/backup` bertahan setelah restart.
- `test_12`: fresh production DB `PRAGMA user_version=7`, health all true.
- Live smoke: health 200 semua checks true + v7 pada temp volume.

## 5. Acceptance criteria / DoD

| Kriteria | Status | Bukti/catatan |
|---|---|---|
| Production path policy aman (root eksplisit, traversal/symlink, testing DB bukan production, approved roots dipertahankan) | PASS | test_01–05, test_11 |
| Database berjalan pada volume yang diizinkan | PASS | test_01, test_06, test_12, entrypoint smoke |
| Data bertahan setelah restart | PASS | test_07, test_09 |
| Media dan backup tersimpan pada volume | PASS | test_09 (QRIS/product/backup file); backup full/restore P0-3 belum |
| Health memvalidasi storage | PASS | test_10 (503/recovery), health 200 all true |
| Automated tests baru lulus | PASS | 12/12 |
| Regression tidak menunjukkan regresi baru | PASS dengan catatan | full backend OK; frontend OK; Vitest transient flake sejak run awal, final 199/199; 6 Playwright P0-1 harness failures tetap known, tidak dimaskakan |
| Dokumentasi diperbarui | PASS | reference/Railway/plan/report |
| Tidak ada perubahan data existing yang tidak disengaja | PASS | temp DB only; no operational/UAT/testing access; no git reset/clean/checkout --force; pre-existing changes preserved |

Catatan: `PASS` di atas untuk lingkup P0-2. **Bukan** klaim production-ready/backup-restore QRIS; P0-3 belum selesai.

## 6. Risiko/limitas yang masih tersisa

1. Docker/Railway: Docker tidak tersedia; image build dan volume platform Railway belum diuji. Dokumentasi dan entrypoint direct test saja.
2. Windows symlink: membuat symlink direktori butuh privilege; test_04 memakai file symlink + mock resolver. Perlu konfirmasi POSIX/CI untuk symlink direktori asli.
3. Permission denial: Windows/root tidak menjalankan cabang chmod asli; test_10 memakai blocker file reguler. POSIX non-root branch belum diexercise di sesi ini.
4. P0-3: backup/restore/verifikasi QRIS belum tervalidasi; test_09 hanya membuktikan file backup sederhana bertahan, bukan prosedur restore.
5. Single instance: multi-replica/network filesystem SQLite tidak didukung; Railway volume harus single disk/local.
6. Health read-write probe menulis temp file di db/media (tidak mengubah data bisnis); ini sengaja untuk membuktikan writable.
7. Full backend awal punya flake/order/cleanup; final bersih, tetapi test suite tetap panjang dan ada ResourceWarning (tidak mengubah hasil).
8. Working tree masih dirty dengan banyak perubahan pre-existing; review/merge manual diperlukan. Tidak ada commit.
9. Entrypoint diuji dengan `sh`/direct, bukan container Docker; CRLF sudah diperbaiki, tetapi image build belum.

## 7. Rollback / operasi

- Karena tidak ada commit, rollback P0-2 dilakukan dengan revert file P0-2-specific (database.py/production.py/entrypoint/Dockerfile/tests/docs) atau restore dari backup working tree; jangan `git clean`/force checkout karena ada pekerjaan pre-existing.
- Untuk deployment: mount volume `/data`, set `CIHUY_DATA_ROOT=/data`, `CIHUY_DB_PATH=/data/cihuy.sqlite`, origin HTTPS, single instance; entrypoint membuat media/backup dan menolak path di luar root.
- Data: backup eksternal sebelum perubahan; restore/QRIS P0-3 belum aman untuk diklaim.
- Jika health 503: periksa root/DB/schema/WAL/media/static/permission; jangan jalankan dev/test untuk menyembunyikan.

## 8. Working tree / commit

- HEAD: `009b8684f5df015ba4a1678320228e817269e0e1`
- Branch: `feature/f7`
- Tidak ada commit/push/merge/reset/amend/checkout --force.
- Working tree: banyak modified/untracked dari pekerjaan sebelumnya; P0-2 menambahkan/mengubah file di §3.1. `git status` masih dirty; review manual diperlukan sebelum commit oleh user.
- Semua temp/evidence P0-2 di `.local/test/` (tidak ada `/data` sungguhan, DB operasional/UAT/testing tidak diubah).

## 9. Kesimpulan

P0-2 lulus untuk lingkup: path policy aman, database/media/backup pada volume, restart persistence, health storage, test baru 12/12, dan regression backend/frontend tanpa regresi baru. Klaim production-ready ditahan sampai P0-3 (backup/restore QRIS) dan uji container/Railway platform. Jangan melanjutkan ke P0-3 tanpa instruksi berikutnya.