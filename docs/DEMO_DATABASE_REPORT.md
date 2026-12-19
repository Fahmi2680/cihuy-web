# Laporan Database Demo 2026 — Dimsum Cihuy Web

**Tanggal**: 2026-12-19  
**Branch**: `feature/f7` (base commit `5a6f966`)  
**Database**: `.local/demo/cihuy-demo-2026.sqlite` (schema v7)  
**Status**: Selesai dan tervalidasi setelah remediasi pra-UAT — **data sintetis, bukan transaksi bisnis nyata**

## 1. Tujuan

Menyediakan database demo komprehensif untuk UAT, presentasi Capstone, pengujian laporan sepanjang 2026, dan dokumentasi aplikasi. Database demo terisolasi dari database UAT (`.local/uat/uat-final.sqlite`) dan database operasional Android.

Seluruh data dibuat sintetis dengan seed `20260101` agar reproducible. Tanggal setelah 18 Desember 2026 merupakan simulasi masa depan.

## 2. Cara reproduksi

```powershell
cd C:\capstone\cihuy-web
python3 scripts/seed_demo_2026.py --force
python3 scripts/verify_demo_2026.py
.\start-demo.ps1
```

Script seed menolak path di luar `.local/demo/` dan tidak pernah membuka database operasional. `--force` membuat ulang database, foto produk, bukti QRIS, backup, dan junction `backup -> backups`.

## 3. Jumlah record aktual

| Tabel | Jumlah |
|---|---:|
| branch | 1 |
| cashier | 3 (1 owner, 2 kasir) |
| product_category | 3 |
| catalog | 15 (14 produk jual + 1 stok internal) |
| package_composition | 7 |
| duty (shift) | 730 (Pagi + Sore sepanjang 2026) |
| delivery | 183 |
| delivery_item | 642 |
| delivery_reference_allocation | 183 |
| delivery_reference_counter | 183 |
| duty_inventory_count | 7.300 |
| sale | 4.183 |
| sale_item | 8.307 |
| stock_movement | 8.150 |
| correction | 48 |
| correction_item | 52 |
| stock_discrepancy | 32 |
| stock_discrepancy_event | 39 |
| qr_payment_evidence | 80 |
| qr_reconciliation | 12 |
| qr_reconciliation_event | 120 |
| replay | 4.183 |
| rejected_uuid | 12 |
| session | 2 (runtime login verifikasi) |

Tabel legacy/nonaktif yang sengaja 0: `delivery_legacy`, `central_migration_sale`. Marker schema (`f3_ext_marker`, `f4_rejected_marker`, `f5_schema_marker`, `f6_schema_marker`, `delivery_reference_marker`, `duty_f3_r02_marker`) masing-masing 1.

## 4. Produk

14 produk jual:

- Paket shared_pool: Dimsum Mentai (`id=0`), Dimsum Mentai Keju, Dimsum Mentai Mozarella, Dimsum Mix, Dimsum Bakar, Paket Hemat 8 pcs, Paket Keluarga 16 pcs.
- Eceran independent: Es Teh Manis, Dimsum Ayam, Dimsum Udang, Dimsum Keju Lumer.
- Eceran untracked: Kerupuk, Sambal Sachet, Air Mineral.
- Stok internal: Stok Gabungan Dimsum (`id=5`, `is_internal=1`).

Semua 14 produk jual memiliki foto produk sintetis di `product_photos/`. Harga historis berubah pada 1 Juli 2026 (snapshot harga tersimpan di `sale_item.historical_price`).

## 5. Rekap penjualan bulanan 2026

Angka dihitung dari `sale_item.subtotal` (nilai transaksi historis), tunai = total transaksi − QRIS, QRIS = `sale.qr_amount`; seluruhnya cocok dengan F6 API (`Monthly report matches F6 API` PASS).

| Bulan | Bruto | Tunai | QRIS | Refund | Net | Transaksi |
|---|---:|---:|---:|---:|---:|---:|
| 2026-01 | 24.603.000 | 14.583.000 | 10.020.000 | 82.000 | 24.521.000 | 367 |
| 2026-02 | 19.801.000 | 11.769.000 | 8.032.000 | 146.000 | 19.655.000 | 314 |
| 2026-03 | 24.011.000 | 13.617.500 | 10.393.500 | 39.000 | 23.972.000 | 351 |
| 2026-04 | 22.714.000 | 12.446.000 | 10.268.000 | 114.000 | 22.600.000 | 349 |
| 2026-05 | 24.110.000 | 13.593.500 | 10.516.500 | 201.000 | 23.909.000 | 367 |
| 2026-06 | 23.061.000 | 13.579.000 | 9.482.000 | 72.000 | 22.989.000 | 354 |
| 2026-07 | 25.150.000 | 15.156.500 | 9.993.500 | 191.500 | 24.958.500 | 333 |
| 2026-08 | 26.325.500 | 15.385.000 | 10.940.500 | 79.000 | 26.246.500 | 368 |
| 2026-09 | 24.977.500 | 14.895.500 | 10.082.000 | 63.500 | 24.914.000 | 341 |
| 2026-10 | 25.006.000 | 14.802.000 | 10.204.000 | 161.500 | 24.844.500 | 350 |
| 2026-11 | 25.051.500 | 13.957.000 | 11.094.500 | 42.000 | 25.009.500 | 339 |
| 2026-12 | 24.813.000 | 13.030.000 | 11.783.000 | 0 | 24.813.000 | 350 |

**Total aktual**: 4.183 transaksi; bruto Rp289.623.500; refund Rp1.191.500; net Rp288.432.000. Jumlah 12 baris bulanan sama tepat dengan total keseluruhan (`Monthly gross/refund/net reconciles to overall` PASS).

## 6. Distribusi metode pembayaran

| Metode | Jumlah transaksi | Nilai transaksi |
|---|---:|---:|
| Tunai | 2.018 | Rp138.526.000 |
| QRIS | 1.426 | Rp100.018.500 |
| Kombinasi | 739 | Rp51.079.000 |

## 7. Distribusi data lain

- Shift: 730 (2 per hari × 365 hari), semua tertutup, tidak tumpang tindih; `sys_open`/`phys_open`/`sys_close`/`phys_close` mengikuti model holder shared (`catalog_id=5`).
- Kiriman: 183 kiriman multi-item; memakai alokasi KRM aktual (`KRM-DDMMYYYY-NN`), `delivery_reference_allocation` 183, `delivery_reference_counter` 183, `operation_id` + `payload_fingerprint` terisi; 642 item.
- `duty_inventory_count`: 7.300 baris (5 hitungan `open` per shift × 730 = 3.650; 5 hitungan `close` per shift × 730 = 3.650 untuk seluruh stock holder independent). Semua discrepancy tertaut ke `inventory_count_id`.
- Retur/refund: 48 koreksi (16 `batal`, 32 `retur`; 52 item koreksi).
- Discrepancy: 32 kasus dengan state machine aktual: `approved` 18, `reconciled_without_adjustment` 10, `pending` 3, `recount_required` 1. Event audit: `approve` 18, `reject` 11, `recount_reconciled` 10. Tidak ada status `rejected` karena tidak dapat dicapai dari state machine F5 saat ini.
- Rekonsiliasi QRIS: 12 header (satu per bulan sesuai kontrak F6) + 120 event audit (10 event per bulan); 6 header `sesuai`, 6 header `perlu_peninjauan`.
- Bukti QRIS: 80 sampel JPEG sintetis dengan referensi `photo/...` dan checksum SHA-256 di database.
- Backup: 3 snapshot valid di `backups/`; UI melihatnya lewat junction `backup -> backups`.

## 8. Hasil integrity verification

Perintah: `python3 scripts/verify_demo_2026.py`  
Hasil: **48/48 PASS**, `PRAGMA integrity_check=ok`, `PRAGMA foreign_key_check=[]`, startup validator schema v7 lolos.

Ringkasan pemeriksaan:

- Stok non-negatif dan cocok dengan view `inventory_balance`.
- Saldo stok akhir: catalog 5=1.115, 6=833, 7=1.232, 8=1.300, 14=1.364.
- Semua shift tertutup, tidak tumpang tindih, jumlah 730; hitungan open/close lengkap.
- Semua sale memiliki referensi shift, idempotency key, fingerprint; `received = cash_amount + qr_amount`, nominal menutup total item; aturan Tunai (cash_amount=received), QRIS (qr=total), Kombinasi (cash+qr=received, qr<total) konsisten.
- Semua sale berada di dalam interval shift.
- Linkage delivery ↔ stock_movement valid; delivery memenuhi alokasi KRM dan counter.
- Refund tidak melebihi nilai item, tidak melebihi total, dan refund tunai tidak melebihi kas yang benar-benar diterima (`total − QRIS`).
- Discrepancy memenuhi invariant diff, anchor, maksimal satu kasus aktif per catalog; urutan event audit sesuai state machine (`approve`, `reject`, `recount_reconciled`); referensi koreksi dan inventory count valid.
- Semua 14 foto produk dan 80 bukti QRIS ada, prefix `photo/`, checksum cocok.
- `replay` mencakup 4.183 sale; fingerprint/result terisi.
- Rekonsiliasi QRIS: 12 header unik per bulan, 120 event, invariant selisih, event pertama `add`.
- Total bulanan bruto/refund/net sama dengan total keseluruhan dan sama dengan F6 API untuk setiap bulan.
- Tiga backup valid (`integrity_check=ok`, `foreign_key_check=ok`, schema v7, 80 foto QRIS + 14 foto produk terverifikasi).

Laporan JSON lengkap: `.local/demo/evidence/integrity_report.json`.

## 9. Audit rekonsiliasi angka sebelumnya (FIX-04)

Audit dilakukan pada backup pra-remediasi `.local/demo/pre-remediation-backup/cihuy-demo-2026.before-remediation.sqlite`:

- Database/API aktual: total refund `correction_item.refund_method='Tunai'` = **Rp1.300.500**; jumlah 12 baris bulanan juga Rp1.300.500.
- Angka total refund Rp1.280.500 di laporan sebelumnya adalah kesalahan penjumlahan manual dokumentasi, bukan selisih data/API.
- Total bruto database = Rp288.890.000, sama dengan jumlah 12 baris bulanan.
- Total net aktual = Rp288.890.000 − Rp1.300.500 = **Rp287.589.500** (bukan Rp287.609.500 yang tertulis sebelumnya).

Setelah regenerasi seed dengan semantik pembayaran dan item yang konsisten, angka baru dihitung ulang dari database/API aktual: bruto Rp289.623.500, refund Rp1.191.500, net Rp288.432.000, dan seluruhnya direkonsiliasi otomatis oleh verifier.

Audit aturan data lain:

- **KRM**: seed lama tidak memiliki alokasi; diperbaiki menjadi alokasi KRM aktual lengkap dengan counter, `operation_id`, dan `payload_fingerprint`.
- **duty_inventory_count**: seed lama kosong; diperbaiki menjadi hitungan open dan close untuk seluruh stock holder independent (7.300 baris).
- **Rekonsiliasi QRIS**: seed lama membuat 10 header pada periode bulan yang sama; diperbaiki menjadi 1 header per bulan + 10 event audit per bulan sesuai kontrak F6.
- **Discrepancy**: seed lama memakai status `rejected` dan event yang tidak sesuai state machine; diperbaiki menjadi `pending`, `recount_required` via `reject`, `approved`, dan `reconciled_without_adjustment` via `reject` → `recount_reconciled`.
- **Pembayaran**: seed lama memakai `cash_amount = total` untuk Tunai; diperbaiki mengikuti kontrak POS (`cash_amount = received`, Kombinasi mendukung kembalian).

## 10. Verifikasi browser dan API

Evidence ada di `.local/demo/evidence/`:

| Bukti | File |
|---|---|
| Dashboard Owner | `00-owner-dashboard.png` |
| Katalog & 14 foto produk | `01-owner-catalog.png` |
| Laporan harian 2026-12-15 | `02-owner-report-daily-2026-12-15.png` |
| Laporan bulanan 2026-12 | `03-owner-report-monthly-2026-12.png` |
| Riwayat transaksi (4.183) | `04-history-transactions.png` |
| Inventori & discrepancy | `05-owner-inventory-discrepancy.png` |
| Koreksi/refund | `06-owner-corrections.png` |
| Rekonsiliasi QRIS | `07-owner-qris-reconciliation.png` |
| Daftar backup | `08-owner-backup-list.png` |
| POS 14 foto produk | `09-kasir-pos-photos.png` |
| POS 1 placeholder (uji sementara) | `09b-kasir-pos-placeholder.png` |
| POS mobile 390×844 | `09c-kasir-pos-mobile.png` |
| Struk transaksi baru via UI (Rp33.000, diterima Rp50.000, kembali Rp17.000) | `10-kasir-new-sale-receipt.png` |
| Penerimaan kiriman via UI | `11-kasir-delivery-received.png` |
| Riwayat kiriman | `12-delivery-history.png` |
| Detail transaksi + bukti QRIS | `13-qris-evidence-detail.png` |
| PDF laporan bulanan | `laporan-2026-12.pdf`, `laporan-2026-12-15.pdf` |
| Render halaman PDF | `14-laporan-2026-12-page1.png` |
| Bukti JSON API | `api_verification.json`, `api_verification_after_restart.json` |
| Bukti JSON browser | `browser_smoke.json` |

Verifikasi browser/API yang dilakukan:

- Login Owner dan Kasir berhasil.
- Dashboard, katalog, foto produk, POS, placeholder (uji sementara satu produk), penerimaan kiriman, riwayat, discrepancy, koreksi/refund, laporan harian/bulanan, rekonsiliasi QRIS, bukti QRIS, backup, dan restore terisolasi tampil.
- PDF bulanan 2026-12: 2 halaman dengan logo, KPI cards, dan lima grafik, memuat bruto Rp24.813.000 dan 350 transaksi; PDF harian 2026-12-15: 2 halaman dengan grafik.
- PDF oleh Kasir ditolak 403.
- Bukti QRIS dapat diunduh Owner dan checksum cocok.
- Backup list 3 snapshot, verify `ok`, restore ke target terisolasi `smoke_ok=true` dengan counts sale=4183, correction=48, discrepancy=32, reconciliation=12, evidence=80.
- Satu transaksi Tunai baru via UI (produk id 1 + id 6, total Rp33.000, uang diterima Rp50.000, kembalian Rp17.000) berhasil: stok catalog 5 turun 1115→1107, catalog 6 turun 833→832, history naik 4183→4184. Satu kiriman baru via UI juga berhasil (delivery 183→184).
- Setelah verifikasi, database demo dikembalikan ke snapshot kanonik agar tetap 730 shift dan 4.183 transaksi; bukti screenshot tetap disimpan.
- Restart server demo (stop/start) berhasil; data, foto, PDF, bukti QRIS, dan backup tetap tersedia.
- Demo API verification setelah restart: **20/20 PASS**, termasuk PDF berisi 5 grafik dan konsistensi `charts` dengan laporan API.
- Evidence visualisasi laporan (P2–P4) disimpan terisolasi di `.local/evidence/report-visualization/`: screenshot laporan/grafik desktop 1280/1440, tablet 768, mobile 390/320, laporan harian/bulanan PDF dengan grafik, laporan kosong, dan `browser_verification.json` (10/10 PASS).

## 11. Defect dan keterbatasan

1. **DEMO-DEF-01 — FIXED**. Laporan kini memakai `sale_item.subtotal` historis; tunai = total − QRIS; kembalian tidak dihitung sebagai omzet. F5 refund limit juga memakai kas aktual (`total − QRIS`).
2. **DEMO-DEF-02 — FIXED**. `catalog_id=0` diterima untuk penjualan; ID negatif, tidak ditemukan, nonaktif, internal, dan stok kurang tetap ditolak.
3. **DEMO-DEF-03 — FIXED**. Test Playwright `f7-pos-photo.spec.ts` stabil dan lulus tanpa skip/pelemahan assertion.
4. **Keterbatasan data**:
   - Semua data sintetis; tanggal setelah 18 Desember 2026 adalah simulasi.
   - Bukti QRIS hanya sampel 80 dari 1.426 transaksi QRIS.
   - Rekonsiliasi QRIS memiliki 12 header bulanan (kontrak F6) dan 120 event audit.
   - Retur/refund hanya dibuat untuk transaksi Tunai dengan item independent/untracked; aturan F5 membatasi retur shared_pool dan QRIS.

## 12. URL dan akun demo

- Frontend: `http://localhost:5194` (mobile: `http://<IP-PC>:5194`, Wi-Fi sama)
- Backend: `http://127.0.0.1:8801`
- Akun: `owner` / `owner_pass_test_fixture_2026`, `kasir1` / `kasir1_pass_test_fixture_2026`, `kasir2` / `kasir2_pass_test_fixture_2026`.
- Start/stop: lihat `docs/DEMO_ENVIRONMENT_GUIDE.md`.

## 13. Arsip ZIP demo

- File: `.local/demo/cihuy-demo-2026-archive.zip`
- Isi: database demo, `product_photos/`, `photos/`, `backups/`, `evidence/`, panduan (`docs/DEMO_*`), script seed/verifikasi, dan `archive-manifest.json` dengan SHA-256 setiap file.
- Manifest: `.local/demo/archive-manifest.json`.
- Arsip tidak di-commit dan tidak berisi credential produksi.

## 14. Batasan pekerjaan

Tidak ada commit, push, merge, deployment online, repository cleanup, atau perubahan database operasional. UAT pengguna nyata tetap terpisah dan tidak diklaim selesai berdasarkan pengujian internal ini.
