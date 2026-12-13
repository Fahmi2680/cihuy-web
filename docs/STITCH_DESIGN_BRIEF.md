# STITCH_DESIGN_BRIEF.md — Versi 1.1 Draft

# STAGE 4 — GOOGLE STITCH DESIGN BRIEF
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | STITCH_DESIGN_BRIEF — Dimsum Mentai Cihuy Web POS & Inventory |
| Versi | 1.1 Draft |
| Status | Draft untuk review (acuan Stage 5 Google Stitch) |
| Tanggal | 11 Des 2026 |
| Repository target | C:\capstone\cihuy-web |
| File output | C:\capstone\cihuy-web\docs\STITCH_DESIGN_BRIEF.md |
| Referensi wajib | PROJECT_SCOPE.md (v1.0 Draft), MIGRATION_AUDIT.md (v1.1), PRD.md (v1.2.1), SYSTEM_ARCHITECTURE.md (v1.1) |
| Pemilik dokumen | Tim pengembang capstone |

Catatan: Dokumen ini adalah kebutuhan desain (design brief) untuk tahap Google Stitch. BUKAN desain visual final. Tidak ada akses ke Google Stitch, tidak ada kode frontend, dan tidak ada desain final pada tahap ini.

================================================================================
2. PURPOSE
================================================================================

Design brief ini menterjemahkan PRD.md v1.2.1 dan SYSTEM_ARCHITECTURE.md v1.1
menjadi kebutuhan desain yang dapat digunakan dalam tahap Google Stitch.
Setiap layar (P0) harus memiliki screen atau interaction state yang sesuai.
Desain P1 diidentifikasi secara terpisah.

Dokumen ini membedakan antara:
- Screen: halaman penuh dengan URL route
- Route: path URL di browser
- Modal: dialog overlay yang muncul di atas screen
- Drawer: panel geser dari sisi layar
- Interaction state: loading, empty, error, pending, success, shift aktif/tidak aktif
- Responsive variant: layout berbeda untuk desktop, tablet, mobile

================================================================================
3. SCREEN AND ROUTE INVENTORY
================================================================================

3.1 Kasir (Pagi/Sore)

| Screen ID | Screen name | Priority | Role | Route | Type | Data source |
|-----------|-------------|----------|------|-------|------|-------------|
| SCR-K-01 | Login | P0 | Kasir, Owner | /login | Screen | — |
| SCR-K-02 | Dashboard Kasir (shift aktif) | P0 | Kasir | /dashboard | Screen | /api/state |
| SCR-K-03 | Dashboard Kasir (tidak ada shift aktif) | P0 | Kasir | /dashboard | Screen | /api/state |
| SCR-K-04 | Buka Shift | P0 | Kasir, Owner | /shift/open | Screen | /api/state, /api/open |
| SCR-K-05 | Katalog POS (cart kosong) | P0 | Kasir, Owner | /pos | Screen | /api/catalog |
| SCR-K-06 | Katalog POS (cart terisi) | P0 | Kasir, Owner | /pos | Screen | /api/catalog |
| SCR-K-07 | Konfirmasi Transaksi | P0 | Kasir, Owner | /pos/confirm | Screen | State keranjang (local) |
| SCR-K-08 | Pembayaran Tunai | P0 | Kasir, Owner | /pos/payment | Screen | State pembayaran (local), /api/sale |
| SCR-K-09 | Pembayaran QRIS Murni | P0 | Kasir, Owner | /pos/payment | Screen | State pembayaran (local), /api/sale |
| SCR-K-10 | Pembayaran Kombinasi | P0 | Kasir, Owner | /pos/payment | Screen | State pembayaran (local), /api/sale |
| SCR-K-11 | Pembayaran Kurang (uang tunai kurang) | P0 | Kasir, Owner | /pos/payment | Screen | State pembayaran (local) |
| SCR-K-12 | Konfirmasi Pembayaran | P0 | Kasir, Owner | /pos/payment | Modal | — |
| SCR-K-13 | Pending Transaction Recovery | P0 | Kasir, Owner | /pos/recovery | Screen | /api/state?key= |
| SCR-K-14 | Struk Transaksi | P0 | Kasir, Owner | /transactions/:id/receipt | Screen | /api/state?key= |
| SCR-K-15 | Upload Bukti QRIS | P0 | Kasir, Owner | /pos/payment | Modal | /api/photo-upload |
| SCR-K-16 | Upload Bukti QRIS Gagal | P0 | Kasir, Owner | /pos/payment | Modal | /api/photo-upload |
| SCR-K-17 | Terima Kiriman Stok | P0 | Kasir, Owner | /inventory/delivery | Screen | /api/delivery |
| SCR-K-18 | Tutup Shift | P0 | Kasir, Owner | /shift/close | Screen | /api/preview-close, /api/close |
| SCR-K-19 | Pratinjau Tutup Shift | P0 | Kasir, Owner | /shift/close | Modal | /api/preview-close |
| SCR-K-20 | Selisih Stok/Kas | P0 | Kasir, Owner | /shift/close | Screen/Modal | /api/close |
| SCR-K-21 | Riwayat Transaksi dan Detail | P0 | Kasir | /history | Screen | /api/state |
| SCR-K-22 | Logout | P0 | Kasir, Owner | — | Action | /api/logout |

3.2 Owner

| Screen ID | Screen name | Priority | Role | Route | Type | Data source |
|-----------|-------------|----------|------|-------|------|-------------|
| SCR-O-01 | Dashboard Owner (tidak ada shift aktif) | P0 | Owner | /owner/dashboard | Screen | /api/report, /api/state |
| SCR-O-02 | Dashboard Owner (dengan shift aktif) | P0 | Owner | /owner/dashboard | Screen | /api/report, /api/state |
| SCR-O-03 | POS Owner | P0 | Owner | /pos | Screen | /api/catalog |
| SCR-O-04 | Manajemen Katalog | P0 | Owner | /owner/catalog | Screen | /api/catalog |
| SCR-O-05 | Tambah Produk | P0 | Owner | /owner/catalog/new | Screen/Modal | /api/catalog |
| SCR-O-06 | Edit Produk | P0 | Owner | /owner/catalog/:id/edit | Screen/Modal | /api/catalog |
| SCR-O-07 | Komposisi Paket | P0 | Owner | /owner/catalog | Screen | /api/package-composition |
| SCR-O-08 | Inventori dan Mutasi Stok | P0 | Owner | /owner/inventory | Screen | /api/stock-movement |
| SCR-O-09 | Manajemen Akun | P0 | Owner | /owner/users | Screen | /api/cashier |
| SCR-O-10 | Koreksi Transaksi | P0 | Owner | /owner/corrections | Screen | /api/correction |
| SCR-O-11 | Retur dan Refund | P0 | Owner | /owner/corrections | Screen/Modal | /api/correction |
| SCR-O-12 | Rekonsiliasi QRIS | P0 | Owner | /owner/reconciliation | Screen | /api/qr-reconciliation |
| SCR-O-13 | Pemeriksaan Selisih Stok | P0 | Owner | /owner/corrections | Screen | /api/correction |
| SCR-O-14 | Approve/Reject Discrepancy | P0 | Owner | /owner/corrections | Modal | /api/stock-discrepancy-review (proposed) |
| SCR-O-15 | Laporan Harian/Bulanan | P0 | Owner | /owner/reports | Screen | /api/report |
| SCR-O-16 | Riwayat Shift | P0 | Owner | /owner/reports | Screen | /api/state |
| SCR-O-17 | Backup/Recovery | P0 | Owner | /owner/backup | Screen | — |
| SCR-O-18 | Logout | P0 | Owner | — | Action | /api/logout |

3.3 P1 (FUTURE)

| Screen ID | Screen name | Priority | Role | Route | Type | Data source |
|-----------|-------------|----------|------|-------|------|-------------|
| SCR-P1-01 | Foto Produk | P1 | Owner | /owner/catalog/:id/photo | Screen | /api/catalog-photo-* |
| SCR-P1-02 | Ekspor PDF | P1 | Owner | /owner/reports | Action | /api/report (data yang sama dengan preview) |

Total P0 screens: 39 (22 Kasir + 17 Owner)
Total P1 screens: 2

================================================================================
4. SCREEN SPECIFICATIONS
================================================================================

4.1 SCR-K-01 Login

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /login |
| Type | Screen (public, tidak perlu autentikasi) |
| Data source | — |
| Available actions | Input username, input kata sandi, tombol masuk, link lupa kata sandi |
| Validation | Username [a-z0-9._-]{2,32}, kata sandi 8-128 karakter |
| Preconditions | Tidak ada sesi aktif |
| Loading | Indikator saat request ke /api/login |
| Empty | Tidak berlaku |
| Error | "Nama akun atau kata sandi salah" (401), "Akun tidak aktif" (403) |
| Success | Diperoleh session token (HttpOnly Cookie), diarahkan ke /dashboard |
| Pending | Tidak berlaku |
| Desktop | Form di tengah layar, lebar maksimal 400px |
| Tablet | Form di tengah layar, lebar 90% |
| Mobile | Form lebar penuh, input besar untuk sentuh |

4.2 SCR-K-02 Dashboard Kasir (shift aktif)

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir |
| Route | /dashboard |
| Type | Screen |
| Data source | /api/state |
| Available actions | Lihat stok sistem, lihat shift aktif, tombol buka POS, lihat riwayat singkat, logout |
| Validation | Tidak ada |
| Preconditions | Sesi aktif, shift aktif untuk pengguna |
| Loading | Indikator saat memuat /api/state |
| Empty | "Belum ada riwayat transaksi" |
| Error | "Gagal memuat dashboard" dengan tombol coba lagi |
| Success | Tampilkan stok sistem, info shift aktif, tombol POS |
| Pending | Tidak berlaku |
| Desktop | Sidebar + konten utama, kartu metrik di atas, tabel riwayat di bawah |
| Tablet | Sidebar collapse, kartu metrik stacked |
| Mobile | Stack vertikal, tombol POS besar di bawah |

4.3 SCR-K-03 Dashboard Kasir (tidak ada shift aktif)

Sama seperti SCR-K-02 tetapi:
- Tidak ada info shift aktif
- Tombol "Buka Shift" ditampilkan sebagai aksi utama
- Tidak ada tombol POS (harus buka shift terlebih dahulu)

4.4 SCR-K-04 Buka Shift

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /shift/open |
| Type | Screen |
| Data source | /api/state, /api/open |
| Available actions | Pilih slot (Pagi/Sore), input stok sistem, input kiriman stok masuk, input stok fisik pembuka, input kas pembuka, tombol buka shift |
| Validation | Slot harus dipilih, semua angka harus integer >= 0, tidak ada shift aktif pada cabang (one_open) |
| Preconditions | Sesi aktif, tidak ada shift aktif pada cabang |
| Loading | Indikator saat request ke /api/open |
| Empty | Tidak berlaku |
| Error | "Masih ada shift aktif" (409), "Input tidak valid" (400) |
| Success | Shift dibuat, diarahkan ke /pos |
| Pending | Tidak berlaku |
| Desktop | Form di tengah layar dengan 4 input field |
| Tablet | Form stacked vertikal |
| Mobile | Form lebar penuh, input besar |

Catatan: Buka Shift membedakan empat input: (1) stok sistem (sys_open dari stok sistem terakhir), (2) kiriman stok masuk (incoming), (3) stok fisik pembuka (phys_open), (4) kas pembuka (float_cash).

4.5 SCR-K-05 Katalog POS (cart kosong) / SCR-K-06 Katalog POS (cart terisi)

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /pos |
| Type | Screen |
| Data source | /api/catalog |
| Available actions | Lihat daftar produk, cari produk, tambah ke keranjang, atur kuantitas, lihat subtotal/total, tombol konfirmasi |
| Validation | Kuantitas 1-1000, produk harus aktif dan price > 0 |
| Preconditions | Sesi aktif, shift aktif, katalog tersedia |
| Loading | Indikator saat memuat katalog |
| Empty | "Katalog kosong" atau "Keranjang kosong" |
| Error | "Gagal memuat katalog" dengan tombol coba lagi |
| Success | Produk ditambahkan ke keranjang, total diperbarui real-time |
| Pending | Tidak berlaku |
| Desktop | Tabel produk di kiri, ringkasan keranjang di kanan (sticky) |
| Tablet | Grid produk, keranjang di bawah |
| Mobile | Daftar produk, keranjang sebagai drawer dari bawah |

Catatan: Tidak ada scroll reset ketika kuantitas berubah di keranjang. Tombol Bayar selalu terlihat (docked) setelah keranjang tidak kosong dan total valid.

4.6 SCR-K-07 Konfirmasi Transaksi

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /pos/confirm |
| Type | Screen |
| Data source | State keranjang (local) |
| Available actions | Lihat rincian item, qty, harga satuan, subtotal, total, tombol konfirmasi, tombol batal |
| Validation | Keranjang tidak kosong |
| Preconditions | Cart terisi |
| Loading | Tidak berlaku |
| Empty | "Keranjang kosong" |
| Error | Tidak berlaku |
| Success | Diperbolehkan melanjutkan ke pembayaran |
| Pending | Tidak berlaku |
| All viewports | Tampilan penuh dengan rincian item dan total besar |

4.7 SCR-K-08 Pembayaran Tunai / SCR-K-09 Pembayaran QRIS Murni / SCR-K-10 Pembayaran Kombinasi

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /pos/payment |
| Type | Screen |
| Data source | State pembayaran (local), /api/sale |
| Available actions | Pilih metode pembayaran, input nominal, tombol bayar, tombol batal |
| Validation | Tunai: received >= total. QRIS: received == total (otomatis, tidak ada input manual). Kombinasi: qr > 0 dan qr < total, cash > 0, cash + qr >= total |
| Preconditions | Transaksi dikonfirmasi, total tagihan diketahui |
| Loading | Indikator saat request ke /api/sale |
| Empty | Tidak berlaku |
| Error | "Uang tunai kurang", "QRIS harus sama dengan total", "Total pembayaran kurang" |
| Success | Transaksi dicatat, diarahkan ke struk |
| Pending | "Hasil transaksi belum dapat dipastikan" dengan opsi cek status atau coba ulang |
| Desktop | Form pembayaran di tengah, tombol Bayar di kanan bawah |
| Tablet | Form stacked, tombol Bayar lebar penuh |
| Mobile | Input besar, tombol Bayar di bawah |

Catatan:
- QRIS murni: nominal otomatis = total tagihan, tidak ada input nominal manual, tidak ada input tunai, tidak ada quick cash, tidak ada kembalian.
- Pembayaran kurang (SCR-K-11): ditampilkan ketika received < total untuk Tunai, dengan pesan "Uang tunai kurang" dan tombol coba lagi.
- Konfirmasi pembayaran (SCR-K-12): modal konfirmasi sebelum tombol bayar dikirim ke server.
- Semua nominal menggunakan format rupiah konsisten (Rp0, Rp1.000, Rp20.000, Rp150.000, -Rp85.000).

4.8 SCR-K-13 Pending Transaction Recovery

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /pos/recovery |
| Type | Screen |
| Data source | /api/state?key= |
| Available actions | Cek status transaksi, coba ulang dengan key sama, batal pending |
| Validation | Key harus valid UUID |
| Preconditions | Ada pending journal di IndexedDB |
| Loading | Indikator saat memeriksa status ke backend |
| Empty | "Tidak ada transaksi pending" |
| Error | "Gagal memeriksa status transaksi" |
| Success | Tampilkan status transaksi (sukses/ditolak/belum diketahui) |
| Pending | Tampilkan status "Belum dapat dipastikan" dengan opsi coba lagi |
| Desktop | Tabel pending transaksi dengan tombol aksi |
| Tablet | Kartu pending dengan tombol aksi |
| Mobile | Daftar pending dengan tombol aksi |

Catatan: Pending transaction UI harus memiliki tindakan pemeriksaan status, bukan generic retry tanpa aturan. Same key + same fingerprint = replay. Same key + different fingerprint = conflict (409).

4.9 SCR-K-14 Struk Transaksi

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /transactions/:id/receipt |
| Type | Screen |
| Data source | /api/state?key= |
| Available actions | Lihat rincian transaksi, cetak struk (window.print), tombol selesai |
| Validation | Tidak ada |
| Preconditions | Transaksi sukses dicatat di server |
| Loading | Indikator saat memuat detail transaksi |
| Empty | "Transaksi tidak ditemukan" |
| Error | "Gagal memuat struk" |
| Success | Tampilkan struk lengkap |
| Pending | Tidak berlaku |
| All viewports | Layout struk (termasuk nomor transaksi, item, qty, harga historis, subtotal, total, metode pembayaran, kembalian, waktu) |

4.10 SCR-K-15 Upload Bukti QRIS / SCR-K-16 Upload Bukti QRIS Gagal

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /pos/payment |
| Type | Modal |
| Data source | /api/photo-upload |
| Available actions | Pilih file foto, unggah, lihat pratinjau, batal |
| Validation | File JPEG, max 5 MB, sale_key wajib diisi |
| Preconditions | Transaksi QRIS sukses, qr_photo_ref kosong |
| Loading | Indikator saat mengunggah |
| Empty | Tidak berlaku |
| Error | "File tidak valid", "File terlalu besar (max 5 MB)", "Foto sudah diunggah" (409) |
| Success | Foto terunggah, qr_photo_ref diperbarui |
| Pending | Tidak berlaku |
| All viewports | Modal overlay dengan drop area untuk file |

Catatan: Kegagalan upload bukti tidak boleh menyebabkan transaksi penjualan dicatat dua kali. Transaksi tetap dicatat sekali; bukti dapat diunggah ulang.

4.11 SCR-K-17 Terima Kiriman Stok

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /inventory/delivery |
| Type | Screen |
| Data source | /api/delivery |
| Available actions | Input nomor kiriman (ref), input jumlah, tombol terima |
| Validation | Ref 1-48 karakter, qty 1-1000000, shift aktif untuk pengguna |
| Preconditions | Sesi aktif, shift aktif |
| Loading | Indikator saat request ke /api/delivery |
| Empty | Tidak berlaku |
| Error | "Nomor kiriman sudah digunakan", "Shift kasir tidak aktif" |
| Success | Stok ditambahkan, diarahkan ke dashboard |
| Pending | Tidak berlaku |
| All viewports | Form sederhana dengan 3 input field |

4.12 SCR-K-18 Tutup Shift / SCR-K-19 Pratinjau Tutup Shift / SCR-K-20 Selisih Stok/Kas

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir, Owner |
| Route | /shift/close |
| Type | Screen/Modal |
| Data source | /api/preview-close, /api/close |
| Available actions | Input stok fisik akhir, input pengeluaran, input setoran, lihat pratinjau selisih, input alasan selisih, tombol tutup shift |
| Validation | Semua angka integer >= 0, alasan wajib jika ada selisih stok |
| Preconditions | Sesi aktif, shift aktif untuk pengguna |
| Loading | Indikator saat request ke /api/close |
| Empty | Tidak berlaku |
| Error | "Shift bukan milik kasir atau sudah ditutup" (409) |
| Success | Shift ditutup, setoran dicatat, selisih dicatat sebagai temuan audit |
| Pending | Tidak berlaku |
| Desktop | Form di tengah dengan ringkasan selisih di kanan |
| Tablet/Mobile | Form stacked |

Catatan: Jika ada selisih stok, tampilkan stok sistem, stok fisik, dan selisih sebelum konfirmasi, wajib input alasan. Selisih dicatat sebagai temuan audit (stok sistem, stok fisik, selisih, alasan, aktor, waktu). Owner meninjau dan menyetujui atau menolak penyesuaian.

4.13 SCR-K-21 Riwayat Transaksi dan Detail

| Atribut | Nilai |
|---------|-------|
| Priority | P0 |
| Role | Kasir |
| Route | /history |
| Type | Screen |
| Data source | /api/state |
| Available actions | Filter per tanggal, lihat detail transaksi |
| Validation | Tidak ada |
| Preconditions | Sesi aktif |
| Loading | Indikator saat memuat riwayat |
| Empty | "Belum ada transaksi" |
| Error | "Gagal memuat riwayat" |
| Success | Tampilkan daftar transaksi |
| Pending | Tidak berlaku |
| Desktop | Tabel riwayat dengan filter di atas |
| Tablet | Tabel riwayat dengan filter di atas |
| Mobile | Daftar kartu transaksi |

Catatan: Route /api/history tidak tersedia di backend; gunakan /api/state untuk riwayat.

4.14 Owner screens (SCR-O-01 to SCR-O-18)

Owner screens mengikuti pola yang sama dengan Kasir dengan tambahan:
- SCR-O-01/O-02 Dashboard Owner: omset tunai/QRIS, total penjualan, stok, selisih belum diselesaikan
- SCR-O-03 POS Owner: sama dengan SCR-K-05/K-06
- SCR-O-04 Manajemen Katalog: daftar produk, tombol tambah/edit/nonaktifkan
- SCR-O-05/O-06 Tambah/Edit Produk: form nama, harga, type, unit, status, foto
- SCR-O-07 Komposisi Paket: daftar paket dengan komponen, tombol tambah komponen
- SCR-O-08 Inventori dan Mutasi Stok: daftar stock_movement dengan filter
- SCR-O-09 Manajemen Akun: daftar kasir, tombol tambah/edit/nonaktifkan
- SCR-O-10 Koreksi Transaksi: daftar koreksi, tombol tambah koreksi
- SCR-O-11 Retur dan Refund: form retur dengan konfirmasi refund
- SCR-O-12 Rekonsiliasi QRIS: bandingkan POS vs merchant, catat selisih
- SCR-O-13 Pemeriksaan Selisih Stok: daftar discrepancy dengan status pending
- SCR-O-14 Approve/Reject Discrepancy: modal dengan input alasan keputusan
- SCR-O-15 Laporan Harian/Bulanan: filter periode, tampilkan omset tunai/QRIS/total
- SCR-O-16 Riwayat Shift: daftar shift dengan detail
- SCR-O-17 Backup/Recovery: tombol backup, restore, verifikasi
- SCR-O-18 Logout: aksi logout

Catatan: Owner dapat mengakses dashboard dan laporan ketika sedang memiliki shift aktif. Rekonsiliasi QRIS lintas transaksi hanya untuk owner. Kasir dapat mengunggah bukti QRIS transaksi sesuai kewenangannya (seller == session user).

4.15 P1 screens (SCR-P1-01, SCR-P1-02)

| Atribut | SCR-P1-01 Foto Produk | SCR-P1-02 Ekspor PDF |
|---------|----------------------|---------------------|
| Priority | P1 | P1 |
| Role | Owner | Owner |
| Route | /owner/catalog/:id/photo | /owner/reports |
| Type | Screen | Action |
| Data source | /api/catalog-photo-* | /api/report |
| Available actions | Unggah, ubah, hapus foto produk | Unduh laporan PDF |
| Validation | JPEG/PNG/WebP, max 5 MB, 32x32-2048x2048 | Tidak ada |
| Preconditions | Produk tersedia | Laporan P0 tersedia |
| Loading | Indikator saat mengunggah/mengunduh | Indikator saat menghasilkan PDF |
| Empty | "Belum ada foto" | Tidak ada laporan |
| Error | "File tidak valid", "Gagal mengunggah" | "Gagal menghasilkan PDF" |
| Success | Foto diperbarui, ditampilkan di katalog | PDF diunduh |
| Pending | Tidak berlaku | Tidak berlaku |

================================================================================
5. DESIGN SYSTEM REQUIREMENTS
================================================================================

- Design system konsisten: layout, tipografi, ikon, card, spacing, navigation, table, input, footer.
- Semua state utama harus tersedia: loading, empty, error, pending, success, shift aktif dan shift tidak aktif.
- Tombol utama tidak boleh terpotong pada semua viewport.
- Tidak ada scroll reset ketika kuantitas berubah di keranjang.
- Jangan mengganti seluruh desain hanya dengan kumpulan button dan card generik.
- Setiap layar harus dibandingkan dengan referensi Stitch pada state dan viewport setara.
- Visual acceptance harus disertai screenshot aktual aplikasi.
- Keberhasilan build atau automated test tidak membuktikan kesesuaian desain visual.

================================================================================
6. BRAND AND ASSETS
================================================================================

- Jangan menentukan brand identity baru secara sepihak.
- Gunakan logo dan aset Dimsum Mentai Cihuy yang tersedia.
- Jika aset belum tersedia, tandai sebagai "asset pending" dan gunakan placeholder generik.
- Tidak ada akses ke Google Stitch pada tahap ini.

================================================================================
7. HANDOFF NOTES
================================================================================

- Dokumen ini adalah acuan untuk Stage 5 Google Stitch.
- Tidak ada desain visual final pada tahap ini.
- Tidak ada akses ke Google Stitch.
- Tidak ada kode frontend yang dibuat.
- Semua layar P0 (39 screen) harus dicakup dalam desain Stitch.
- P1 screens (2 screen) dilakukan setelah P0 stabil.
- Cross-referensi dengan PRD.md dan SYSTEM_ARCHITECTURE.md untuk konsistensi aturan bisnis.
- Route /api/history tidak tersedia; gunakan /api/state untuk riwayat transaksi.
- Endpoint /api/stock-discrepancy-review adalah PROPOSED NEW ENDPOINT.

--- Akhir dokumen STITCH_DESIGN_BRIEF.md versi 1.1 Draft ---
