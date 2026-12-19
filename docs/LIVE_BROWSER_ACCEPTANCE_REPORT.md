# Laporan Live Browser Acceptance — Final Pre-UAT Review

**Tanggal**: 19 Desember 2026  
**Repository**: `C:/capstone/cihuy-web`  
**Branch**: `feature/f7`  
**HEAD**: `5a6f966`  
**Schema**: v7  
**Status**: **DIHENTIKAN pada blocker High** sesuai instruksi. Skenario 16–21 belum dijalankan. UAT pengguna nyata tetap **PENDING**.

---

## 1. Konfigurasi live browser

- Playwright **headed mode**, Chromium.
- `workers=1`, `fullyParallel=false`.
- `slowMo=600` ms.
- Jendela dimaksimalkan (`viewport: null`, `--start-maximized`, `--window-size=1440,900`).
- Config sementara: `frontend/playwright.live.config.ts` (tidak mengubah konfigurasi produksi).
- Spec live: `frontend/src/tests/e2e/live-acceptance.spec.ts`.
- Setiap skenario memakai fixture backend SQLite terisolasi dari `frontend/src/tests/e2e/support.ts` (`e2e-tools/backend.py`, temporary directory `pw-*`).
- Database operasional, UAT, dan demo tidak disentuh.

Perintah:

```text
npx playwright test src/tests/e2e/live-acceptance.spec.ts \
  --config=playwright.live.config.ts --workers=1 --reporter=line
```

---

## 2. Hasil per skenario

| # | Skenario | Hasil | Bukti / catatan |
|---|---|---|---|
| 1 | Login Owner dan buka dashboard | **PASS** | `01-owner-dashboard.png` |
| 2 | Manajemen katalog, upload/ganti/hapus foto produk | **PASS fungsional** | Upload, replace, delete berhasil; `02`–`04`. Ada defect UX sedang: alert sukses tidak tampil (lihat DEFECT-02). |
| 3 | Login Kasir | **PASS** | Login/logout role berhasil; lanjut ke buka shift. |
| 4 | Pembukaan shift dan pemeriksaan stok fisik | **PASS** | `05-open-shift.png`; semua holder independent diisi. |
| 5 | Penerimaan kiriman multi-item | **PASS** | `06-delivery-multi-item.png` |
| 6 | Riwayat kiriman, klik Detail, modal popup | **PASS** | `07-delivery-detail-modal.png`; judul, KRM, produk multi-item tampil. |
| 7 | Tutup modal, posisi tabel tetap | **PASS** | `08-delivery-modal-closed-table-preserved.png`; Escape menutup modal; baris dan posisi scroll tetap. |
| 8 | Transaksi tunai dengan kembalian | **PASS** | `09-pos-cash-change.png`; struk digital, kembalian Rp75.000. |
| 9 | Transaksi QRIS dan upload bukti | **PASS** | `10-pos-qris.png`, `11-qris-proof-upload.png`. |
| 10 | Transaksi kombinasi | **PASS** | `12-pos-combination.png`. |
| 11 | Verifikasi riwayat transaksi | **PASS** | `13-history-verification.png`; ketiga transaksi dan metode muncul. |
| 12 | Tutup shift tanpa selisih; alasan tidak wajib | **PASS** | `14-close-without-difference-no-reason.png`, `15-close-without-difference-success.png`; field alasan tidak dirender, kas Rp0, stok 0. |
| 13 | Tutup shift dengan selisih; alasan wajib dan opsi unknown | **PASS** | `16-close-difference-empty-reason-rejected.png`, `17-close-difference-unknown-reason.png`, `18-close-difference-success.png`; whitespace ditolak, opsi unknown terisi, discrepancy pending tanpa perubahan stok otomatis. |
| 14 | Owner memeriksa dan menyetujui discrepancy | **PASS** | `19-owner-approved-discrepancy.png`; aksi Setujui & sesuaikan stok berhasil, status berubah menjadi Disetujui, saldo 133 sesuai approval. |
| 15 | Koreksi transaksi dan refund | **FAIL — BLOCKER High** | `20-owner-correction-refund-result.png`; UI menolak `catalog_id=0` dengan pesan “ID produk harus bilangan bulat positif.” |
| 16 | Laporan harian dan bulanan dengan grafik | **NOT RUN** | Dihentikan setelah blocker #15. |
| 17 | Unduh PDF dengan refund dan alasan panjang | **NOT RUN** | Dihentikan setelah blocker #15. |
| 18 | Buka PDF pada viewer | **NOT RUN** | Dihentikan setelah blocker #15. |
| 19 | Rekonsiliasi QRIS | **NOT RUN** | Dihentikan setelah blocker #15. |
| 20 | Backup dan restore terisolasi | **NOT RUN** | Dihentikan setelah blocker #15. |
| 21 | Pengujian tampilan mobile | **NOT RUN** | Dihentikan setelah blocker #15. |

Catatan hasil test runner:
- `LIVE-01` (skenario 1–12): **PASS** — 53.5 s.
- `LIVE-02` (skenario 13–14): **PASS** — dijalankan pada run gabungan; assertion akhir diperbaiki dari mencari `-3` (yang sudah menjadi 0 setelah approval) menjadi baris `Stok Gabungan Dimsum` berstatus `Disetujui` dengan saldo 133.
- `LIVE-03` (skenario 15–21): **FAIL pada langkah 15** — blocker di bawah; langkah 16–21 tidak dieksekusi.

---

## 3. Defect yang ditemukan

### DEFECT-01 — HIGH BLOCKER: Koreksi/refund UI menolak catalog ID 0

**Skenario**: 15 (koreksi transaksi dan refund)  
**Transaksi uji**: `VIS-042`, item `catalog_id=0` (`Dimsum Mentai`), qty 2, subtotal Rp40.000.

**Gejala aktual**:
- Owner mengisi form koreksi retur parsial: `catalog_id=0`, qty 1, metode `Tunai`, nominal refund `5000`, alasan panjang.
- Klik `Simpan koreksi` menampilkan error:
  `ID produk harus bilangan bulat positif.`
- Tidak ada koreksi/refund yang tersimpan; laporan belum dapat diverifikasi pada skenario 16–18.

**Bukti**:
- `docs/evidence/live-acceptance-2026-12-19/20-owner-correction-refund-result.png`
- `docs/evidence/live-acceptance-2026-12-19/20-defect-correction-catalog-0-error-context.md`

**Root cause**:
- `frontend/src/features/owner/OwnerCorrectionsPage.tsx:142` memvalidasi `row.catalog_id <= 0` sebagai error.
- Backend `backend/f5.py:572` dan `:609` memakai `_require_int(..., min=0)` sehingga `catalog_id=0` valid secara kontrak.
- Schema asset `backend/schema_assets/ledger.sql` memiliki produk `catalog.id=0` (`Dimsum Mentai`), dan sale `VIS-042` di fixture memang berisi item tersebut.

**Dampak**: koreksi/refund untuk transaksi yang memuat produk ID 0 tidak dapat dilakukan lewat UI Owner; ini memblokir alur koreksi/refund dan verifikasi laporan/PDF dengan refund untuk data fixture/default.

**Rekomendasi perbaikan (BELUM diterapkan — menunggu persetujuan)**: selaraskan validasi frontend dengan backend (`catalog_id >= 0`) atau validasi terhadap item sisa transaksi tanpa menolak ID 0; tambahkan E2E untuk koreksi `catalog_id=0`.

### DEFECT-02 — MEDIUM: Notifikasi sukses upload/ganti/hapus foto tidak tampil

**Skenario**: 2 (manajemen foto produk).

**Gejala aktual**:
- Upload, replace, dan delete foto mengubah state produk dengan benar:
  - upload → `Foto produk tersimpan.` dan `<img>` muncul;
  - replace → `src` foto berubah;
  - delete → placeholder dan `Belum ada foto; placeholder akan ditampilkan.` muncul.
- Namun alert sukses yang di-set oleh `CatalogPhotoManager` (`Foto produk berhasil disimpan.` / `Foto produk dihapus.`) tidak terlihat setelah `onUpdated()` memuat ulang katalog; dialog ter-reload sehingga notice hilang.

**Bukti**: `02-catalog-photo-upload.png`, `03-catalog-photo-replace.png`, `04-catalog-photo-delete.png`; snapshot `error-context.md` run awal menunjukkan dialog berisi state terbaru tanpa alert notice.

**Dampak**: fungsionalitas foto benar, tetapi umpan balik sukses tidak konsisten; operator mungkin mengira upload/hapus gagal. Tidak memblokir alur utama.

**Lokasi terkait**: `frontend/src/features/f8/CatalogPhotoManager.tsx:23-46`, `frontend/src/features/owner/CatalogPage.tsx:336` (`activePhotoProduct` dan reload melalui `onUpdated`).

---

## 4. Verifikasi kebijakan alasan tutup shift

- **Tanpa selisih**: field `close-reason` tidak dirender (`toHaveCount(0)`); penutupan berhasil dengan `selisih kas Rp0` dan `Selisih stok 0`. **PASS**.
- **Dengan selisih stok**: field wajib muncul; alasan `"   "` ditolak dengan pesan `Alasan wajib diisi bila ada selisih stok atau kas.` dan dialog konfirmasi tidak muncul; tombol unknown mengisi `Penyebab belum diketahui; perlu pemeriksaan Owner`; penutupan berhasil membuat discrepancy pending; stok sistem tidak diubah. **PASS**.
- **Dengan selisih kas saja**: diverifikasi oleh backend test `test_close_reason.py` (5/5 lulus pada pekerjaan sebelumnya); tidak diulang live karena blocker #15 menghentikan sesi.
- Mekanisme approval, rejection, recount, audit trail, dan safe available tidak diubah; approval owner pada skenario 14 berhasil dan menghasilkan penyesuaian stok hanya setelah persetujuan eksplisit.

---

## 5. Repository protection dan status

- Tidak ada `git add`, `commit`, `push`, `merge`, `amend`, `rebase`, atau repository cleanup.
- Tidak ada database operasional/UAT/demo yang direset atau ditimpa.
- 48 PNG evidence existing dipertahankan; evidence baru disimpan di direktori terisolasi `docs/evidence/live-acceptance-2026-12-19/`.
- `docs/evidence/f9-remediation/backend-full.log` tetap untracked dan **tidak termasuk kandidat commit**.
- File testing sementara `frontend/playwright.live.config.ts`, `frontend/src/tests/e2e/live-acceptance.spec.ts`, dan evidence live tetap ada sebagai bukti; belum di-commit.
- UAT pengguna nyata tetap **PENDING**.

---

## 6. Keputusan

Live testing **dihentikan** pada skenario 15 karena **DEFECT-01 (High)**. Skenario 16–21 belum dijalankan. Menunggu persetujuan pengguna sebelum:
1. memperbaiki DEFECT-01 (dan bila disetujui DEFECT-02),
2. melanjutkan live acceptance skenario 16–21,
3. menjalankan final regression/release gate.
