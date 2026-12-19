# Laporan Final UI/UX & PDF Remediasi — FIX-05

**Tanggal**: 19 Desember 2026  
**Repository**: `C:/capstone/cihuy-web`  
**Branch**: `feature/f7`  
**HEAD**: `5a6f966`  
**Schema**: v7  
**Status**: FIX-05 selesai dan terverifikasi; menunggu final review. **UAT pengguna nyata tetap PENDING.**  
**Komit/push/merge/deploy**: belum dilakukan.

---

## 1. Ringkasan

FIX-05 menutup celah validasi alasan pada penutupan shift: alasan hanya wajib ketika ada selisih kas atau selisih pada minimal satu stock holder independent; tanpa selisih, alasan tidak wajib dan dapat dikosongkan/whitespace. Frontend menampilkan input alasan secara kondisional, daftar selisih per holder, dan opsi "penyebab belum diketahui; perlu pemeriksaan Owner". Backend memvalidasi ulang kondisi tersebut pada transaksi `BEGIN IMMEDIATE`, menyimpan alasan pada audit yang tersertai, dan tidak melakukan penyesuaian stok otomatis.

Audit PRD/API contract menunjukkan kebijakan ini sudah sesuai dengan `BR-SHIFT-003`, `FR-SHIFT-002`, `AC-EXT-18`, dan API_CONTRACT §13.6/§13.7. Tidak ada perubahan kebijakan bisnis atau contract pada FIX-05. Perubahan dibatasi pada validasi, UX, dan test target.

Selain FIX-05, laporan ini juga mencatat audit perbaikan laporan/PDF dari pekerjaan FINAL UI/PDF yang sudah ada: filter shift pada laporan/PDF, grafik jumlah transaksi dengan sumbu integer, tabel refund dengan alasan panjang, dan modal detail kiriman. Bukti dan test aktual dilampirkan pada bagian 5–7.

---

## 2. Audit PRD dan API contract

| Rujukan | Isi yang diuji |
|---|---|
| `docs/PRD.md` BR-SHIFT-003 | Selisih stok/kas saat tutup shift dicatat dengan alasan, aktor, waktu; tidak dihapus otomatis. |
| `docs/PRD.md` FR-SHIFT-002 | Kasir menutup shift dengan selisih disertai alasan wajib; tanpa selisih tidak menjadi syarat. |
| `docs/PRD.md` AC-EXT-18 | Data discrepancy minimal: stok aplikasi, fisik, selisih, operator, shift, waktu, alasan bila ada, status verifikasi. |
| `docs/API_CONTRACT.md` §13.6 | `duty_inventory_count` dan `stock_discrepancy` per holder; alasan tersimpan dan traceable. |
| `docs/API_CONTRACT.md` §13.7 | `reason` wajib bila ada selisih kas atau minimal satu selisih stok; bila hanya kas, `duty.cash_diff_reason` dipakai tanpa membuat discrepancy palsu. |
| `docs/F5_EXECUTION_PLAN.md` | State machine discrepancy: pending, recount, approval/rejection, reconciliation tanpa adjustment. |

Kesimpulan audit: implementasi aktual memenuhi kontrak; tidak ada perbedaan requirement yang perlu persetujuan tambahan. Perbaikan FIX-05 adalah penguatan uji dan penyelesaian UI/UX, bukan perubahan aturan bisnis.

---

## 3. FIX-05 — Validasi alasan selisih tutup shift

### 3.1 Ruang yang ditutup / akar masalah

1. **Validasi backend bergantung pada gabungan selisih, tetapi traceability per holder belum diamankan oleh test.** Backend sudah memvalidasi `any_phys_diff or cash_diff != 0`; namun sebelumnya tidak ada kasus eksplisit selisih kas saja (stok sesuai) yang memastikan `reason` wajib, `duty.cash_diff_reason` tersimpan, dan tidak ada discrepancy palsu.
2. **UX kondisional perlu bukti browser.** Input alasan dan tombol "penyebab belum diketahui" hanya muncul bila ada selisih; tanpa selisih, tombol tutup harus aktif tanpa alasan.
3. **Alasan perlu terhubung ke discrepancy/count per holder.** Backend menulis `duty_inventory_count.reason` dan `stock_discrepancy.reason`; test harus membuktikan alasan tidak hilang dan stok tidak berubah.
4. **PDF/laporan perlu memastikan alasan panjang tidak terpotong** dan filter shift tidak menyebarkan data shift lain. Ini bagian dari remediation PDF/REPORT, bukan perubahan aturan penutupan.

### 3.2 Perubahan kode

#### Frontend — `frontend/src/features/cashier/CloseShiftPage.tsx`

- `reasonRequired = anyInventoryDiff || (cashDiff !== null && cashDiff !== 0)` pada baris 210.
- Validasi submit: bila `reasonRequired` dan `reason.trim()` kosong, tampilkan error "Alasan wajib diisi bila ada selisih stok atau kas." pada baris 230.
- Blok input alasan dan tombol unknown hanya render saat `reasonRequired` (baris 466–490). Tombol `close-reason-unknown` mengisi `Penyebab belum diketahui; perlu pemeriksaan Owner`.
- Daftar `close-inventory-diffs` menampilkan nama, ID catalog, sistem, fisik, selisih, satuan, dan status (sesuai/lebih/kurang) untuk setiap holder independent (baris 448–463).
- Pesan konfirmasi memasukkan alasan dan menjelaskan discrepancy pending / audit kas, tanpa klaim penyesuaian otomatis (baris 327).
- Hasil akhir menampilkan selisih per holder dari respons `inventory_diffs` dan menyatakan stok sistem tidak diubah.

#### Backend — `backend/server.py`, `_handle_close`

- Validasi alasan: `elif (any_phys_diff or cash_diff != 0) and not reason: 400 "Alasan wajib diisi bila ada selisih stok atau kas"` (baris 1810). `reason` sudah di-`strip()` dan ditolak bila kosong/whitespace.
- `duty.cash_diff_reason` diisi bila ada selisih kas, tanpa membuat discrepancy stok palsu (baris 1841).
- Untuk setiap holder independent, backend menulis `duty_inventory_count` stage `close` dengan `system_quantity` (projected), `physical_quantity`, `difference`, dan `reason` hanya bila selisih (baris 1874–1878).
- Bila ada discrepancy aktif dan fisik sesuai buku, status diubah menjadi `reconciled_without_adjustment` dengan `resolution_reason` yang menyebut alasan; tidak ada `stock_movement` penyesuaian (baris 1881–1890).
- Bila selisih tetap, backend memperbarui discrepancy aktif atau membuat `stock_discrepancy` pending per holder dengan `reason`, `anchor_physical`, `anchor_book_stock`, dan `inventory_count_id` (baris 1891–1909).
- Tidak ada penambahan `stock_movement`/penyesuaian stok pada path close; hanya audit count/discrepancy.

#### Test backend — `backend/test_close_reason.py` (baru, 5 test)

- `test_no_difference_allows_empty_reason`: tanpa selisih stok/kas, reason `"   "` diterima; `duty_inventory_count` kedua holder difference 0 dan reason null; `cash_diff_reason` null; tidak ada `stock_discrepancy`.
- `test_positive_stock_difference_requires_reason_and_records_pending_discrepancy`: reason whitespace ditolak 400; reason valid menghasilkan discrepancy pending holder 5, count reason terisi, stok sistem tidak berubah.
- `test_negative_stock_difference_and_cash_difference_store_reason`: selisih negatif stok dan kas disimpan pada discrepancy dan `duty.cash_diff_reason`; stok tidak otomatis diubah.
- `test_cash_only_difference_requires_reason_and_creates_no_stock_discrepancy` (baru): stok sesuai, kas selisih Rp5.000; reason whitespace ditolak; reason valid menghasilkan `cash_diff_reason` dan **nol** discrepancy stok; count holder tetap reason null.
- `test_multiple_holders_each_have_traceable_reason`: holder 5 -3 dan holder 400 +5; kedua discrepancy dan count punya alasan yang sama; saldo stok tidak berubah.

#### Test E2E — `frontend/src/tests/e2e/f3-flow.spec.ts`

- Kasir menutup shift tanpa selisih (`physical 136`, deposit `165000`): `close-reason` harus `toHaveCount(0)`, tombol tutup aktif, dan hasil menunjukkan `selisih kas Rp0` / `Selisih stok 0`.
- Kasir dengan selisih stok `-3`: tombol `close-reason-unknown` menghasilkan nilai `"Penyebab belum diketahui; perlu pemeriksaan Owner"`.
- Regresi tes discresi existing diubah assertion text mengikuti teks final ("Selisih stok: ... #5 ... -3", "discrepancy pending") tanpa mengurangi cakupan.

### 3.3 Matriks kondisi dan traceability

| Kondisi | Alasan wajib? | Penyimpanan | Discrepancy | Test |
|---|---|---|---|---|
| Tanpa selisih stok/kas | Tidak | Tidak ada | 0 | `test_no_difference_allows_empty_reason` |
| Stok positif saja | Ya | `duty_inventory_count.reason` + `stock_discrepancy.reason` | 1 pending holder | `test_positive_stock_difference...` |
| Stok negatif + kas selisih | Ya | Dua tempat di atas + `duty.cash_diff_reason` | 1 pending holder | `test_negative_stock_difference_and_cash...` |
| Kas saja (stok sesuai) | Ya | `duty.cash_diff_reason` | 0 | `test_cash_only_difference...` |
| Beberapa holder, sebagian selisih | Ya | Count/discrepancy per holder yang selisih | N pending sesuai selisih | `test_multiple_holders...` |

### 3.4 Mekanisme yang dipertahankan

- Approval, rejection, recount, audit trail, dan `safe_available` pada F5 tidak diubah.
- Penutupan dengan selisih tetap menciptakan/memperbarui discrepancy sesuai state machine F5, bukan langsung mengubah stok.
- `preview_expected`/`preview_stock`/`preview_inventory` tetap divalidasi ulang; mismatch tetap 409.
- Kasir hanya bisa menutup shift miliknya; owner/RBAC tidak berubah.

---

## 4. Audit perbaikan laporan/PDF (FIX-02, FIX-03, FIX-04)

### 4.1 Filter shift laporan dan PDF

- `backend/f6.py`: `financial_report` kini menahan `shift_filter` sejak awal dan memakai filter tersebut pada query refund, penyesuaian stok, dan data ringkas; respons `shift_id` konsisten.
- `backend/test_f6_api.py::test_report_shift_filter_applies_to_sales_charts_and_refunds` memverifikasi shift hanya memuat sale/refund shift tersebut, chart `gross_vs_net`, `payment_composition`, timeline per jam, dan granularitas harian saat filter period.
- PDF memakai data laporan yang sama, termasuk judul "Laporan Keuangan ... — Shift #..." dan subtitle agregasi.

### 4.2 Grafik jumlah transaksi dan nominal

- `frontend/src/features/f6/ReportCharts.tsx`: sumbu Y `TransactionsChart` kini interval integer (`tickStep`/`axisMax`), bukan fraksi; `TrendChart` menampilkan catatan "Refund 0 ... garis bruto dan net berimpit" bila tidak ada refund, tanpa membuat refund sintetis.
- Formula bruto/tunai/QRIS/refund/net tetap sesuai kontrak: `net = gross − refund`; net bukan laba bersih.
- `backend/test_report_charts.py` dan `frontend/src/tests/unit/report-charts.test.tsx` tetap lulus.

### 4.3 Tabel refund PDF dan alasan panjang

- `backend/f8.py`: `_pdf_table` mendukung `right_cols` eksplisit; tabel refund hanya rata kanan pada Qty/Nominal, bukan kolom Alasan.
- `backend/f8.py`: grafik jumlah transaksi memakai tick integer; grafik tren memunculkan subtitle "Bruto = Net (refund 0)" bila relevan; judul PDF kini menyebut tanggal/shift dan jenis laporan.
- `backend/test_f8_api.py::test_pdf_refund_reason_and_shift_filter` membuat PDF harian + shift dengan refund dan alasan 500 karakter; memverifikasi:
  - alasan lengkap tetap ada (prefix/suffix tanpa whitespace),
  - halaman multipage dan semua blok text berada di dalam batas halaman,
  - judul shift dan agregasi per jam ada,
  - artefak PDF dan render halaman disimpan ke `docs/evidence/f9-remediation/pdf/`.
- `test_pdf_matches_json_empty_multipage_and_visual_bounds` tetap memverifikasi PDF 80 transaksi, grafik 1–5, escaping XML, dan batas halaman.

### 4.4 Modal detail kiriman (FIX-01)

- `frontend/src/features/history/DeliveryHistoryPage.tsx` memakai komponen `Modal` existing dengan judul "Detail Kiriman", tombol X/Tutup, Escape, backdrop, scroll internal, loading/error, dan state seleksi. Mekanisme tampilan di bawah tabel dihapus.
- `frontend/src/tests/e2e/f3-history-inventory.spec.ts` menguji detail multi-item, penutupan via Escape/X/Tutup, state error + "Coba lagi", mobile 390 tanpa horizontal overflow, dan scoping kasir.
- Bukti: `docs/evidence/f9-remediation/modal/modal-detail-kiriman-desktop.png` dan `modal-detail-kiriman-mobile-390.png` dihasilkan oleh test tersebut.

---

## 5. Hasil pengujian aktual

### 5.1 Backend FIX-05

Perintah:

```text
python3 -m unittest backend.test_close_reason -v
```

Hasil:

```text
test_cash_only_difference_requires_reason_and_creates_no_stock_discrepancy ... ok
test_multiple_holders_each_have_traceable_reason ... ok
test_negative_stock_difference_and_cash_difference_store_reason ... ok
test_no_difference_allows_empty_reason ... ok
test_positive_stock_difference_requires_reason_and_records_pending_discrepancy ... ok

----------------------------------------------------------------------
Ran 5 tests in 6.832s

OK
```

### 5.2 Backend laporan/PDF

Perintah:

```text
python3 -m unittest backend.test_f6_api.F6ApiTests.test_report_shift_filter_applies_to_sales_charts_and_refunds backend.test_f8_api.F8PdfTests.test_pdf_refund_reason_and_shift_filter -v
```

Hasil: kedua test `ok`. Test PDF menghasilkan `docs/evidence/f9-remediation/pdf/pdf-refund-shift.pdf` dan dua halaman render; assertion mencakup text, multipage, dan batas halaman.

### 5.3 Backend full regression

Perintah:

```text
python3 -m unittest discover -s backend -t . -p 'test_*.py'
```

Hasil (jalankan setelah perubahan final): **254 tests OK in 306.955s**; log lengkap tersimpan di `docs/evidence/f9-remediation/backend-full.log`. Tidak ada test yang di-skip/dilemahkan.

### 5.4 Frontend unit / typecheck / lint

Perintah:

```text
npm run typecheck
npm run lint
npm test -- --run
```

Hasil:

- `tsc -b --noEmit`: PASS.
- `eslint src --ext .ts,.tsx --max-warnings 0`: PASS.
- Vitest: **19 files / 153 tests passed**.

### 5.5 Playwright

Perintah dan hasil:

```text
npx playwright test src/tests/e2e/f3-flow.spec.ts --reporter=line
→ 7 passed
```

```text
npx playwright test src/tests/e2e/f3-history-inventory.spec.ts --reporter=line
→ 1 passed
```

```text
npx playwright test src/tests/e2e/f6-report-charts.spec.ts --reporter=line
→ 1 passed
```

Cakupan: buka shift, kiriman, tutup dengan/without selisih, opsi alasan unknown, modal detail multi-item, modal mobile, filter/scoping, grafik laporan dan PDF.

---

## 6. Bukti dan artefak

| Artefak | Lokasi | Keterangan |
|---|---|---|
| Modal desktop | `docs/evidence/f9-remediation/modal/modal-detail-kiriman-desktop.png` | Detail kiriman multi-item owner. |
| Modal mobile | `docs/evidence/f9-remediation/modal/modal-detail-kiriman-mobile-390.png` | Modal 390px tanpa overflow (test assertion). |
| PDF refund/shift | `docs/evidence/f9-remediation/pdf/pdf-refund-shift.pdf` | PDF harian + shift dengan refund dan alasan panjang. |
| Render PDF halaman 1–2 | `docs/evidence/f9-remediation/pdf/pdf-refund-shift-page-1.png`, `...-page-2.png` | Hasil PyMuPDF 110 dpi. |
| Test backend | `backend/test_close_reason.py` | 5 test FIX-05. |
| Test laporan/PDF | `backend/test_f6_api.py`, `backend/test_f8_api.py` | Shift filter dan PDF refund/shift. |
| Test E2E | `frontend/src/tests/e2e/f3-flow.spec.ts`, `f3-history-inventory.spec.ts` | Kondisional reason, unknown option, modal. |

Catatan visual: layar/PDF dirender dan assert batas halaman/DOM overflow, tetapi layar analisis gambar (`vision_analyze`) tidak dapat dijalankan karena layanan mengembalikan 401 unauthorized pada sesi ini. Karena itu, tinjauan visual manusia untuk gambar PNG/PDF masih menjadi langkah final; bukan keberadaan artefak yang hilang. PDF test tetap membuktikan text, multipage, dan batas blok.

---

## 7. Kandidat commit (belum di-commit)

Belaian saat ini masih berisi perubahan beberapa pekerjaan sebelumnya. Kandidat grouping yang disarankan:

1. `fix(f5): conditional close-shift reason per holder and cash` — `backend/server.py`, `backend/test_close_reason.py`.
2. `test(e2e): close reason conditional and unknown option` — `frontend/src/tests/e2e/f3-flow.spec.ts`.
3. `fix(f6/f8): shift report filter, PDF refund/shift and chart ticks` — `backend/f6.py`, `backend/f8.py`, `backend/test_f6_api.py`, `backend/test_f8_api.py`, `frontend/src/features/f6/ReportCharts.tsx`, test charts.
4. `test(e2e): delivery detail modal evidence` — `frontend/src/tests/e2e/f3-history-inventory.spec.ts`.
5. `docs: final UI/PDF remediation report and evidence` — `docs/FINAL_UI_PDF_REMEDIATION_REPORT.md`, `docs/evidence/f9-remediation/`.

Tidak ada `git add`, `git commit`, `git push`, `merge`, `amend`, atau `rebase`. Pengguna harus meminta final review sebelum kommit.

---

## 8. Risiko residual dan batas verifikasi

1. **Visual review manusia**: artefak PNG/PDF tersedia, tetapi layanan vision tidak tersedia (401); tinjauan visual tetap perlu dilakukan manusia sebelum UAT.
2. **Full Playwright 140**: target regression akhir belum diulang seluruhnya pada commit final; test yang relevan (f3-flow, f3-history, f6-report-charts) lulus. Full final regression tetap pada release gate.
3. **PDF long reason**: test memverifikasi text dan batas halaman, bukan perfeksi tipografi manusia; jarak baris/kerapatan perlu diperiksa visual bila alasan sangat panjang.
4. **Cash-only reason**: desain mengguna `duty.cash_diff_reason`, bukan baris discrepancy stok, sesuai API contract; ini bukan bug, tetapi operator perlu tahu kas-only tidak menghasilkan discrepancy stok.
5. **UAT**: pengguna nyata, data produk/laboratorium, dan alur owner/kasir end-to-end tetap PENDING.

---

## 9. UAT readiness dan next step

- FIX-05: **CLOSED/VERIFIED** pada test backend dan E2E.
- FIX-01 modal: **VERIFIED** oleh E2E dan artefak screenshot.
- FIX-02/03/04 laporan/PDF: **VERIFIED** oleh test backend/unit/E2E dan artefak PDF.
- Final regression penuh (backend, F1 integration, Vitest, Playwright 140, demo verifier) dan visual review artefak: menunggu final review/UAT.
- Belum ada kommit/push/deploy. Database operasional, UAT, dan demo tidak direset/overwrite.

**Next step**: tinjau diff dan bukti, lalu izinkan kandidat commit/final regression. Setelah itu jalankan UAT pengguna nyata dengan fixture terisolasi.
