# PROJECT SCOPE — Dimsum Mentai Cihuy Web

| Atribut | Keterangan |
| --- | --- |
| Versi | 1.0 (Draft) |
| Status | Usulan untuk validasi tim dan dosen |
| Jenis proyek | Capstone — Sistem POS dan manajemen inventori |
| Mitra | UMKM Dimsum Mentai Cihuy |
| Platform target | Responsive web application |
| Teknologi frontend target | React (TypeScript direkomendasikan) |
| Cakupan implementasi | Satu cabang |
| Pendekatan | Migrasi dari aplikasi Native Android existing |

## 1. Latar Belakang

Berdasarkan Laporan Capstone Pertemuan 9, proses pencatatan penjualan, stok, serah terima shift, dan penyusunan laporan Dimsum Mentai Cihuy masih dilakukan secara manual menggunakan buku. Pembayaran QRIS tercatat pada aplikasi merchant terpisah sehingga rekonsiliasi pembayaran masih membutuhkan pencatatan dan pemeriksaan manual.

Tiga kandidat masalah yang teridentifikasi adalah:

1. Kesalahan pencatatan dan perhitungan transaksi yang dapat menimbulkan kerugian.
2. Kesulitan memperoleh data stok secara real-time dan serah terima stok antar shift tanpa validasi sistem.
3. Pencatatan transaksi berulang karena belum tersedia sistem POS terintegrasi.

Proyek versi web mempertahankan permasalahan bisnis tersebut dan mengubah platform implementasi dari Native Android menjadi web responsif. Perubahan platform perlu diselaraskan dengan dokumen Capstone dan dikonfirmasi kepada tim serta dosen apabila judul atau ruang lingkup sebelumnya telah disetujui.

## 2. Tujuan Proyek

- Mendigitalisasi pencatatan transaksi penjualan dan mengotomatisasi perhitungan nominal.
- Mengintegrasikan data penjualan, stok, shift, dan laporan dalam satu sistem terpusat.
- Membantu kasir melakukan transaksi secara efisien dan mengurangi risiko kesalahan input.
- Membantu owner memperoleh informasi penjualan dan stok serta menyusun laporan bulanan dengan mudah.
- Mendukung akses melalui browser pada HP, tablet, dan laptop tanpa instalasi APK.

## 3. Batasan Implementasi

- Implementasi awal hanya untuk satu cabang, meskipun mitra memiliki empat unit usaha menurut laporan Capstone.
- Sistem digunakan oleh pengguna internal usaha, bukan pelanggan umum.
- Operasional mencakup dua shift: pagi (08.00–14.00) dan sore (14.00–22.00), dengan satu kasir aktif per shift sebagai asumsi operasional versi awal.
- Bahasa antarmuka adalah bahasa Indonesia; nilai uang menggunakan format rupiah dengan pemisah ribuan, misalnya Rp25.000.
- Sistem berbasis web responsif dan membutuhkan koneksi ke server untuk transaksi. Tidak ada jaminan transaksi offline pada versi awal.
- Repository Android tetap dipertahankan sebagai referensi fungsional. Penggunaan kembali backend, database, dan pengujian ditentukan melalui audit teknis; tidak diasumsikan kompatibel sebelum diverifikasi.
- Tidak ada migrasi data produksi atau perubahan pada repository Android dalam tahap penetapan scope ini.

## 4. Pengguna dan Tanggung Jawab

| Role | Tanggung jawab dalam sistem |
| --- | --- |
| Owner | Memantau penjualan, stok, laporan, dan shift; mengakses fungsi pengelolaan sesuai hak akses yang ditetapkan. |
| Admin | Mengelola produk, kategori, harga, foto produk, stok, dan akun pengguna sesuai hak akses. |
| Kasir | Membuka shift, melayani transaksi, menerima pembayaran, melihat struk, mencatat stok sesuai kewenangan, dan menutup shift. |

Owner dan karyawan/kasir adalah aktor yang tercantum dalam laporan. Admin merupakan role aplikasi yang diusulkan berdasarkan cakupan proyek existing, bukan jabatan tambahan yang dinyatakan oleh mitra. Kasir pagi dan kasir sore menggunakan role Kasir dengan akun masing-masing; tidak perlu role baru hanya untuk membedakan shift. Hak akses terperinci, termasuk akses POS oleh owner dan siapa yang boleh mengoreksi stok, ditetapkan pada PRD setelah audit.

## 5. Ruang Lingkup Fungsional (In Scope)

Prioritas: P0 = kebutuhan inti versi pertama; P1 = kelengkapan versi web setelah P0 stabil. Prioritas tidak menghapus fitur existing; kesesuaian akhir diperiksa pada tahap audit dan PRD.

| ID | Modul | Cakupan | Prioritas |
| --- | --- | --- | --- |
| S01 | Autentikasi dan otorisasi | Login, logout, pembatasan akses berdasarkan role, pengelolaan akun sesuai kewenangan. | P0 |
| S02 | Master produk | Pengelolaan nama, kategori, harga, status produk, konfigurasi penjualan eceran/paket, dan keterkaitan produk dengan stok. | P0 |
| S03 | Point of Sale | Katalog, keranjang, kuantitas, subtotal, total, konfirmasi transaksi, dan pencatatan penjualan eceran/paket. | P0 |
| S04 | Pembayaran | Tunai, QRIS dengan konfirmasi penerimaan, dan pembayaran kombinasi tunai–QRIS. | P0 |
| S05 | Manajemen inventori | Stok awal, stok masuk, pengurangan otomatis akibat penjualan, stok akhir, penyesuaian dan riwayat perubahan stok. | P0 |
| S06 | Manajemen shift | Buka/tutup shift, pencatatan kas dan stok sesuai proses yang disepakati, serah terima, serta pencatatan selisih. | P0 |
| S07 | Riwayat transaksi dan struk | Riwayat penjualan, rincian transaksi, serta struk yang dapat ditampilkan pada browser. | P0 |
| S08 | Dashboard dan laporan | Ringkasan penjualan, metode pembayaran, stok, laporan harian dan bulanan, serta laporan shift untuk owner. | P0 |
| S09 | Foto produk | Unggah, ubah, dan tampilkan foto pada katalog dan halaman pengelolaan produk. | P1 |
| S10 | Ekspor laporan | Unduh laporan penjualan dalam format yang disepakati pada PRD. | P1 |

## 6. Aturan Bisnis Utama

- Nominal transaksi dihitung berdasarkan produk dan kuantitas; server menjadi sumber kebenaran perhitungan dan validasi.
- Pada pembayaran tunai, nominal diterima tidak boleh kurang dari tagihan; kembalian dihitung otomatis.
- Pada pembayaran QRIS penuh, nominal yang harus dibayar sama dengan total tagihan. Tidak diperlukan input nominal QRIS bebas. Kasir mengonfirmasi penerimaan melalui mekanisme merchant yang tersedia.
- Pada pembayaran kombinasi, bagian pembayaran tunai dan QRIS harus memenuhi total tagihan setelah memperhitungkan kembalian tunai jika fitur tersebut disepakati di PRD. Tidak ada kembalian dari komponen QRIS.
- Transaksi berhasil tercatat satu kali dan pengurangan stok dilakukan secara konsisten dengan pencatatan transaksi. Percobaan ulang akibat gangguan koneksi tidak boleh menghasilkan transaksi ganda.
- Kuantitas dan stok tidak boleh menjadi negatif akibat transaksi; penjualan paket harus mengurangi stok sesuai komposisi paket yang valid.
- Selisih stok atau kas saat penutupan shift dicatat dan dapat ditinjau, bukan dihilangkan secara otomatis.
- Pengguna hanya dapat melakukan tindakan sesuai otorisasi di server, bukan sekadar pembatasan tampilan frontend.

Detail pembatalan/refund, koreksi transaksi, perhitungan setoran, dan aturan serah terima shift harus diverifikasi pada audit dan dirinci di PRD. Jangan mengubah aturan bisnis existing tanpa alasan dan persetujuan yang terdokumentasi.

## 7. Kebutuhan Nonfungsional

- **Responsivitas:** alur utama dapat digunakan melalui browser pada HP, tablet, dan laptop; tidak ada kontrol transaksi utama yang terpotong.
- **Usabilitas:** alur kasir ringkas, tombol mudah digunakan, nominal konsisten, serta status loading, sukses, gagal, dan transaksi belum pasti dibedakan dengan jelas.
- **Integritas data:** transaksi, pembayaran, dan perubahan stok tervalidasi dan konsisten; kondisi kegagalan atau percobaan ulang ditangani tanpa duplikasi.
- **Keamanan:** autentikasi, otorisasi server, perlindungan kredensial, validasi input, dan HTTPS ketika deployment publik dilakukan.
- **Pemeliharaan:** struktur kode modular, dokumentasi, version control, dan pengujian dapat dijalankan ulang.
- **Keandalan:** terdapat prosedur pencadangan dan pemulihan data sebelum penggunaan operasional. Target performa dan lingkungan uji ditetapkan pada PRD/test plan.

## 8. Di Luar Ruang Lingkup (Out of Scope)

- Pengelolaan dan konsolidasi banyak cabang.
- Aplikasi Native Android/iOS baru atau distribusi APK untuk versi web.
- Marketplace, pemesanan pelanggan secara online, delivery, dan integrasi layanan pesan antar.
- Pembelian bahan baku, pengelolaan supplier, dan proses produksi (di luar batas masalah pada laporan Capstone).
- Akuntansi lengkap, penggajian, loyalty, dan CRM.
- Integrasi otomatis payment gateway, QRIS dinamis, atau verifikasi webhook pembayaran; pencatatan QRIS tidak berarti pembayaran telah terverifikasi otomatis.
- Transaksi offline dengan sinkronisasi, PWA installable, serta integrasi langsung printer thermal/Bluetooth. Fitur tersebut dapat dievaluasi setelah versi inti stabil atau jika menjadi kebutuhan wajib mitra.

## 9. Indikator Keberhasilan dan Batas Penerimaan

Indikator mitra dari wawancara Q34 tetap menjadi acuan utama:

1. Laporan bulanan dapat dibuat dengan mudah.
2. Sistem dapat menangani penjualan eceran dan paket.
3. Stok sistem sesuai dengan stok fisik di kedai.

Kriteria penerimaan teknis yang diusulkan untuk mendukung indikator tersebut:

| ID | Kriteria penerimaan versi web |
| --- | --- |
| AC01 | Pengguna dapat login dan menjalankan fungsi sesuai role; akses tidak sah ditolak oleh server. |
| AC02 | Kasir dapat membuka shift, melakukan transaksi satu atau beberapa produk, dan menutup shift sesuai aturan. |
| AC03 | Transaksi tunai, QRIS, dan kombinasi yang valid berhasil, sedangkan nominal tidak valid ditolak; total dan kembalian benar. |
| AC04 | Transaksi eceran/paket mengurangi stok secara tepat; transaksi gagal atau duplikat tidak mengurangi stok dua kali. |
| AC05 | Riwayat transaksi, struk, dashboard, dan laporan bulanan menampilkan data konsisten dengan transaksi tersimpan. |
| AC06 | Alur utama kasir dan owner dapat digunakan pada viewport HP, tablet, dan desktop tanpa kontrol utama terhalang. |
| AC07 | Seluruh nilai rupiah menggunakan format konsisten; kuantitas tidak negatif, status transaksi tidak ambigu, dan kegagalan tidak menyebabkan loading tanpa akhir. |
| AC08 | Skenario UAT inti lulus; tidak ada bug kritis yang diketahui terkait keamanan akses, pembayaran, transaksi ganda, atau integritas stok sebelum rilis. |

Kriteria ini adalah target pengujian, bukan klaim bahwa fitur telah diimplementasikan atau dinyatakan lulus.

## 10. Asumsi, Risiko, dan Keputusan Terbuka

| Topik | Status / tindak lanjut |
| --- | --- |
| Perubahan platform | Laporan sebelumnya menyebut mobile pada judul dan ruang lingkup; revisi dan konfirmasi ke tim/dosen diperlukan sesuai prosedur akademik. |
| Perangkat dan internet | Wawancara Q30 menyebut tidak ada keterbatasan; kondisi operasional browser dan jaringan tetap perlu diverifikasi. |
| Satu cabang | Batas implementasi versi awal yang telah dibahas; bukan berarti mitra hanya memiliki satu cabang. |
| Backend dan database | Belum diaudit pada tahap ini; keputusan reuse/adapt/rebuild setelah audit, termasuk API, autentikasi, konkurensi, dan penyimpanan. |
| Pembayaran QRIS | Pencatatan nominal tidak membuktikan pembayaran diterima; konfirmasi merchant diperlukan. |
| Role dan shift | Role Admin, akses POS Owner, pengelolaan akun, serta aturan kas/shift harus diselaraskan dengan aplikasi existing dan mitra. |
| Perangkat cetak dan offline | Kebutuhan nyata belum dikonfirmasi; jika wajib, evaluasi ulang scope dan kelayakan web. |
| Deadline dan deployment | Belum ditetapkan dalam dokumen ini; tidak ada komitmen biaya, hosting, atau jadwal migrasi. |

## 11. Deliverable dan Tahapan Berikutnya

Deliverable target: aplikasi web responsif beserta backend/database yang sesuai, dokumentasi, panduan penggunaan, serta bukti pengujian. Rincian deployment dan format ekspor laporan diputuskan pada tahap terkait.

Urutan kerja setelah scope disetujui:

1. Audit repository `cihuy-android` → `MIGRATION_AUDIT.md`.
2. Revisi kebutuhan dan aturan bisnis → `PRD.md`.
3. Tentukan arsitektur, tech stack, kontrak API, dan model data.
4. Desain UI/UX desktop, tablet, dan mobile di Google Stitch.
5. Susun `AGENTS.md`, `IMPLEMENTATION_PLAN.md`, dan `TEST_PLAN.md`.
6. Implementasi bertahap pada repository web yang terpisah, dengan pengujian setiap fase.
7. UAT, perbaikan bug, dan deployment sesuai kebutuhan.

Dokumen ini bukan instruksi untuk mulai coding. Perubahan scope harus dicatat dan disetujui sebelum implementasi agar kebutuhan, desain, dan pengujian tetap konsisten.

## 12. Dasar Penyusunan

- **Laporan capstone pert 9.docx**, halaman 1: judul proyek berbasis mobile; halaman 2–3: profil mitra dan batas proses; halaman 7: Q30–Q34; halaman 10–16: kandidat masalah; halaman 18: ruang lingkup dan tolok ukur keberhasilan.
- Diskusi proyek Dimsum Mentai Cihuy: target satu cabang, role aplikasi, dua shift, pembayaran kombinasi, foto produk, konsistensi rupiah, dan rencana migrasi React Web. Fitur dan kondisi implementasi dari diskusi tersebut perlu dikonfirmasi melalui audit repository.
