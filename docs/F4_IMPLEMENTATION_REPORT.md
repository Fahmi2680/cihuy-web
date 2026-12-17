# F4 Implementation Report — POS & Pembayaran

Tanggal: 17 Desember 2026
Branch: `feature/f4`
Base: `47d5c1d9addc2efc7216b9a2bf1a40dc5c260333`
Status: P0-P5 terimplementasi; final gate 17 Des 2026. UAT manual perangkat dan UAT final belum diselesaikan; verifikasi commit/push SHA/ahead-behind/index dilakukan setelah push (laporan akhir). Dokumen ini bukan klaim UAT final.

## Ringkas

- `POST /api/sale` dan `POST /api/sale` action `status` terimplementasi di `backend/server.py`.
- Pembayaran Tunai/QRIS/Kombinasi mengikuti OD-EXT-1; QRIS penuh otomatis sesuai total dan butuh `confirmed=true`.
- Stok dihitung/diaggregasi lewat `backend/inventory.py`; `safe_available` dan pending discrepancy diperhitungkan; mutasi stok hanya untuk holder valid.
- Sale, sale_item, stock_movement, dan replay disimpan atomik; duplikat key tidak menggandakan transaksi.
- Schema v6/`rejected_uuid` sudah diterapkan pada fixture; migrasi v5→v6 dan fresh v6 diuji.
- Klien POS (`frontend/src/features/cashier/PosPage.tsx`) memakai keranjang multi-item, pembayaran tiga metode, pending journal IndexedDB, recovery, dan struk digital.
- Rute `/pos` dan tautan "Catat Penjualan" sudah ada untuk Owner/Kasir.

## P0 — Kontrak, OD-EXT-1, schema, acceptance

- `docs/API_CONTRACT.md` §13.11 diperbarui sebagai deskripsi implementasi: request/response, aturan pembayaran, status recovery, idempotency, error, dan batas.
- `docs/F4_EXECUTION_PLAN.md` status diubah menjadi "SELESAI/FINAL GATE"; OD-EXT-1 dan schema v6/QRIS manual dicatat sebagai keputusan 17 Des 2026.
- Migration v6: `backend/schema.py` menambahkan `rejected_uuid`, kolom idempotency/fingerprint pada `sale`, dan marker F4. Uji fresh v6 dan upgrade v5→v6 ada di `backend/test_migration_v6.py` (3 test).
- Database operasional tidak dijangkau/diubah; seluruh test memakai fixture sementara di `.local/test/`.

Evidence: `python3 -m unittest backend.test_migration_v6.MigrationV6Tests -v` → 3/3 OK.

## P1 — Backend POS, payment, inventory aggregation, atomic

- `backend/server.py`: validasi shift/owner/kasir, produk aktif/non-internal, qty integer, harga dari katalog, snapshot `sale_item`, agregasi holder, `safe_available`, pembayaran OD-EXT-1, tombstone definitif, replay, dan status.
- `backend/inventory.py`: `safe_available`, `expand_sale_requirements` untuk menggabung kebutuhan independent/shared_pool sebelum validasi; untracked tanpa stok/movement.
- Atomik: `BEGIN IMMEDIATE` + satu commit setelah sale/sale_item/stock_movement/replay; kegagalan membatalkan semuanya.
- Konflik idempotency 409; stok tidak cukup 409 `INSUFFICIENT_STOCK` dengan `detail.required`/`detail.safe_available`; produk/qty/pembayaran invalid 422; generik/network tetap bukan definitif.

Evidence: `python3 -m unittest backend.test_sale_f4.SaleF4Tests -v` → 21/21 OK (termasuk cash/QRIS/kombinasi, agregasi lintas baris, pending discrepancy, komponen nonaktif, atomic/rollback, concurrent, duplicate/fingerprint, expected_total/PRICE_CHANGED, timeout setelah commit, status 4 outcome, metadata definitif).

## P2 — Frontend POS, katalog, keranjang, pembayaran

- `frontend/src/features/cashier/PosPage.tsx`: katalog aktif/non-internal, keranjang tambah/kurangi/hapus, subtotal/total estimasi, metode Tunai/QRIS/Kombinasi, konfirmasi QRIS, kembalian, tombol bayar, struk digital, panel pending.
- Harga final dari server; frontend mengirim item/shift/nominal/konfirmasi dan `expected_total` (tagihan yang disetujui), bukan harga/stok; server membandingkan total dan menolak 409 `PRICE_CHANGED` tanpa sale.
- QRIS penuh tidak punya input nominal manual; kombinasi memvalidasi `0 < QRIS < total` dan tunai + QRIS ≥ total; tunai memerlukan uang ≥ total.
- Rute `/pos` di `frontend/src/App.tsx`; tombol dashboard Kasir/Owner dan entri nav sudah diarahkan ke POS.

Evidence: `npx vitest run src/features/cashier/PosPage.test.tsx` → 11/11 OK; `npx vitest run` → 150/150 (18 files; 135 baseline + 15 POS/regression).

## P3 — Idempotency, IndexedDB pending journal, recovery

- `frontend/src/features/f4/pendingSale.ts`: IndexedDB `cihuy-pos`/store `pending-sales`, key/path owner, menyimpan payload asli + fingerprint, tanpa password/session token/CSRF.
- `frontend/src/features/f4/saleFingerprint.ts`: SHA-256 kanonik dengan shift, seller, item terurut, metode, cash/qr/received, confirmed, `qr_photo_ref`; key tidak termasuk fingerprint.
- `PosPage`: saat mount membaca pending milik operator/shift, mengecek status; `recorded` menutup pending dan menampilkan struk; `not_recorded` boleh kirim ulang dengan key/payload asli; `conflict`/`definitive_rejection` menahan/menghapus sesuai bukti dan menampilkan eskalasi; tidak ada force retry/force delete.
- Backend status: `recorded`, `conflict`, `not_recorded`, `definitive_rejection`; tombstone memuat key/fingerprint/owner/status/error/waktu.

Evidence: PosPage test 11/11; backend timeout-after-commit 1/1; backend status outcomes dan duplicate/concurrent dalam 21 sale test; Playwright POS smoke 1/1 pada fixture nyata.

## P4 — Receipt, histori minimum, dashboard

- Struk digital ditampilkan dari respons server (`sale.items`, subtotal/total, method, cash/qr/received, change_due), bukan kalkulasi klien.
- Dashboard Kasir/Owner punya tombol "Catat Penjualan" ke `/pos`; entri navigasi juga diperbarui.
- `/api/report` existing menyediakan `recent_transactions` dan agregasi harian/shift; F4 tidak menambah endpoint histori baru. Histori item per transaksi tersedia dalam `sale_item` dan struk server.

Evidence: PosPage test struk/pembulatan/ubah nominal 11/11; backend receipt test `test_cash_sale_atomic_stock_and_receipt`.

## P5 — Keamanan, RBAC, regression, UAT

- RBAC: `sale` diizinkan Owner/Kasir; kasir tidak boleh transaksi pada shift milik Owner (test 403 `FORBIDDEN`).
- CSRF/Origin/session dan auth deny-by-default tidak diubah; backend test existing tetap lulus.
- Regression akhir (output aktual):
  - Backend: `python3 -m unittest discover -s backend -t . -p 'test*.py' -v` → 190/190 OK (targeted SaleF4 21/21; full backend 190/190).
  - Vitest: `npm run test` → 18 files, 150/150 OK (7.46s).
  - Playwright: `npx playwright test --reporter=list` → 129/129 OK (127 baseline + 2 cross-tab; termasuk 5 test `f4-pos-double-submit.spec.ts`).
  - `npm run typecheck`, `npm run lint`, `npm run build` → PASS.
  - `python3 -m py_compile backend/server.py backend/test_sale_f4.py backend/test_migration_v6.py` → OK.
- F1 integration runner: `python3 backend/f1_integration_test.py` → 59/59. Cross-tab E2E: 2/2 (dua tab independen dua key/transaksi; retry key sama via IndexedDB).
- UAT manual perangkat/browser, uji jaringan mundur nyata, dan final review belum dijalankan. Test memakai fixture/IndexedDB dan database sementara, bukan database operasional.

## Remediasi final FIX-01..FIX-05 dan A-D

### FIX-01 — Double-submit prevention

- `PosPage.tsx`: `submitLockRef` useRef diset true sebelum operasi asynchronous pertama dan dilepas hanya di `finally` setelah respons terminal (recorded, definitive rejection, not_recorded, atau conflict). Tombol Bayar juga di-disable sebagai lapisan UX, bukan satu-satunya perlindungan.
- Satu checkout intent menghasilkan satu key UUID dan satu payload; pending journal IndexedDB disimpan sebelum `submitSale`; retry memakai key dan payload asli dari jurnal.
- Tombol retry memakai guard yang sama (`submitLockRef` + `submitting` + status `not_recorded` terverifikasi); tidak ada force retry/force delete.
- Guard tidak dilepas terlalu dini; transaksi baru sah tetap bisa setelah transaksi sebelumnya selesai.
- `checkStatus` kini men-set `statusState[key] = 'not_recorded'`; sebelumnya pesan "Belum tercatat" muncul tetapi tombol retry tetap disabled (bug nyata D-01).

Regression Playwright `frontend/src/tests/e2e/f4-pos-double-submit.spec.ts` (5 test PASS; masing-masing memeriksa count di fixture DB):
1. Double-click Bayar: satu `sale`, satu `sale_item`, satu set `stock_movement`, struk digital tampil.
2. Klik cepat berulang (5 click dalam satu task): tetap satu sale.
3. Double-click retry setelah status `not_recorded`: key asli dipakai, satu sale, jurnal dihapus.
4. Request lambat + double-click: tetap satu sale; request tidak dibuat ulang.
5. Timeout setelah commit: pending dipertahankan, tidak ada retry otomatis; status `recorded` menutup pending dan menampilkan struk.

Bukti DB: test memeriksa `sale`, `sale_item`, dan `stock_movement`, bukan hanya perubahan tampilan. Risiko residual: submit tab browser berbeda tidak ditangani guard karena `useRef` per instance; server idempotent untuk key sama, tetapi UI tab kedua dapat terlihat ganda.

### FIX-02 — SQLite lock dan rollback

- `backend/server.py`: helper `_json_db_unavailable` mengembalikan 503 JSON strukturnya `{ok:false, error:"Database sementara tidak tersedia. Coba kembali.", code:"DB_UNAVAILABLE", retryable:true}` tanpa traceback/path/internal.
- Session validation, sale handler, `do_POST`, dan `_dispatch_post` menangani `sqlite3.Error`; rollback hanya pada koneksi terbuka; tidak ada rollback pada koneksi sudah ditutup.
- Error database sementara tidak membuat tombstone definitive rejection; pending tetap tersimpan; retry setelah lock dilepas memakai key asli.
- Transaksi sale tetap atomik; kegagalan membatalkan sale, sale_item, stock_movement, dan replay.
- Test baru: `test_database_lock_on_session_validation_returns_503_and_retry_uses_original_key`, `test_database_error_inside_sale_returns_503_no_partial_and_retry`, `test_tombstone_and_replay_race_never_both`, `test_other_kasir_cannot_read_or_replay_transaction_metadata`.

### FIX-03 — Repository hygiene

- 49 PNG evidence F2/F3 di `docs/evidence/` tetap ada sebagai file tracked yang diubah; tidak di-revert/dihapus, tidak di-stage, tidak dikomit; dikeluarkan dari kandidat commit F4.
- Tidak ada `git add -A`, commit/push/merge. Screenshot berikutnya ke `frontend/test-results/` (terisolasi).
- Inventory: 49 baris `.png` di `docs/evidence/`; kandidat non-evidence 35 file (22 modified + 13 untracked individual).

### FIX-04 — Schema version

- Runtime F4 memakai `schema_version=6`; default v5 dokumentasikan sebagai bukan F4-ready; migrasi v5→v6 dan fresh v6 diuji (`backend/test_migration_v6.py`, 3 test).
- Database operasional tidak disentuh; test memakai fixture sementara/`:memory:`.

### FIX-05 — Pending recovery UX

- Panel pending menampilkan item/kuantitas, total (atau snapshot tidak tersedia), metode/nominal pembayaran, shift, idempotency key (dengan salinan lengkap), waktu transaksi, dan status recovery.
- Escalation Owner untuk conflict/unverifiable; retry hanya untuk `not_recorded` terverifikasi; tanpa force delete/force retry tanpa bukti transaksi.
- `validStatusRejection`/`matchingRejection` memvalidasi key/fingerprint/owner/status sebelum pending dihapus; generic error/4xx/503 mempertahankan pending.
- Bug `not_recorded` status state di `checkStatus` diperbaiki (D-01).

### Additional integrity A-D

A. Definitive rejection: HTTP 4xx/503 bukan otomatis definitif; pending hanya dihapus bila metadata rejection cocok key/fingerprint/owner/operasi. Generic error mempertahankan pending.
B. Authorization: `_handle_sale_status` memvalidasi pemilik/owner; kasir lain 403 pada status orang lain, replay key/fingerprint orang lain 409 `IDEMPOTENCY_CONFLICT` tanpa metadata dan tanpa count tambahan. Test negatif ada.
C. Perubahan harga: `refreshCatalogForCheckout` membandingkan harga katalog sebelum submit; perubahan menahan transaksi dan `submitSale` tidak dipanggil. Test unit baru ditambahkan.
D. Tombstone concurrency: `test_tombstone_and_replay_race_never_both` memastikan rejection dan successful replay tidak tercatat bersamaan untuk key sama.

### Defect register

| ID | Defect | Status | Bukti |
|----|--------|--------|-------|
| D-01 | `checkStatus` not_recorded hanya set pesan, bukan `statusState`; retry disabled | Fixed | Playwright retry PASS; Vitest 150/150 |
| D-02 | Test rapid force-click mengubah state/modal; bukan duplikasi server | Test harness fixed (5 click sinkron) | Playwright rapid PASS |
| D-03 | Test retry route abort menahan status/server | Test harness fixed (503 fulfilled; server tidak melihat percobaan pertama) | Playwright retry PASS |
| D-04 | Ekspektasi Vitest conflict belum mengikuti copy escalation final | Test expectation fixed (badge `conflict` + `/eskalasi ke Owner/`) | Vitest 150/150 |
| D-05 | DeliveryPage test flaky (finish dicek sebelum enabled) | Wait `toBeEnabled` ditambahkan | Vitest 150/150 |
| D-06 | Ketiadaan test perubahan harga C | Test unit baru | Vitest 150/150 |
| D-07 | Kebutuhan FIX-02/A-D belum punya test | 4 test backend baru | Backend 190/190 |
| D-08 | API_CONTRACT tanpa `DB_UNAVAILABLE` | Dokumentasi diperbarui | API_CONTRACT §7 |
| D-09 | Race harga antara konfirmasi frontend dan penyimpanan backend | Fixed: `expected_total` wajib + server recompute + 409 `PRICE_CHANGED` tanpa sale | Test `test_price_change_after_confirmation_is_rejected_without_sale`: 409, tanpa sale/movement; backend 190/190 |
| D-10 | Checkout lintas tab: dua tab independen dapat membuat dua key/transaksi; belum ada koordinasi transaksi baru | Terbatas/dokumentasi: dua key sah; retry key sama via IndexedDB; tanpa dedupe item/nominal | E2E cross-tab 2/2; residual operasional |
| D-11 | `f1_integration_test.py` masih menuntut 501/not_implemented untuk `/api/sale` | Test runner diperbarui ke 200/400/422; 59/59 | F1 59/59 |
| D-12 | API_CONTRACT/OPENAPI/PRD/DATABASE_DESIGN/F4_PLAN masih menyatakan 501/schema v5 lama | Dokumen disinkronkan | YAML valid; grep 501 untuk `/api/sale`; docs diff |

Tidak ada test dilemahkan atau di-skip; D-02/D-03/D-04/D-05 adalah perbaikan scoping/timing/ekspektasi.

### Bukti regresi akhir

- Backend: 190/190 OK (targeted SaleF4 21/21; full 190/190).
- Vitest: 18 files, 150/150 OK.
- Playwright: 129/129 OK (127 baseline + 2 cross-tab), termasuk 5 test double-submit.
- F1 integration runner: 59/59; targeted `test_price_change_after_confirmation_is_rejected_without_sale` 21/21 dalam SaleF4Tests; cross-tab E2E 2/2.
- Typecheck/lint/build PASS; py_compile OK.

### Kandidat commit F4 (belum di-stage/dikomit)

Modified (22): backend/f1_integration_test.py, backend/inventory.py, backend/rbac.py, backend/schema.py, backend/server.py, docs/API_CONTRACT.md, docs/DATABASE_DESIGN.md, docs/F4_EXECUTION_PLAN.md, docs/OPENAPI.yaml, docs/PRD.md, frontend/e2e-tools/backend.py, frontend/package-lock.json, frontend/package.json, frontend/src/App.tsx, frontend/src/api/client.ts, frontend/src/components/layout/AppShell.tsx, frontend/src/features/cashier/CashierDashboard.test.tsx, frontend/src/features/cashier/CashierDashboard.tsx, frontend/src/features/cashier/DeliveryPage.test.tsx, frontend/src/features/owner/OwnerDashboard.tsx, frontend/src/tests/e2e/support.ts, frontend/src/types/index.ts.

Untracked (13 individual, termasuk isi f4/): backend/test_migration_v6.py, backend/test_sale_f4.py, docs/F4_IMPLEMENTATION_REPORT.md, docs/F4_TECHNICAL_CLOSURE_REPORT.md, frontend/src/features/cashier/PosPage.test.tsx, frontend/src/features/cashier/PosPage.tsx, frontend/src/features/f4/pendingRecovery.test.ts, frontend/src/features/f4/pendingRecovery.ts, frontend/src/features/f4/pendingSale.ts, frontend/src/features/f4/saleFingerprint.ts, frontend/src/tests/e2e/f4-cross-tab.spec.ts, frontend/src/tests/e2e/f4-pos-double-submit.spec.ts, frontend/src/tests/e2e/f4-pos-smoke.spec.ts.

Total kandidat non-evidence: 35 file (22 modified + 13 untracked individual). File `docs/evidence/**/*.png` (49) dikeluarkan. Sebagian file (App.tsx, AppShell, CashierDashboard, OwnerDashboard, package.json/lock, e2e-tools/backend.py) mencakup dukungan F3/F4; perlu tinjauan final. Kandidat ini dipilih untuk commit gate setelah audit; commit dilakukan setelah audit, tanpa `git add -A`, amend, rebase, merge, atau force-push.

### Status 49 PNG evidence F2/F3

- 49 file PNG di `docs/evidence/` sebagai file tracked yang diubah: 24 `f2-manual-uat/screenshots`, 5 `f3/screens`, 13 `f3-manual-uat/corrections`, 5 `f3-audit`, 2 `f3-enh01`.
- Semua tetap ada; tidak di-revert/dihapus/ditimpa; tidak di-stage/dikomit; dikeluarkan dari kandidat F4. Screenshot berikutnya ke `frontend/test-results/`.

### Risiko residual

- Submit tab browser berbeda: guard useRef per instance; server idempotent key sama, tetapi UI tab kedua dapat terlihat ganda (risiko residual FIX-01).
- IndexedDB tidak menjamin recovery lintas perangkat; backend sumber status.
- QRIS manual; tanpa gateway/webhook; `qr_photo_ref` tanpa upload/bukti foto di UI F4.
- Guard harga hanya harga katalog; stok/price source lain tetap divalidasi server.
- Recovery 503/ambiguous butuh "Periksa status"; jangan retry otomatis berdasarkan status HTTP.
- UAT manual/final review belum dijalankan; bukti otomatis memakai fixture/IndexedDB/database sementara.
- Test harness D-02/D-03 memakai 503/click sinkron, bukan jaringan nyata; tetap memverifikasi guard/key/payload/DB.

### Rekomendasi closure dan UAT readiness

- Remediasi F4 siap UAT; regresi otomatis penuh hijau dan bukti DB/Playwright tersedia.
- UAT manual wajib di CihuyQA dengan fixture DB: jaringan mundur nyata, reload/restart, tab paralel (risiko residual), perangkat mobile.
- Rekomendasi: tutup remediasi ini, jangan mulai F5; commit/push gate 17 Des 2026 setelah audit kandidat; SHA lokal/remote/ahead-behind diverifikasi. UAT final dan persetujuan bisnis/akademik belum dianggap selesai.
- Deadline Capstone: 21 Desember 2026 12.00 WIB; saat ini 17 Desember 2026.

## Batas yang tetap berlaku

- QRIS manual konfirmasi; tidak ada payment gateway/webhook/integrasi merchant otomatis.
- Tidak ada printer fisik, foto produk, ekspor PDF, F5 approval/adjustment, atau perpanjangan F5/F6.
- IndexedDB tidak menjamin recovery lintas perangkat; backend tetap sumber status.
- `qr_photo_ref` bisa dikirim, tetapi UI F4 saat ini tidak mengupload/buktikan foto; bukti QRIS bergantung pada konfirmasi manual operator.
- Commit/push gate dilakukan setelah audit kandidat; jangan force-push/amend/rebase/merge. Working tree boleh tetap mengandung 49 PNG evidence yang tidak ikut commit.

## Perintah uji acuan

```bash
python3 -m unittest discover -s backend -t . -v
cd frontend && npx tsc -b --noEmit && npx eslint src --ext .ts,.tsx --max-warnings 0 && npx vitest run && npm run build
cd frontend && npm run test:e2e
```