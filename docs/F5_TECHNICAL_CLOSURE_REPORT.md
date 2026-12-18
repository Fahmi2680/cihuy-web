# F5 Technical Closure Report

Tanggal: 18 Desember 2026
Branch: `feature/f5`
Base commit: `7eda0e59315d0cf9d549c1f65d4497ed1750bf5c`
Status: implementasi teknis F5 selesai; gate teknis lulus; UAT final, UAT perangkat nyata, dan persetujuan bisnis/akademik tetap pending.
Cakupan: approval/reject/recount discrepancy, stock adjustment terkontrol, koreksi/retur/refund, dan manajemen akun Owner. Fokus perubahan F5; audit ulang seluruh proyek tidak diulang.

## 1. Peta requirement dan bukti

| ID | Requirement | Implementasi | Bukti/tes | Status |
|---|---|---|---|---|
| F5-01 | Approve discrepancy Owner, stale 409, tepat satu movement, atomic | `backend/f5.py::approve_discrepancy`; endpoint `/api/stock-discrepancy` action `approve`; `backend/schema.py::_apply_f5_extension` | `test_owner_approve_applies_one_adjustment_and_audit`, `test_concurrent_approval_only_one_adjustment`, `test_stale_version_and_anchor_do_not_mutate`; F5 Playwright approve | Lulus |
| F5-02 | Reject tanpa movement, `recount_required`, audit, `safe_available` tidak naik | `backend/f5.py::reject_discrepancy`; action `reject` | `test_reject_no_movement_and_recount_outcomes`, `test_kasir_cannot_approve_reject_or_recount`; F5 Playwright reject | Lulus |
| F5-03 | Recount tiga kondisi: = book, = projected, berbeda | `backend/f5.py::recount_discrepancy`; action `recount` | `test_reject_no_movement_and_recount_outcomes`; F5 Playwright reject/recount | Lulus |
| F5-04 | Stock adjustment terkontrol Owner, satu movement per keputusan | Approve discrepancy; correction `stock_movement` + `act_koreksi=penyesuaian`; `backend/f5.py::create_correction` | `test_stock_movement_correction_and_idempotency`, `test_untracked_and_shared_pool_rules`; tanpa auto-adjust F3-EXT | Lulus |
| F5-05 | Retur/refund, cumulative, dua refund/retur bersamaan, shared_pool historis, replay/conflict, atomik, transaksi asli tidak dihapus | `backend/f5.py::create_correction`, `_remaining_by_catalog`, `_historical_shared_pool_components`, `_prepare_sale_lines` | `test_concurrent_refunds_and_returns_are_capped`, `test_shared_pool_return_uses_historical_movement_not_current_composition`, `test_correction_atomicity_rolls_back_failed_attempt`, `test_owner_return_cash_restores_stock_and_is_idempotent`; F5 Playwright retur/refund dan batas | Lulus |
| F5-06 | RBAC owner-only, kasir 403, last owner/active shift concurrent, tanpa password/hash | `backend/server.py::_handle_cashier`/`_handle_correction`/`_handle_stock_discrepancy`; `backend/f5.py::list_cashiers/add_cashier/update_cashier` | `test_kasir_cannot_create_correction`, `test_kasir_cannot_approve_reject_or_recount`, `test_concurrent_last_owner_protection`, `test_concurrent_active_shift_protection`, `test_list_add_update_and_last_owner_protection`; F1 59/59 | Lulus |
| F5-07 | Migration/fresh/upgrade/rollback/FK/integrity/data historis/idempoten | `backend/schema.py::_apply_f5_extension`, `_validate_v6`; marker `f5_schema_marker` | `backend.test_f5_migration` 3/3; full backend 209/209 | Lulus |
| F5-08 | F6 handoff data final; F6 tidak menulis approval | Desain/API/PRD §26.9; F6 belum dimulai | Dokumentasi; tidak ada implementasi F6 | Untuk handoff |

Klarifikasi: `safe_available` pada reject tidak naik karena status berubah saja; movement tidak dibuat. Approve hanya dari `pending` dan memakai `case_version`/anchor yang dikirim Owner; kegagalan stale/anchor tidak membuat audit event atau movement. Recount `fisik == book` menghasilkan `reconciled_without_adjustment` tanpa movement; `fisik == projected` kembali `pending` dengan anchor baru; berbeda dari keduanya juga anchor baru dan `pending`.

## 2. Bukti implementasi

- Backend: `backend/f5.py` berisi workflow discrepancy, koreksi/retur/refund, dan manajemen akun; `backend/server.py` memublikasikan `/api/stock-discrepancy`, `/api/correction`, `/api/cashier`; `backend/schema.py` menambahkan `correction_item`, `stock_discrepancy_event`, `f5_schema_marker`, dan kolom F5 pada `correction` secara aditif pada versi teknis 6.
- Frontend: `OwnerCorrectionsPage.tsx` (koreksi/retur/refund), `OwnerAccountsPage.tsx` (akun), `InventoryPage.tsx` (discrepancy/approve/reject/recount), route guard di `App.tsx`, navigasi `AppShell.tsx`, dan type/API di `api/client.ts`/`features/f3/api.ts`.
- OpenAPI/API: `docs/OPENAPI.yaml` disinkronkan untuk aksi discrepancy, item koreksi, respons list koreksi/akun, dan enum status baru (`recount_required`, `reconciled_without_adjustment`); `docs/API_CONTRACT.md` §13.12 memuat endpoint/implementasi F5.
- Uji backend F5: `backend/test_f5_discrepancy.py` (16 tes) dan `backend/test_f5_migration.py` (3 tes). Full backend 209/209 OK.
- Uji browser F5: `frontend/src/tests/e2e/f5-owner-actions.spec.ts` 5/5 (approve, reject/recount, stale case_version, retur/refund shared_pool + batas, pembatasan kasir), dan `f5-owner-pages.spec.ts` smoke.
- Fixture SQLite terisolasi (`CIHUY_TEST_MODE`, DB temporary); database operasional dan emulator utama tidak diubah.

## 3. Regression dan verifikasi aktual

Perintah/eksekusi pada 18 Desember 2026:

| Gate | Hasil aktual |
|---|---|
| Backend full (`python -m unittest discover -s backend -t .`) | 209 tests, OK (228 s) |
| F1 integration (`python backend/f1_integration_test.py`) | 59/59 PASS |
| F5 targeted migration | 3/3 OK |
| F5 targeted discrepancy/correction/cashier | 16/16 OK |
| Vitest full (`npm test`) | 18 files, 150/150 PASS |
| Playwright full (`npx playwright test`) | 137/137 PASS |
| Typecheck (`npm run typecheck`) | PASS |
| Lint (`npm run lint`) | PASS |
| Build (`npm run build`) | PASS (dist) |
| Android build (`python build_demo.py`) | APK berhasil dan terverifikasi tanda tangan: `C:/capstone/cihuy-android/dist/Cihuy-Plaju-Latihan.apk` |
| Flake evaluasi | Vitest DeliveryPage 6/6; Playwright F4 cross-tab 2/2; PosPage pending-after-definitive-rejection diperbaiki aserti menunggu refresh asinkron IndexedDB |

Catatan: backend awal 202/202 menjadi 209/209 karena tambahan test F5; angka di atas adalah hasil aktual setelah perubahan, bukan klaim baseline. Playwright 137/137 mencakup 5 tes F5 baru di atas baseline 132. Tidak ada test critical yang di-skip atau di-weakening.

## 4. Defect register

| # | Temuan | Dampak | Tindakan | Status |
|---|---|---|---|---|
| D-01 | F1 integration mengasumsikan owner `/api/cashier` 501/`not_implemented` | 2 kegagalan F1 setelah F5 menerapkan manajemen akun | Update aserti F1 menjadi owner 200 tanpa flag `not_implemented`; kasir tetap 403 | Ditutup, verifikasi 59/59 |
| D-02 | Test migration mewarnai `CIHUY_DEV_MODE/TEST_MODE` dari test lain, sehingga fixture kasir terduplikasi | 2 error F5 migration pada full suite | `_reset` memaksa mode non-dev/test saat membangun DB milik test | Ditutup, full backend 209/209 |
| D-03 | Aserti PosPage memeriksa penghapusan pending sebelum refresh asinkron IndexedDB; full suite gagal, isolated lulus | Flake timing | Ganti aserti menjadi `waitFor` untuk penghapusan pending; bukan rerun tersembunyi | Ditutup, Vitest 150/150 |
| D-04 | Parameter `stock` tidak terpakai di helper Playwright F5 | TS6133/lint warning | Hapus parameter dan sesuaikan pemanggilan | Ditutup, typecheck/lint/build PASS |
| D-05 | OpenAPI/status docs masih "proposed/belum dimulai" dan schema belum memuat aksi F5 | Dokumen tidak sinkron | Perbaiki schema/path, enum status, item koreksi, akun; update plan/PRD/DATABASE_DESIGN/API_CONTRACT/IMPLEMENTATION_PLAN | Ditutup |
| D-06 | File lock Windows pada fixture sementara saat full backend berjalan paralel dengan F1 | 2 error teardown transient | Jalankan ulang full backend sequential/bersih; 209/209 OK tanpa perubahan assertion | Ditutup/transien |

Tidak ada defect Critical/High terbuka. D-01/D-02 adalah ketidaksesuaian test/fixtures terhadap perubahan F5 yang disetujui, bukan regression fitur. D-03 adalah perbaiki aseri timing, bukan perubahan perilaku produk. D-06 adalah flaky lingkungan Windows; full backend ulang lulus.

## 5. Risiko residual dan batas

- UAT manual final, UAT perangkat nyata, dan UAT jaringan/tab tidak diklaim selesai. Playwright memakai fixture SQLite terisolasi, bukan database operasional.
- Persetujuan bisnis dan akademik belum diberikan; laporan ini tidak mengklaim persetujuan.
- QRIS tetap manual; tidak ada klaim pengembalian dana otomatis oleh merchant. Refund F5 adalah cash atau penyesuaian stok sesuai input; rekonsiliasi QRIS adalah F6.
- F6 (riwayat, laporan, rekonsiliasi, backup/recovery) belum dimulai dan tidak menulis approval F5.
- Tidak ada perubahan database operasional; migration hanya pada fixture/DB uji.
- 49 PNG `docs/evidence/` tetap modified di luar commit; tidak di-stage, di-revert, atau dihapus.
- Commit/push bersyarat: hanya setelah gate lulus; tanpa force-push/amend/rebase/merge, tanpa `git add -A`, dan tanpa stage PNG evidence.
- Risiko sisa: konkurensi last owner/active shift sudah diuji; real-time device/network dan pengguna nyata tetap butuh UAT manual. Kehandalan penyimpanan pending IndexedDB tidak menjamin recovery lintas perangkat; backend sumber status.

## 6. Gate commit/push dan F6

Gate teknis lulus: backend 209/209, F1 59/59, Vitest 150/150, Playwright 137/137, typecheck/lint/build PASS, Android build PASS, tidak ada blocker Critical/High. Commit/push F5 hanya dilakukan bila semua syarat ini terpenuhi; pesan commit ditetapkan `feat(f5): owner discrepancy, corrections/refunds, cashier management`. Setelah push, verifikasi SHA lokal/remote, ahead/behind 0/0, dan index bersih; jangan stage PNG evidence.

F6 belum dimulai. Rencana F6 berdasarkan PRD dan implementasi aktual akan disiapkan setelah gate F5 dan push terverifikasi, dengan prioritas riwayat transaksi/shift, laporan harian/bulanan, bruto-koreksi-refund-bersih, rekonsiliasi QRIS manual, backup/recovery, dan penutupan requirement dokumentasi/bukti QRIS yang masih terbuka.