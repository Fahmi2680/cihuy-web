# Laporan Final Live Browser Remediation & Acceptance

**Tanggal**: 19 Desember 2026  
**Repository**: `C:/capstone/cihuy-web`  
**Branch**: `feature/f7`  
**Baseline HEAD**: `5a6f966`  
**Schema**: v7  
**Status**: Perbaikan DEFECT-01/DEFECT-02 selesai; live acceptance 21 skenario PASS; menunggu persetujuan commit/push. **UAT pengguna nyata tetap PENDING.**

---

## 1. Root cause dan perubahan setiap defect

### DEFECT-01 — Owner correction/refund menolak catalog ID 0 (High, fixed)

**Akar masalah berlapis yang ditemukan saat audit:**

1. `frontend/src/features/owner/OwnerCorrectionsPage.tsx` mengubah input dengan `Number(row.catalog_id)` lalu menolak `catalog_id <= 0`. Akibatnya ID 0 (produk legacy `Dimsum Mentai`) ditolak, sementara input kosong secara tidak sengaja menjadi `0` bila validasi hanya diubah menjadi `< 0`.
2. `backend/f8.py::_clean_id` juga menolak `catalog_id <= 0` untuk upload/hapus foto produk, padahal produk ID 0 valid dan dapat dipakai owner.
3. Untuk VIS-042 (produk shared_pool ID 0, sale item historis 2 × Rp20.000, kombinasi Tunai Rp15.000 + QRIS Rp25.000), backend F5 sebelumnya:
   - menolak refund tunai shared_pool secara mutlak;
   - mewajibkan nominal refund tunai sama persis dengan nilai historis item, sehingga refund parsial Rp5.000 tidak dapat dicatat;
   - hanya mengenali alasan mutasi historis `Penjualan paket`, sedangkan fixture VIS-042 memakai alasan legacy `Penjualan`.

**Perubahan:**

- **Frontend** `OwnerCorrectionsPage.tsx`:
  - Menambahkan `parseCatalogId`: hanya string digit non-negatif yang aman (`^\d+$`, `Number.isSafeInteger`) yang diterima; ID 0 diterima; kosong/whitespace, negatif, pecahan, nonnumerik, dan nilai tidak aman ditolak tanpa koersi `Number('') === 0`.
  - Pesan error menjadi `ID produk harus bilangan bulat tidak negatif.`
- **Backend** `backend/f8.py`: `_clean_id` sekarang menolak `< 0` (bukan `<= 0`); ID 0 diterima untuk foto produk; ID negatif tetap 400.
- **Backend** `backend/f5.py`:
  - Refund tunai eksplisit boleh parsial selama `1 <= nominal <= nilai historis item` dan tetap dibatasi `nominal <= sisa kas aktual` (`REFUND_EXCEEDS_PAID`); nominal di atas nilai historis ditolak `REFUND_AMOUNT_MISMATCH`.
  - Shared_pool dengan bukti mutasi historis dapat melakukan retur tunai: baris paket ID 0 dicatat sebagai `Tunai` dengan nominal refund, komponen historis dikembalikan sebagai `Penyesuaian stok` (`stock_movement` masuk), dan header koreksi menjadi `Campuran`.
  - Query komposisi historis menerima alasan legacy `Penjualan` selain `Penjualan paket`.
  - Batas qty retur, batas kas, RBAC, atomicity, audit trail, idempotency/replay, dan aturan `PACKAGE_COMPOSITION_REVIEW` untuk paket tanpa bukti historis tetap dipertahankan.
- **Regression test backend** `backend/test_f5_discrepancy.py`:
  - `test_catalog_zero_partial_return_cash_refund_replay_and_history` — retur parsial ID 0, refund Rp5.000, restorasi 8 unit komponen, replay identik tidak menggandakan correction/refund/stock movement, payload berbeda dengan operation_id sama ditolak 409.
  - `test_catalog_zero_partial_stock_adjustment_keeps_inactive_history_correctable` — retur parsial ID 0 dengan Penyesuaian stok dan produk historis nonaktif tetap dapat dikoreksi.
  - `test_catalog_zero_invalid_ids_and_limits_are_rejected` — ID negatif/string/pecahan/boolean/null, qty melebihi batas, refund melebihi kas, dan refund melebihi nilai historis ditolak tanpa mutasi.
- **Regression test backend** `backend/test_f8_api.py`:
  - `test_product_photo_catalog_zero_and_negative_id` — upload/baca/hapus foto catalog 0 berhasil; ID negatif 400.

### DEFECT-02 — Notifikasi sukses foto produk hilang setelah reload (Medium, fixed)

**Akar masalah:** `CatalogPhotoManager` menyimpan `notice` lokal, lalu memanggil `onUpdated()`; `CatalogPage.load()` melakukan `setLoading(true)` dan karena `if (loading) return <LoadingSkeleton />`, seluruh halaman/dialog di-unmount. Setelah reload selesai, `CatalogPhotoManager` mount ulang dengan state notice kosong.

**Perubahan:**

- `frontend/src/features/f8/CatalogPhotoManager.tsx`:
  - Menerima `notice` dan `onNotice` dari parent; notice sukses dirender di dalam dialog antara error dan tombol aksi.
  - `onNotice(null)` dipanggil di awal setiap upload/delete dan saat alert ditutup; pesan sukses hanya dipanggil setelah respons API sukses. Error API tetap memakai Alert error lokal dan tidak pernah menjadi success notice.
- `frontend/src/features/owner/CatalogPage.tsx`:
  - State `photoNotice` disimpan di parent, direset saat dialog dibuka/ditutup.
  - Loading skeleton hanya dipakai saat `products.length === 0`; refresh katalog setelah mutasi foto tidak lagi membongkar dialog/thumbnail.
  - `CatalogPhotoManager` menerima `notice={photoNotice}` dan `onNotice={setPhotoNotice}`.
- **Regression E2E** `frontend/src/tests/e2e/final-remediation-regression.spec.ts`:
  - Upload, replace, dan delete foto catalog ID 0 masing-masing menampilkan tepat satu alert sukses; thumbnail/placeholder langsung berubah; alert dapat ditutup; dialog mobile 390 tanpa overflow.

---

## 2. Hasil retest DEFECT-01 dan DEFECT-02

| Defect | Retest | Hasil |
|---|---|---|
| DEFECT-01 | Backend F5 catalog 0: retur parsial, refund tunai 5000, stock movement komponen, replay, konflik, invalid ID, limit | **PASS** |
| DEFECT-01 | Backend F8 foto catalog 0/negatif | **PASS** |
| DEFECT-01 | UI owner koreksi VIS-042: refund 5000 tersimpan, baris koreksi `Campuran · 5000`, DB `refund_amount=5000`, `correction_item` Tunai 5000 | **PASS** |
| DEFECT-01 | UI validation: kosong/whitespace, negatif, desimal, nonnumerik tidak mengirim POST koreksi | **PASS** |
| DEFECT-02 | UI upload → alert `Foto produk berhasil disimpan.` + `Foto produk tersimpan.` + img; replace → alert + src berubah; delete → alert `Foto produk dihapus.` + placeholder; tepat satu alert; mobile 390 | **PASS** |
| Retest live headed | Semua skenario 1–21 pada fixture terisolasi | **PASS** — 3 test, 1.8 menit |

---

## 3. Hasil aktual setiap skenario 1–21 (live headed Chromium)

Konfigurasi: headed Chromium, `headless=false`, `workers=1`, `fullyParallel=false`, `slowMo=600`, jendela maximized (`viewport: null`, `--start-maximized`), fixture SQLite terisolasi per test. Config sementara: `frontend/playwright.live.config.ts`; spec: `frontend/src/tests/e2e-live/live-acceptance.spec.ts`.

| # | Skenario | Hasil | Evidence |
|---|---|---|---|
| 1 | Login Owner dan dashboard | **PASS** | `01-owner-dashboard.png` |
| 2 | Katalog, upload, replace, delete foto, notifikasi | **PASS** | `02`–`04`; alert sukses terlihat |
| 3 | Login Kasir | **PASS** | urutan live; role logout/login |
| 4 | Buka shift dan pemeriksaan stok fisik | **PASS** | `05-open-shift.png` |
| 5 | Penerimaan kiriman multi-item | **PASS** | `06-delivery-multi-item.png` |
| 6 | Riwayat kiriman dan modal detail | **PASS** | `07-delivery-detail-modal.png` |
| 7 | Tutup modal, posisi tabel tetap | **PASS** | `08-delivery-modal-closed-table-preserved.png` |
| 8 | Transaksi tunai dengan kembalian | **PASS** | `09-pos-cash-change.png` |
| 9 | Transaksi QRIS dan bukti pembayaran | **PASS** | `10-pos-qris.png`, `11-qris-proof-upload.png` |
| 10 | Transaksi kombinasi | **PASS** | `12-pos-combination.png` |
| 11 | Riwayat transaksi | **PASS** | `13-history-verification.png` |
| 12 | Tutup shift tanpa selisih | **PASS** | `14-close-without-difference-no-reason.png`, `15-...success.png`; field alasan tidak dirender |
| 13 | Tutup shift dengan selisih + alasan + opsi unknown | **PASS** | `16`, `17`, `18`; whitespace ditolak; discrepancy pending; stok tidak otomatis diubah |
| 14 | Owner approve discrepancy | **PASS** | `19-owner-approved-discrepancy.png` |
| 15 | Koreksi dan refund produk ID 0 | **PASS** | `20-owner-correction-refund-long-reason.png`; VIS-042 refund 5000 |
| 16 | Laporan harian dan bulanan dengan grafik | **PASS** | `21-report-daily-charts.png`, `22-report-daily-shift-filter.png`, `23-report-monthly-charts.png` |
| 17 | Unduh PDF dengan refund dan alasan panjang | **PASS** | `report-refund-long-reason.pdf`; 2 halaman; angka 40.000/5.000/35.000 |
| 18 | Buka PDF pada viewer | **PASS** | `24-pdf-viewer.png`; PDF juga dibuka via viewer default Windows (Start-Process) |
| 19 | Rekonsiliasi QRIS | **PASS** | `25-qris-reconciliation.png`; selisih Rp0 |
| 20 | Backup, verify, restore terisolasi | **PASS** | `26-backup-verify-restore-isolated.png`; notice verify + restore smoke test |
| 21 | Responsive desktop dan mobile | **PASS** | `27`–`31`; 390px dan 320px tanpa horizontal overflow, drawer mobile |

Test runner live: `3 passed (1.8m)` — LIVE-01 (1–12), LIVE-02 (13–14), LIVE-03 (15–21).

---

## 4. Screenshot dan PDF evidence

Folder retest terisolasi: `docs/evidence/live-acceptance-retest-2026-12-19/` (36 file):

- 31 screenshot PNG (skenario 1–21; termasuk laporan, QRIS, backup/restore, mobile 390/320).
- `report-refund-long-reason.pdf` (PDF asli hasil generate live).
- `pdf-refund-page-1.png`, `pdf-refund-page-2.png` (render PyMuPDF 130 dpi).
- `pdf-check.json` (hasil pemeriksaan otomatis PDF).
- Evidence kegagalan sebelumnya tetap dipertahankan di `docs/evidence/live-acceptance-2026-12-19/` sebagai histori defect.

PDF check aktual (`pdf-check.json`): `page_count=2`, `multipage=true`, `has_gross_40000=true`, `has_refund_5000=true`, `has_net_35000=true`, `has_reason_prefix=true`, `has_reason_suffix=true`, `has_chart_titles_1_to_5=true`, `has_page_numbers=true`, `bounds_ok=true`; kedua halaman A4 595×842 pt tanpa blok keluar batas.

**Catatan visual:** layanan `vision_analyze` tidak tersedia (401 unauthorized) pada sesi ini, sehingga pemeriksaan visual piksel tidak dapat dilakukan oleh agent. PDF sudah dibuka pada viewer default Windows agar dapat diperiksa langsung; tinjauan visual manusia tetap diperlukan. Tidak ada klaim visual review yang belum dilakukan.

---

## 5. Konsistensi bruto, refund, net, dan stock movement

Fixture `VIS-042` (hanya satu transaksi dalam filter tanggal/shift 42):

| Sumber | Bruto | Tunai aktual | QRIS | Refund | Net | Jumlah transaksi |
|---|---:|---:|---:|---:|---:|---:|
| UI laporan harian | Rp40.000 | Rp15.000 | Rp25.000 | Rp5.000 | Rp35.000 | 1 |
| API `/api/report` date | Rp40.000 | Rp15.000 | Rp25.000 | Rp5.000 | Rp35.000 | 1 |
| API `/api/report` date + shift 42 | Rp40.000 | Rp15.000 | Rp25.000 | Rp5.000 | Rp35.000 | 1 |
| PDF halaman 1–2 | Rp40.000 | Rp15.000 | Rp25.000 | Rp5.000 | Rp35.000 | 1 |
| Database (correction/correction_item) | — | — | — | 5000 (`Tunai`) | — | 1 correction |

- Kembalian tidak dihitung sebagai omzet: bruto berasal dari `SUM(sale_item.subtotal)` (VIS-042 = 2 × Rp20.000 = Rp40.000), bukan `cash_amount` tender.
- Tunai aktual = bruto − QRIS = Rp40.000 − Rp25.000 = Rp15.000; QRIS Rp25.000; net = bruto − refund = Rp35.000.
- Chart `gross_vs_net` = `{gross:40000, net:35000}`; `payment_composition` = `{tunai:15000, qr:25000, total:40000}`; timeline harian berjumlah sama dengan ringkasan; seluruh nilai transaksi integer.
- Stock movement koreksi: retur parsial 1 paket ID 0 memulihkan 8 unit historis komponen catalog 5 (mutasi `masuk`, reference correction); replay identical tidak menambah correction, refund, atau stock movement; payload berbeda dengan operation_id sama 409 IDEMPOTENCY_CONFLICT.
- Koreksi memiliki audit trail (`correction`, `correction_item`, `stock_movement_id`, actor/time/reason); laporan mengambil refund dari `correction_item` Tunai sekali saja.

---

## 6. Hasil full regression

| Suite / Pemeriksaan | Perintah | Hasil aktual |
|---|---|---:|
| Backend full | `python3 -m unittest discover -s backend -t . -p 'test_*.py'` | **258 tests OK** — 324.076s |
| F1 integration | `python3 backend/f1_integration_test.py` | **59/59 PASS** (118 baris `[PASS]`, 0 FAIL) |
| Vitest full | `npm test -- --run` | **19 files / 153 tests PASS** |
| Playwright full | `npx playwright test` | **145 passed (145/145)** — 7.2m (run final setelah perbaikan assertion copy dan retest transient lock) |
| Typecheck | `npm run typecheck` | **PASS** |
| Lint | `npm run lint` | **PASS** |
| Production build | `npm run build` | **PASS** (Vite 80 modules; hanya warning ukuran chunk existing) |
| OpenAPI YAML | `yaml.safe_load('docs/OPENAPI.yaml')` | **PASS** — OpenAPI 3.1.0, 86.871 bytes |
| `git diff --check` | `git diff --check` | **PASS** (hanya warning LF/CRLF existing) |
| New E2E regression | `npx playwright test src/tests/e2e/final-remediation-regression.spec.ts` | **3/3 PASS** |
| Live headed acceptance | `npx playwright test --config=playwright.live.config.ts --workers=1` | **3/3 PASS** — 1.8m |
| PDF check | `check_live_pdf.py` pada PDF live | **semua true**, 2 halaman, bounds_ok |

Catatan: baseline backend sebelumnya 254; penambahan 4 regression test backend (3 F5 + 1 F8) menghasilkan 258. Vitest tetap 153 (live spec dikecualikan lewat `vitest.config.ts`). Playwright full akhir: **145 passed** (baseline 140 + 5 test baru/regresi relevan). Run full pertama sempat 142 passed / 3 failed: dua assertion copy lama `/dicatat sebagai pending/` di `f3-evidence-flow.spec.ts` diselaraskan ke copy final `/discrepancy pending/` (cek tetap ketat, tidak dilemahkan), dan satu transient Windows file lock screenshot `catalog-composition-320x640.png` lulus saat retest; ketiga test tersebut lulus sebelum rerun penuh final 145/145. Tidak ada test dihapus, di-skip, atau dilemahkan.

---

## 7. Defect register final

| ID | Severity | Status | Ringkasan | Bukti/resolusi |
|---|---|---|---|---|
| DEFECT-01 | High | **FIXED/VERIFIED** | Koreksi/refund catalog ID 0 ditolak frontend; validasi backend/F5 shared_pool historis juga belum mendukung VIS-042 refund 5000 | `OwnerCorrectionsPage.tsx`, `backend/f5.py`, `backend/f8.py`; tests F5/F8/E2E/live PASS |
| DEFECT-02 | Medium | **FIXED/VERIFIED** | Alert sukses upload/replace/delete foto hilang saat katalog reload | `CatalogPhotoManager.tsx`, `CatalogPage.tsx`; E2E + live PASS |
| — | — | No new Critical/High | Tidak ada blocker baru selama retest atau live acceptance | live 3/3 PASS |

---

## 8. Residual risks

1. **Visual pixel review**: `vision_analyze` 401; PDF viewer sudah dibuka dan pemeriksaan layout otomatis (PyMuPDF text bounds, multipage, angka, alasan panjang, grafik 1–5) PASS, tetapi tinjauan visual manusia tetap disarankan sebelum UAT.
2. **Kebijakan refund shared_pool**: retur tunai shared_pool kini memerlukan bukti mutasi historis; tanpa bukti tetap ditolak. Nominal refund tunai eksplisit boleh parsial sampai nilai historis dan sisa kas aktual; ini diperlukan untuk VIS-042 (`Rp5.000`) dan tetap dibatasi. Perlu persetujuan bisnis bila kebijakan ini akan dianggap final.
3. **Playwright full**: hasil final ada di bagian 6 setelah run selesai; tidak ada test dihapus/dilemahkan/di-skip.
4. **UAT pengguna nyata**: PENDING; live acceptance agent adalah pengujian internal, bukan pengganti UAT Owner/Kasir.
5. **Repository**: working tree masih memuat perubahan pekerjaan sebelumnya dan 48 PNG evidence modified; belum ada commit/push/merge/deploy/cleanup.

---

## 9. Daftar kandidat commit (eksplisit, belum di-commit)

1. `fix(f5): accept catalog id 0 in owner corrections and historical shared-pool partial refunds`
   - `backend/f5.py`
   - `backend/test_f5_discrepancy.py`
   - `frontend/src/features/owner/OwnerCorrectionsPage.tsx`
2. `fix(f8): allow catalog id 0 product photos and preserve success notices`
   - `backend/f8.py`
   - `backend/test_f8_api.py`
   - `frontend/src/features/f8/CatalogPhotoManager.tsx`
   - `frontend/src/features/owner/CatalogPage.tsx`
3. `test(e2e): regress catalog zero correction, photo notices and live acceptance`
   - `frontend/src/tests/e2e/final-remediation-regression.spec.ts`
   - `frontend/src/tests/e2e/f3-evidence-flow.spec.ts`
   - `frontend/src/tests/e2e-live/live-acceptance.spec.ts`
   - `frontend/playwright.live.config.ts`
   - `frontend/vitest.config.ts`
4. `docs: final live browser acceptance report and retest evidence`
   - `docs/FINAL_LIVE_BROWSER_ACCEPTANCE_REPORT.md`
   - `docs/evidence/live-acceptance-retest-2026-12-19/`

**Jangan dimasukkan ke kandidat commit:** `docs/evidence/f9-remediation/backend-full.log`, log testing scratch, database/backup/credential, cache, build artifact, `frontend/test-results/`, 48 PNG evidence lama yang modified, evidence kegagalan lama `docs/evidence/live-acceptance-2026-12-19/` (dipertahankan sebagai histori).

Perubahan remediasi sebelumnya (FIX-01..FIX-05, laporan/PDF, close reason, chart, dll.) tetap uncommitted dan perlu dikelompokkan terpisah saat final review; jangan gunakan `git add -A`.

---

## 10. Rekomendasi final release gate

- DEFECT-01/02: **closed/verified** dengan backend, E2E, live headed, dan PDF checks.
- Semua 21 skenario live: **PASS**.
- Backend 258, F1 59/59, Vitest 153, typecheck/lint/build/OpenAPI/diff check: **PASS**.
- **Syarat sebelum commit/push**: tunggu persetujuan pengguna; selesaikan tinjauan visual PDF/screenshot dan konfirmasi kebijakan refund shared_pool parsial; pastikan hasil full Playwright final PASS dan commit hanya file kandidat eksplisit (tanpa log/evidence lama/DB/build artifact).
- Rekomendasi: **layak lanjut ke final review/UAT setelah persetujuan**; belum ada commit/push/deploy.

---

## 11. Status kesiapan UAT pengguna nyata

**PENDING.** Seluruh data/akun UAT, skenario UAT, dan persetujuan Owner/Kasir nyata belum dijalankan/ditandatangani. Live browser acceptance ini adalah pengujian internal agent, bukan pengganti UAT pengguna nyata.

---

## 12. Estimasi progres proyek

**±96%** — implementasi teknis F0–F8, remediasi FIX-01–FIX-05, laporan/PDF, live acceptance, dan regression internal selesai; residual: tinjauan visual manusia, persetujuan kandidat commit, full Playwright final, dan UAT pengguna nyata.
