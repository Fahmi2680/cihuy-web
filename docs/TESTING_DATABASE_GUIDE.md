# Panduan Database Manual Testing 2026 — Dimsum Cihuy Web

## 1. Tujuan

Database ini dibuat khusus untuk **manual testing lokal** Dimsum Cihuy Web dengan data sintetis satu tahun penuh (1 Januari–31 Desember 2026). Database ini terisolasi dari database demo, UAT, automated testing, dan database operasional Android.

Database menggunakan schema v7 dan akun login sederhana khusus environment testing lokal. **Jangan gunakan akun atau database ini untuk produksi.**

## 2. Lokasi database

- Database: `.local/testing/cihuy-testing-2026.sqlite`
- Schema: v7
- Foto produk: `.local/testing/product_photos/`
- Bukti QRIS: `.local/testing/photos/`
- Backup: `.local/testing/backups/`
- Evidence: `.local/testing/evidence/`
- Log server: `.local/testing/logs/`
- PID file: `.local/testing/testing.pids.json`

Seed bersifat deterministik menggunakan `random.Random(20260101)`. Semua data sintetis; tanggal setelah tanggal berjalan merupakan simulasi.

## 3. Menjalankan environment testing

Dari root repository:

```powershell
cd <repo>
.\start-testing.ps1
```

Jika database testing belum ada (repo bersih), script otomatis men-seed data sintetis dan mencetak password yang dihasilkan. Gunakan `-Seed` untuk memaksa reseed, `-ResetPassword` untuk mengganti password owner/kasir tanpa menghapus data, dan `-Stop` untuk menghentikan server.

Cek konfigurasi tanpa menjalankan server:

```powershell
.\start-testing.ps1 -CheckMode
```

Menghentikan server testing saja:

```powershell
.\start-testing.ps1 -Stop
```

Script memeriksa keberadaan database, schema v7, dependency Python/npm, dan ketersediaan port sebelum startup. Script hanya menghentikan proses yang tercatat di `.local/testing/testing.pids.json` dan tidak menyentuh server demo atau UAT.

## 4. URL

| Layanan | URL |
|---|---|
| Frontend desktop | http://localhost:5195 |
| Frontend mobile (Wi-Fi sama) | `http://<IP-PC>:5195` |
| Backend | http://127.0.0.1:8802 |
| Proxy API | http://localhost:5195/api/... |

## 5. Akun login testing

| Role | Username | Password |
|---|---|---|
| Owner | `owner` | Dihasilkan saat seed; lihat `.local/testing/seed-credentials.txt` |
| Kasir | `kasir` | Dihasilkan saat seed; lihat `.local/testing/seed-credentials.txt` |

Catatan:
- `start-testing.ps1` atau `scripts/seed_testing_2026.py` menghasilkan password acak saat seeding; tidak ada password default yang dihardcode.
- Password disimpan sebagai hash PBKDF2-HMAC-SHA256 (600.000 iterasi), bukan plaintext.
- File `.local/testing/seed-credentials.txt` hanya di mesin lokal, tidak di-commit. Jika hilang tetapi database masih ada, jalankan `.\start-testing.ps1 -ResetPassword`; jika database juga belum ada, jalankan `.\start-testing.ps1` (auto-seed) atau `.\start-testing.ps1 -Seed` (dengan konfirmasi `RESET` bila DB sudah ada).
- `scripts/verify_testing_2026.py` membaca file kredensial itu, atau variabel lingkungan `CIHUY_TEST_PASSWORD` bila disediakan.
- Role internal aplikasi untuk kasir adalah `kasir`; akun ini hanya tersedia pada database testing lokal.

## 6. Data awal

| Tabel | Jumlah aktual |
|---|---:|
| branch | 1 |
| cashier | 2 (owner + kasir) |
| product_category | 3 |
| catalog | 15 (14 produk jual + 1 stok internal) |
| package_composition | 7 |
| duty (shift) | 730 (Pagi + Sore, 365 hari) |
| sale | 4.184 |
| sale_item | 8.307 |
| delivery | 183 |
| delivery_item | 642 |
| delivery_reference_allocation | 183 |
| delivery_reference_counter | 183 |
| duty_inventory_count | 7.300 |
| stock_movement | 8.154 |
| correction | 48 |
| correction_item | 53 |
| stock_discrepancy | 32 |
| stock_discrepancy_event | 39 |
| qr_payment_evidence | 80 |
| qr_reconciliation | 12 |
| qr_reconciliation_event | 120 |
| replay | 4.184 |
| rejected_uuid | 12 |

Ringkasan transaksi awal:
- Bruto: Rp289.413.500
- Refund: Rp1.382.500
- Net: Rp288.031.000
- Transaksi: 4.184
- Tunai: 2.016 transaksi
- QRIS: 1.430 transaksi
- Kombinasi: 738 transaksi
- Saldo stok akhir: catalog 5 = 1.115; 6 = 821; 7 = 1.235; 8 = 1.306; 14 = 1.396.
- Tiga snapshot backup valid tersedia di `.local/testing/backups/` dan dapat diakses lewat junction `.local/testing/backup/`.

Data sudah mencakup seluruh bulan Januari–Desember 2026, transaksi pagi/sore, variasi produk/kuantitas, tunai/QRIS/kombinasi, refund/pembatalan, penerimaan kiriman multi-item, mutasi stok, discrepancy berbagai status, rekonsiliasi QRIS bulanan, replay/idempotency, foto produk, dan bukti QRIS.

## 7. Reset database testing / password

Reset database menghapus database/foto/backup di `.local/testing/` dan hanya boleh dilakukan pada database testing:

```powershell
cd <repo>
.\start-testing.ps1 -Stop
.\start-testing.ps1 -Seed
python3 scripts/verify_testing_2026.py
.\start-testing.ps1
```

`-Seed` memaksa reseed; tanpa itu, `start-testing.ps1` hanya men-seed bila database belum ada. Jika database testing sudah ada, `-Seed` akan menampilkan peringatan dan meminta Anda mengetik `RESET`; kalau konfirmasi tidak sesuai, script membatalkan dan tidak mengubah DB. Script seed menolak path di luar `.local/testing/` dan tidak pernah menulis ke database demo, UAT, automated testing, atau operasional.

### Reset password tanpa reseed

Kalau password login testing lupa, tetapi data testing masih dipakai:

```powershell
cd <repo>
.\start-testing.ps1 -ResetPassword
python3 scripts/verify_testing_2026.py
```

`-ResetPassword` memutar hash password `owner` dan `kasir` dengan password acak baru, lalu menulis ulang `.local/testing/seed-credentials.txt`. Data transaksi/foto/backup tidak dihapus. Password tidak dihardcode; script memakai `secrets`/environment. Sesi login yang sudah ada mungkin masih aktif; logout atau restart aplikasi bila perlu memastikan sesi lama tidak dipakai.

Jangan pakai `-Seed` hanya untuk ganti password: `-Seed` membuat ulang database. Gunakan `-ResetPassword` untuk kasus password, dan `-Seed` hanya bila data testing memang perlu dibuat ulang.

## 8. Verifikasi integritas

```powershell
python3 scripts/verify_testing_2026.py
```

Hasil aktual: **PASS** seluruh pemeriksaan, termasuk schema v7, `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, jumlah produk/shift/transaksi, konsistensi sale–sale_item, metode pembayaran, stok/mutasi, kiriman, koreksi/refund, discrepancy/event, replay/idempotency, foto/bukti QRIS, rekonsiliasi laporan bulanan, tiga backup, login Owner/Kasir, dan RBAC.

Verifier membaca password dari `.local/testing/seed-credentials.txt` atau `CIHUY_TEST_PASSWORD`; tidak ada kredensial hardcoded. Jika `verify` gagal karena password tidak ditemukan/tertukar, jalankan `.\start-testing.ps1 -ResetPassword` lalu verifikasi lagi. Jika schema/data testing rusak, baru gunakan `.\start-testing.ps1 -Seed` (dengan konfirmasi `RESET` bila DB sudah ada) atau `python3 scripts/seed_testing_2026.py --force`.

Laporan bukti: `.local/testing/evidence/integrity_report.json`.

Bukti browser smoke: `.local/testing/evidence/browser_smoke.json` (24/24 PASS) dan PDF laporan: `.local/testing/evidence/browser-report-2026-12.pdf`.

## 9. Perbedaan environment

| Environment | Database | Backend | Frontend | Akun | Kegunaan |
|---|---|---:|---:|---|---|
| Testing | `.local/testing/cihuy-testing-2026.sqlite` | 8802 | 5195 | `owner`/`kasir`; password dihasilkan dan disimpan di `.local/testing/seed-credentials.txt` | Manual testing lokal dengan akun sederhana |
| Demo | `.local/demo/cihuy-demo-2026.sqlite` | 8801 | 5194 | akun fixture demo (lihat konfigurasi demo lokal) | Demo presentasi/UAT |
| UAT | `.local/uat/uat-final.sqlite` | 8791 | 5184 | akun fixture UAT (tidak diubah) | UAT pengguna nyata |

Jangan mencampur database atau port antar-environment.

## 10. Aturan keselamatan

- Jangan mengubah database demo, UAT, automated testing, atau operasional dari environment testing.
- Jangan mengubah konfigurasi default produksi.
- Jangan menonaktifkan autentikasi atau melonggarkan RBAC.
- Password sederhana hanya untuk environment testing lokal.
- Reset hanya boleh menghapus database testing dan harus memakai script dengan validasi path ketat.
- Tidak ada commit, push, merge, atau deployment tanpa instruksi.
