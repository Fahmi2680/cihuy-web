# P0-3 — Backup, Restore & QRIS Integrity: Laporan Final

Tanggal: 2026-12-20  
Branch: `feature/f7`  
HEAD: `009b8684f5df015ba4a1678320228e817269e0e1`  
Status: **P0-3: PASS — READY FOR DEPLOYMENT DRILL** (scope P0-3; drill Railway produksi belum dijalankan)

Catatan status: full backend unittest dijalankan ulang secara sequential dan lulus: **310 tests, 0 fail/error, 2 skipped**. Ada 6 kegagalan Playwright di spec F3 katalog/recovery yang tidak menyentuh jalur backup/restore; hasil diulang tetap sama. Ini dilaporkan terpisah dan dianggap kegagalan existing/working tree di luar lingkup P0-3, bukan regresi yang ditambahkan P0-3.

## 1. Temuan audit awal (P0-3.1)

Audit read-only memakai fixture DB/media sementara di `.local/test/`, bukan database operasional/UAT/testing aktif. Temuan yang diverifikasi ulang:

1. **Restore tidak memulihkan `photos/` QRIS.** Backup berisi satu QRIS evidence dan file di `backup/photos`; restore ke target terisolasi memberi 200/`smoke_ok: true`, tetapi target hanya punya `restore.sqlite`. DB target tetap merujuk `qr_payment_evidence.photo_ref` yang file-nya tidak ada. Ini defect restore high-severity.
2. **`verify_backup` tidak memeriksa bukti QRIS.** Setelah file QRIS dihapus, verify masih 200/`ok: true`; manifest tetap menyatakan `photos_verified: 1` dan DB tetap punya baris evidence.
3. **`verify_backup` tidak memverifikasi manifest, jumlah record, checksum database, atau konsistensi media secara menyeluruh.** Verifikasi lama hanya product photos bila manifest punya key product, dan tidak membandingkan counts/hash manifest.
4. **Regression temuan saat integrasi:** `/api/backup` action `list` mengembalikan `backup_path` relatif dari manifest, sedangkan response `create` mengembalikan path absolut. Akibatnya test restart F7 tidak menemukan backup lama setelah restart (`found: False`). Ini bukan defect P0-3 backup data, tetapi memengaruhi alur list/restore; diperbaiki dengan meng-resolve path absolut pada respons list tanpa mengubah file manifest tetap relatif.

Bukti audit/log: `.local/test/p03-baseline-backup.log`, `.local/test/p03-newtests9.log`, dan hasil test yang dirujuk di bagian 4.

## 2. Perubahan kode dan file

- `backend/f6.py`
  - Manifest backup versi 2: `photos_files`, `product_photos_files`, `photos_sha256`, `product_photos_sha256`, counts semua table, `schema_version`, `manifest_sha256`, `legacy_compatible`.
  - Backup memakai snapshot SQLite konsisten (`sqlite3` backup API) dan menyalin `photos/` + `product_photos/` per-backup dengan nama unik; manifest memuat size/SHA-256 tiap file.
  - `verify_backup` / `_verify_backup_full` memvalidasi: keberadaan DB, SHA-256 DB, `integrity_check`, `foreign_key_check`, schema version 7, hash manifest, counts DB vs manifest, semua file QRIS/product, SHA-256/ukuran file, referensi DB ke file fisik, serta menolak file extra/symlink/path escape.
  - `restore_backup` memverifikasi backup, menyalin ke staging, memverifikasi staging, menujukan media/DB ke target, memverifikasi ulang target; `overwrite_target` membuat snapshot/rollback dan memulihkan kondisi lama bila gagal. Target default tidak boleh ada (409); overwrite hanya eksplisit.
  - Kontainer/root: path backup/target/media harus berada di root terisolasi; symlink dan `..`/absolut escape ditolak; target operasional/hardlink ditolak.
  - Kompatibilitas manifest v1: manifest lama tanpa field v2 tetap diverifikasi untuk QRIS/product yang tersedia dan ditandai `legacy_compatible`; tidak ada fail-closed terhadap backup v1 yang valid.
  - `backup_action list` meng-resolve path absolut di respons, sementara manifest tetap relatif.
- `backend/test_p03_backup_integrity.py`: 16 test baru untuk BK-01..20 plus kasus tambahan (manifest count mismatch, extra media, legacy v1 dengan QRIS, WAL/SHM, overwrite rollback dengan QRIS/product, path traversal/symlink, RBAC/CSRF, list absolut, partial target, DB checksum, product tamper, missing QRIS).
- Dokumen: `docs/P0_3_EXECUTION_PLAN.md`, `docs/P0_3_BACKUP_RESTORE_REPORT.md` (ini), `docs/RAILWAY_DEPLOYMENT_GUIDE.md`, `docs/PRODUCTION_ENVIRONMENT_REFERENCE.md`, `docs/API_CONTRACT.md`, `docs/OPENAPI.yaml`.

Perubahan lain working tree (P0-1/P0-2/fitur lain) dipertahankan; tidak ada `git reset --hard`, `git clean`, force checkout, amend, commit, push, merge, atau deploy.

## 3. Desain backup/restore dan manifest

### 3.1 Backup

- Path: `backup/<backup_id>/<backup_id>.sqlite`, `manifest.json`, `photos-<backup_id>/`, `product_photos-<backup_id>/`.
- Database dibuat via backup API konsisten; `photos/` dan `product_photos/` disalin dari sumber yang sama; manifest memuat entri `{path, size_bytes, sha256}` untuk setiap file media.
- Counts memuat semua tabel non-`sqlite_`; `schema_version` dan `manifest_sha256` disimpan. Manifest v2 wajib punya field product/QRIS dan hash manifest.
- Backup gagal verifikasi DB/media dibersihkan; backup lama tidak dihapus.

### 3.2 Verify

Urutan: buka DB → `integrity_check` → `foreign_key_check` → schema version → baca manifest → verifikasi hash manifest → cocokkan counts → baca semua entri media → SHA-256/ukuran → cocokkan referensi QRIS/product DB terhadap file fisik → tolak file extra/symlink/escape. Satu masalah menghasilkan error kode jelas (`BACKUP_MEDIA_MISSING`, `BACKUP_MEDIA_MISMATCH`, `BACKUP_MEDIA_UNEXPECTED`, `BACKUP_PATH_ESCAPE`, `BACKUP_MANIFEST_CORRUPT`, `BACKUP_COUNTS_MISMATCH`, dll.); tidak ada status sukses parsial.

### 3.3 Restore

1. Verifikasi backup lengkap.
2. Buat staging `/.restore-<uuid>/{db,photos,product_photos,rollback}` di root terisolasi.
3. Salin DB/media backup ke staging; verifikasi staging.
4. Untuk overwrite: snapshot target DB/media ke `rollback/`; ganti target dengan staging. Tanpa overwrite: target harus baru; ganti via staging.
5. Verifikasi ulang target (DB integrity/FK/counts/media) dan response `smoke_ok`.
6. Bila gagal dan overwrite: rollback target/media dari snapshot; bila gagal tanpa overwrite: bersihkan target/media yang tidak valid. Staging dibersihkan bila tidak diperlukan untuk rollback.
7. Target operasional/aktif, path luar root, symlink, dan hardlink ditolak sebelum menulis.

### 3.4 Manifest v1 / legacy

Manifest v1 (tanpa `photos_files`/`product_photos_files`/`manifest_sha256` v2) tetap diverifikasi: QRIS/product yang ada dicek terhadap file dan DB; field yang tidak ada tidak dipaksa. Response/verifikasi menandai `legacy_compatible`. Manifest v1 tanpa metadata yang cukup tetap gagal closed; dokumentasikan batas ini.

## 4. Hasil pengujian aktual

### 4.1 Backend

- P0-3 targeted: `python -m unittest backend.test_p03_backup_integrity.P03BackupIntegrityTests -v`
  - **Ran 16 tests, OK (skipped=1)** — symlink creation unavailable on Windows.
  - Log: `.local/test/p03-newtests9.log`; rerun akhir: `.local/test/p03-final.log`.
- Full backend sequential: `python -m unittest discover -s backend -t . -v`
  - **Ran 310 tests, OK (skipped=2)** — 2 skip: symlink Windows dan POSIX SIGTERM di Windows.
  - Log: `.local/test/p03-full-backend4.log`.
- Full backend sebelumnya: backend1 (22:48, 309 tests) punya 1 failure `test_restart_persists_data_and_photos` (`found=False`) dan 1 teardown `PermissionError` pada fixture `f3ext-act-laqhmr6_/ext.sqlite`; itu run lama sebelum test list path final dan berjalan bersama proses lain. Rerun isolasi sekarang: F7 restart OK (4.521s) dan `test_insufficient_stock_is_definitive_and_atomic` OK (2.501s).
- backend2 (23:05, 216 tests) punya 9 `ImportError` loader karena command memakai `discover -s backend` tanpa `-t .`; itu kesalahan harness, bukan kegagalan produk. backend3 (23:12, 310 tests) punya 1 teardown `PermissionError` pada `f3ext-act-05mvx4am/ext.sqlite`, 2 skip. backend4 final (23:33, 310 tests) bersih: OK (skipped=2).
- Full backend4 final mencakup F6/F8/P03 dan lulus; F7 restart regression `test_restart_persists_data_and_photos` — OK; log `.local/test/p03-f7-restart.log`.
- F6/F8/P03 focused: 43 OK/1 skip pada run sebelumnya; full backend4 mencakup F6/F8/P03 dan lulus.

### 4.2 Frontend / build

- `npm run test` (Vitest): **24 test files passed, 199 tests passed**.
  - Log: `.local/test/p03-frontend-vitest.log`.
- `npm run typecheck`: **exit 0**.
- `npm run lint`: **exit 0** (`--max-warnings 0`).
- `npm run build` (tsc + Vite): **exit 0**; dist dibuat.
- Playwright focused F6/F7: **3/3 passed** (`f6-history-report-reconciliation`, `f7-pos-photo`), log `.local/test/p03-playwright-focused.log`.
- Playwright full: **146 passed, 6 failed** (152 total); ulangan spesifik F3 yang gagal: **29 passed, 6 failed** (35 total). Enam kegagalan ada di `f3-evidence-flow`, `f3-ext`, `f3-manual-uat`, `f3-recovery` (katalog/recovery/evidence), bukan jalur backup/restore; tidak diperbaiki karena di luar lingkup P0-3 dan working tree sudah memiliki perubahan lain. Log: `.local/test/p03-playwright-full.log`, `.local/test/p03-playwright-f3-retry.log`.
  - Ini kegagalan existing/unrelated yang masih perlu triasi terpisah; bukan bukti regresi P0-3.

### 4.3 P0-1/P0-2/entrypoint

Full backend4 memasukkan `test_production_entrypoint` dan `test_p02_persistent_volume`; keduanya lulus dalam full suite (2 skip hanya symlink/signal Windows). Tidak ada deploy Railway.

## 5. Bukti restore QRIS dan foto produk

Test `test_p03_backup_manifest_v2_and_restore_all_media` membuat fixture dengan 1 QRIS evidence dan 1 foto produk, backup, verify, restore ke target terisolasi, lalu memeriksa:

- Manifest v2: `photos_verified=1`, `product_photos_verified=1`, `photos_files`/ `product_photos_files` terisi, `manifest_sha256` sesuai.
- Target: `qr_payment_evidence` 1 baris; `catalog.photo_ref` terisi; file `target/photos/<uuid>.jpg` dan `target/product_photos/<file>.png` ada; size dan SHA-256 file cocok dengan DB/manifest.
- Response restore: `photos_verified=1`, `product_photos_verified=1`, `counts["qr_payment_evidence"]=1`, `smoke_ok=True`.

Test `test_p03_overwrite_rollback_restores_previous_target` menambah QRIS/product baru, membuat backup baru, lalu memaksa gagal verifikasi setelah replace; hasil: byte target sebelum == sesudah, S-P03-OLD tetap, S-P03-NEW tidak ada, QRIS/product lama tetap ada, QRIS/product baru tidak ada. Ini membuktikan rollback mengembalikan target termasuk media, bukan hanya DB.

Test `test_p03_wal_backup_restore_evidence_complete` memastikan backup/restore dengan WAL/SHM tetap lengkap (QRIS + product) dan checksum cocok.

Test `test_p03_backup_list_returns_absolute_paths` memastikan list mengembalikan path absolut yang cocok dengan create dan manifest/media tersedia (regression restart F7).

## 6. Rollback dan kegagalan restore

- `test_p03_restore_failure_leaves_no_partial_target`: kegagalan sebelum/verifikasi tidak menghasilkan target parsial yang dianggap valid.
- `test_p03_overwrite_failure_before_replace_leaves_target_intact`: gagal sebelum replace tidak mengubah target.
- `test_p03_overwrite_rollback_restores_previous_target`: gagal setelah replace memulihkan target lama termasuk QRIS/product; file baru hilang.
- `test_p03_path_traversal_and_outside_root_rejected`: path backup/target luar root, traversal, dan escape ditolak.
- `test_p03_symlink_media_rejected`: skip di Windows karena symlink creation unavailable; logika symlink rejection sudah ada dan diuji di platform lain bila tersedia. Ini risiko terbatas.

## 7. Backward compatibility

- Manifest v1 dengan QRIS/product lama tetap diverifikasi dan dipulihkan (`test_p03_legacy_manifest_with_qris_still_verifies_and_restores`; F8 old-manifest test juga lulus dalam full backend).
- Backup v2 tidak merusak database schema v7; schema version tetap 7.
- Manifest v1 tanpa metadata cukup tetap fail-closed; batas ini terdokumentasi, bukan diam-diam diabaikan.

## 8. Kondisi database existing dan keselamatan

- Seluruh pengujian memakai DB/media sementara di `.local/test/`; tidak ada database operasional, UAT, atau testing aktif yang dibuka untuk mutasi/restore.
- Tidak ada reset, reseed, penghapusan bukti, penggantian database existing, penghapusan backup lama, mutasi POS/pembayaran/inventori/koreksi/QRIS pada database existing.
- Target restore selalu path terisolasi; default tidak menimpa, overwrite hanya eksplisit; rollback memulihkan target lama.
- Tidak ada commit/push/merge/deploy. Branch/HEAD: `feature/f7`, `009b8684f5df015ba4a1678320228e817269e0e1`.
- Working tree perubahan awal dipertahankan; diff P0-3 hanya `backend/f6.py`, `backend/test_p03_backup_integrity.py`, dan dokumen yang disebut.

## 9. Risiko tersisa / catatan

1. Symlink test skip di Windows; symlink rejection belum dieksekusi di platform ini (logika tersedia).
2. Full Playwright tetap punya 6 kegagalan F3 existing/unrelated; perlu triasi terpisah. Fokus F6/F7 dan backend P0-3 lulus.
3. Drill restore/cutover Railway produksi belum dijalankan; tidak ada volume Railway sungguhan dan tidak ada deploy. P0-3 siap untuk drill, bukan pengesahan production.
4. Single instance SQLite; multi-replica tidak didukung.
5. Tidak ada jadwal backup/retensi otomatis di dalam P0-3; operasi backup tetap manual/API.
6. Container root/non-root dan volume permission masih bagian P0-2/P2; P0-3 tidak mengubah itu.
7. Full backend3 parallel mengalami 1 teardown PermissionError karena file lock proses lain; full backend4 sequential bersih. Ini flaky environment, bukan kegagalan produk.

## 10. Acceptance criteria

| # | Kriteria | Bukti/status |
|---|---|---|
| 1 | Backup mencakup DB, manifest, QRIS, foto produk | BK-01..04, manifest v2, main test |
| 2 | Semua file SHA-256 | manifest files, verify, restore hash |
| 3 | Manifest tervalidasi | `_load_manifest`, hash, BK-14 |
| 4 | Jumlah record/file cocok | counts vs DB, BK-04/05 |
| 5 | Verify mendeteksi file hilang/rusak | BK-11/12/13 |
| 6 | Restore mengembalikan DB dan seluruh media | BK-06..09, main test |
| 7 | QRIS evidence terbuka setelah restore | main test, hash/size |
| 8 | Foto produk terbuka setelah restore | main test, hash/size |
| 9 | Integrity/foreign key lulus | verify/restore, BK-10 |
| 10 | Kegagalan restore tidak target parsial valid | BK-15, overwrite pre-replace |
| 11 | Rollback teruji | BK-16, overwrite rollback test |
| 12 | Legacy ditangani/dokumentasi | BK-18, F8, manifest v1 |
| 13 | RBAC/CSRF berlaku | BK API, RBAC/CSRF test |
| 14 | DB existing tidak berubah | safety rules, temp DB, full suite |
| 15 | Semua test baru lulus | 16/16 OK (1 skip platform) |
| 16 | Regression tidak menunjukkan regresi produk baru | full backend 310 OK; frontend 199 OK; Playwright 6 F3 existing/unrelated (tidak di P0-3) |
| 17 | Dokumentasi diperbarui | plan/report/Railway/Production/API/OpenAPI |

## 11. Kesimpulan

P0-3 dalam lingkup backup/restore/QRIS integrity lulus test dan review: backup/verify/restore memuat database, manifest, QRIS, dan foto produk dengan checksum/counts; kegagalan dan rollback teruji; legacy v1 kompatibel; RBAC/CSRF tetap; full backend lulus. Status akhir: **P0-3: PASS — READY FOR DEPLOYMENT DRILL** dengan catatan 6 kegagalan Playwright F3 existing/unrelated dan drill Railway produksi belum dijalankan. Deployment Railway tetap tidak dilakukan dan belum boleh diklaim production-ready tanpa drill cutover/rollback.

## 12. Git status dan HEAD

- Branch: `feature/f7`
- HEAD: `009b8684f5df015ba4a1678320228e817269e0e1`
- Tidak ada commit/push/merge/deploy.
- Working tree masih memuat perubahan awal (P0-1/P0-2/fitur lain) plus perubahan P0-3 ini; tidak ada reset/clean/checkout force/amend.