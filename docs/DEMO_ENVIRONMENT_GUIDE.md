# Panduan Environment Demo 2026

**Database**: `.local/demo/cihuy-demo-2026.sqlite` (schema v7, terisolasi)  
**Port demo**: backend `8801`, frontend `5194`  
**Tidak bertabrakan** dengan environment UAT (`8791`/`5184`) atau database operasional.

## 1. Menjalankan dan menghentikan

Di PowerShell dari root repo:

```powershell
cd C:\capstone\cihuy-web
.\start-demo.ps1
```

Cek konfigurasi tanpa menjalankan server:

```powershell
.\start-demo.ps1 -CheckMode
```

Hentikan:

```powershell
.\start-demo.ps1 -Stop
```

Script hanya menghentikan proses demo yang dilacak PID file `.local/demo/demo.pids.json` dan tidak menyentuh server UAT.

## 2. URL dan akun demo

| Layanan | URL |
|---|---|
| Frontend desktop | http://localhost:5194 |
| Frontend mobile (Wi-Fi sama) | `http://<IP-PC>:5194` |
| Backend | http://127.0.0.1:8801 |
| Proxy API | `http://localhost:5194/api/...` |

| Role | Username | Password |
|---|---|---|
| Owner | `owner` | `owner_pass_test_fixture_2026` |
| Kasir 1 | `kasir1` | `kasir1_pass_test_fixture_2026` |
| Kasir 2 | `kasir2` | `kasir2_pass_test_fixture_2026` |

Akun adalah fixture sintetis, bukan kredensial produksi.

## 3. Isi direktori demo

```text
.local/demo/
├── cihuy-demo-2026.sqlite     # database demo utama
├── product_photos/            # 14 foto produk sintetis
├── photos/                    # 80 bukti QRIS sintetis
├── backups/                   # 3 snapshot backup valid + manifest
├── backup/                    # junction ke backups/ (dipakai UI Backup)
├── evidence/                  # screenshot, PDF, JSON verifikasi
└── cihuy-demo-2026-archive.zip (arsip demo)
```

## 4. Reproduksi / reset database demo

Peringatan: perintah ini menghapus dan membuat ulang **database demo** `.local/demo/cihuy-demo-2026.sqlite` beserta foto/backup demo. Tidak menyentuh `.local/uat/` atau database operasional.

```powershell
cd C:\capstone\cihuy-web
.\start-demo.ps1 -Stop
python3 scripts/seed_demo_2026.py --force
python3 scripts/verify_demo_2026.py
.\start-demo.ps1
```

Seed memakai `random.Random(20260101)` sehingga hasil reproducible. Script menolak path di luar `.local/demo/`.

## 5. Verifikasi

```powershell
python3 scripts/verify_demo_2026.py
python3 scripts/demo_verify_api.py --base http://127.0.0.1:5194
```

- `verify_demo_2026.py` memeriksa schema v7, integrity, foreign key, stok, shift, sale, delivery, koreksi/refund, discrepancy, foto, bukti QRIS, replay/idempotency, rekonsiliasi, dan backup. Output: `.local/demo/evidence/integrity_report.json`.
- `demo_verify_api.py` memeriksa login, PDF, bukti QRIS, riwayat, foto katalog, backup list/verify/restore. Output: `.local/demo/evidence/api_verification.json`.

## 6. Backup dan restore

- Tiga snapshot valid ada di `.local/demo/backups/`.
- UI **Backup/Recovery** membaca direktori `backup/` yang merupakan junction ke `backups/`, sehingga ketiga snapshot terlihat dan dapat diverifikasi/direstore.
- Restore dari UI/API wajib ke target terisolasi (bukan database demo aktif). Contoh target dari verifikasi: `.local/demo/backup/restore-verify-<id>.sqlite`.

## 7. UAT vs Demo

- **UAT final**: `.local/uat/uat-final.sqlite`, port `8791`/`5184`, dokumen `docs/UAT_*`.
- **Demo 2026**: `.local/demo/cihuy-demo-2026.sqlite`, port `8801`/`5194`, dokumen ini dan `docs/DEMO_DATABASE_REPORT.md`.

Jangan mencampur database atau port. Jangan menjalankan `seed_uat.py` pada database demo atau `seed_demo_2026.py` pada database UAT.

## 8. Keterbatasan

- Seluruh data adalah sintetis. Tanggal setelah 18 Desember 2026 adalah simulasi masa depan, bukan transaksi aktual.
- Bukti QRIS hanya sampel 80 transaksi.
- Defect yang ditemukan saat verifikasi (laporan Tunai memakai uang diterima; produk `catalog_id=0` gagal dijual via POS) tercatat di `docs/DEMO_DATABASE_REPORT.md` dan tidak diubah dalam tugas ini.
- Tidak ada deployment online, commit, push, merge, atau repository cleanup dalam tugas ini.
