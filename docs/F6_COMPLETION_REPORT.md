# Laporan Penutupan Implementasi F6

Tanggal: 18 Desember 2026
Cabang: `feature/f6`
Base: `b124e3c2fe67610553e385b44380ea168caafe7d`
Status: TECHNICALLY CLOSED — READY FOR UAT. UAT final, persetujuan bisnis, dan
persetujuan akademik tetap pending. Commit/push normal ke `origin/feature/f6`
disetujui setelah lulus gate; verifikasi SHA/ahead-behind dilaporkan setelah commit.

## 1. Implementasi setiap subfase F6

### F6-01 — Riwayat transaksi dan shift
- Endpoint `POST /api/history` untuk daftar dan detail; `POST /api/transaction-detail`
  untuk akses detail langsung; `POST /api/shift-history` untuk riwayat shift.
- Riwayat memakai snapshot `sale_item.historical_name` dan
  `historical_price`, bukan harga katalog terkini. Detail memuat item, qty,
  harga historis, metode pembayaran tunai/QRIS/kombinasi, status, koreksi,
  retur/refund, mutasi stok, dan bukti QRIS bila ada.
- Filter tanggal/period (Asia/Jakarta), shift, operator, metode pembayaran,
  dan status. Pagination `limit/offset` stabil dengan `total` terpisah.
- RBAC server-side: owner melihat seluruh cabang PLAJU; kasir hanya duty/
  transaksi miliknya. Akses detail transaksi orang lain menghasilkan 404.
- Riwayat read-only; tidak ada endpoint delete/edit transaksi asli.
- Terdapat test scope kasir/owner, filter, pagination, batas WIB, detail
  snapshot, koreksi, dan scope shift open/closed.

### F6-02 — Laporan keuangan
- `POST /api/report` dengan `format: "f6"` mengembalikan laporan F6;
  tanpa `format` tetap mengembalikan bentuk legacy `sales_report` untuk
  dashboard. Pemisahan ini mencegah perubahan perilaku dashboard F2/F5.
- Laporan F6 memuat penjualan bruto, tunai, QRIS, refund, net, jumlah
  transaksi, jumlah item, jumlah koreksi, penyesuaian stok, pending
  discrepancy, rincian produk, ringkasan stok, daftar refund, dan daftar
  penyesuaian stok.
- Semua perhitungan backend. Refund Tunai dihitung sekali melalui
  `correction_item.refund_method='Tunai'` dan `refund_amount>0`; koreksi
  tanpa refund dana (`Penyesuaian stok`) tidak menambah refund dan tidak
  mengurangi omzet. Pending discrepancy tidak dianggap adjustment approved.
- Atribusi teknis: penjualan pada `sale.created`; refund/koreksi pada
  `correction.time` (tanggal kejadian) dengan referensi transaksi asal.
  Kebijakan ini dilaporkan eksplisit di `attribution_policy` dan belum
  disebut persetujuan bisnis.
- Test mencakup kombinasi tunai/QRIS, koreksi/refund sekali, penyesuaian
  stok, dan output yang diketahui dari fixture.

### F6-03 — Rekonsiliasi QRIS manual
- `POST /api/qr-reconciliation` dengan `action=add/update/list/events`.
- Owner memilih periode, sistem menghitung nominal QRIS POS dari transaksi
  aktif, owner memasukkan nominal merchant, sistem menghitung selisih dan
  menyimpan catatan/operator/waktu plus `qr_reconciliation_event`.
- Selisih nol `sesuai`; selisih non-nol `perlu_peninjauan`. Tanpa threshold
  toleransi bisnis. Kasir 403. Tidak ada penurunan nilai merchant karena
  refund tunai, gateway, webhook, atau otomatisasi refund merchant.
- Test mencakup pembatasan owner, perhitungan POS 5000 vs merchant 4800
  (selisih 200), update ke 5000 (selisih 0), dan event add/update.

### F6-04 — Bukti pembayaran QRIS
- Upload multipart `sale_key` + `photo` pada `/api/photo-upload`; validasi
  tipe/ukuran (JPEG/PNG/PDF, maks 5 MB), magic bytes, nama/path aman, dan
  penyimpanan di luar web root. Bukti dihubungkan ke `sale_id` yang sudah
  tercatat dan mengisi `sale.qr_photo_ref`.
- Kasir hanya mengelola bukti transaksi yang menjadi kewenangannya; owner
  dapat meninjau dalam kewenangannya. Unduhan memerlukan sesi dan tidak
  publik (`Cache-Control: no-store`, `X-Content-Type-Options: nosniff`).
- Upload gagal tidak menulis ulang sale; duplikat sale tidak dibuat.
  Upload kedua untuk sale yang sama 409. Status review default `menunggu`.
- Test mencakup upload/unduh/auth, unggahan lain 404, upload gagal tanpa
  duplicate evidence/sale, dan cash sale 422.

### F6-05 — Backup dan recovery
- `POST /api/backup` dengan `action=create/list/verify/restore` (owner-only).
- Create memakai SQLite backup API (bukan penyalinan file aktif), menyalin
  bukti QRIS, menulis manifest JSON dengan SHA-256, counts, versi skema,
  hasil `PRAGMA integrity_check` dan `PRAGMA foreign_key_check`.
- Verify melakukan verifikasi ulang; restore menuliskan target terpisah,
  menjalankan smoke test dan counts. Restore ke database operasional/aktif
  ditolak 403. Tidak ada UI restore yang menimpa produksi.
- Test mencakup create/verify/restore terisolasi, counts sale/evidence,
  foto yang disalin, dan penolakan target operasional.

## 2. Perubahan schema dan file

### Schema
- `backend/schema.py`: `_finish_v5` upgrade v5→v6→v7; `_apply_f6_extension`
  menambahkan `qr_reconciliation_event`, `qr_payment_evidence`,
  `f6_schema_marker`, dan kolom audit pada `qr_reconciliation` dengan
  backfill; `_validate_f6` memvalidasi marker, kolom, invariant selisih/
  periode/metadata bukti, FK, dan integrity. `user_version=7` ditulis paling
  akhir sehingga gagal validasi tidak meninggalkan marker parsial.
- Fresh v7, upgrade v6→v7, upgrade v5→v7, dan startup ulang v7 diuji;
  upgrade idempotent dan data historis terjaga.
- Tabel data: `qr_reconciliation` (legacy + kolom audit/backfill),
  `qr_reconciliation_event`, `qr_payment_evidence`, `f6_schema_marker`.

### Backend
- `backend/f6.py` (baru): history/detail/shift, laporan F6, rekonsiliasi
  QRIS, bukti QRIS, backup/verify/restore, kebijakan atribusi.
- `backend/server.py`: routing F6, `/api/report` dual-mode (`legacy` default,
  `format=f6`), foto upload/downer, backup/restore, penanganan error.
- `backend/rbac.py`: operasi F6 dalam peta permission; backup owner-only.
- `backend/test_f3_ext_migration.py`: helper `_site` memulihkan global modul
  `web` setelah test mode agar test dashboard tidak mengalami 403 akibat
  allowed-origin/test-mode global yang tertinggal.
- `backend/test_f6_api.py` (baru): 7 test HTTP/E2E API dengan fixture
  terisolasi; mencakup history/filter/pagination/WIB, detail snapshot/koreksi,
  shift scope, laporan/refund sekali, rekonsiliasi/audit, bukti/upload/
  auth/duplicate, dan backup/restore.
- `backend/test_f6_migration.py` (baru): 3 test migration v5→v7, v6→v7,
  idempotent, backfill legacy, dan penolakan invariant selisih salah.

### Frontend
- `frontend/src/api/client.ts`: tipe dan fungsi F6 (`getHistory`,
  `getTransactionDetail`, `getShiftHistory`, `getReportF6` dengan `format=f6`,
  `getQrisReconciliation`, `saveQrisReconciliation`, `uploadPhoto`, backup).
- `frontend/src/features/f6/`: `TransactionHistoryPage`, `TransactionDetailPage`,
  `ShiftHistoryPage`, `OwnerReportsPage`, `QrisReconciliationPage`,
  `BackupRecoveryPage`.
- `frontend/src/App.tsx`: route `/history`, `/transactions/:saleKey`,
  `/shift-history`, `/owner/reports`, `/owner/qris-reconciliation`,
  `/owner/backup` dengan guard owner.
- `frontend/src/components/layout/AppShell.tsx`: navigasi aktif untuk halaman
  F6; placeholder unavailable dihapus untuk cakupan ini.
- `frontend/src/tests/e2e/f6-history-report-reconciliation.spec.ts` (baru):
  E2E kasir history/detail/upload, shift history, owner report, rekonsiliasi
  QRIS, dan backup.

### Dokumentasi
- `docs/API_CONTRACT.md`: addendum F6 dan traceability endpoint.
- `docs/OPENAPI.yaml`: schema/path F6 dan deskripsi dual-mode report.
- `docs/DATABASE_DESIGN.md`: §16 schema v7, tabel, kolom, invariant, backup.
- `docs/IMPLEMENTATION_PLAN.md`: baris F6/backup/history/shift diperbarui.
- `docs/PRD.md`: catatan status implementasi F6 tanpa klaim persetujuan.
- `docs/F6_EXECUTION_PLAN.md`: status implementasi dan catatan baseline.
- `docs/F6_COMPLETION_REPORT.md`: laporan ini.

## 3. Acceptance criteria

| Kriteria | Status | Bukti |
|---|---|---|
| FR-HISTORY-001: riwayat owner/kasir, detail snapshot, shift, filter, pagination, read-only, RBAC backend termasuk detail | PASS | 10 test API F6; E2E history/detail/upload; Owner detail transaksi + bukti QRIS |
| FR-REPORT-001: harian/bulanan, filter shift/periode, bruto/tunai/QRIS/refund/net/jumlah/rincian/stok, backend, snapshot historis, no double-count, pending bukan adjustment, WIB, atribusi terdokumentasi | PASS | Test report fixture; E2E laporan owner |
| FR-RECON-001: periode, POS QRIS, merchant manual, selisih, catatan/operator/waktu/audit, riwayat, manual tanpa gateway, tidak kurangi merchant karena refund tunai, non-nol tampil review | PASS | Test QRIS add/list/update/events; E2E rekonsiliasi |
| F6-04: upload QRIS/kombinasi, taut ke sale_id, owner/kasir scope, validasi tipe/ukuran, path aman, tanpa publik, tanpa credential, gagal upload tanpa duplicate sale | PASS | Test upload JPEG/PNG/PDF magic bytes/auth/duplicate/failed/concurrent; E2E upload; Kasir cross-user 404 |
| FR-BACKUP-001: backup SQLite konsisten, akses owner, integrity/FK, restore DB sementara, smoke, prosedur, foto bukti, tanpa overwrite operasional | PASS | Test create/verify/restore/403/409; restore luar root/operasional; backup concurrent upload |
| Regression F5 dan full suite | PASS | Backend 223/223, F1 integration 59/59, Vitest 150/150, Playwright 138/138 |
| Dokumentasi sinkron | PASS | API contract/OpenAPI/database/implementation plan/PRD/F6 plan/update |
| UAT final/persetujuan bisnis/akademik | PENDING | Tidak diklaim selesai; final review diperlukan |

## 4. Hasil pengujian aktual

Perintah dan hasil ringkas (terminal, bukan klaim):

- Backend full regression:
  `python3 -m unittest discover -s backend -t . -p 'test*.py'`
  → `Ran 223 tests in 247.474s` / `OK` (exit 0).
- F6 API targeted: `python3 -m unittest backend.test_f6_api -v`
  → 10 tests OK (history scope/filter/pagination/WIB, detail snapshot/koreksi,
  shift scope, report/refund, QRIS audit, bukti auth/duplicate/concurrent upload/
  JPEG-PNG-PDF, backup/restore/403/409).
- F6 migration: `python3 -m unittest backend.test_f6_migration` → 4 tests OK
  (v6→v7 discrepancy/correction/refund/stock/idempotency dan branch/duty fixture).
- Dashboard regression: `python3 -m unittest backend.test_dashboard` → 7 tests OK
  (setelah isolasi helper `_site`; `/api/report` legacy tidak berubah).
- F1 integration script: `ALL TESTS PASSED` (baseline 59 checks).
- Frontend unit: `npm test -- --run` → 18 files, 150 tests passed.
- Playwright full: `npx playwright test` → 138 passed, 0 failed (6.9 menit);
  termasuk test F6 baru dengan bukti Owner dan fixture E2E. Full suite diulang
  setelah koreksi test F3 yang membaca body response setelah `page.reload()`.
- `npm run lint` → PASS (0 warnings).
- `npm run build` (`tsc -b && vite build`) → PASS; hanya warning chunk >500 kB
  dan warning konfigurasi Vite, bukan error.
- `npm run typecheck` via build → PASS.
- Android native build tidak diulang sesuai batas scope: APK bukan target
  implementasi F6 web dan tidak ada dependensi Android yang diubah.

Catatan: full backend menghasilkan `ResourceWarning` pada socket yang belum
ditutup di beberapa teardown, tetapi suite tetap `OK` dan exit 0; ini warning
Python/test teardown, bukan kegagalan produksi.

## 5. Rekonsiliasi angka laporan dengan database

Fixture test (database sementara, bukan operasional):
- `S-RPT` Kombinasi 15.000 (tunai 10.000 + QRIS 5.000), correction 1 refund
  Tunai 5.000, correction 2 penyesuaian stok 0. Hasil laporan F6:
  gross 15.000; tunai 10.000; QRIS 5.000; refund 5.000; net 10.000;
  transaction_count 1; correction_count 2; stock_adjustment_units 2;
  refunds 1; stock_adjustments 1; item subtotal 10.000. Ini konsisten dengan
  baris `sale`, `sale_item`, `correction`, `correction_item`, dan `stock_movement`.
- `S-KAS` Kombinasi 7.000 (tunai 5.000 + QRIS 2.000) dengan refund Tunai
  2.000; detail totals gross 7.000, refund 2.000, net 5.000, harga historis
  7.000. Kasir hanya melihat `S-KAS`; `S-OWN` milik owner menghasilkan 404.
- Rekonsiliasi: POS QRIS 5.000 vs merchant 4.800 → selisih 200 dan
  `perlu_peninjauan`; update merchant 5.000 → selisih 0 dan `sesuai`; event
  `add`/`update` tersimpan.
- Shift: owner shift tutup dengan gross 10.000/net 10.000; kasir shift terbuka
  dengan gross 7.000/refund 0/net 7.000; kasir melihat 1 shift, owner melihat 2.
- E2E fixture `VIS-042`: tunai 15.000 + QRIS 25.000 = 40.000; item 2 × 20.000
  = 40.000. Halaman laporan owner menampilkan `Rp40.000`; rekonsiliasi merchant
  25.000 menghasilkan selisih 0/`Sesuai`; bukti upload dan backup berhasil.
- Migration: v5→v7 mempertahankan `SALE-OLD` (10.000 tunai), menambahkan
  marker dan tabel F6; v6→v7 backfill `qr_reconciliation` lama dan idempotent.
- E2E Owner: setelah login owner, `/transactions/VIS-042` menampilkan heading
  Detail Transaksi, heading Bukti QRIS, dan taut Lihat bukti; arsip bukti QRIS
  dari kasir dapat ditinjau. Kasir tidak dapat mengakses bukti transaksi owner
  lain (API 404).
- Backup concurrent: upload foto QRIS dan create backup bersamaan menghasilkan
  backup yang termuat, `photos_copied`/`photos_verified` konsisten, integrity/FK
  OK, dan backup tetap dapat di-restore.

## 6. Hasil backup/restore

- `backup create` menghasilkan file SQLite + manifest; `integrity_check=ok`,
  `foreign_key_check=ok`, `photos_copied >= 1`, SHA-256 dan counts tersedia.
- `backup verify` meluluskan pada backup yang sama.
- `backup restore` ke path target sementara menghasilkan `smoke_ok=true`,
  counts `sale=1` dan `qr_payment_evidence=1`, dan target berbeda dari DB aktif.
- Restore ke path database aktif/operasional ditolak HTTP 403; target di luar
  direktori backup terisolasi ditolak 403; target yang sudah ada ditolak 409.
  Tidak ada jalur restore yang menimpa database operasional atau path arbitrary.
- Upload bukti QRIS menerima JPEG/PNG/PDF dengan validasi magic bytes; UI dan
  server sinkron. Foto dikompres/validasi tidak merusak metadata transaksi.
- `backup create` dan upload bukti QRIS bersamaan tetap menghasilkan backup
  konsisten; `photos_copied`/`photos_verified` dan counts cocok, integrity/FK
  OK, dan backup dapat di-restore.
- Tidak ada restore ke database operasional dalam uji; semua fixture di
  `.local/test/` atau path target sementara.

## 7. Defect register

| ID | Temuan | Tingkat | Status |
|---|---|---|---|
| D-01 | `shift_history` memakai kolom `d.closed_at` yang tidak ada pada `duty` (kolom `closed`), menghasilkan 503 | Medium | Fixed; test shift scope open/closed |
| D-02 | Kasir `shift-history` punya predikat `d.user` tanpa parameter, menghasilkan 503 | Medium | Fixed; test scope kasir |
| D-03 | `/api/report` default berubah ke bentuk F6 dan merusak test dashboard yang mengharapkan `count/items/recent_transactions` | High | Fixed dengan `format=f6`/legacy default; dashboard 7/7 |
| D-04 | Halaman detail menampilkan `#—` karena key `sale_id`/`sale_key` tidak ada; response memakai `id` | Low | Fixed; E2E detail lulus |
| D-05 | Selector E2E `/#42/` dan `getByText('Kasir')` gagal/strict mode | Low | Fixed asertion; E2E 138 passed |
| D-06 | Test migration v5→v7 duplikat cashier saat mode test global men-seed fixture | Low | Fixed dengan `insert or ignore`/reset fixture; full suite OK |
| D-07 | Helper `_site` membiarkan global `web` (allowed origin/test mode) tertinggal, menyebabkan dashboard 403 setelah F6 | Medium | Fixed dengan reload modul setelah test mode; combined/full suite OK |
|| D-08 | ResourceWarning socket di teardown full suite | Low (non-blocking) | Tetap OK/exit 0; tidak ada perubahan produksi |
|| D-09 | Restore awal tidak membatasi target ke direktori backup terisolasi dan tidak menolak target yang sudah ada; risiko menimpa database | High | Fixed di `backup_restore` (root/existing/operational/hardlink); test 403/409 dan fixture |
| D-10 | Test E2E membaca body response `/api/state` setelah `page.reload()`, sehingga gagal/Timeout pada full suite | Low | Fixed: baca body sebelum reload dan POST dengan CSRF melalui browser |

Tidak ada blocker Critical/High yang terbuka.

## 8. Risiko residual

- Kebijakan atribusi refund/koreksi masih usulan teknis (tanggal kejadian +
  referensi transaksi asal) dan belum persetujuan bisnis. Jika bisnis memilih
  tanggal transaksi asal, hasil laporan harian/bulanan dapat berubah.
- Tidak ada threshold toleransi QRIS; semua selisih non-nol wajib review.
  Ini disengaja sesuai keputusan, tetapi beban kerja review bisa naik.
- Backup/restore teruji pada database terisolasi; prosedur restore di lingkungan
  produksi/maintenance belum diuji. RPO/RTO dan retensi tidak dijanjikan.
- Upload foto memeriksa magic bytes dan tipe, tetapi tidak mendeteksi malware
  pada PDF atau validasi dimensi/teks gambar; PDF dan gambar sangat besar tetap
  dibatasi 5 MB. Keamanan tambahan (antivirus, image re-encoding) di luar scope.
- Backup dan upload QRIS bersamaan diuji pada fixture; perilaku crash mid-upload
  dan retensi ganti backup tidak dijamin di bawah semua kondisi proses.
- QRIS tetap manual; tidak ada gateway/webhook/automasi refund. Refund tunai
  tidak mengurangi nilai merchant secara otomatis.
- Belum ada ekspor PDF, foto katalog, atau fitur di luar scope F6 (F8).
- APK Android tidak dibangun/diuji ulang untuk F6; target web.
- Performa data besar/load test belum diukur; pagination dan batas respons
  ada, tetapi belum ada benchmark kampus/data riil.
- 49 file PNG evidence di `docs/evidence` tampak modified di working tree;
  semuanya tidak di-stage dan tidak termasuk kandidat commit. Mereka tetap ada
  sebagai artefak, tetapi perubahan PNG tersebut tidak diminta/di-claim oleh F6.
- Full suite memunculkan ResourceWarning teardown; bukan kegagalan, tetapi
  perbaikan teardown opsional.

## 9. Kandidat commit

Belum commit/push/merge. Kandidat yang disarankan (tanpa PNG evidence):

1. Backend:
   - `backend/schema.py`
   - `backend/f6.py` (new)
   - `backend/server.py`
   - `backend/rbac.py`
   - `backend/test_f3_ext_migration.py`
   - `backend/test_f6_api.py` (new)
   - `backend/test_f6_migration.py` (new)
2. Frontend:
   - `frontend/src/api/client.ts`
   - `frontend/src/App.tsx`
   - `frontend/src/components/layout/AppShell.tsx`
   - `frontend/src/features/f6/*` (6 halaman)
   - `frontend/src/tests/e2e/f6-history-report-reconciliation.spec.ts` (new)
   - `frontend/src/tests/e2e/f3-evidence-flow.spec.ts` (koreksi deterministik)
3. Dokumentasi:
   - `docs/API_CONTRACT.md`
   - `docs/OPENAPI.yaml`
   - `docs/DATABASE_DESIGN.md`
   - `docs/IMPLEMENTATION_PLAN.md`
   - `docs/PRD.md`
   - `docs/F6_EXECUTION_PLAN.md`
   - `docs/F6_COMPLETION_REPORT.md`
   - `docs/F6_TECHNICAL_CLOSURE_REPORT.md` (new)
   - `docs/F7_EXECUTION_PLAN.md` (new)

Exclude: `docs/evidence/**/*.png` (49 modified, unstaged) dan artefak
`.local/test/`/`test-results/` yang tidak seharusnya ikut commit.

## 10. Kesiapan F7 dan deployment

- Kesiapan teknis: backend full 223/223, F1 59/59, Vitest 150/150,
  Playwright 138/138, lint/build/typecheck/diff check PASS. Kode siap untuk
  final review; F6 TECHNICALLY CLOSED — READY FOR UAT.
- Belum siap untuk UAT final atau deployment produksi tanpa review final,
  persetujuan bisnis/akademik, dan uji lingkungan nyata.
- F7 direncanakan di `docs/F7_EXECUTION_PLAN.md` dengan deadline
  21 Desember 2026 pukul 12.00 WIB; F8 foto katalog/ekspor PDF di luar target.
  F7 belum dimulai sebelum persetujuan lanjutan.
- Checklist deploy: backup sebelum migration; verifikasi schema v7/marker;
  migrasi v5→v6→v7 idempotent; smoke history/report/reconciliation/photo/
  backup; pastikan backup/restore hanya owner dan target terpisah; monitoring
  error 503/403/409; rencana rollback memakai restore terisolasi, bukan
  overwrite langsung.
- Rollback: restore ke database sementara/snapshot dan verifikasi integrity/FK/
  smoke; jangan menimpa operasional tanpa maintenance dan otorisasi.
- Tidak ada klaim UAT final, persetujuan bisnis, atau persetujuan akademik.