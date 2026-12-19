# Panduan Lingkungan UAT Final

**Branch**: `feature/f7` (commit `5a6f966`)  
**Database**: `.local/uat/uat-final.sqlite` — terisolasi, **bukan database operasional**  
**Status**: Siap untuk pengujian pengguna nyata (UAT final masih PENDING sampai penguji mengisi hasil).

## 1. Menjalankan aplikasi

Buka PowerShell di root repo:

```powershell
cd C:\capstone\cihuy-web
.\start-uat.ps1
```

Skrip akan:
- memakai database `.local/uat/uat-final.sqlite` (dari `.f3-uat.config.json`);
- menjalankan backend di `http://127.0.0.1:8791`;
- menjalankan frontend Vite di `http://localhost:5184` dengan proxy `/api` ke backend;
- membuka dua jendela PowerShell. Biarkan keduanya terbuka selama UAT.

Cek konfigurasi tanpa menjalankan server:

```powershell
.\start-uat.ps1 -CheckMode
```

### Prasyarat

- Python 3 (disarankan `python3`) dengan `Pillow` dan `reportlab` terpasang.
- Node.js + npm.
- `frontend/node_modules` sudah terpasang (`cd frontend; npm install`).
- Port `8791` dan `5184` bebas.

## 2. URL

| Layanan | URL |
|---|---|
| Frontend desktop | http://localhost:5184 |
| Frontend mobile (Wi-Fi sama) | `http://<IP-PC>:5184` (contoh: `http://192.168.1.6:5184`) |
| Backend (lokal) | http://127.0.0.1:8791 |
| Proxy API dari frontend | `http://localhost:5184/api/...` |

Untuk melihat IP PC di Windows: `ipconfig` → lihat **IPv4 Address** pada adapter Wi-Fi/LAN.

## 3. Akun demo UAT

| Role | Username | Password |
|---|---|---|
| Owner | `owner` | `owner_pass_test_fixture_2026` |
| Kasir | `kasir` | `kasir_pass_test_fixture_2026` |

Akun ini adalah fixture sintetis untuk UAT, bukan kredensial produksi.

## 4. Langkah pengujian Owner dan Kasir secara berurutan

Gunakan `docs/UAT_TEST_SCENARIOS.md` sebagai daftar lengkap dan `docs/UAT_RESULT_TEMPLATE.md` untuk mencatat hasil.

### Urutan yang disarankan

1. **Owner login** (UAT-AUTH-01) — buka dashboard, pastikan data awal tampil.
2. **Owner katalog dan foto** (UAT-CAT-01..03, UAT-PHOTO-01..03) — tambah/ubah produk, unggah/ganti/hapus foto.
3. **Owner laporan dan PDF** (UAT-REP-01..03) — muat laporan tanggal `2026-12-15`, unduh PDF, periksa angka.
4. **Owner discrepancy** (UAT-DISC-01) — buka kasus pending Dimsum Udang, coba recount/approve/reject.
5. **Owner rekonsiliasi QRIS** (UAT-RECON-01) — periksa transaksi QRIS `UAT-SALE-002` dan isi total merchant.
6. **Owner backup** (UAT-BACKUP-01/02) — buat backup, verifikasi, restore ke target terisolasi.
7. **Kasir login** (UAT-AUTH-02) — pastikan dashboard Kasir dan status shift tampil.
8. **Kasir buka shift** (UAT-SHIFT-01) — isi kas awal dan hitungan stok fisik.
9. **Kasir terima kiriman** (UAT-SHIFT-02) — tambah minimal dua item kiriman.
10. **Kasir POS: foto dan transaksi** (UAT-PHOTO-04, UAT-POS-01..03) — pastikan foto/placeholder tampil, lakukan penjualan Tunai, QRIS + bukti, Kombinasi.
11. **Kasir idempotency/recovery** (UAT-POS-04/05) — uji klik ganda dan pemulihan pending.
12. **Kasir tutup shift** (UAT-SHIFT-03) — masukkan selisih stok dan alasan.
13. **Owner koreksi/refund** (UAT-CORR-01) — lakukan retur/refund atas transaksi.
14. **Owner riwayat dan laporan ulang** (UAT-HIST-01/02, UAT-REP-01/02) — bandingkan angka setelah koreksi.
15. **Uji restart** (UAT-BACKUP-03) — hentikan backend lewat `start-uat.ps1 -Stop`, jalankan lagi, cek data/foto/PDF masih ada.
16. **Uji mobile/tablet** (UAT-RESP-01) — buka dari perangkat mobile di Wi-Fi yang sama.
17. **Uji RBAC/error** (UAT-RBAC-01, UAT-PHOTO-05, UAT-REP-04, UAT-ERR-01).

### Catatan data awal

- Tanggal transaksi sintetis: **15 Desember 2026**; gunakan filter tanggal `2026-12-15` pada laporan/riwayat.
- Shift awal sudah **tertutup**; Kasir perlu membuka shift baru untuk POS.
- Produk berfoto: Dimsum Mentai, Es Teh Manis, Dimsum Ayam.
- Produk tanpa foto (placeholder): Dimsum Mentai Keju, Dimsum Mentai Mozarella, Dimsum Mix, Dimsum Bakar, Dimsum Udang, Paket Hemat 5 pcs.
- Discrepancy pending: Dimsum Udang (selisih -2).

## 5. Panduan pengujian dari perangkat mobile

1. Pastikan HP/tablet dan PC terhubung ke Wi-Fi yang sama.
2. Jalankan `.\start-uat.ps1` di PC.
3. Cari IPv4 PC dengan `ipconfig` (mis. `192.168.1.6`).
4. Di browser HP buka `http://192.168.1.6:5184`.
5. Jika Windows Firewall memblokir, izinkan akses Node.js/Vite pada jaringan privat.
6. Uji halaman: login, dashboard, katalog/foto, POS, laporan, drawer navigasi, modal, dan form.
7. Jangan gunakan database operasional atau data pelanggan nyata.

## 6. Cara mencatat bug dan feedback

1. Salin `docs/UAT_RESULT_TEMPLATE.md` menjadi mis. `docs/UAT_RESULT_<tanggal>.md`.
2. Isi identitas sesi, tabel hasil per skenario, dan kolom PASS/FAIL.
3. Untuk setiap bug gunakan format `BUG-UAT-___` di bagian 5 template: langkah reproduksi, actual, expected, severity, perangkat/browser, evidence.
4. Simpan screenshot/PDF di `.local/uat/evidence/uat-<tanggal>/` dengan nama yang menyebut ID skenario, mis. `UAT-PHOTO-04-pos-desktop.png`.
5. Jangan menulis password, cookie sesi, token CSRF, atau data pribadi di evidence.
6. Sampaikan file hasil dan evidence ke fasilitator untuk ditindaklanjuti.

## 7. Menghentikan atau mereset environment UAT dengan aman

### Menghentikan

```powershell
cd C:\capstone\cihuy-web
.\start-uat.ps1 -Stop
```

`-Stop` hanya menghentikan proses yang dilacak oleh skrip UAT (berdasarkan PID file); tidak mematikan proses lain.

### Reset database UAT ke data seed bersih

**Hati-hati**: perintah ini menghapus dan membuat ulang **database UAT terisolasi** `.local/uat/uat-final.sqlite`. Jangan menjalankannya pada database operasional.

```powershell
cd C:\capstone\cihuy-web
.\start-uat.ps1 -Stop
python3 scripts/seed_uat.py --db .local/uat/uat-final.sqlite --force
.\start-uat.ps1
```

Database UAT lama lain di `.local/uat/` tidak dihapus oleh perintah di atas.

### Verifikasi cepat setelah reset

```powershell
python3 scripts/uat_smoke.py --base http://127.0.0.1:5184 --db .local/uat/uat-final.sqlite --verify-existing
```

## 8. Batasan

- Tidak ada deployment online dan tidak ada layanan berbayar yang dipakai.
- Repository cleanup belum dilakukan; menunggu UAT final selesai.
- Bukti otomatis/internal bukan pengganti UAT pengguna nyata.
- Persetujuan bisnis, akademik, dan mitra tetap mengikuti proses terpisah.
