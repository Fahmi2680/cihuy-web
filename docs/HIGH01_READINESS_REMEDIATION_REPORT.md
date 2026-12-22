# HIGH-01 FINAL UAT READINESS REMEDIATION — Bukti

Waktu: 2026-12-20 17:05–17:12 WIB
Mode: restart terkontrol environment testing; database wajib dipertahankan: `.local/testing/cihuy-testing-2026.sqlite`
Tidak ada database baru, reset/reseed, schema change, delete data, atau database operasional. Tidak ada commit/push/merge.

## 1. Kondisi Sebelum Restart

- Listener 127.0.0.1:8802 PID 12956; listener 0.0.0.0:5195 PID 4112.
- `backend/server.py` mtime 2026-12-20 15:38:03 WIB; SHA-256 `d5c718962f810a762a01cb1d0793ca6589b9452e95e32e531f3232dca867f338`.
- DB aktif 6.656.000 byte; mtime 16:53:47 WIB; session 2.
- Proses mutasi/upload/backup/transaksi yang sedang berjalan: tidak ditemukan. Tidak ada file `-journal`, `-wal`, atau `-shm`.
- Baseline data bisnis: sale 4187, sale_item 8314, stock_movement 8160, catalog 18, correction 51, stock_discrepancy 33, qr_reconciliation 12, qr_payment_evidence 83, delivery 183, delivery_item 642, duty 731, cashier 2, package_composition 7, product_category 3.
- Hash deterministik tabel bisnis (kecuali `session`) dan SHA-256 file QRIS/foto produk disimpan sebagai baseline di scratch.

## 2. Restart

Perintah:
1. `powershell -NoProfile -ExecutionPolicy Bypass -File start-testing.ps1 -Stop`
   - Hasil: menghentikan pohon backend PID 11208 dan frontend PID 16988; port 8802 dan 5195 bebas; `testing.pids.json` dihapus.
2. `powershell -NoProfile -ExecutionPolicy Bypass -File start-testing.ps1`
   - Hasil: backend/frontend baru aktif pada port yang sama.

Setelah start:
- Backend: PID 18888, start 2026-12-20 17:07:04 WIB, command line `python -m backend.server --port 8802 --db <repo>/.local/testing/cihuy-testing-2026.sqlite`.
- Frontend: PID 18200, start 2026-12-20 17:07:06 WIB, `vite --host 0.0.0.0 --port 5195 --strictPort --bypass-lock`.
- `backend/server.py` mtime 15:38:03 WIB, lebih lama dari start backend 17:07:04 WIB; proses aktif memuat file terbaru (hash file `d5c718962f810a762a01cb1d0793ca6589b9452e95e32e531f3232dca867f338`).
- Listener: `127.0.0.1:8802` PID 18888; `0.0.0.0:5195` PID 18200. Tidak ada listener ganda.

## 3. Database dan Integrity Setelah Restart

- Path proses: sama dengan database wajib, `<repo>/.local/testing/cihuy-testing-2026.sqlite`.
- Log backend: `Backend web di 127.0.0.1:8802, database <repo>/.local/testing/cihuy-testing-2026.sqlite`.
- `PRAGMA integrity_check`: `ok`.
- `PRAGMA foreign_key_check`: kosong.
- `PRAGMA user_version`: `7`.
- Jumlah tabel bisnis persis sama dengan baseline; hash deterministik tabel bisnis (kecuali `session`) sama persis.
- SHA-256 file QRIS (83) dan foto produk (15) sama persis dengan baseline.
- Jumlah session: 2 (owner/kasir akun uji); login browser mengganti baris session auth. Tidak ada penambahan sale, sale_item, stock_movement, catalog, correction, discrepancy, atau data QRIS.
- DB mtime berubah menjadi 17:07:04 WIB karena start/auth testing, tetapi data bisnis dan file bukti tetap identik.

## 4. Login Aktual dan Verifikasi Browser

Login dibutuhkan untuk halaman Owner dan Kasir; session auth dibuat/mengganti baris `session` (owner dan kasir), bukan data bisnis.

### Owner — 2026-12-20 17:10 WIB
- Login berhasil ke `/owner/dashboard`.
- Tab katalog: `Aktif (15)`, `Nonaktif (3)`, `Semua (18)`.
- Tab Nonaktif: ID `15, 16, 17`; semua status Nonaktif.
- Tab Semua: ID `0–17` (18 baris).
- Tab Aktif: ID `0–14` (15 baris, termasuk internal #5); ID 15/16/17 tidak ada.
- ID #0 aktif dengan nama `Dimsum Mentai`, tipe `paket`, unit `pcs`, stock_mode `shared_pool`, kategori #1.
- Modal Edit Produk: muncul; nama `Dimsum Mentai`; tipe `paket`; unit `pcs`; mode stok `shared_pool`; kategori #1.
- Validasi duplikat nama: mengubah nama modal ke `Dimsum Biasa` lalu menekan Simpan Perubahan menghasilkan `Nama produk sudah digunakan`; modal tetap terbuka; tidak ada request update katalog.
- Validasi backend: POST add nama `Dimsum Mentai` dengan harga 0 (tidak mungkin insert meski validasi duplikat hilang) menghasilkan HTTP 409, `code: DUPLICATE_PRODUCT_NAME`, `Nama produk sudah digunakan`.

### Kasir
- Login berhasil ke `/dashboard`.
- POS menampilkan 14 kartu produk; hanya satu kartu exact `Dimsum Mentai Rp22.000 / pcs Paket`; `Dimsum Biasa` tidak muncul.
- API `/api/catalog` action list kasir mengembalikan 14 item dengan ID `0,1,2,3,4,6,7,8,9,10,11,12,13,14`; ID 15, 16, dan 17 tidak ada.
- Tidak ada request `/api/sale` selama verifikasi.

## 5. Kesimpulan HIGH-01

**PASS.** Environment testing restart terkontrol, backend memuat `backend/server.py` terbaru, database aktif tetap path yang sama, integrity/FK/versi baik, login Owner/Kasir berhasil, tab/modal/duplikat/ID katalog dan keamanan POS nonaktif terverifikasi, dan data bisnis/foto/QRIS tidak berubah.

HIGH-02 belum dimulai sesuai instruksi berhenti setelah HIGH-01.
