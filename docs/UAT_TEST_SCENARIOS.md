# Skenario UAT Final — Dimsum Mentai Cihuy Web

Dokumen ini adalah skenario pengujian pengguna nyata (Owner dan Kasir) untuk seluruh fitur F0–F8. **Actual result, PASS/FAIL, evidence, dan catatan pengguna harus diisi oleh penguji**; dokumen ini tidak mengisi hasil UAT otomatis dan tidak menyatakan persetujuan.

## Informasi lingkungan

| Item | Nilai |
|---|---|
| Frontend | http://localhost:5184 (desktop) / http://<IP-PC>:5184 (mobile, Wi-Fi sama) |
| Backend | http://127.0.0.1:8791 (loopback; diakses lewat proxy frontend) |
| Database UAT | `.local/uat/uat-final.sqlite` (terisolasi, bukan database operasional) |
| Akun Owner | `owner` / `owner_pass_test_fixture_2026` |
| Akun Kasir | `kasir` / `kasir_pass_test_fixture_2026` |

Data sintetis awal: 10 produk (3 berfoto), 1 shift tertutup dengan 1 kiriman multi-item, 3 transaksi (Tunai, QRIS dengan bukti, Kombinasi), dan 1 discrepancy pending pada produk Dimsum Udang.

---

## F0–F1 — Autentikasi, Sesi, RBAC, Akun

### UAT-AUTH-01 — Login Owner
- **ID**: UAT-AUTH-01
- **Requirement PRD**: FR-AUTH-001, FR-RBAC-001
- **Role pengguna**: Owner
- **Prasyarat**: Aplikasi berjalan; database UAT terisi; belum login.
- **Langkah pengujian**:
  1. Buka URL frontend.
  2. Isi Username `owner` dan kata sandi.
  3. Klik **Masuk**.
  4. Amati halaman yang muncul.
- **Input**: Username `owner`, password `owner_pass_test_fixture_2026`.
- **Expected result**: Login berhasil, diarahkan ke dashboard Owner, nama/role Owner terlihat, tidak ada error.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-AUTH-02 — Login Kasir
- **ID**: UAT-AUTH-02
- **Requirement PRD**: FR-AUTH-001, FR-RBAC-001
- **Role pengguna**: Kasir
- **Prasyarat**: Aplikasi berjalan; akun Kasir aktif.
- **Langkah pengujian**:
  1. Logout dari akun sebelumnya atau buka jendela privat.
  2. Buka URL frontend.
  3. Isi Username `kasir` dan kata sandi.
  4. Klik **Masuk**.
- **Input**: Username `kasir`, password `kasir_pass_test_fixture_2026`.
- **Expected result**: Login berhasil, diarahkan ke dashboard Kasir, menu Kasir tampil.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-AUTH-03 — Sesi Bertahan Setelah Refresh
- **ID**: UAT-AUTH-03
- **Requirement PRD**: FR-AUTH-002
- **Role pengguna**: Owner dan Kasir
- **Prasyarat**: Sudah login.
- **Langkah pengujian**:
  1. Setelah login, tekan F5 / refresh browser.
  2. Amati apakah diminta login ulang atau tetap di halaman.
- **Input**: Refresh browser.
- **Expected result**: Sesi valid tetap dipertahankan; tidak diarahkan ke login selama sesi berlaku.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-AUTH-04 — Logout dan Pencabutan Sesi
- **ID**: UAT-AUTH-04
- **Requirement PRD**: FR-AUTH-003
- **Role pengguna**: Owner dan Kasir
- **Prasyarat**: Sudah login.
- **Langkah pengujian**:
  1. Klik **Keluar** di sidebar/menu.
  2. Konfirmasi dialog logout.
  3. Coba buka kembali halaman dashboard melalui URL langsung.
- **Input**: Klik Keluar → konfirmasi.
- **Expected result**: Diarahkan ke halaman login; membuka URL dashboard langsung tidak menampilkan data tanpa login.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-RBAC-01 — Kasir Tidak Dapat Mengakses Halaman Owner
- **ID**: UAT-RBAC-01
- **Requirement PRD**: FR-RBAC-001, NFR-SEC-002
- **Role pengguna**: Kasir
- **Prasyarat**: Login sebagai Kasir.
- **Langkah pengujian**:
  1. Coba buka URL `/owner/catalog`, `/owner/reports`, `/owner/backup` secara langsung.
  2. Amati respons yang muncul.
- **Input**: URL halaman Owner.
- **Expected result**: Akses ditolak/diarahkan ke halaman yang diizinkan; tidak ada data Owner yang tampil.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-ACCT-01 — Manajemen Akun Kasir
- **ID**: UAT-ACCT-01
- **Requirement PRD**: FR-ACCOUNT-001
- **Role pengguna**: Owner
- **Prasyarat**: Login sebagai Owner.
- **Langkah pengujian**:
  1. Buka menu **Akun Kasir**.
  2. Tambah akun kasir baru (nama unik), atur status aktif/nonaktif.
  3. Ubah kata sandi akun tersebut.
  4. Coba nonaktifkan akun yang sedang memiliki shift aktif.
- **Input**: Nama akun uji baru, password sementara, status aktif/nonaktif.
- **Expected result**: Akun baru dapat dibuat; perubahan status/password berlaku; akun dengan shift aktif tidak dapat dinonaktifkan dan pesan error jelas.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

---

## F2 — Dashboard

### UAT-DASH-01 — Dashboard Owner
- **ID**: UAT-DASH-01
- **Requirement PRD**: FR-DASH-002
- **Role pengguna**: Owner
- **Prasyarat**: Login Owner.
- **Langkah pengujian**:
  1. Buka menu **Dashboard**.
  2. Amati ringkasan penjualan, stok, discrepancy, dan status shift.
- **Input**: Tanpa input.
- **Expected result**: Ringkasan tampil sesuai data UAT; discrepancy pending terlihat; tidak ada loading tanpa akhir.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-DASH-02 — Dashboard Kasir
- **ID**: UAT-DASH-02
- **Requirement PRD**: FR-DASH-001
- **Role pengguna**: Kasir
- **Prasyarat**: Login Kasir.
- **Langkah pengujian**:
  1. Buka menu **Dashboard**.
  2. Amati status shift aktif/tidak aktif dan pintasan transaksi.
- **Input**: Tanpa input.
- **Expected result**: Status shift terlihat; pintasan Buka Shift / Terima Kiriman / Catat Penjualan / Tutup Shift tersedia sesuai kondisi.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

---

## F3 — Katalog, Foto Produk, Shift, Kiriman, Inventori

### UAT-CAT-01 — Owner Menambah Produk
- **ID**: UAT-CAT-01
- **Requirement PRD**: FR-CATALOG-001
- **Role pengguna**: Owner
- **Prasyarat**: Login Owner; kategori tersedia.
- **Langkah pengujian**:
  1. Buka menu **Produk**.
  2. Isi Nama produk, Harga, Tipe, Unit, Mode stok, dan Kategori.
  3. Klik **Tambah Produk**.
  4. Cari produk baru di Daftar Produk.
- **Input**: Contoh: Nama `Dimsum Uji UAT`, Harga `21000`, Tipe `Eceran`, Unit `porsi`, Mode stok `Independent`, Kategori `Dimsum`.
- **Expected result**: Produk tersimpan dan muncul di daftar; harga tampil format Rupiah.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-CAT-02 — Owner Mengubah Produk dan Status Aktif
- **ID**: UAT-CAT-02
- **Requirement PRD**: FR-CATALOG-001
- **Role pengguna**: Owner
- **Prasyarat**: Ada produk uji dari UAT-CAT-01.
- **Langkah pengujian**:
  1. Klik **Ubah** pada produk uji.
  2. Ubah harga dan/atau status aktif.
  3. Simpan.
- **Input**: Harga baru `22000`; status nonaktif/aktif.
- **Expected result**: Perubahan tersimpan; produk nonaktif tidak tampil sebagai produk dapat dijual di POS.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-CAT-03 — Komposisi Paket
- **ID**: UAT-CAT-03
- **Requirement PRD**: FR-CATALOG-001, FR-EXT-INV-001
- **Role pengguna**: Owner
- **Prasyarat**: Ada produk paket dan komponen independent aktif.
- **Langkah pengujian**:
  1. Buka bagian **Komposisi Paket**.
  2. Pilih paket dan komponen, isi jumlah, klik **Tambah Komposisi**.
  3. Amati daftar komposisi.
- **Input**: Paket `Dimsum Mentai`, komponen `Stok Gabungan Dimsum`, jumlah `8`.
- **Expected result**: Komposisi tersimpan dan tampil; paket dapat dihitung ketersediaannya di POS.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-PHOTO-01 — Owner Mengunggah Foto Produk
- **ID**: UAT-PHOTO-01
- **Requirement PRD**: FR-PHOTO-001
- **Role pengguna**: Owner
- **Prasyarat**: Produk non-internal tanpa foto tersedia (mis. `Dimsum Mentai Keju`); file JPEG/PNG/WebP ≤5 MB, ≤2048×2048.
- **Langkah pengujian**:
  1. Buka menu **Produk**.
  2. Klik tombol **Foto** pada produk tanpa foto.
  3. Klik **Unggah Foto** dan pilih file gambar valid.
  4. Amati pesan dan thumbnail.
- **Input**: File PNG/JPEG valid.
- **Expected result**: Upload berhasil, pesan sukses tampil, foto produk tersimpan dan terlihat pada dialog.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-PHOTO-02 — Owner Mengganti Foto Produk
- **ID**: UAT-PHOTO-02
- **Requirement PRD**: FR-PHOTO-001
- **Role pengguna**: Owner
- **Prasyarat**: Produk sudah memiliki foto.
- **Langkah pengujian**:
  1. Klik **Foto** pada produk berfoto.
  2. Klik **Ganti Foto**, pilih file gambar lain.
  3. Amati thumbnail dan pesan.
- **Input**: File gambar valid berbeda.
- **Expected result**: Foto lama diganti; file lama tidak lagi dapat diakses lewat URL publik; foto baru tampil.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-PHOTO-03 — Owner Menghapus Foto Produk
- **ID**: UAT-PHOTO-03
- **Requirement PRD**: FR-PHOTO-001
- **Role pengguna**: Owner
- **Prasyarat**: Produk memiliki foto.
- **Langkah pengujian**:
  1. Klik **Foto** pada produk berfoto.
  2. Klik **Hapus Foto**.
  3. Amati perubahan pada dialog dan daftar produk.
- **Input**: Klik Hapus Foto.
- **Expected result**: Foto terhapus; produk kembali menampilkan placeholder; URL foto lama tidak dapat diakses.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-PHOTO-04 — Foto Produk dan Placeholder Tampil di POS
- **ID**: UAT-PHOTO-04
- **Requirement PRD**: FR-PHOTO-001, FR-POS-001
- **Role pengguna**: Kasir
- **Prasyarat**: Ada minimal satu produk berfoto dan satu produk tanpa foto; shift aktif.
- **Langkah pengujian**:
  1. Login Kasir dan buka **Catat Penjualan** / POS.
  2. Amati kartu produk berfoto (`Dimsum Mentai`, `Es Teh Manis`, `Dimsum Ayam`).
  3. Amati kartu produk tanpa foto (mis. `Dimsum Mentai Keju`).
- **Input**: Tanpa input.
- **Expected result**: Produk berfoto menampilkan gambar; produk tanpa foto menampilkan placeholder ikon gambar; tidak ada gambar rusak.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-PHOTO-05 — Kasir Tidak Dapat Mengubah Foto Produk
- **ID**: UAT-PHOTO-05
- **Requirement PRD**: FR-PHOTO-001, FR-RBAC-001
- **Role pengguna**: Kasir
- **Prasyarat**: Login Kasir.
- **Langkah pengujian**:
  1. Buka menu POS/Katalog.
  2. Pastikan tidak ada tombol unggah/ganti/hapus foto produk.
  3. (Opsional teknis) coba panggil endpoint upload/delete foto dengan sesi Kasir.
- **Input**: Upaya akses endpoint foto produk.
- **Expected result**: Tidak ada kontrol UI untuk Kasir; endpoint mengembalikan 403.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-SHIFT-01 — Buka Shift
- **ID**: UAT-SHIFT-01
- **Requirement PRD**: FR-SHIFT-001
- **Role pengguna**: Kasir
- **Prasyarat**: Tidak ada shift aktif; login Kasir.
- **Langkah pengujian**:
  1. Buka menu **Buka Shift**.
  2. Isi slot, kas awal, dan hitungan stok fisik untuk produk independent.
  3. Klik **Buka Shift**.
- **Input**: Slot `Pagi`, kas awal `150000`, stok fisik sesuai kondisi.
- **Expected result**: Shift terbuka; dashboard menampilkan shift aktif milik Kasir; transaksi POS dapat dimulai.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-SHIFT-02 — Terima Kiriman Multi-item
- **ID**: UAT-SHIFT-02
- **Requirement PRD**: FR-INV-001, FR-EXT-DEL-001
- **Role pengguna**: Kasir
- **Prasyarat**: Shift aktif; kiriman dari Owner tersedia.
- **Langkah pengujian**:
  1. Buka menu **Terima Kiriman Stok**.
  2. Tambahkan minimal dua item kiriman dengan jumlah.
  3. Kirim dan amati referensi kiriman otomatis.
- **Input**: Contoh: `Es Teh Manis` 12 gelas, `Dimsum Ayam` 6 porsi.
- **Expected result**: Kiriman tercatat; referensi otomatis tampil; stok bertambah; riwayat kiriman memuat data.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-INV-01 — Inventori dan Mutasi Stok
- **ID**: UAT-INV-01
- **Requirement PRD**: FR-INV-002, FR-EXT-INV-003
- **Role pengguna**: Owner dan Kasir
- **Prasyarat**: Ada transaksi, kiriman, dan discrepancy.
- **Langkah pengujian**:
  1. Buka menu **Inventori**.
  2. Amati saldo buku, pending, projected, safe, dan status tiap produk.
  3. Buka riwayat mutasi stok.
- **Input**: Tanpa input.
- **Expected result**: Saldo konsisten dengan transaksi/kiriman; mutasi memuat aktor, waktu, referensi, dan alasan.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

---

## F4 — POS, Pembayaran, Idempotency, Recovery

### UAT-POS-01 — Penjualan Tunai Multi-item
- **ID**: UAT-POS-01
- **Requirement PRD**: FR-POS-001, FR-POS-002, FR-POS-003, FR-PAY-001
- **Role pengguna**: Kasir
- **Prasyarat**: Shift aktif; stok cukup.
- **Langkah pengujian**:
  1. Buka **Catat Penjualan**.
  2. Tambahkan dua produk ke keranjang (mis. `Dimsum Mentai` 1, `Es Teh Manis` 2).
  3. Pilih **Tunai**, isi nominal diterima di atas total.
  4. Konfirmasi pembayaran.
- **Input**: Total sesuai harga; uang diterima `50000`.
- **Expected result**: Transaksi tersimpan; kembalian benar; stok berkurang; struk/ringkasan tampil.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-POS-02 — Penjualan QRIS dan Unggah Bukti
- **ID**: UAT-POS-02
- **Requirement PRD**: FR-PAY-002, FR-RECON-001
- **Role pengguna**: Kasir
- **Prasyarat**: Shift aktif.
- **Langkah pengujian**:
  1. Tambahkan produk ke keranjang.
  2. Pilih **QRIS**.
  3. Konfirmasi pembayaran.
  4. Unggah bukti pembayaran QRIS (foto/screenshot valid ≤5 MB).
- **Input**: Produk `Es Teh Manis` 1; foto bukti JPEG/PNG valid.
- **Expected result**: Transaksi QRIS tersimpan; bukti tersimpan; status bukti `menunggu`; bukti dapat diunduh Owner.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-POS-03 — Pembayaran Kombinasi Tunai–QRIS
- **ID**: UAT-POS-03
- **Requirement PRD**: FR-PAY-003
- **Role pengguna**: Kasir
- **Prasyarat**: Shift aktif.
- **Langkah pengujian**:
  1. Tambahkan produk ke keranjang.
  2. Pilih **Kombinasi**.
  3. Isi nominal tunai dan QRIS; pastikan jumlah sama dengan total.
  4. Konfirmasi.
- **Input**: Total `30000`; tunai `12000`; QRIS `18000`.
- **Expected result**: Transaksi tersimpan sebagai Kombinasi; nominal tunai/QRIS tercatat benar; stok berkurang.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-POS-04 — Idempotency / Tidak Ada Transaksi Ganda
- **ID**: UAT-POS-04
- **Requirement PRD**: FR-PEND-001, NFR-DI-001
- **Role pengguna**: Kasir
- **Prasyarat**: Shift aktif; POS terbuka.
- **Langkah pengujian**:
  1. Tambahkan produk ke keranjang dan siapkan pembayaran.
  2. Klik tombol bayar dua kali cepat, atau kirim ulang setelah gangguan jaringan.
  3. Periksa riwayat transaksi.
- **Input**: Satu transaksi yang sama dengan idempotency key sama.
- **Expected result**: Hanya satu transaksi tercatat; tidak ada duplikasi stok/penjualan.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-POS-05 — Pemulihan Transaksi Pending
- **ID**: UAT-POS-05
- **Requirement PRD**: FR-PEND-001, BUG-04
- **Role pengguna**: Kasir
- **Prasyarat**: Shift aktif; ada mekanisme pending journal.
- **Langkah pengujian**:
  1. Mulai transaksi lalu putuskan koneksi / tutup tab sebelum respons sukses.
  2. Buka kembali aplikasi dalam sesi yang sama.
  3. Amati apakah transaksi pending dapat dilanjutkan/dipulihkan tanpa duplikasi.
- **Input**: Gangguan jaringan simulatif.
- **Expected result**: Status pending jelas; percobaan ulang dengan key sama tidak membuat transaksi ganda; data dapat dipulihkan.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

---

## F5 — Tutup Shift, Discrepancy, Koreksi, Refund

### UAT-SHIFT-03 — Tutup Shift dengan Selisih Stok
- **ID**: UAT-SHIFT-03
- **Requirement PRD**: FR-SHIFT-002, BUG-10
- **Role pengguna**: Kasir
- **Prasyarat**: Shift aktif; ada stok fisik berbeda dari sistem.
- **Langkah pengujian**:
  1. Buka menu **Tutup Shift**.
  2. Isi hitungan fisik yang berbeda untuk salah satu produk.
  3. Isi alasan selisih, lalu konfirmasi.
- **Input**: Selisih stok fisik (mis. `-2`) dan alasan.
- **Expected result**: Peringatan selisih tampil; penutupan tercatat; discrepancy masuk status `pending`; tidak ada penyesuaian otomatis tanpa persetujuan.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-DISC-01 — Owner Menangani Discrepancy (Recount/Approve/Reject)
- **ID**: UAT-DISC-01
- **Requirement PRD**: FR-EXT-DISC-001, BUG-10
- **Role pengguna**: Owner
- **Prasyarat**: Ada discrepancy pending (data sintetis atau dari UAT-SHIFT-03).
- **Langkah pengujian**:
  1. Buka menu **Selisih Stok** / discrepancy.
  2. Pilih kasus pending.
  3. Lakukan recount, lalu setujui atau tolak dengan alasan.
- **Input**: Alasan keputusan; hasil recount bila dipilih.
- **Expected result**: Keputusan tercatat dengan aktor/waktu; approval membuat koreksi stok; rejection tidak membuat koreksi; riwayat keputusan tersedia.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-CORR-01 — Koreksi, Retur, dan Refund
- **ID**: UAT-CORR-01
- **Requirement PRD**: FR-CORRECTION-001, FR-RETURN-001
- **Role pengguna**: Owner
- **Prasyarat**: Ada transaksi aktif yang dapat dikoreksi.
- **Langkah pengujian**:
  1. Buka menu **Koreksi**.
  2. Pilih transaksi, item, jumlah retur, alasan, dan metode refund.
  3. Simpan koreksi.
  4. Periksa stok dan riwayat transaksi.
- **Input**: Retur 1 item, alasan `Retur UAT`, refund Tunai/penyesuaian.
- **Expected result**: Koreksi tercatat; stok kembali sesuai arah retur; refund tercatat; transaksi asli tetap dapat diaudit.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

---

## F6 — Riwayat, Laporan, Rekonsiliasi, Backup

### UAT-HIST-01 — Riwayat dan Detail Transaksi
- **ID**: UAT-HIST-01
- **Requirement PRD**: FR-HISTORY-001
- **Role pengguna**: Owner dan Kasir
- **Prasyarat**: Ada transaksi di shift terkait.
- **Langkah pengujian**:
  1. Buka menu **Riwayat Transaksi**.
  2. Terapkan filter tanggal/shift.
  3. Buka detail salah satu transaksi.
  4. Ulangi sebagai Kasir dan pastikan hanya transaksi miliknya yang terlihat.
- **Input**: Filter tanggal/shift.
- **Expected result**: Daftar dan detail transaksi tampil; total, item, pembayaran, dan bukti sesuai; Kasir tidak melihat transaksi kasir lain.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-HIST-02 — Riwayat Shift
- **ID**: UAT-HIST-02
- **Requirement PRD**: FR-HISTORY-001
- **Role pengguna**: Owner dan Kasir
- **Prasyarat**: Ada shift tertutup.
- **Langkah pengujian**:
  1. Buka menu **Riwayat Shift**.
  2. Pilih salah satu shift.
  3. Amati ringkasan kas, penjualan, dan selisih.
- **Input**: Tanpa input.
- **Expected result**: Ringkasan shift sesuai transaksi dan penutupan; detail dapat dibuka.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-REP-01 — Laporan Harian
- **ID**: UAT-REP-01
- **Requirement PRD**: FR-REPORT-001
- **Role pengguna**: Owner
- **Prasyarat**: Ada transaksi pada tanggal yang dipilih.
- **Langkah pengujian**:
  1. Buka menu **Laporan**.
  2. Pilih tanggal `2026-12-15` (data sintetis) atau tanggal transaksi UAT.
  3. Klik **Muat laporan**.
  4. Bandingkan total dengan riwayat transaksi.
- **Input**: Tanggal laporan.
- **Expected result**: Total bruto, tunai, QRIS, refund, bersih, jumlah transaksi, dan rincian produk sesuai data.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-REP-02 — Laporan Bulanan dan Filter
- **ID**: UAT-REP-02
- **Requirement PRD**: FR-REPORT-001
- **Role pengguna**: Owner
- **Prasyarat**: Ada transaksi pada periode bulan yang dipilih.
- **Langkah pengujian**:
  1. Pada menu Laporan, pilih mode **Periode**.
  2. Isi periode `2026-12` (atau bulan transaksi UAT).
  3. Muat laporan; coba juga filter shift.
- **Input**: Periode `2026-12`; filter shift opsional.
- **Expected result**: Laporan bulanan tampil; filter mengubah hasil sesuai data; angka konsisten dengan laporan harian.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-REP-03 — Unduh PDF Laporan
- **ID**: UAT-REP-03
- **Requirement PRD**: FR-REPORT-002
- **Role pengguna**: Owner
- **Prasyarat**: Login Owner; laporan sudah dimuat.
- **Langkah pengujian**:
  1. Buka menu **Laporan** dan muat laporan yang berisi transaksi.
  2. Klik **Unduh PDF**.
  3. Buka file PDF yang terunduh.
- **Input**: Filter laporan yang sama dengan tampilan.
- **Expected result**: File PDF terunduh; berisi angka yang sama dengan laporan; format Rupiah/WIB; halaman tidak terpotong; laporan kosong tetap menghasilkan PDF valid.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-REP-04 — PDF Tidak Dapat Diunduh Kasir
- **ID**: UAT-REP-04
- **Requirement PRD**: FR-REPORT-002, FR-RBAC-001
- **Role pengguna**: Kasir
- **Prasyarat**: Login Kasir.
- **Langkah pengujian**:
  1. Buka menu laporan (jika tampil) atau coba endpoint PDF dengan sesi Kasir.
  2. Amati respons.
- **Input**: Upaya unduh PDF sebagai Kasir.
- **Expected result**: Akses ditolak (403) dan tidak ada PDF yang terunduh.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-REP-05 — Grafik Laporan Owner
- **ID**: UAT-REP-05
- **Requirement PRD**: FR-REPORT-001 (visualisasi laporan)
- **Role pengguna**: Owner
- **Prasyarat**: Login Owner; ada transaksi pada periode uji.
- **Langkah pengujian**:
  1. Buka menu **Laporan**, muat laporan harian (mis. `2026-12-15`) dan amati lima grafik: tren penjualan per jam, bruto vs net, komposisi pembayaran, produk terlaris, jumlah transaksi.
  2. Ganti ke laporan bulanan `2026-12`; amati tren dan jumlah transaksi berubah menjadi agregasi per hari.
  3. Muat periode kosong (mis. `2025-01-01`); amati empty state grafik.
  4. Ulangi tampilan pada desktop 1280/1440px dan mobile 320/390px; periksa tooltip, legenda, format Rupiah/WIB, dan tidak ada overflow.
- **Input**: Filter tanggal/bulan; viewport desktop/tablet/mobile.
- **Expected result**: Grafik sesuai angka ringkasan (bruto, net, tunai aktual, QRIS, refund, jumlah transaksi); kombinasi dialokasikan per komponen; produk terlaris menampilkan nama, kuantitas bruto, nilai; periode kosong menampilkan pesan jelas; tidak ada overflow.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-REP-06 — Grafik dan Desain PDF Laporan
- **ID**: UAT-REP-06
- **Requirement PRD**: FR-REPORT-002 (visualisasi PDF)
- **Role pengguna**: Owner
- **Prasyarat**: Login Owner; laporan berisi data dan laporan dengan halaman panjang/multipage.
- **Langkah pengujian**:
  1. Pada laporan bulanan berisi data, klik **Unduh PDF**, buka dan periksa halaman 1–2.
  2. Periksa logo/identitas brand, KPI cards, lima grafik, tabel rincian produk, tabel koreksi/refund, filter aktif, dan nomor halaman.
  3. Uji PDF dengan banyak item/refund dan pastikan header tabel berulang, teks terbungkus, tidak terpotong/overlap.
  4. Uji laporan kosong: PDF valid dengan pesan "Data kosong".
- **Input**: Periode berisi data, periode dengan refund, periode kosong.
- **Expected result**: PDF A4 multipage valid; KPI cards dan grafik konsisten dengan laporan; tidak ada clipping/overlap; header tabel berulang; laporan kosong valid; Kasir tidak dapat mengunduh.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-RECON-01 — Rekonsiliasi QRIS
- **ID**: UAT-RECON-01
- **Requirement PRD**: FR-RECON-001
- **Role pengguna**: Owner
- **Prasyarat**: Ada transaksi QRIS pada periode terpilih.
- **Langkah pengujian**:
  1. Buka menu **Rekonsiliasi QRIS**.
  2. Pilih periode/bulan.
  3. Masukkan total QRIS merchant dan catatan, simpan.
  4. Amati selisih dan riwayat rekonsiliasi.
- **Input**: Total merchant sesuai/selisih dari POS; catatan.
- **Expected result**: Perbandingan POS vs merchant tampil; selisih dihitung benar; riwayat tersimpan.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-BACKUP-01 — Buat dan Verifikasi Backup
- **ID**: UAT-BACKUP-01
- **Requirement PRD**: FR-BACKUP-001, NFR-BACKUP-001
- **Role pengguna**: Owner
- **Prasyarat**: Login Owner; database UAT berisi data dan foto.
- **Langkah pengujian**:
  1. Buka menu **Backup/Recovery**.
  2. Klik **Buat Backup**.
  3. Catat hasil integrity check dan jumlah foto.
  4. Jalankan verifikasi backup.
- **Input**: Aksi create lalu verify.
- **Expected result**: Backup terbuat; integrity check `ok`; manifest mencatat foto produk dan bukti QRIS; verifikasi sukses.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-BACKUP-02 — Restore ke Target Terisolasi
- **ID**: UAT-BACKUP-02
- **Requirement PRD**: FR-BACKUP-001, NFR-BACKUP-001
- **Role pengguna**: Owner
- **Prasyarat**: Sudah ada backup dari UAT-BACKUP-01.
- **Langkah pengujian**:
  1. Di menu Backup/Recovery, pilih backup.
  2. Jalankan restore ke target terisolasi (bukan database aktif).
  3. Periksa smoke check dan data hasil restore.
- **Input**: Backup path; target path baru.
- **Expected result**: Restore berhasil ke target terpisah; smoke check `ok`; data transaksi, stok, foto produk, dan bukti QRIS sesuai backup; database aktif tidak berubah.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-BACKUP-03 — Data Bertahan Setelah Restart
- **ID**: UAT-BACKUP-03
- **Requirement PRD**: FR-BACKUP-001, NFR-REL-001
- **Role pengguna**: Owner dan Kasir
- **Prasyarat**: Aplikasi berjalan dengan database UAT; ada data transaksi, foto, dan bukti.
- **Langkah pengujian**:
  1. Hentikan backend lalu jalankan kembali dengan database UAT yang sama.
  2. Login ulang Owner dan Kasir.
  3. Periksa transaksi, laporan, foto produk, dan bukti QRIS.
- **Input**: Restart proses aplikasi (bukan reset database).
- **Expected result**: Semua data tetap tersedia; foto produk dan bukti QRIS tetap dapat diakses; tidak ada data hilang.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

---

## F7–F8 — Integrasi, Responsivitas, Error Handling

### UAT-RESP-01 — Tampilan Desktop, Tablet, Mobile
- **ID**: UAT-RESP-01
- **Requirement PRD**: NFR-RESP-001
- **Role pengguna**: Owner dan Kasir
- **Prasyarat**: Aplikasi dapat diakses dari desktop dan perangkat mobile pada Wi-Fi yang sama.
- **Langkah pengujian**:
  1. Buka login, dashboard, katalog, POS, dan laporan di desktop (≥1024px).
  2. Buka di tablet/mobile (≤768px / ≤390px).
  3. Periksa navigasi drawer, modal, tabel, form, dan tombol utama.
- **Input**: Berbagai ukuran viewport/perangkat.
- **Expected result**: Tidak ada kontrol utama terpotong; tidak ada overflow horizontal; tombol dan form dapat digunakan.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

### UAT-ERR-01 — Pesan Error dan Loading
- **ID**: UAT-ERR-01
- **Requirement PRD**: NFR-ERR-001, NFR-USAB-001, FR-AUTH-001
- **Role pengguna**: Owner dan Kasir
- **Prasyarat**: Aplikasi berjalan.
- **Langkah pengujian**:
  1. Coba login dengan password salah.
  2. Coba submit form kosong/tidak valid.
  3. Amati tampilan loading, error, dan tombol coba lagi.
- **Input**: Kredensial salah; form kosong; aksi valid.
- **Expected result**: Pesan error jelas dan dapat ditindaklanjuti; loading berhenti; tidak ada layar tertahan tanpa umpan balik.
- **Actual result**: ______________________________________________
- **PASS/FAIL**: [ ] PASS  [ ] FAIL
- **Evidence**: ______________________________________________
- **Catatan pengguna**: ______________________________________________

---

## Matriks Ringkas Requirement → Skenario

| Requirement | Skenario utama |
|---|---|
| FR-AUTH-001/002/003 | UAT-AUTH-01..04 |
| FR-RBAC-001 | UAT-RBAC-01, UAT-PHOTO-05, UAT-REP-04 |
| FR-DASH-001/002 | UAT-DASH-01/02 |
| FR-SHIFT-001/002 | UAT-SHIFT-01/03 |
| FR-INV-001/002 | UAT-SHIFT-02, UAT-INV-01 |
| FR-POS-001/002/003 | UAT-POS-01/02/03, UAT-PHOTO-04 |
| FR-PAY-001/002/003/004 | UAT-POS-01/02/03 |
| FR-PEND-001 | UAT-POS-04/05 |
| FR-CATALOG-001 | UAT-CAT-01/02/03 |
| FR-PHOTO-001 | UAT-PHOTO-01..05 |
| FR-CORRECTION-001, FR-RETURN-001 | UAT-CORR-01 |
| FR-RECON-001 | UAT-POS-02, UAT-RECON-01 |
| FR-HISTORY-001 | UAT-HIST-01/02 |
| FR-REPORT-001/002 | UAT-REP-01..06 |
| FR-ACCOUNT-001 | UAT-ACCT-01 |
| FR-BACKUP-001 | UAT-BACKUP-01..03 |
| NFR-SEC-001..007 | UAT-AUTH-01..04, UAT-RBAC-01, UAT-PHOTO-05, UAT-REP-04 |
| NFR-RESP-001 | UAT-RESP-01 |
| NFR-DI-001 | UAT-POS-04, UAT-CORR-01, UAT-BACKUP-01/02 |
| NFR-ERR-001 | UAT-ERR-01 |

**Catatan**: Status UAT final hanya dapat diisi setelah pengujian pengguna nyata. Dokumen ini tidak menyatakan persetujuan bisnis, akademik, atau mitra.
