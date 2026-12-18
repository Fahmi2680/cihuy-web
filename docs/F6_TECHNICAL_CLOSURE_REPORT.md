# Laporan Penutupan Teknis F6

Tanggal: 18 Desember 2026
Cabang: `feature/f6`
Status: **TECHNICALLY CLOSED — READY FOR UAT**
UAT final, persetujuan bisnis, persetujuan akademik, dan persetujuan mitra tetap PENDING.
Laporan ini tidak mengklaim UAT akhir atau persetujuan pihak luar.

## 1. Ringkasan

F6-01 sampai F6-05 diimplementasikan di `feature/f6`:

- F6-01 riwayat transaksi, detail, shift history, filter, pagination, RBAC.
- F6-02 laporan keuangan dengan `format=f6` dan kompatibilitas legacy dashboard.
- F6-03 rekonsiliasi QRIS manual dengan event dan review selisih non-nol.
- F6-04 upload bukti QRIS JPEG/PNG/PDF, RBAC pemilik transaksi, magic bytes, path aman, tanpa publik.
- F6-05 backup/restore owner-only dengan restore target terisolasi, verifikasi, dan smoke test.

F6 ini selesai dari sisi implementasi dan uji teknis. UAT final, demo kampus, dan persetujuan bisnis/akademik/mitra belum dilakukan.

## 2. Acceptance criteria dan hasil verifikasi

| Kriteria | Status | Bukti/verifikasi |
|---|---|---|
| Konsistensi subtotal produk, gross sales, refund, dan net sales pada fixture laporan | PASS | `S-RPT`: gross 15.000; tunai 10.000; QRIS 5.000; refund 5.000; net 10.000; item subtotal 10.000; correction_count 2; refunds 1; stock_adjustments 1; stock_adjustment_units 2. `S-KAS`: gross 7.000; refund 2.000; net 5.000. E2E `VIS-042`: 15.000 tunai + 25.000 QRIS = 40.000; item 2 × 20.000 = 40.000; merchant 25.000 → selisih 0. |
| Konsistensi backup database dan file bukti QRIS, termasuk concurrent upload | PASS | `backup create/verify` menghasilkan SQLite + manifest, `integrity_check=ok`, `foreign_key_check=ok`, `photos_copied`/`photos_verified` konsisten, SHA-256 dan counts tersedia. Test upload JPEG/PNG/PDF dengan magic bytes dan upload concurrent bersama `backup create`; backup tetap dapat restore. |
| Restore hanya ke direktori target terisolasi yang diizinkan, tanpa overwrite database operasional atau arbitrary path | PASS | Restore target wajib di dalam `backup/` terisolasi, tidak boleh ada, dan bukan database aktif/operasional. Uji: path luar root 403, target sudah ada 409, restore ke database aktif/operasional 403. Kode juga menolak `samefile`/hardlink ke DB aktif. Tidak ada UI restore produksi. |
| Migrasi v6 dengan extension F5 ke v7 mempertahankan discrepancy, correction, refund, stock movement, dan idempotency | PASS | `test_f6_migration` 4/4. v6→v7 mempertahankan `SALE-OLD` (10.000 tunai), correction/refund, mutasi stok, discrepancy, backfill `qr_reconciliation`, dan idempotent re-run. |
| Owner dapat meninjau bukti QRIS melalui UI; Kasir tidak dapat mengakses bukti transaksi pengguna lain | PASS | E2E owner login, `/transactions/VIS-042`, heading Detail Transaksi, heading Bukti QRIS, dan taut Lihat bukti. API Kasir akses bukti transaksi owner lain → 404. Kasir hanya mengelola bukti miliknya. |
| Audit konsistensi PRD, API_CONTRACT, OPENAPI, DATABASE_DESIGN, dan implementation plan | PASS | Dokumentasi diperbarui untuk JPEG/PNG/PDF, magic bytes, respons foto, target restore, dan restore isolation. Tidak ada kontradiksi hasil uji; tetap ada batasan yang dicatat residual risk. |

## 3. Baseline regression (hasil aktual)

| Gate | Hasil aktual | Status |
|---|---|---|
| Backend full (`python3 -m unittest discover -s backend -t . -p 'test*.py'`) | 223/223, `OK`, exit 0 (247.474s) | PASS |
| F1 integration (`python3 backend/f1_integration_test.py`) | `ALL TESTS PASSED`, baseline 59 checks, exit 0 | PASS |
| Vitest (`npm test -- --run`) | 18 files, 150/150 passed | PASS |
| Playwright full (`npx playwright test`) | 138/138 passed, 0 failed (6.9 menit) | PASS |
| Lint (`npm run lint`) | PASS, 0 warning | PASS |
| Build/typecheck (`npm run build` → `tsc -b && vite build`) | PASS; warning chunk >500 kB dan warning config Vite, bukan error | PASS |
| `git diff --check` | PASS, exit 0 | PASS |
| OpenAPI YAML parse | `yaml.safe_load` OK | PASS |

Koreksi test F3 E2E dilakukan sebelum full Playwright akhir: body response `/api/state` dibaca sebelum `page.reload()`, dan state dibaca via fetch browser dengan CSRF. Test ini bukan perubahan produksi.

## 4. Migration verification v6/F5 → v7

- Jalur: `schema.initialize_database(..., schema_version=6)` lalu ekstensi F5/migrasi ke v7.
- Data yang dipertahankan: `SALE-OLD` (10.000 tunai), correction, refund, stock movement, discrepancy, dan `qr_reconciliation` lama.
- Idempotency: migration dijalankan ulang; tidak ada duplikasi marker/tabel F6 atau data.
- Fixture branch/duty sengaja dibuat agar test migration tidak bergantung pada global web yang men-seed cashier.
- Full backend 223/223 termasuk test migration dan F6 API.

## 5. Backup/restore dan batasan

- Backup/restore hanya owner.
- Backup menyertakan SQLite, manifest, dan salinan file bukti QRIS; `photos_copied`/`photos_verified` dicatat.
- Restore menulis target terpisah, menjalankan smoke test dan counts, lalu tidak menimpa database aktif.
- Target restore harus berada di direktori backup terisolasi, belum ada, dan bukan path operasional/hardlink ke operasional. Path luar 403; target ada 409; operasional 403.
- Batasan: uji restore hanya pada database terisolasi, bukan lingkungan produksi/maintenance. RPO/RTO dan retensi belum dijanjikan. Perilaku crash mid-upload dan retensi ganti backup belum dijamin. PDF tidak di-scan malware; validasi tipe/magic bytes dan batas 5 MB tetap ada.
- Tidak ada klaim bahwa restore produksi atau disaster recovery telah diuji.

## 6. Defect register

| ID | Temuan | Tingkat | Status |
|---|---|---|---|
| D-01 | `shift_history` memakai kolom `d.closed_at` yang tidak ada pada `duty` (kolom `closed`), menghasilkan 503 | Medium | Fixed; test shift scope open/closed |
| D-02 | Kasir `shift-history` punya predikat `d.user` tanpa parameter, menghasilkan 503 | Medium | Fixed; test scope kasir |
| D-03 | `/api/report` default berubah ke bentuk F6 dan merusak test dashboard | High | Fixed dengan `format=f6`/legacy default; dashboard 7/7 |
| D-04 | Halaman detail menampilkan `#—` karena key `sale_id`/`sale_key` tidak ada | Low | Fixed; E2E detail lulus |
| D-05 | Selector E2E `/#42/` dan `getByText('Kasir')` gagal/strict mode | Low | Fixed asertion; E2E 138 passed |
| D-06 | Test migration v5→v7 duplikat cashier saat mode test global men-seed fixture | Low | Fixed dengan `insert or ignore`/reset fixture |
| D-07 | Helper `_site` membiarkan global `web` tertinggal, menyebabkan dashboard 403 setelah F6 | Medium | Fixed dengan reload modul setelah test mode |
| D-08 | ResourceWarning socket di teardown full suite | Low (non-blocking) | Tetap OK/exit 0; perbaikan teardown opsional |
| D-09 | Restore awal tidak membatasi target ke direktori backup terisolasi dan tidak menolak target yang sudah ada | High | Fixed di `backup_restore`; test 403/409 dan fixture |
| D-10 | Test E2E membaca body response `/api/state` setelah `page.reload()`, sehingga gagal/Timeout pada full suite | Low | Fixed: baca body sebelum reload dan POST dengan CSRF melalui browser |

Tidak ada blocker Critical/High yang terbuka. D-09 adalah High yang sudah diperbaiki dan diverifikasi.

## 7. Risiko residual

- Kebijakan atribusi refund/koreksi (tanggal kejadian + referensi transaksi asal) masih usulan teknis dan belum persetujuan bisnis; hasil laporan dapat berubah bila bisnis memilih tanggal transaksi asal.
- Tidak ada threshold toleransi QRIS; semua selisih non-nol wajib review. Beban kerja review bisa naik.
- Backup/restore teruji pada database terisolasi; prosedur produksi/maintenance, RPO/RTO, dan retensi belum diuji.
- Upload foto memeriksa magic bytes/tipe tetapi tidak mendeteksi malware PDF atau validasi dimensi/teks gambar; PDF/gambar tetap dibatasi 5 MB.
- Crash mid-upload, retensi ganti backup, dan kondisi proses ekstrem tidak dijamin.
- APK Android tidak dibangun/diuji ulang untuk F6; target web.
- Performa data besar/load test belum diukur; pagination/batas respons ada, tetapi benchmark data riil belum.
- 49 file PNG evidence di `docs/evidence` tampak modified di working tree; tidak di-stage dan tidak termasuk kandidat commit. Perubahan PNG tersebut bukan hasil klaim F6.
- Full suite memunculkan ResourceWarning teardown; bukan kegagalan, tetapi perbaikan teardown opsional.

## 8. Batasan backup/recovery

1. Backup/restore menguji database terisolasi dan file fixture; bukan DB operasional.
2. Restore target wajib terisolasi dan belum ada; tidak ada overwrite langsung produksi.
3. Backup mencantumkan file bukti QRIS; manifest memuat photos_copied/photos_verified dan counts.
4. Retensi, jadwal, otomasi, dan encrypt-at-rest tidak diuji/dijanjikan.
5. Restore produksi memerlukan maintenance window, otorisasi owner, verifikasi, dan rollback terpisah; prosedur ini belum diuji di lingkungan nyata.

## 9. Commit/push

Commit dan push normal ke `origin/feature/f6` disetujui setelah seluruh gate lulus. Ketentuan: daftar file eksplisit, tidak `git add -A`, 49 PNG evidence tetap tidak di-restore/di-ubah/di-stage, tidak ada database/credential/backup/log/build artifact, tidak menyentuh DB operasional, tidak force-push/amend/rebase/merge. Setelah commit, verifikasi SHA lokal/remote identik dan ahead/behind 0/0.

Status saat penulisan laporan: commit/push belum diverifikasi. Rencana commit: `feat(f6): implement transaction history, reports, QRIS reconciliation and backup`.

## 10. Klaim batas

F6 **TECHNICALLY CLOSED — READY FOR UAT**. Tidak ada klaim UAT final, persetujuan bisnis/akademik/mitra, deployment produksi, atau disaster recovery nyata. F8 (foto katalog dan ekspor PDF) tetap di luar target Capstone. F7 tidak dimulai sebelum persetujuan lanjutan.