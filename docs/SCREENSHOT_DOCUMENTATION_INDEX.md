# Indeks Screenshot Dokumentasi — Dimsum Cihuy Web

Waktu capture: 2026-12-20 16:52–16:54 WIB; tambahan HIGH-02 2026-12-20 17:21–17:22 WIB
Environment: frontend testing `http://localhost:5195`, backend testing `http://127.0.0.1:8802`, database `.local/testing/cihuy-testing-2026.sqlite`
Resolusi: 1440x900 (viewport screenshot, tanpa chrome browser)
Lokasi file: `.local/documentation/screenshots/`
Total: 26 screenshot

## Catatan Penting

- Semua screenshot diambil dari browser aktual terhadap frontend testing yang sedang berjalan. Frontend Vite 5195 menyajikan source terbaru; modul `CatalogPage.tsx` yang dilayani memuat `catalog-tab-${option.key}`, `catalog-edit-modal`, `catalog-search`, dan `catalog-status-dialog`, dan log HMR mencatat update `CatalogPage.tsx` pukul 16:04 WIB.
- **Screenshot awal tidak membuktikan perilaku backend terbaru.** Proses backend awal PID 12956 dimulai 14:59:19 WIB, sedangkan `backend/server.py` terakhir diubah 15:38:03 WIB; backend belum direstart pada capture awal. Setelah HIGH-01, backend testing dipidakan ulang (PID 18888, start 17:07:04 WIB) sehingga screenshot tambahan HIGH-02 diambil terhadap backend yang memuat `server.py` terbaru.
- Tidak ada transaksi baru, pembayaran, penerimaan kiriman, koreksi, upload/delete foto, atau mutasi stok yang dijalankan pada capture awal. Backup/restore tidak dijalankan pada capture awal; HIGH-02 kemudian membuat dan memverifikasi backup melalui aplikasi dan menambahkan screenshot 26.
- Untuk mengakses halaman Owner dan Kasir, browser melakukan login ke environment testing. Efek sampingnya hanya baris `session` autentikasi untuk owner dan kasir; jumlah data bisnis tidak berubah: sale 4187, sale_item 8314, stock_movement 8160, catalog 18, correction 51, stock_discrepancy 33, qr_reconciliation 12, qr_payment_evidence 83. Tidak ada password, token, atau data sensitif yang ditampilkan pada screenshot.
- Kategori folder yang digunakan: `01-autentikasi`, `02-owner-dashboard`, `03-owner-katalog`, `04-owner-inventori`, `05-owner-laporan`, `06-owner-koreksi`, `07-owner-qris`, `08-owner-backup`, `09-owner-shift`, `10-kasir-dashboard`, `11-kasir-pos`, `12-kasir-pengiriman`, `13-kasir-riwayat`, `14-kasir-tutup-shift`.

## Daftar Screenshot

| No | Nama file | Fitur | Role | Keterangan | Rekomendasi penggunaan | Frontend terbaru |
|---:|---|---|---|---|---|---|
| 1 | `01-autentikasi/01-login.png` | Autentikasi — halaman login | Publik / Owner / Kasir | Halaman login Dimsum Mentai Cihuy Cabang Plaju; field Username dan Kata Sandi kosong; tidak ada kredensial terlihat. | PPT | Ya |
| 2 | `02-owner-dashboard/02-owner-dashboard.png` | Dashboard Owner | Owner | Ringkasan dashboard Owner: status shift, metrik utama, laporan periode, dan transaksi terbaru. | PPT | Ya |
| 3 | `03-owner-katalog/03-katalog-tab-aktif.png` | Katalog — tab Aktif | Owner | Tab Aktif dengan jumlah produk, kolom pencarian, tabel produk, status, foto, dan aksi Edit/Nonaktifkan. | PPT | Ya |
| 4 | `03-owner-katalog/04-katalog-tab-nonaktif.png` | Katalog — tab Nonaktif | Owner | Tab Nonaktif menampilkan produk nonaktif termasuk baris legacy Dimsum Mentai; tidak ada perubahan status. | Laporan + PPT | Ya |
| 5 | `03-owner-katalog/05-katalog-pencarian.png` | Katalog — pencarian produk | Owner | Pencarian nama produk "Dimsum Mentai" pada tab Aktif; daftar terfilter sesuai kata kunci. | Laporan | Ya |
| 6 | `03-owner-katalog/06-katalog-modal-edit.png` | Katalog — modal Edit Produk | Owner | Modal Edit Produk terisi data produk terpilih: nama, harga, tipe, unit, status, mode stok, dan kategori; tidak disimpan. | PPT | Ya |
| 7 | `03-owner-katalog/07-katalog-konfirmasi-aktivasi.png` | Katalog — konfirmasi aktivasi | Owner | Dialog konfirmasi "Aktifkan Kembali Produk" untuk produk nonaktif; tombol konfirmasi tidak diklik. | Laporan | Ya |
| 8 | `03-owner-katalog/08-katalog-modal-foto.png` | Katalog — modal Foto Produk | Owner | Modal Foto Produk untuk produk aktif; menampilkan foto yang sudah ada; tidak ada upload, replace, atau delete. | PPT | Ya |
| 9 | `04-owner-inventori/09-inventori-saldo-stok.png` | Inventori — saldo & ketersediaan stok | Owner | Halaman Inventori & Mutasi Stok bagian saldo dan ketersediaan stok; tampilan read-only tanpa mutasi. | Laporan | Ya |
| 10 | `04-owner-inventori/10-inventori-temuan-selisih.png` | Inventori — temuan selisih stok | Owner | Bagian Temuan Selisih Stok (F5) dengan filter status dan tabel temuan; tidak ada tindakan yang dijalankan. | Laporan | Ya |
| 11 | `05-owner-laporan/11-laporan-keuangan-harian.png` | Laporan keuangan — tampilan harian | Owner | Halaman Laporan Keuangan dengan filter periode, KPI, dan ringkasan laporan; hanya membaca data. | Laporan + PPT | Ya |
| 12 | `05-owner-laporan/12-laporan-keuangan-bulanan-grafik.png` | Laporan keuangan — grafik bulanan | Owner | Laporan periode bulanan dengan bagian grafik/visualisasi; filter bulan diisi dan laporan dimuat ulang tanpa mutasi. | PPT | Ya |
| 13 | `06-owner-koreksi/13-koreksi-retur-refund.png` | Koreksi, retur & refund | Owner | Halaman Koreksi, Retur & Refund: form pembuatan koreksi dan riwayat koreksi; tidak ada koreksi yang dikirim. | Laporan | Ya |
| 14 | `07-owner-qris/14-rekonsiliasi-qris.png` | Rekonsiliasi QRIS | Owner | Halaman Rekonsiliasi QRIS: form input manual, tabel rekonsiliasi, dan audit trail; tidak ada penyimpanan. | Laporan | Ya |
| 15 | `08-owner-backup/15-backup-recovery.png` | Backup & recovery | Owner | Halaman Backup & Recovery pada capture awal: daftar backup dan panel restore; backup/restore belum dijalankan pada capture awal. HIGH-02 kemudian membuat dan memverifikasi backup; lihat entri 26. | Laporan | Ya |
| 16 | `09-owner-shift/16-riwayat-shift.png` | Riwayat shift | Owner | Halaman Riwayat Shift dengan filter dan daftar shift; hanya membaca data. | Laporan | Ya |
| 17 | `10-kasir-dashboard/17-kasir-dashboard.png` | Dashboard Kasir | Kasir | Dashboard Kasir dengan banner shift aktif milik kasir, ringkasan penjualan/tunai/QRIS/stok, dan transaksi terbaru. | PPT | Ya |
| 18 | `11-kasir-pos/18-pos-katalog-produk.png` | POS — katalog produk | Kasir | Halaman POS menampilkan kartu produk aktif dengan foto, harga, unit, dan mode stok; keranjang kosong. | PPT | Ya |
| 19 | `11-kasir-pos/19-pos-keranjang.png` | POS — keranjang & panel pembayaran | Kasir | POS dengan satu produk ditambahkan ke keranjang lokal dan panel pembayaran terlihat; tombol Bayar tidak diklik dan tidak ada transaksi dibuat. | PPT | Ya |
| 20 | `12-kasir-pengiriman/20-terima-kiriman.png` | Terima kiriman stok | Kasir | Halaman Terima Kiriman Stok dengan form penerimaan dan riwayat mutasi stok terbaru; tidak ada kiriman yang diterima. | Laporan | Ya |
| 21 | `12-kasir-pengiriman/21-riwayat-kiriman.png` | Riwayat kiriman | Kasir | Halaman Riwayat Kiriman berisi daftar kiriman dan pagination; hanya membaca data. | Laporan | Ya |
| 22 | `12-kasir-pengiriman/22-detail-kiriman.png` | Detail kiriman | Kasir | Modal Detail Kiriman yang dibuka dari daftar riwayat; hanya membaca detail, tidak ada penerimaan atau perubahan stok. | Laporan | Ya |
| 23 | `13-kasir-riwayat/23-riwayat-transaksi.png` | Riwayat transaksi | Kasir | Halaman Riwayat Transaksi dengan filter tanggal/periode/shift/operator/metode/status dan tabel transaksi. | Laporan | Ya |
| 24 | `13-kasir-riwayat/24-detail-transaksi-qris.png` | Detail transaksi QRIS | Kasir | Detail transaksi QRIS `TEST-20261231-04184` dengan kartu Bukti QRIS; hanya membaca data, tidak ada upload bukti. | Laporan + PPT | Ya |
| 25 | `14-kasir-tutup-shift/25-tutup-shift.png` | Tutup shift — pratinjau | Kasir | Halaman Tutup Shift menampilkan Pratinjau Penutupan; tidak ada penutupan shift yang dikonfirmasi. | Laporan | Ya |
| 26 | `08-owner-backup/26-backup-recovery-verified.png` | Backup & Recovery — backup terbaru dan verifikasi | Owner | Halaman setelah membuat dan memverifikasi backup `cihuy-20261220T102156240759Z` (17:21:56 WIB); daftar menunjukkan 5 backup dan pesan verifikasi lulus. Backup dibuat melalui tombol "Buat backup" pada Backup & Recovery. | Laporan + PPT | Ya |

## Fitur yang Dilewati / Pending (Memerlukan Mutasi)

Sesuai ketentuan, fitur berikut tidak dijalankan karena memerlukan mutasi data/transaksi/stok atau perubahan status:
- Simpan Edit Produk, Nonaktifkan/Aktifkan Kembali produk, tambah produk, tambah komposisi paket.
- Upload, replace, atau delete foto produk; upload bukti QRIS.
- Buat koreksi/retur/refund, simpan rekonsiliasi QRIS.
- Buat backup sudah dijalankan pada HIGH-02 melalui aplikasi dan diverifikasi; restore backup atau verifikasi restore masih pending.
- Buka shift, tutup shift, terima kiriman stok, simpan perubahan pengeluaran/setoran.
- Pembayaran POS (Bayar), pembuatan transaksi baru, atau mutasi stok.
- Tambah/ubah/nonaktifkan akun Owner/Kasir.

Screenshot awal hanya membuktikan tampilan frontend dan data testing yang sudah ada pada saat capture; bukan bukti perilaku backend sebelum restart. Setelah HIGH-01, backend testing di-restart (PID 18888) dan HIGH-02 memverifikasi backup serta login Owner/Kasir pada backend tersebut. Screenshot 26 menunjukkan hasil backup/verifikasi, bukan restore atau mutasi data bisnis.
