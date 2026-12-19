# Laporan Remediasi Final Pra-UAT

**Tanggal**: 2026-12-19  
**Branch**: `feature/f7` (HEAD `5a6f966`)  
**Database demo**: `.local/demo/cihuy-demo-2026.sqlite`  
**Status**: Remediasi selesai, menunggu final review — **UAT pengguna nyata tetap PENDING**

## 1. Ringkasan

DEMO-DEF-01, DEMO-DEF-02, dan DEMO-DEF-03 telah diperbaiki. Audit FIX-04 menemukan bahwa selisih angka pada laporan demo sebelumnya berasal dari kesalahan penjumlahan manual dokumentasi, bukan selisih database/API; setelah audit, seed demo diperbaiki agar seluruh aturan bisnis (KRM, inventory count, QRIS reconciliation, discrepancy state machine, semantik pembayaran) sesuai implementasi aktual.

Tidak ada commit, push, merge, deployment, atau repository cleanup. Database operasional dan database UAT tidak disentuh. Backup database demo pra-remediasi disimpan di `.local/demo/pre-remediation-backup/cihuy-demo-2026.before-remediation.sqlite`.

## 2. FIX-01 — Akurasi laporan keuangan

### 2.1 Akar masalah

Kontrak pembayaran (API_CONTRACT §14.1 dan PRD BR-PAY-001..003) menetapkan:

- Tunai: `cash_amount = received >= total`; `change = received - total`.
- QRIS: `cash_amount = 0`, `qr_amount = total`, `received = total`.
- Kombinasi: `cash_amount > 0`, `qr_amount > 0`, `qr_amount < total`, `received = cash_amount + qr_amount >= total`; kembalian dari kelebihan tunai.

`financial_report` F6 dan beberapa proyeksi sebelumnya menjumlahkan `sale.cash_amount + sale.qr_amount` sebagai bruto. Untuk transaksi Tunai/Kombinasi yang memiliki kembalian, `cash_amount` adalah uang tunai yang diserahkan (termasuk kembalian), sehingga laporan melebihkan bruto, tunai, dan net sebesar kembalian.

### 2.2 Perbaikan

Nilai transaksi historis yang authoritative adalah `SUM(sale_item.subtotal)`. Formula laporan disamakan di seluruh permukaan:

- `gross = SUM(sale_item.subtotal)`
- `qr = SUM(sale.qr_amount)`
- `tunai = gross - qr` (kas yang benar-benar diterima setelah kembalian)

Perubahan kode:

- `backend/f6.py`: `financial_report`, `history_list`, `history_detail`, `shift_history` memakai total `sale_item` dan komponen kas/QRIS yang benar.
- `backend/dashboard.py`: `sales_report` memakai total `sale_item`; `recent_transactions.total` memakai total historis.
- `backend/server.py`: `preview-close` dan `close` menghitung `cash_sales` dari total − QRIS.
- `backend/schema.py`: view `summary` diperbarui (`cash_sales` dari total − QRIS) dan dibuat ulang idempoten pada `_apply_f6_extension` untuk database v6/v7 yang sudah ada.
- `backend/f5.py`: batas refund tunai memakai kas aktual `total - qr_amount`, bukan `cash_amount` (tender).
- `frontend/src/features/f6/TransactionDetailPage.tsx`: header detail menampilkan tunai = total − QRIS.
- `docs/API_CONTRACT.md`: klarifikasi semantik laporan.

Transaksi lama tidak ditulis ulang secara destruktif; pembacaan laporan memakai `sale_item.historical_price`/`subtotal` yang sudah tersimpan.

### 2.3 Bukti pengujian wajib

Regression baru di `backend/test_pre_uat_fixes.py`:

- Penjualan Rp33.000, diterima Rp50.000, kembalian Rp17.000: bruto/tunai bertambah Rp33.000 (bukan Rp50.000) pada F6 report, legacy report, history list, history detail, shift history, summary view, preview close, dan PDF.
- Tunai bayar pas, QRIS, Kombinasi dengan kembalian: bruto/tunai/QRIS sesuai; kombinasi dengan total Rp20.000, QRIS Rp12.000, tunai diserahkan Rp13.000, diterima Rp25.000 (kembalian Rp5.000) dilaporkan bruto Rp20.000, tunai Rp8.000, QRIS Rp12.000.
- Refund parsial dan penuh dengan transaksi berkembalian: berhasil dan net sesuai; refund tunai kombinasi yang melebihi kas aktual ditolak `REFUND_EXCEEDS_PAID`.
- `Monthly report matches F6 API` dan rekonsiliasi total bulanan vs total keseluruhan PASS pada verifier demo.

## 3. FIX-02 — Catalog ID 0

- `_normalize_sale_items` di `backend/server.py` sekarang menerima `catalog_id >= 0` (sebelumnya minimal 1).
- Validasi tetap menolak ID negatif, ID tidak ditemukan, produk nonaktif, produk internal, dan stok tidak cukup.
- Regression `test_tunai_change_excludes_change_and_catalog_zero_sells` menjual produk Dimsum Mentai `id=0` melalui `POST /api/sale`: berhasil, stok shared berkurang 8, receipt/replay/laporan konsisten.
- `test_catalog_zero_validation_rejects_bad_products` memverifikasi penolakan ID -1, 999999, produk internal 5, produk nonaktif, dan stok kurang.

## 4. FIX-03 — Playwright POS photo

`frontend/src/tests/e2e/f7-pos-photo.spec.ts` diperbaiki: produk POS dirender sebagai tombol kartu, bukan `tbody tr`; locator diarahkan ke tombol produk lalu `data-testid="product-photo"`. Assertion tidak dikurangi, tidak di-skip, tidak dihapus. Test lulus 1/1 secara terisolasi dan menjadi bagian full Playwright regression.

## 5. FIX-04 — Rekonsiliasi demo dan audit seed

### 5.1 Sumber selisih angka laporan lama

Audit terhadap backup pra-remediasi menunjukkan:

- Total refund aktual database/API = **Rp1.300.500**; jumlah 12 baris bulanan = Rp1.300.500.
- Total refund tertulis Rp1.280.500 di laporan lama adalah kesalahan penjumlahan manual dokumentasi.
- Total bruto aktual = Rp288.890.000; total net aktual = **Rp287.589.500**, bukan Rp287.609.500 yang tertulis.

### 5.2 Perbaikan seed

- **KRM**: seed sekarang membuat `delivery_reference_allocation` 183 baris, `delivery_reference_counter` 183 baris, `operation_id`, `payload_fingerprint`, referensi format aktual `KRM-DDMMYYYY-NN`, dan `consumed_at`; diverifikasi linkage dan counter.
- **duty_inventory_count**: seed mengisi 7.300 baris (5 open + 5 close per shift × 730 shift), untuk seluruh stock holder independent; semua discrepancy tertaut ke `inventory_count_id`.
- **Rekonsiliasi QRIS**: seed sekarang membuat 12 header (satu per bulan sesuai kontrak F6 `unique(branch_id, period)`) dan 120 event audit (10 per bulan), bukan 10 header pada periode yang sama.
- **Discrepancy state machine**: hanya status yang dapat dicapai F5 (`pending`, `recount_required`, `approved`, `reconciled_without_adjustment`); event audit mengikuti urutan aktual (`approve`, `reject`, `recount_reconciled`); status `rejected` yang tidak dapat dicapai dihapus dari seed.
- **Pembayaran**: seed sekarang mengikuti kontrak POS (`cash_amount = received` untuk Tunai; Kombinasi mendukung kembalian; QRIS penuh).
- **Shift**: `sys_open`/`phys_open`/`sys_close`/`phys_close` memakai model holder shared `catalog_id=5`.

### 5.3 Angka aktual setelah regenerasi

- Sale 4.183; bruto Rp289.623.500; refund Rp1.191.500; net Rp288.432.000; 48 koreksi (16 batal, 32 retur); 32 discrepancy; 183 delivery; 12 header + 120 event QRIS reconciliation; 80 bukti QRIS; 14 foto produk; 3 backup valid.
- Verifier demo: **48/48 PASS**; termasuk rekonsiliasi total bulanan vs total keseluruhan, monthly F6 API match, KRM allocation, duty inventory count lengkap (open+close 5 holder per shift), state machine discrepancy, QRIS header/event, dan backup.

## 5.4 Tindak lanjut P0 — Audit inventory count penutupan shift

Audit menemukan bug aplikasi: `POST /api/preview-close` belum mengembalikan daftar seluruh stock holder independent, dan `POST /api/close` hanya mencatat `duty_inventory_count` stage `close` untuk `catalog_id=5`. PRD (AC-EXT-09) dan API_CONTRACT §13.6 mewajibkan pemeriksaan pembukaan **dan penutupan** untuk setiap stock holder independent.

Perbaikan terbatas:
- `_handle_preview_close` mengembalikan `inventory[]` untuk seluruh holder independent (system/projected/book/pending/safe/unit).
- `_handle_close` menerima `inventory_counts` dan `preview_inventory`, memvalidasi kelengkapan seluruh holder, mencatat stage `close` untuk setiap holder, serta memperbarui/membuat discrepancy per holder sesuai model D3.
- `CloseShiftPage` menampilkan input stok fisik per holder (testid `close-physical` untuk ID 5, `close-physical-<id>` untuk holder lain) dan mengirim payload lengkap.
- Seed demo menghasilkan 7.300 baris `duty_inventory_count` (3.650 open + 3.650 close).
- Regression `backend/test_close_inventory.py` memverifikasi preview 2 holder dan close mencatat 2 baris close + discrepancy holder 400.

Verifier demo kini memeriksa 48/48 PASS, termasuk setiap shift memiliki 5 hitungan open dan 5 hitungan close.

## 6. FIX-05 — Final regression

| Suite / Pemeriksaan | Hasil |
|---|---|
| Backend unittest | **247 tests OK** (236 baseline + 4 F7 + 4 pre-UAT + 2 report charts + 1 close inventory) |
| F1 integration | **59/59 PASS** |
| Vitest | **153/153 PASS** (150 baseline + 3 report charts) |
| Playwright | **140/140 PASS** (139 baseline + 1 report charts E2E) |
| Report visualization browser smoke | **10/10 PASS** (laporan harian/bulanan, responsive, PDF, empty state) |
| Typecheck, lint, build, OpenAPI, `git diff --check` | **PASS** |
| Demo verifier | **48/48 PASS** |
| Demo API verification | **20/20 PASS** |
| UAT smoke `--verify-existing` | **11/11 PASS** (login, foto, seeded sale, PDF, persistensi setelah restart) |
| Restart demo / UAT | **PASS** (data, foto, PDF, bukti, backup tetap tersedia) |
| Commit/push/merge/deploy | **Belum dilakukan** (menunggu persetujuan) |
| OpenAPI YAML | **PASS** |
| `git diff --check` | **PASS** |
| Demo verifier | **48/48 PASS** |
| Demo API verification (setelah restart) | **20/20 PASS** (termasuk chart consistency & PDF charts) |
| Demo browser smoke | **15/15 PASS** |
| Restart demo | **PASS** (data, foto, PDF, bukti QRIS, backup tetap tersedia) |

## 7. Evidence dan arsip

- Evidence: `.local/demo/evidence/` (screenshot 00–14, `browser_smoke.json`, `api_verification.json`, `api_verification_after_restart.json`, `integrity_report.json`, PDF laporan).
- Evidence visualisasi laporan/PDF: `.local/evidence/report-visualization/` (13 PNG, 2 PDF, 2 JSON).
- Database demo final: `.local/demo/cihuy-demo-2026.sqlite` (kanonik, 4.183 sale, 730 shift tertutup, 14 foto produk).
- Arsip: `.local/demo/cihuy-demo-2026-archive.zip` dan `archive-manifest.json` (246 entri; diperbarui setelah laporan visualisasi dan bukti final).
- Backup pra-remediasi: `.local/demo/pre-remediation-backup/cihuy-demo-2026.before-remediation.sqlite`.
- Database UAT `.local/uat/uat-final.sqlite` tidak di-reset; 48 PNG evidence di `docs/evidence/` dipertahankan dan tidak dihapus/di-restore (status modified dari pekerjaan sebelumnya dibiarkan apa adanya).

## 8. Risiko residual dan batasan

- Seluruh data demo sintetis; tanggal setelah 18 Desember 2026 adalah simulasi.
- Bukti QRIS hanya sampel 80 transaksi.
- Rekonsiliasi QRIS memiliki 12 header bulanan + 120 event audit.
- UAT pengguna nyata tetap PENDING; laporan ini tidak mengklaim persetujuan bisnis, akademik, atau mitra.
- Tidak ada commit, push, merge, deployment, atau repository cleanup dalam tugas ini.

## 9. Rekomendasi

Seluruh gate teknis dan remediasi lulus. Rekomendasi: **lanjut ke final review dan UAT pengguna** setelah persetujuan; lakukan commit/push hanya dengan persetujuan eksplisit berikutnya.
