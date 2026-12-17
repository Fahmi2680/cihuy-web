# F3_TECHNICAL_CLOSURE_REPORT.md — F3 Final Technical Closure

- Tanggal: 17 Desember 2026
- Branch: `feature/f3`
- HEAD audit: `38a7388bb52e300d228469fd921fd5e3699f1d4e`
- Repository: `Fahmi2680/cihuy-web`
- Cakupan: F-01 sampai F-04 dan FIX-01 sampai FIX-04
- Status teknis: siap commit/push; F3 TECHNICALLY CLOSED setelah verifikasi push
- Status bisnis/akademik/UAT: BELUM final dan tidak dinyatakan disetujui

## 1. Ringkasan

F3 telah mengimplementasikan riwayat kiriman multi-item, saldo/ketersediaan inventori read-only, keputusan teknis shared_pool dengan komponen nonaktif, dan recovery HTTP 409 pada penerimaan kiriman. Perubahan mencakup backend, helper inventory, frontend Delivery/Inventory/PendingMutation, test unit/E2E, dan dokumentasi.

F3 technical closure berarti implementasi, kontrak, regression, dan pengesahan akhir kode sudah diverifikasi. F3 technical closure TIDAK sama dengan UAT final, persetujuan bisnis/akademik, atau persetujuan mitra. F4 belum dimulai dan belum disetujui untuk implementasi.

## 2. Requirement F3 dan acceptance criteria

| Requirement | Sumber | Implementasi | Bukti | Status |
|---|---|---|---|---|
| FR-EXT-HIST-001 list/detail KRM, KRM, tanggal, penerima, sumber/catatan, detail multi-item, legacy | PRD, API_CONTRACT §13.2, OPENAPI | `_handle_delivery` action list/detail; `DeliveryHistoryPage`; scope owner/kasir; pagination; legacy fallback | 4 test history/scope/pagination/legacy + E2E history-inventory; f3-recovery | Implemented |
| FR-EXT-INV-003/S05 saldo dan availability read-only per stock_mode | PRD, DATABASE_DESIGN §15.3a, API_CONTRACT §13.5 | `independent_snapshot`, `shared_pool_available`, `inventory_rows`, `_handle_inventory`; tanpa mutasi | 4 test inventory/independent/shared_pool/untracked/pending/receipt + E2E inventory | Implemented |
| FR-EXT-DEL-001 multi-item KRM dan idempotency/recovery 409 | PRD, API_CONTRACT §13.2/§13.5a, OPENAPI | `_handle_delivery` receive multi-item; fingerprint/operation_id; 409 conflict; status recorded/not_recorded/unverifiable/conflict | 3 test 409/definitive/recovery + 1 unit classifier + 3 E2E recovery | Implemented |
| Keputusan teknis shared_pool nonaktif (F-03) | Keputusan pengguna 17 Des 2026, PRD AC-EXT-24, DATABASE_DESIGN | `shared_pool_available` memeriksa seluruh komponen; available=0/can_sell=false bila tidak valid; ledger tetap | 6 test F-03/F-04 baru | Implemented |
| Perbaikan final blocker 409 (F-04) | Approval final blocker 17 Des 2026 | `classifyDeliveryMutationOutcome` delivery-specific; PendingMutationPanel pilihan/atestasi; escalation Owner | 1 unit + 3 E2E baru; test lama diperbarui | Implemented |

Acceptance kunci:
1. Owner melihat seluruh KRM PLAJU; kasir hanya miliknya; detail milik orang lain 404.
2. Legacy satu produk tampil dengan `legacy=true` dan qty lama.
3. Detail multi-item memuat semua `delivery_item` dan kuantitas.
4. Pagination konsisten dengan total.
5. Independent memakai ledger; shared_pool memakai komposisi; untracked tanpa saldo.
6. Pending discrepancy memakai `safe_available`/`pending_delta`; penjualan dibatasi safe_available.
7. 409 tidak menghapus pending, operation_id/tuple/fingerprint/payload asli dipertahankan; status tersedia; recorded cocok selesai; not_recorded mengulang tuple asli sekali.
8. Mismatch/unverifiable tidak dianggap sukses atau gagal definitif; pending tetap; tanpa force retry/hapus; eskalasi Owner.
9. Shared_pool dengan komponen nonaktif/tidak ditemukan/tidak valid: available=0, can_sell=false, ledger/histori tetap; reaktivasi memulihkan.
10. Read-only inventory tidak mutasi stok; helper reusable F4.

## 3. Implementasi final F-01 sampai F-04

### F-01 — Delivery history
- Backend: `POST /api/delivery` action `list`/`detail` read-only, pagination `limit`/`offset`, scope owner seluruh PLAJU dan kasir hanya shift miliknya; fallback `delivery_legacy` untuk riwayat satu produk.
- Frontend: `frontend/src/features/history/DeliveryHistoryPage.tsx` (daftar, detail, pagination, label legacy, guarded 404), route/menu `/inventory/history`, API client/types.
- Test: scope/pagination/legacy/detail multi-item; kasir tidak melihat ref owner; E2E history-inventory.

### F-02 — Inventory read-only
- Backend: `backend/inventory.py` dengan `independent_snapshot`, `shared_pool_available`, `inventory_rows`; `_handle_inventory` action `list` read-only.
- `available_quantity` independent memakai `safe_available`; shared_pool memakai minimum floor(saldo komponen / quantity komposisi); untracked tanpa saldo; internal tidak dapat dijual.
- Frontend: `InventoryPage` tabel saldo/availability, status discrepancy, catatan mode; tanpa tombol mutasi.
- Test: independent/shared_pool/untracked, pending discrepancy, perubahan setelah receipt, helper reusable F4.

### F-03 — Shared pool inactive component
- Keputusan teknis: paket shared_pool tidak dapat dijual bila salah satu komponen wajib nonaktif/tidak ditemukan/tidak valid. `available_quantity` yang dapat dijual menjadi 0 dan `can_sell=false`.
- Saldo ledger komponen, histori stok, dan tampilan produk nonaktif untuk audit tetap dipertahankan. Paket kembali tersedia bila seluruh komponen valid/aktif dan hasil perhitungan saldo mengizinkan.
- Implementasi: `backend/inventory.py::shared_pool_available`; dokumentasi PRD AC-EXT-24, DATABASE_DESIGN, API_CONTRACT, OPENAPI.
- Test: aktif/semua aktif, satu nonaktif, beberapa nonaktif, reaktivasi, komponen tidak ditemukan, saldo nol, pending discrepancy.

### F-04 — Recovery HTTP 409
- `classifyDeliveryMutationOutcome` khusus delivery: 409 = `conflict`; 400/422 = definitif; 401/403/429/5xx dan error lokal/jaringan = `uncertain`. Tidak ada classifier global yang mengubah endpoint lain.
- DeliveryPage tidak menghapus pending pada 409; operation_id, tuple (shift/ref), fingerprint, dan payload asli tetap di `PendingMutation`; tidak ada operation_id baru atau resubmit otomatis.
- `PendingMutationPanel` memeriksa status asli; `recorded` cocok dapat diselesaikan setelah pilihan hasil dan atestasi; `not_recorded` dapat mengirim ulang tuple asli dengan operation_id asli; `conflict`/`unverifiable` menahan pending dan menampilkan eskalasi Owner.
- Tidak ada tombol force delete/force retry. Penghapusan pending hanya setelah outcome diverifikasi dan sesuai kontrak.
- Test: 1 unit classifier + 3 E2E (recorded setelah commit; not_recorded resubmit tuple asli sekali; mismatch/unverifikasi + eskalasi); test lama diperbarui untuk alur pilihan/atestasi.

## 4. Hasil FIX-01 sampai FIX-04

| Fix | Temuan awal | Perbaikan | Status |
|---|---|---|---|
| FIX-01 | HTTP 409 langsung menghapus pending / berisiko resubmit | Klasifikasi delivery-specific; pending dipertahankan; status asli; recorded complete; not_recorded resubmit tuple asli; mismatch/unverifiable terkunci + eskalasi | Closed/verified |
| FIX-02 | Alur penyelesaian konflik kurang aman | Recorded cocok selesai; not_recorded terverifikasi resubmit sekali; unverifiable/conflict tidak sukses/gagal definitif; eskalasi Owner; tanpa force | Closed/verified |
| FIX-03 | Shared pool masih terjual bila komponen nonaktif | available=0/can_sell=false; ledger/histori tetap; reaktivasi memulihkan; produk nonaktif tetap tampil | Closed/verified |
| FIX-04 | Dokumen/OpenAPI tidak sinkron: request per action, anchor, contoh independent, status F-04 | OpenAPI per action; deskripsi inventory; API_CONTRACT contoh dan keputusan; PRD/DATABASE_DESIGN/AC-EXT-24; plan/report diperbarui | Closed/verified |

Temuan test lama yang diperbarui: `DeliveryPage.test.tsx`, `f3-recovery.spec.ts`, `f3-ext.spec.ts`, `f3-manual-uat.spec.ts` hanya disesuaikan dengan alur pilihan/atestasi panel; tidak ada assertion penting yang dilemahkan atau dihapus. `pendingMutation.test.ts` memperoleh 1 test klasifikasi 409.

## 5. Regression test aktual

Perintah dan hasil terakhir pada source/test yang sama (tidak ada perubahan source/test setelah run terakhir):

- Backend: `python3 -m unittest discover -s backend -t .` → Ran 166 tests, OK (160 baseline + 6 test F-03/F-04 baru).
- F1 integration runner: `python3 backend/f1_integration_test.py` → 59/59 PASS, `ALL TESTS PASSED`.
- Vitest: `npm test -- --run` → 135 passed (135) (134 baseline + 1 test unit klasifikasi 409 baru).
- Playwright: `npm run test:e2e` → 121 passed (118 baseline + 3 E2E recovery 409 baru).
- Typecheck: `npm run typecheck` → PASS.
- Lint: `npm run lint` → PASS (0 warning).
- Build: `npm run build` → PASS.
- `python3 -m py_compile backend/server.py backend/inventory.py backend/test_f3_ext_history_inventory.py` → PASS.
- `git diff --check` → exit 0 (hanya warning CRLF pada tiga file frontend; tidak ada whitespace error).

Catatan: screenshot `docs/evidence/**/*.png` yang diubah oleh run E2E adalah artefak generated dan telah dikembalikan sebelum commit; status worktree hanya berisi perubahan yang dimaksud. Tidak ada database operasional, log, build artifact, credential, atau screenshot tidak disengaja dalam daftar commit.

## 6. Defect register dan status penyelesaian

| ID | Temuan | Severity | Status | Bukti/risiko residual |
|---|---|---|---|---|
| D-01 | 409 delivery menghapus pending / berisiko resubmit | High | Closed/verified | E2E recorded/not_recorded/mismatch; pending retained, no duplicate |
| D-02 | Shared pool terjual dengan komponen nonaktif | High | Closed/verified | Test 6 F-03/F-04; available=0/can_sell=false/ledger preserved |
| D-03 | OpenAPI request schema/anchor tidak sinkron | Medium | Closed/verified | YAML valid; request per action; deskripsi inventory |
| D-04 | Dokumen status F-04/contoh independent/tidak konsisten | Medium | Closed/verified | Laporan/plan/PRD/API_CONTRACT/OPENAPI diperbarui |
| D-05 | Test lama mengasumsikan tombol selesai langsung aktif | Low | Closed/verified | Test diperbarui memilih hasil/atestasi; tidak ada dilemahkan assertion |
| D-06 | Screenshot evidence generated berubah setelah E2E | Low | Closed/verified | PNG tracked dikembalikan; `git diff --exit-code -- docs/evidence` bersih |

Tidak ada defect blocker atau high open. Risiko residual: UAT manual final belum dilakukan, recovery sessionStorage tidak lintas browser, dan POS/payment/receipt F4 belum diimplementasikan.

## 7. Keputusan teknis shared_pool

- Syarat jual: seluruh komponen wajib ada, aktif, dan `stock_mode=independent`.
- Bila ada komponen nonaktif/tidak ditemukan/tidak valid: `available_quantity=0`, `can_sell=false`; `book_stock`/ledger komponen dan histori tidak berubah.
- Produk nonaktif tetap tampil untuk audit; paket dapat kembali tersedia setelah seluruh komponen valid/aktif dan saldo memenuhi formula.
- Ini keputusan teknis developer, bukan persetujuan bisnis/akademik. Selaraskan dengan PRD AC-EXT-24, DATABASE_DESIGN availability, API_CONTRACT, dan OPENAPI.
- Helper `independent_snapshot`/`shared_pool_available`/`inventory_rows` dirancang reusable F4 tanpa duplikat business logic.

## 8. Prosedur eskalasi recovery conflict/unverifiable

Untuk kasir/owner saat pending delivery `conflict` atau `unverifiable`:
1. Jangan mengubah operation_id, tuple, fingerprint, atau payload; jangan kirim ulang otomatis, force retry, atau hapus pending.
2. Buka panel "Hasil kiriman belum pasti" dan catat/ simpan detail: shift, ref, operation_id, fingerprint, state terakhir, timestamp, dan nama pengguna.
3. Gunakan "Salin detail eskalasi" bila tersedia, lalu kirim ke Owner/leader dengan ringkasan: apa yang dikirim, status server terakhir, bukti yang ditampilkan, dan aksi yang diperlukan.
4. Owner memeriksa delivery header/item/allocation dan status `/api/delivery` action=status dengan tuple asli. Jika recorded cocok, kasir dapat menyelesaikan dengan pilihan hasil/atestasi. Jika not_recorded terverifikasi, pengiriman ulang hanya memakai tuple/operation_id asli dan hanya sekali.
5. Jika unverifiable/conflict atau backend tidak menyediakan resolusi resmi, pending tetap terkunci; Owner melakukan penelusuran manual dan, bila perlu, koreksi melalui prosedur F5/penyesuaian yang disetujui. Jangan membuat resolusi otomatis atau menghapus data.
6. Catat hasil eskalasi dan tindakan pada log operasi/rewind; pastikan tidak ada double receipt. Jika ragu, biarkan pending dan eskalasi lebih lanjut.

## 9. Batas cakupan F3

- F3 mencakup delivery history, inventory read-only, shared_pool availability, dan recovery 409 delivery.
- F3 TIDAK memasukkan POS/keranjang, pembayaran tunai/QRIS/kombinasi, pending transaction recovery POS, receipt, QRIS evidence, atau F4.
- Tidak ada perubahan schema/migration operasional; backend schema tetap `user_version=5` dan marker F3-EXT; F4 memakai v6 sesuai rencana.
- Tidak ada perubahan database operasional; test memakai fixture sementara.
- Tidak ada perubahan arsitektur utama, redesign UI, atau fitur di luar requirement.
- F3 technical closure bukan UAT final, bukan persetujuan bisnis/akademik, dan bukan persetujuan mitra.

## 10. Status persetujuan dan UAT

- Persetujuan bisnis dan akademik atas PRD v1.2.1: `PENDING ACADEMIC APPROVAL`; butuh dosen pembimbing dan mitra UMKM. Tetap pending.
- F3 manual UAT: alur fungsional utama passed pada laporan manual, tetapi final acceptance/retest pengguna belum selesai. Beberapa skenario `NOT TESTED`/retest tetap ada, termasuk UAT-NT-01 dan retest koreksi sebelumnya. UAT keseluruhan proyek belum final.
- Regression otomatis: backend 166/166, F1 59/59, Vitest 135/135, Playwright 121/121; typecheck/lint/build/py_compile PASS.
- F3 tidak dinyatakan diterima secara bisnis/akademik; status UAT final tetap pending.

## 11. Rekomendasi closure

- F3 TECHNICALLY CLOSED setelah commit/push dan verifikasi remote SHA/ahead-behind 0/0.
- Commit yang disetujui: `feat(f3): finalize delivery history, inventory and recovery controls`.
- F4: belum mulai; buat rencana eksekusi ringkas dan menunggu persetujuan sebelum implementasi.
- Risiko residual: UAT manual final, persetujuan akademik/bisnis, dan kesiapan produksi QRIS/POS tidak termasuk bukti F3.

## 12. F4 ringkas

F4 akan dimulai setelah F3 push terverifikasi dan persetujuan rencana F4. Prioritas: POS/keranjang, pembayaran tunai/QRIS/kombinasi, validasi stok memakai `inventory.py`, transaksi atomik, idempotency, pending transaction recovery, receipt, dan akses Owner/Kasir. Rencana detail: `docs/F4_EXECUTION_PLAN.md`. Tidak ada implementasi F4 dalam commit F3 ini.