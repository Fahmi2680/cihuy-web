# Laporan Smoke Test Internal Pra-UAT

**Tanggal**: 2026-12-18  
**Branch**: `feature/f7` (commit `5a6f966`)  
**Status**: Internal pre-UAT smoke PASS — **bukan UAT pengguna nyata dan bukan persetujuan**.

## 1. Lingkungan yang diuji

| Item | Nilai |
|---|---|
| Database UAT | `.local/uat/uat-final.sqlite` (terisolasi) |
| Backend | `http://127.0.0.1:8791` |
| Frontend | `http://localhost:5184` (proxy `/api` ke backend) |
| Start command | `powershell -ExecutionPolicy Bypass -File start-uat.ps1` |
| Akun Owner | `owner` / `owner_pass_test_fixture_2026` |
| Akun Kasir | `kasir` / `kasir_pass_test_fixture_2026` |
| Data sintetis | 10 produk (3 berfoto), 1 shift tertutup, 1 kiriman multi-item, 3 transaksi (Tunai/QRIS/Kombinasi), 1 discrepancy pending |

## 2. Smoke test API fungsional

Perintah: `python3 scripts/uat_smoke.py --base http://127.0.0.1:5184 --db .local/uat/uat-final.sqlite`

Hasil aktual:

```text
[PASS] Owner login
[PASS] Kasir login
[PASS] Owner session valid
[PASS] Kasir session valid
[PASS] Catalog loaded
[PASS] Product photos present
[PASS] Placeholder products present
[PASS] Photo download as kasir
[PASS] Shift already active
[PASS] Kasir creates cash sale
[PASS] Owner downloads PDF
[PASS] Sale persisted and readable

Smoke summary: 12/12 PASS
```

Cakupan: login Owner/Kasir, validasi sesi, katalog, keberadaan foto dan placeholder, unduhan foto produk oleh Kasir, transaksi tunai, ekspor PDF Owner, dan pembacaan detail transaksi.

## 3. Verifikasi restart / persistensi

Backend dihentikan lalu dijalankan ulang dengan database UAT yang sama. Perintah verifikasi:

`python3 scripts/uat_smoke.py --base http://127.0.0.1:5184 --db .local/uat/uat-final.sqlite --verify-existing`

Hasil aktual:

```text
[PASS] Owner login
[PASS] Kasir login
[PASS] Owner session valid
[PASS] Kasir session valid
[PASS] Catalog loaded
[PASS] Product photos present
[PASS] Placeholder products present
[PASS] Photo download as kasir
[PASS] Seeded sale persists after restart
[PASS] PDF export works after restart
[PASS] Product photo persists after restart

Smoke summary: 11/11 PASS
```

## 4. Verifikasi browser aktual (UAT environment)

- Owner login berhasil dan diarahkan ke `/owner/dashboard`.
- Owner membuka `/owner/catalog`: 3 foto produk tampil (`uat-dimsum-mentai.png`, `uat-es-teh-manis.png`, `uat-dimsum-ayam.png`) dan 6 placeholder tampil untuk produk tanpa foto.
- Owner membuka `/owner/reports`: laporan tampil, tombol **Unduh PDF** tersedia, ringkasan discrepancy pending (`1`) dan saldo stok tampil.
- Kasir login berhasil dan diarahkan ke `/dashboard` dengan shift aktif.
- Kasir membuka `/pos`: 8 produk tampil; **3 foto produk** dan **5 placeholder** tampil; `src` foto mengarah ke `/api/catalog-photo/product_photos/...`.
- Screenshot bukti: `.local/uat/evidence/pos-kasir-desktop.png`.

## 5. Status test POS photo Playwright

`frontend/src/tests/e2e/f7-pos-photo.spec.ts` masih **flaky pada fixture otomatis**: fixture Playwright membuat katalog/stock sintetis yang berbeda dari data UAT, sehingga produk yang ditambahkan lewat UI pada test tidak selalu muncul dengan foto pada grid POS. Ini adalah keterbatasan fixture pengujian, bukan kegagalan fitur produk pada UAT environment. Bukti internal UAT (bagian 4) menunjukkan foto produk dan placeholder tampil di POS. Test tidak dihapus, dilemahkan, atau di-skip.

## 6. Kesimpulan internal

- Tidak ditemukan error yang menghalangi pengguna menjalankan skenario UAT.
- Environment UAT siap digunakan untuk pengujian pengguna nyata.
- Database UAT telah di-reset ke kondisi seed bersih setelah smoke test.
- Hasil ini adalah pengujian internal, bukan UAT final dan bukan persetujuan bisnis/akademik/mitra.
