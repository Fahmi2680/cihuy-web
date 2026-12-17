# F3-EXT F-01/F-02/F-03/F-04 — Laporan Implementasi & Verifikasi

- Tanggal: 17 Des 2026
- Branch: `feature/f3`
- HEAD: `38a7388bb52e300d228469fd921fd5e3699f1d4e` (basis audit; commit final dibuat pada tahap commit)
- Cakupan: FR-EXT-HIST-001 (F-01), FR-EXT-INV-003/S05 (F-02), keputusan teknis shared_pool nonaktif (F-03), perbaikan 409/recovery (F-04)
- Database operasional: tidak tersentuh; seluruh test memakai fixture sementara.

## 1. Perubahan

### Backend
- `backend/server.py`
  - `POST /api/delivery` action `list`/`detail`: read-only, pagination `limit`/`offset`, scope owner seluruh PLAJU dan kasir hanya shift miliknya; fallback `delivery_legacy` untuk riwayat satu produk.
  - `POST /api/inventory` action `list`: read-only saldo/availability per `stock_mode`; tanpa mutasi.
  - 409 idempotency tetap rollback dan tidak menghapus header/operation/payload; status tetap membaca data asli.
- `backend/inventory.py`
  - `independent_snapshot`, `shared_pool_available`, `inventory_rows` reusable untuk F4.
  - `can_sell` mempertimbangkan `is_active`; untracked tetap tanpa saldo.
  - `shared_pool_available` menolak paket bila ada komponen wajib nonaktif/tidak ditemukan/tidak valid: available=0 dan can_sell=false, saldo ledger tidak berubah.
- `backend/test_f3_ext_history_inventory.py` (13 test: 7 F-01/F-02/recovery lama + 6 test F-03/F-04 baru):
  - scope owner/kasir, pagination, legacy satu produk, detail multi-item;
  - independent/shared_pool/untracked, pending discrepancy, perubahan setelah receipt;
  - 409 mempertahankan operasi/status, rejection definitif tanpa side effect, recovery recorded idempotent;
  - classifier delivery memisahkan 409 conflict dari 400/422 definitif dan 401/403/429/5xx tidak pasti.

### Frontend
- `frontend/src/features/history/DeliveryHistoryPage.tsx` (baru): daftar, detail, pagination, legacy label, guarded 404.
- `frontend/src/features/owner/InventoryPage.tsx`: tabel saldo/availability read-only, status discrepancy, catatan mode.
- `frontend/src/api/client.ts` + `frontend/src/features/f3/api.ts`: fungsi `listDeliveryHistory`, `getDeliveryDetail`, `listInventory` dan tipe.
- `frontend/src/App.tsx`, `AppShell.tsx`: route/menu `/inventory/history` untuk kasir dan owner.
- `frontend/src/tests/e2e/f3-history-inventory.spec.ts` (1 E2E baru): owner membuat kiriman multi-item, membuka daftar/detail, memeriksa tabel inventory, lalu memastikan kasir tidak melihat ref owner.
- `frontend/src/tests/e2e/f3-delivery-409-recovery.spec.ts` (3 E2E baru): 409 setelah commit tetap pending + recorded cocok selesai tanpa duplikat; 409 belum commit + not_recorded mengulang tuple asli sekali; mismatch/unverifiable tidak dianggap sukses dan menampilkan eskalasi Owner. Tiga E2E lama (`f3-recovery`, `f3-ext`, `f3-manual-uat`) dan 1 test unit diperbarui untuk alur pilihan hasil/atestasi pada panel.

### Dokumen
- `docs/API_CONTRACT.md`: referensi implementasi web `backend/server.py`, status EP-NEW-007/008/009 menjadi Implemented F3-EXT, rekap kontrak 29 operasi logis, contoh `available_quantity` independent, dan keputusan teknis shared_pool nonaktif.
- `docs/OPENAPI.yaml`: ringkasan `/api/inventory` dan `/api/product-category` diubah dari proposed ke implemented; request `/api/delivery` dibuat per action (`receive` wajib items/operation_id, `status` wajib operation_id, `list/detail` tanpa items); deskripsi inventory dihapus anchor field yang tidak ada pada response dan ditambahkan aturan shared_pool nonaktif.
- `docs/PRD.md` dan `docs/DATABASE_DESIGN.md`: keputusan teknis F3-EXT shared_pool nonaktif dicatat (bukan persetujuan bisnis/akademik) beserta AC-EXT-24 dan invariant availability.
- `docs/F3_EXT_DATABASE_IMPLEMENTATION_PLAN.md`: status plan, §16 rekonsiliasi, acceptance criteria, dan bukti test diperbarui; `docs/F3_F01_F02_IMPLEMENTATION_REPORT.md`: status F-03/F-04 dan hasil akhir diperbarui.

## 2. Requirement dan acceptance

| Requirement | Status | Bukti |
|---|---|---|
| FR-EXT-HIST-001 list/detail, KRM, tanggal, penerima, sumber/catatan, detail multi-item, legacy | Implemented | 7 test backend + 1 E2E UI |
| Scope owner semua PLAJU; kasir hanya miliknya | Implemented | test scope/detail 404 + E2E kasir tidak melihat ref owner |
| Pagination sederhana | Implemented | test `limit=1&offset=1` dan total |
| FR-EXT-INV-003/S05 saldo & availability read-only | Implemented | test independent/shared_pool/untracked/pending/receipt |
| 409 tidak menghapus pending, tuple/payload asli, status dapat diperiksa, tanpa ganda | Implemented | test 409/status/duplicate + rejection definitif |
| UI daftar/detail kiriman dan tabel inventory | Implemented | E2E + typecheck/lint/build |
| Paket shared_pool dengan komponen nonaktif/tidak ditemukan/tidak valid: available=0, can_sell=false, ledger tetap | Implemented | test shared_pool inactive/multi/rekaktivasi/tidak ditemukan/saldo nol/pending discrepancy |
| 409 delivery tidak menghapus pending, mempertahankan operation_id/tuple/fingerprint/payload, status asli tersedia, recorded cocok selesai, not_recorded mengulang tuple asli sekali | Implemented | 1 test unit klasifikasi + 3 E2E recovery |
| Mismatch/unverifiable tidak dianggap sukses/gagal definitif, tanpa force retry/hapus; eskalasi Owner | Implemented | E2E mismatch/unverifiable + panel escalation |

Acceptance kunci lulus:
1. Owner melihat semua KRM; kasir tidak melihat milik orang lain.
2. Legacy satu produk tampil dengan `legacy=true` dan qty lama.
3. Detail multi-item memuat semua baris dan kuantitas.
4. Pagination konsisten dengan `total`.
5. Independent memakai ledger; shared_pool memakai komposisi; untracked tanpa saldo.
6. Pending discrepancy memakai `safe_available`/`pending_delta`.
7. 409 mempertahankan header/operation/fingerprint, tidak menambah movement, status `recorded`; resubmit sama tetap duplicate.
8. Rejection definitif 400 tanpa header/movement dan alokasi tidak terkonsumsi.
9. UI read-only; kasir tidak melihat ref owner.
10. 409 setelah commit mempertahankan pending; status recorded cocok selesai dan tidak ada movement kedua; 409 belum commit + not_recorded mengulang payload/operation_id asli tepat satu kali.
11. Mismatch/unverifiable tidak membuka tombol selesai/kirim ulang, pending tetap, dan eskalasi Owner menampilkan referensi operasi tanpa force retry/hapus.

## 3. Hasil pengujian (output aktual)

- Backend: `python3 -m unittest discover -s backend -t .` → **Ran 166 tests ... OK** (160 baseline + 6 test F-03/F-04 baru).
- F1 integration runner aktual: `python3 backend/f1_integration_test.py` → **59/59 PASS, ALL TESTS PASSED**.
- Vitest: `npm test -- --run` → **135 passed (135)** (134 baseline + 1 test klasifikasi 409 baru).
- Playwright: `npm run test:e2e` → **121 passed** (118 baseline + 3 E2E recovery 409 baru).
- Typecheck: `npm run typecheck` → PASS.
- Lint: `npm run lint` → PASS (0 warning).
- Build: `npm run build` → PASS.
- `git diff --check` → PASS.
- `python3 -m py_compile backend/server.py backend/inventory.py backend/test_f3_ext_history_inventory.py` → PASS.

Regression historis F1 118/118 vs runner aktual 59/59: perbedaan ini bukan regresi; angka 59/59 berasal dari runner aktual pada checkout ini, sedangkan 118/118 adalah historis laporan. Tidak ada bukti pemetaan 1:1 yang memadai untuk mengubah historis; dokumentasi perbedaan dipertahankan.

## 4. Defect tersisa

- Tidak ada defect blocker atau defect regresi yang terbukti pada cakupan ini.
- Catatan: inventory menampilkan produk nonaktif beserta saldo ledger, tetapi `can_sell=false`; ini disengaja agar Owner dapat melihat riwayat saldo tanpa menjual produk nonaktif.
- F4 belum dimulai; fitur F4 dan F8 (foto produk/ekspor PDF) di luar cakupan ini.

## 5. Status F3 closure

- F-01, F-02, F-03, dan F-04: **COMPLETE**.
- F-03 keputusan teknis shared_pool nonaktif diimplementasikan pada `backend/inventory.py` dan didokumentasikan di PRD/DATABASE_DESIGN/API_CONTRACT/OPENAPI sebagai keputusan teknis, bukan persetujuan bisnis/akademik.
- F-04 recovery 409 diperbaiki pada DeliveryPanel/PendingMutationPanel: pending tidak dihapus otomatis, tuple/payload/operation_id/fingerprint asli dipertahankan, status asli dapat diperiksa, recorded cocok selesai, not_recorded mengulang tuple asli sekali, mismatch/unverifikasi menahan pending dan menampilkan eskalasi Owner tanpa force retry/hapus.
- F3 closure: **SIAP COMMIT / FINAL**. F4 tidak termasuk cakupan F3 dan belum dimulai.

## 5A. Remediation final blocker (FIX-01..FIX-04, 17 Des 2026)

### FIX-01 — HTTP 409 pending delivery
- `classifyDeliveryMutationOutcome` khusus delivery membedakan 409 sebagai `conflict`, bukan definitif; 400/422 tetap definitif; 401/403/429/5xx tetap `uncertain`.
- DeliveryPage tidak menghapus pending pada 409; operation_id, tuple (shift/ref), fingerprint, dan payload asli tetap di `PendingMutation`; tidak ada operation_id baru atau resubmit otomatis.
- Panel menawarkan "Periksa status kiriman asli"; hasil `recorded` cocok dapat diselesaikan setelah pilihan hasil dan atestasi; `not_recorded` dapat mengirim ulang tuple asli dengan operation_id asli; `conflict`/`unverifiable` tidak membuka selesai/kirim ulang dan menampilkan eskalasi Owner.
- Unit test: 1 test klasifikasi delivery 409 vs definitif/tidak pasti. E2E: 3 test (recorded setelah commit; not_recorded resubmit tuple asli sekali; mismatch/unverifiable + eskalasi). Test lama diperbarui untuk alur pilihan/atestasi panel.

### FIX-02 — Safe conflict resolution
- Recorded dengan identitas/fingerprint cocok: penyelesaian hanya setelah evidence cocok, pilihan hasil sesuai, dan atestasi.
- Not_recorded terverifikasi: resubmit memakai payload dan operation_id asli; tidak ada operation_id baru.
- Unverifiable/conflict: pending tetap, tidak ada tombol force/hapus/retry otomatis; eskalasi Owner menampilkan shift, ref, operation_id, fingerprint, dan aksi yang diperlukan.
- Tidak ada resolusi otomatis yang mengarang; jika backend tidak menyediakan resolusi resmi, pending tetap dan prosedur eskalasi dipakai.

### FIX-03 — Shared pool inactive component
- `shared_pool_available` memerlukan seluruh komponen wajib ada, aktif, dan stock_mode independent. Bila ada nonaktif/tidak ditemukan/tidak valid: available=0 dan can_sell=false; saldo ledger dan histori tidak berubah; produk nonaktif tetap tampil untuk audit.
- Reaktivasi seluruh komponen memulihkan available sesuai formula; pending discrepancy tidak mengubah keputusan ini.
- Test: aktif/semua aktif, satu nonaktif, beberapa nonaktif, reaktivasi, komponen tidak ditemukan, saldo nol, pending discrepancy. Helper `independent_snapshot`/`shared_pool_available`/`inventory_rows` tetap reusable F4.
- Dokumentasi: PRD AC-EXT-24 dan keputusan teknis, DATABASE_DESIGN availability, API_CONTRACT contoh independent + aturan, OPENAPI request per action/deskripsi inventory.

### FIX-04 — Documentation alignment
- OpenAPI `/api/delivery` request schema dipisah per action: receive wajib `operation_id`+`items`, status wajib `operation_id`, list/detail tanpa `items`; deskripsi inventory dihapus anchor field yang tidak ada pada response; aturan shared_pool nonaktif ditambahkan.
- API_CONTRACT: contoh `available_quantity` independent (id 4), keputusan shared_pool nonaktif, dan penjelasan anchor hanya pada perhitungan discrepancy.
- PRD/DATABASE_DESIGN: keputusan teknis + AC-EXT-24; F3 plan/report: status, §16, acceptance, dan bukti test diperbarui.
- Indentasi file terdampak diperbaiki tanpa refactor tambahan; field/requirement desain yang belum diimplementasikan tidak dihapus.

## 6. Estimasi aktual (kasar)

- F-01 backend + UI + test: ±1,5 hari.
- F-02 inventory + UI + test: ±1 hari.
- F-04 regression 409/recovery: ±0,5 hari.
- Dokumentasi/rekonsiliasi: ±0,5 hari.
- Total: ±3,5 hari developer. Angka ini estimasi kasar, bukan jam yang dicatat.

## 7. Rencana F4 (ringkas, menunggu persetujuan)

1. POS dan keranjang.
2. Pembayaran tunai, QRIS, kombinasi.
3. Validasi ketersediaan stok memakai `backend/inventory.py`.
4. Transaksi atomik.
5. Idempotency penjualan.
6. Pending transaction recovery.
7. Receipt.
8. Integrasi Owner dan Kasir.

Manfaatkan business logic repository Android sebagai referensi migrasi, sesuaikan dengan kontrak web. F8 foto produk dan ekspor PDF ditunda dari target Capstone. Deadline: 21 Desember 2026, 12.00 WIB.

## 8. Batas

- Tidak ada commit, push, merge, amend, atau rebase.
- Dokumen yang sebelumnya unstaged (`docs/API_CONTRACT.md`, `docs/F3_EXT_DATABASE_IMPLEMENTATION_PLAN.md`) tetap dipertahankan; perubahan lain pada PRD/DATABASE_DESIGN/OPENAPI dan laporan ini tidak menghapus isi lama. Belum ada commit/push/merge/amend/rebase.
- Schema tidak diubah.