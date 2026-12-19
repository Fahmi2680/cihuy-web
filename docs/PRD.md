# PRD.md — Versi 1.4 Draft

# STAGE 3.1 — PRODUCT REQUIREMENTS DOCUMENT (PRD)
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | PRD — Dimsum Mentai Cihuy Responsive Web POS & Inventory |
| Versi | 1.5 Draft |
| Status | TECHNICAL BASELINE UPDATED (F3-EXT / F8 SCOPE DECISION) — PENDING BUSINESS AND ACADEMIC APPROVAL |
| Tanggal | 18 Des 2026 |
| Repository sumber | C:\capstone\cihuy-android |
| Repository target | C:\capstone\cihuy-web |
| File output | C:\capstone\cihuy-web\docs\PRD.md |
| Referensi wajib | PROJECT_SCOPE.md (v1.0 Draft), MIGRATION_AUDIT.md (v1.1) |
| Pemilik dokumen | Tim pengembang capstone |
| Persetujuan | Tim pengembang (TECHNICAL BASELINE APPROVED); dosen pembimbing dan mitra UMKM (PENDING) |

Histori revisi:
| Versi | Tanggal | Perubahan | Penulis | Status |
|-------|---------|-----------|---------|--------|
| 1.0 Draft | 11 Des 2026 | Dokumen awal disusun berdasarkan PROJECT_SCOPE.md dan MIGRATION_AUDIT.md v1.1 | Hermes Agent | Awaiting Review and Approval |
| 1.1 Draft | 11 Des 2026 | Revisi STAGE 3.1: koreksi jumlah requirement (FR 27, NFR 18, BR 18, SEC 10), klarifikasi shift (satu aktif per cabang), payment rules (QRIS konfirmasi merchant, bukti terkait sale_id), pending transaction idempotency (6 kondisi), global rupiah standard (Rp0, Rp1.000, -Rp85.000), scope alignment (laporan P0, PDF P1, foto P1), BUG-10 proposed business rule, regression prevention matrix, visual acceptance, non-functional acceptance, status labels terpisah | Hermes Agent | Awaiting Final Review and Approval |
| 1.2 | 11 Des 2026 | Finalisasi STAGE 3.2: baseline teknis disetujui oleh pengembang proyek (APPROVED BY PROJECT DEVELOPER): role Owner+Kasir, tidak ada Admin, HttpOnly Cookie, Same-origin + Reverse Proxy, SQLite, file system server, BUG-10 handling; status TECHNICAL BASELINE APPROVED, bisnis dan akademik tetap PENDING | Hermes Agent | TECHNICAL BASELINE APPROVED — PENDING BUSINESS AND ACADEMIC APPROVAL |
| 1.3 Draft | 15 Des 2026 | Addendum F3-EXT: metode stok independent/shared_pool/untracked, penerimaan KRM multi-item, audit stok per item, aturan POS, acceptance criteria, dan ketentuan migrasi | Tim pengembang proyek | Draft teknis; persetujuan mitra dan akademik tetap PENDING |
| 1.4 Draft | 16 Des 2026 | Rekonsiliasi R1 F3-EXT: stock_mode nullable fisik permanen + validasi startup produk aktif, is_internal NOT NULL DEFAULT 0, tanpa rebuild catalog, guard aktivasi katalog + pilihan stock_mode form Owner (create aktif tanpa mode valid ditolak HTTP 400), produk draft/nonaktif boleh NULL | Tim pengembang proyek | Draft teknis; persetujuan mitra dan akademik tetap PENDING |
| 1.5 Draft | 18 Des 2026 | Addendum keputusan scope F8: F8 (foto produk dan ekspor PDF) resmi dimasukkan kembali ke target Capstone dengan urutan F6 → F8 → F7 → UAT final → deployment. S09/S10 berubah dari Future development menjadi target F8 (P1, teknis 19 Des 2026); keputusan sebelumnya tetap dicatat sebagai historis. | Tim pengembang proyek | Draft teknis; implementasi F8 menunggu persetujuan eksplisit |

Keputusan teknis yang disetujui eksplisit oleh pengembang proyek (APPROVED BY PROJECT DEVELOPER):
| # | Keputusan | Nilai disetujui | Sumber |
|---|---------|-----------------|--------|
| 1 | Role | Owner dan Kasir (tidak ada role Admin terpisah pada v1) | STAGE 3.2 A2 |
| 2 | Autentikasi browser | HttpOnly Cookie | STAGE 3.2 A2 |
| 3 | Arsitektur API | Same-origin + Reverse Proxy (CORS tidak diperlukan) | STAGE 3.2 A2 |
| 4 | Database | SQLite untuk satu cabang | STAGE 3.2 A2 |
| 5 | Penyimpanan foto | File system server | STAGE 3.2 A2 |
| 6 | BUG-10 | Pencatatan selisih dan persetujuan owner | STAGE 3.2 A2/A3 |

Keputusan yang tetap PENDING (belum disetujui):
| # | Keputusan | Status | Keterangan |
|---|---------|--------|------------|
| 1 | Kebijakan operasional BUG-10 (batasan penjualan ketika stok fisik < stok sistem) | PENDING MITRA APPROVAL | Butuh konfirmasi mitra UMKM |
| 2 | Persetujuan bisnis dan akademik atas PRD v1.2 | PENDING | Butuh dosen pembimbing dan mitra UMKM |

Catatan: Label "APPROVED BY PROJECT DEVELOPER" hanya berlaku untuk baseline teknis. Tidak mengklaim persetujuan dosen pembimbing atau mitra UMKM yang belum tersedia.

================================================================================
2. EXECUTIVE SUMMARY
================================================================================

Dimsum Mentai Cihuy adalah UMKM POS dan manajemen inventori yang sebelumnya
berbasis Native Android. Proyek ini bermigrasi ke aplikasi web responsif
menggunakan React dan TypeScript, dengan backend Python existing yang diadaptasi
dan database SQLite yang dipertahankan. Cakupan implementasi versi awal adalah
satu cabang (Plaju) dengan dua shift (Pagi dan Sore) yang bergantian, maksimal
satu shift aktif pada satu cabang dalam satu waktu. Bahasa antarmuka adalah
Indonesia dengan format nominal rupiah. Tidak ada integrasi payment gateway
otomatis, transaksi offline, multi-cabang, atau aplikasi Native baru pada v1.

Dokumen PRD v1.1 ini menyusun kebutuhan fungsional, aturan bisnis, kebutuhan
nonfungsional, user flow, matriks pencegahan regresi, dan kriteria penerimaan
sebagai dasar untuk tahap desain UI/UX (Google Stitch) dan implementasi.
Keputusan yang belum dikonfirmasi mitra ditandai sebagai Proposed business rule
atau Pending approval.

================================================================================
3. PRODUCT BACKGROUND
================================================================================

Berdasarkan Laporan Capstone Pertemuan 9, proses pencatatan penjualan, stok,
serah terima shift, dan penyusunan laporan Dimsum Mentai Cihuy masih dilakukan
secara manual menggunakan buku. Pembayaran QRIS tercatat pada aplikasi merchant
terpisah sehingga rekonsiliasi pembayaran masih membutuhkan pencatatan dan
pemeriksaan manual.

Tiga kandidat masalah yang teridentifikasi:
1. Kesalahan pencatatan dan perhitungan transaksi yang dapat menimbulkan kerugian.
2. Kesulitan memperoleh data stok secara real-time dan serah terima stok antar
   shift tanpa validasi sistem.
3. Pencatatan transaksi berulang karena belum tersedia sistem POS terintegrasi.

Proyek versi web mempertahankan permasalahan bisnis tersebut dan mengubah
platform implementasi dari Native Android menjadi web responsif. Repository
Android (`cihuy-android`) tetap dipertahankan sebagai referensi fungsional.

================================================================================
4. PROBLEM STATEMENT
================================================================================

| Masalah | Dampak | Sumber |
|---------|--------|--------|
| Pencatatan transaksi manual menggunakan buku | Rentan kesalahan perhitungan nominal dan pencatatan ganda | PROJECT_SCOPE.md §1 |
| Pembayaran QRIS tercatat di aplikasi merchant terpisah | Rekonsiliasi membutuhkan pencatatan manual, risiko ketidakcocokan data | PROJECT_SCOPE.md §1 |
| Tidak ada data stok real-time | Serah terima stok antar shift tidak tervalidasi sistem | PROJECT_SCOPE.md §1 |
| Platform Native Android memerlukan instalasi APK per perangkat | Akses melalui browser pada HP, tablet, laptop belum tersedia | PROJECT_SCOPE.md §2 |

================================================================================
5. PRODUCT OBJECTIVES
================================================================================

1. Mendigitalisasi pencatatan transaksi penjualan dan mengotomatisasi
   perhitungan nominal.
2. Mengintegrasikan data penjualan, stok, shift, dan laporan dalam satu sistem
   terpusat.
3. Membantu kasir melakukan transaksi secara efisien dan mengurangi risiko
   kesalahan input.
4. Membantu owner memperoleh informasi penjualan dan stok serta menyusun
   laporan bulanan dengan mudah.
5. Mendukung akses melalui browser pada HP, tablet, dan laptop tanpa instalasi
   APK.

================================================================================
6. SUCCESS METRICS
================================================================================

Indikator mitra dari wawancara Q34 (PROJECT_SCOPE.md §9):
1. Laporan bulanan dapat dibuat dengan mudah.
2. Sistem dapat menangani penjualan eceran dan paket.
3. Stok sistem sesuai dengan stok fisik di kedai.

Kriteria penerimaan teknis (PROJECT_SCOPE.md §9, AC01-AC08):
| ID | Kriteria penerimaan versi web | Status |
|----|------------------------------|--------|
| AC01 | Pengguna dapat login dan menjalankan fungsi sesuai role; akses tidak sah ditolak oleh server. | Web requirement |
| AC02 | Kasir dapat membuka shift, melakukan transaksi satu atau beberapa produk, dan menutup shift sesuai aturan. | Web requirement |
| AC03 | Transaksi tunai, QRIS, dan kombinasi yang valid berhasil, sedangkan nominal tidak valid ditolak; total dan kembalian benar. | Web requirement |
| AC04 | Transaksi eceran/paket mengurangi stok secara tepat; transaksi gagal atau duplikat tidak mengurangi stok dua kali. | Web requirement |
| AC05 | Riwayat transaksi, struk, dashboard, dan laporan bulanan menampilkan data konsisten dengan transaksi tersimpan. | Web requirement |
| AC06 | Alur utama kasir dan owner dapat digunakan pada viewport HP, tablet, dan desktop tanpa kontrol utama terhalang. | Web requirement |
| AC07 | Seluruh nilai rupiah menggunakan format konsisten; kuantitas tidak negatif; status transaksi tidak ambigu; kegagalan tidak menyebabkan loading tanpa akhir. | Web requirement |
| AC08 | Skenario UAT inti lulus; tidak ada bug kritis yang diketahui terkait keamanan akses, pembayaran, transaksi ganda, atau integritas stok sebelum rilis. | Web requirement |

================================================================================
7. STAKEHOLDERS
================================================================================

| Stakeholder | Peran | Kebutuhan utama |
|-------------|-------|-----------------|
| Mitra UMKM Dimsum Mentai Cihuy | Pemilik usaha / Owner | Laporan penjualan, stok, rekonsiliasi QRIS, audit setoran |
| Kasir Pagi | Aplikasi POS shift Pagi | Buka shift, transaksi, pembayaran, tutup shift |
| Kasir Sore | Aplikasi POS shift Sore | Buka shift, transaksi, pembayaran, tutup shift |
| Tim pengembang capstone | Implementasi | Backend adaptasi, frontend React, pengujian |
| Dosen pembimbing | Review akademis | Konsistensi dengan laporan capstone, dokumen terstruktur |

================================================================================
8. USER PERSONAS
================================================================================

### 8.1 Kasir (Pagi/Sore)
- **Tujuan:** Melayani transaksi pelanggan, membuka/tutup shift, menerima
  pembayaran tunai/QRIS/kombinasi, mencetak struk.
- **Keterbatasan:** Tidak dapat mengakses fungsi owner (laporan semua shift,
  manajemen akun, rekonsiliasi QRIS).
- **Alur:** Login → Buka shift → Pilih produk → Keranjang → Pembayaran → Struk →
  Tutup shift.

### 8.2 Owner
- **Tujuan:** Memantau penjualan dan stok, mengelola akun kasir, katalog produk,
  foto produk, koreksi transaksi, rekonsiliasi QRIS, laporan bulanan.
- **Keterbatasan:** Tidak ada (akses penuh dalam satu cabang).
- **Alur:** Login → Dashboard → Manajemen katalog/akun → Laporan → Rekonsiliasi QRIS.

================================================================================
9. PRODUCT SCOPE
================================================================================

### 9.1 In Scope (P0 — versi pertama)

| ID | Modul | Cakupan | Sumber | Prioritas | Status |
|----|-------|---------|--------|-----------|--------|
| S01 | Autentikasi dan otorisasi | Login, logout, pembatasan akses berdasarkan role, pengelolaan akun sesuai kewenangan. | PROJECT_SCOPE.md | Must Have | Web requirement |
| S02 | Master produk | Pengelolaan nama, kategori, harga, status produk, konfigurasi eceran/paket, keterkaitan stok. | PROJECT_SCOPE.md | Must Have | Web requirement |
| S03 | Point of Sale | Katalog, keranjang, kuantitas, subtotal, total, konfirmasi, penjualan eceran/paket. | PROJECT_SCOPE.md | Must Have | Web requirement |
| S04 | Pembayaran | Tunai, QRIS dengan konfirmasi, kombinasi tunai–QRIS. | PROJECT_SCOPE.md | Must Have | Web requirement |
| S05 | Manajemen inventori | Stok awal, stok masuk, pengurangan otomatis, stok akhir, penyesuaian, riwayat. | PROJECT_SCOPE.md | Must Have | Web requirement |
| S06 | Manajemen shift | Buka/tutup shift, kas dan stok, serah terima, pencatatan selisih. | PROJECT_SCOPE.md | Must Have | Web requirement |
| S07 | Riwayat transaksi dan struk | Riwayat penjualan, rincian transaksi, struk browser. | PROJECT_SCOPE.md | Must Have | Web requirement |
| S08 | Dashboard dan laporan | Ringkasan penjualan, metode pembayaran, stok, laporan harian dan bulanan, laporan shift owner. | PROJECT_SCOPE.md | Must Have | Web requirement |

### 9.2 P1 — setelah P0 stabil

| ID | Modul | Cakupan | Sumber | Prioritas | Status |
|----|-------|---------|--------|-----------|--------|
| S09 | Foto produk | Unggah, ubah, tampilkan foto katalog dan halaman pengelolaan produk. | PROJECT_SCOPE.md | Could Have (P1) | Target F8 — teknis 19 Des 2026 |
| S10 | Ekspor laporan PDF | Unduh laporan penjualan dalam format PDF. | PROJECT_SCOPE.md | Could Have (P1) | Target F8 — teknis 19 Des 2026 |

Catatan keputusan scope: pada 18 Desember 2026 F8 resmi dimasukkan kembali ke target Capstone dengan urutan F6 → F8 → F7 → UAT final → deployment. Status "Future development" pada revisi sebelumnya dipertahankan sebagai historis; S09/S10 kini target F8 dan tetap P1 (Could Have). F8 tidak boleh dimulai tanpa persetujuan implementasi.

### 9.3 Out of Scope (v1)

- Pengelolaan dan konsolidasi banyak cabang.
- Aplikasi Native Android/iOS baru atau distribusi APK untuk versi web.
- Marketplace, pemesanan pelanggan secara online, delivery, dan integrasi layanan pesan antar.
- Pembelian bahan baku, pengelolaan supplier, dan proses produksi.
- Akuntansi lengkap, penggajian, loyalty, dan CRM.
- Integrasi otomatis payment gateway, QRIS dinamis, atau verifikasi webhook pembayaran.
- Transaksi offline dengan sinkronisasi, PWA installable, serta integrasi langsung printer thermal/Bluetooth.

### 9.4 Koreksi Transaksi, Retur, Refund, Rekonsiliasi, dan Backup

| Fitur | Prioritas | Status | Keterangan |
|-------|-----------|--------|------------|
| Koreksi transaksi dan stok | Must Have | Web requirement | Dalam S05/S06, detail diverifikasi audit |
| Retur dan refund | Must Have | Web requirement | Dalam S05, owner-only |
| Rekonsiliasi QRIS | Must Have | Web requirement | Dalam S04/S08, owner-only |
| Backup dan recovery database | Must Have | Web requirement | Non-fungsional, sistem-level |
| Laporan harian dan bulanan | Must Have | Web requirement | Dalam S08 |
| Ekspor laporan PDF | Could Have (P1) | Target F8 — teknis 19 Des 2026 | S10, P1 |
| Foto produk | Could Have (P1) | Target F8 — teknis 19 Des 2026 | S09, P1 |

================================================================================
10. USER ROLES AND PERMISSIONS
================================================================================

### 10.1 Role existing (diberikan oleh audit)

| Role | Sumber | Keterangan |
|------|--------|------------|
| Owner | cashier.role = 'owner' | Akses penuh: laporan semua shift, manajemen akun, katalog, koreksi, rekonsiliasi QRIS |
| Kasir | cashier.role = 'kasir' | Buka/tutup shift miliknya, transaksi, pembayaran, struk, lihat stok |

Kasir Pagi dan Kasir Sore adalah akun berbeda dengan role Kasir yang sama;
tidak perlu role baru hanya untuk membedakan shift (PROJECT_SCOPE.md §4).

### 10.2 Aturan Shift (Klarifikasi)

| Aturan | Deskripsi |
|--------|-----------|
| Maksimal satu shift aktif per cabang dalam satu waktu | Tidak boleh ada dua shift aktif secara bersamaan di cabang yang sama |
| Slot Pagi dan Sore digunakan secara bergantian | Shift Pagi (08.00–14.00) dan Sore (14.00–22.00) |
| Owner dapat membuka, menjalankan, dan menutup shift miliknya | Owner memiliki akses penuh terhadap shift yang dibukanya |
| Kasir hanya dapat beroperasi pada shift yang menjadi kewenangannya | Kasir tidak dapat membuka atau menutup shift kasir lain |
| Owner tetap dapat mengakses dashboard dan laporan ketika sedang memiliki shift aktif | Akses dashboard tidak diblokir oleh shift aktif |
| Stok tidak di-reset saat pergantian shift | Stok sistem dilanjutkan dari shift sebelumnya |
| Stok awal sistem berasal dari stok sistem terakhir | Sys_open diambil dari stok akhir shift sebelumnya |
| Stok fisik merupakan hasil audit, bukan penyesuaian otomatis | Phys_open adalah input manual kasir, diverifikasi owner |

### 10.3 Role Permission Matrix

| Fitur | Owner | Kasir | Keterangan |
|-------|-------|-------|------------|
| Login / Logout | Ya | Ya | Autentikasi bersama |
| Buka shift | Ya | Ya | Maksimal satu shift aktif per cabang |
| Tutup shift + audit setoran | Ya | Ya | Owner dapat menutup shift miliknya |
| Penerimaan kiriman stok | Ya | Ya | Delivery ke shift aktif |
| Point of Sale (transaksi) | Ya | Ya | Owner dapat mencatat penjualan pada shift miliknya |
| Transaksi multibarang | Ya | Ya | Keranjang dengan banyak produk |
| Pembayaran Tunai | Ya | Ya | Validasi cukup, kembalian otomatis |
| Pembayaran QRIS | Ya | Ya | Nominal otomatis sesuai tagihan, konfirmasi merchant |
| Pembayaran Kombinasi | Ya | Ya | Tunai + QRIS, validasi split |
| Konfirmasi dan struk transaksi | Ya | Ya | Historical snapshot |
| Pending transaction dan idempotency | Ya | Ya | Anti-transaksi ganda |
| Inventori dan mutasi stok | Ya | Ya | Stok masuk, keluar, penyesuaian |
| Manajemen katalog produk | Ya | Tidak | Hanya Owner |
| Foto produk | Ya | Tidak | P1, hanya Owner |
| Koreksi transaksi | Ya | Tidak | Hanya Owner, audit trail |
| Retur dan refund | Ya | Tidak | Hanya Owner |
| Rekonsiliasi QRIS dan bukti pembayaran | Ya | Tidak | Hanya Owner |
| Riwayat transaksi dan shift | Ya | Ya | Owner: semua; Kasir: miliknya |
| Laporan keuangan dan ekspor PDF | Ya | Tidak | Hanya Owner |
| Manajemen akun | Ya | Tidak | Hanya Owner |
| Backup dan recovery | Ya | Tidak | Sistem-level |

Keputusan role Admin: **Pending approval** — tidak ada role Admin terpisah
pada v1, fungsi administrasi ditangani Owner.

================================================================================
11. FUNCTIONAL REQUIREMENTS
================================================================================

Setiap requirement memiliki ID, deskripsi, aktor, prioritas, preconditions,
expected behavior, alternative/error flow, acceptance criteria, dan referensi
scope/audit.

### 11.1 Autentikasi dan Session Persistence

**FR-AUTH-001** — Login pengguna
- Deskripsi: Pengguna dapat login dengan username dan kata sandi. Server
  memverifikasi kredensial dan mengeluarkan token sesi.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Akun pengguna aktif dalam database; server backend tersedia.
- Expected behavior: Setelah login sukses, sesi dibuat (12 jam), token
  diterbitkan, pengguna diarahkan ke dashboard sesuai role.
- Alternative/error flow: Kata sandi salah → error 401, akun nonaktif → error
  403, server tidak tersedia → error 503, pesan kesalahan ditampilkan.
- Acceptance criteria: Login sukses memberikan sesi yang valid; login gagal
  tidak membuat sesi; akses tanpa sesi ditolak.
- Referensi: PROJECT_SCOPE.md S01, MIGRATION_AUDIT.md §10 (Autentikasi)
- Status: Web requirement

**FR-AUTH-002** — Session persistence setelah browser refresh
- Deskripsi: Sesi pengguna dapat dipulihkan secara aman setelah browser refresh
  selama sesi masih valid, tanpa melewati proses login ulang.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Sesi masih valid (belum expired 12 jam), cookie/HttpOnly tersimpan.
- Expected behavior: Setelah refresh, aplikasi memeriksa status sesi ke
  backend, jika valid maka mempertahankan state aplikasi.
- Alternative/error flow: Sesi expired → arahkan ke halaman login; sesi
  dicabut server → arahkan ke login.
- Acceptance criteria: Browser refresh tidak menghilangkan sesi yang valid;
  sesi expired memaksa login ulang.
- Referensi: PROJECT_SCOPE.md S01, MIGRATION_AUDIT.md §19.4 (BUG-02)
- Status: Web requirement

**FR-AUTH-003** — Logout dan pencabutan sesi
- Deskripsi: Pengguna dapat logout; server mencabut sesi (revoke), token tidak
  dapat digunakan kembali.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Pengguna memiliki sesi aktif.
- Expected behavior: Setelah logout, sesi dihapus di server, arahkan ke halaman
  login, token tidak valid untuk request berikutnya.
- Acceptance criteria: Sesi tidak dapat digunakan setelah logout; server
  menolak request dengan token yang sudah dicabut.
- Referensi: PROJECT_SCOPE.md S01, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.2 Role-Based Access Control

**FR-RBAC-001** — Pembatasan akses berdasarkan role
- Deskripsi: Setiap endpoint API dicek otorisasi di server; role dicek untuk
  endpoint owner-only. Kasir tidak dapat mengakses fungsi owner.
- Aktor: Owner, Kasir
- Prioritas: Must Have
- Preconditions: Pengguna sudah login dengan role yang terdefinisi.
- Expected behavior: Kasir yang mengakses endpoint owner-only menerima error
  403; Owner dapat mengakses semua fungsi dalam satu cabang.
- Alternative/error flow: Akses tidak sah → error 403 dengan pesan yang jelas.
- Acceptance criteria: Endpoint owner-only (manajemen akun, katalog, koreksi,
  rekonsiliasi, laporan) ditolak untuk kasir; role dicek di server, bukan
  hanya frontend.
- Referensi: PROJECT_SCOPE.md S01, MIGRATION_AUDIT.md §10 (RBAC)
- Status: Web requirement

### 11.3 Dashboard Kasir

**FR-DASH-001** — Dashboard kasir
- Deskripsi: Kasir melihat dashboard personal: stok sistem, shift aktif,
  riwayat transaksi miliknya, dan tombol operasi POS.
- Aktor: Kasir
- Prioritas: Must Have
- Preconditions: Pengguna login sebagai kasir dengan shift yang tersedia.
- Expected behavior: Tampilkan stok sistem (sisa gabungan dimsum), shift aktif
  (Pagi/Sore), dan ringkasan transaksi hari ini.
- Acceptance criteria: Data dashboard konsisten dengan database; hanya data
  milik kasir yang ditampilkan.
- Referensi: PROJECT_SCOPE.md S03, S08, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.4 Dashboard Owner

**FR-DASH-002** — Dashboard owner
- Deskripsi: Owner melihat dashboard keseluruhan: omset tunai/QRIS, total
  penjualan, jumlah transaksi, stok tersedia, dan selisih yang belum
  diselesaikan.
- Aktor: Owner
- Prioritas: Must Have
- Preconditions: Pengguna login sebagai owner.
- Expected behavior: Tampilkan metrik seluruh cabang (satu cabang PLAJU),
  filter per shift dan periode.
- Acceptance criteria: Metrik konsisten dengan data transaksi tersimpan;
  selisih stok/kas yang belum diselesaikan ditampilkan dengan jelas.
- Referensi: PROJECT_SCOPE.md S08, MIGRATION_AUDIT.md §19.1 (BUG-10)
- Status: Web requirement

### 11.5 Buka Shift

**FR-SHIFT-001** — Buka shift
- Deskripsi: Kasir atau Owner membuka shift dengan memilih slot Pagi atau Sore. Stok pembuka diambil dari stok sistem terkini (termasuk mutasi yang sah dan kiriman masuk yang telah diverifikasi), dan kas pembuka (float_cash) dicatat. Maksimal satu shift aktif per cabang dalam satu waktu.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Tidak ada shift aktif pada cabang (trigger one_open mencegah duplikasi, bukan hanya per slot).
- Expected behavior: Shift baru dibuat dengan status aktif, sys_open diambil dari stok sistem terakhir, phys_open dicatat, float_cash disimpan.
- Alternative/error flow: Sudah ada shift aktif pada cabang → error "Masih ada shift aktif"; nilai kas negatif → ditolak.
- Acceptance criteria: Hanya satu shift aktif per waktu per cabang; stok pembuka dan kas pembuka dicatat dengan benar; sys_open berasal dari stok sistem terkini termasuk kiriman masuk.
- Referensi: PROJECT_SCOPE.md S06, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.6 Tutup Shift dan Audit Setoran

**FR-SHIFT-002** — Tutup shift dan audit setoran
- Deskripsi: Kasir menutup shift dengan pencatatan stok fisik, pengeluaran,
  dan setoran. Sistem menghitung expected dan cash_diff. Selisih stok
  dicatat dengan alasan wajib (BUG-10).
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Shift aktif untuk pengguna; transaksi hari ini tersimpan.
- Expected behavior: Sistem menghitung expected = float_cash + cash_sales -
  expenses, cash_diff = deposit - expected. Selisih stok dicatat dengan
  alasan, aktor, dan waktu. Owner menyetujui penyesuaian.
- Alternative/error flow: Stok fisik tidak sesuai → peringatan selisih,
  wajib alasan; kas tidak mencukupi → error.
- Acceptance criteria: Selisih stok dan kas dicatat sebagai temuan audit;
  tidak ada penyesuaian stok otomatis tanpa otorisasi; owner dapat
  menyetujui atau menolak penyesuaian; persetujuan tidak dapat diterapkan
  dua kali.
- Referensi: PROJECT_SCOPE.md S06, Aturan Bisnis #7, MIGRATION_AUDIT.md §19.1 (BUG-10)
- Status: Web requirement

### 11.7 Penerimaan Kiriman Stok

**FR-INV-001** — Penerimaan kiriman stok (delivery)
- Deskripsi: Owner atau kasir menerima kiriman stok, mencatat jumlah dan
  sumber, menambah stok sistem.
- Aktor: Owner, Kasir
- Prioritas: Must Have
- Preconditions: Shift aktif; katalog produk tersedia.
- Expected behavior: Stok bertambah sesuai jumlah kiriman; stock_movement
  dicatat dengan type 'masuk', reference ke delivery.
- Acceptance criteria: Stok sistem bertambah sesuai kiriman; mutasi stok dapat
  ditelusuri.
- Referensi: PROJECT_SCOPE.md S05, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.8 Point of Sale

**FR-POS-001** — Katalog dan keranjang
- Deskripsi: Pengguna melihat katalog produk (eceran/paket), menambahkan item
  ke keranjang dengan kuantitas, melihat subtotal dan total.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Katalog produk aktif; shift aktif.
- Expected behavior: Produk ditampilkan dengan harga dan stok; item dapat
  ditambahkan/dihapus dari keranjang; subtotal dan total diperbarui secara
  real-time.
- Acceptance criteria: Katalog hanya menampilkan produk aktif; kuantitas
  tidak boleh negatif; total = jumlah subtotal item.
- Referensi: PROJECT_SCOPE.md S03, MIGRATION_AUDIT.md §10
- Status: Web requirement

**FR-POS-002** — Konfirmasi transaksi
- Deskripsi: Sebelum pembayaran, sistem menampilkan rincian transaksi (item,
  qty, harga satuan, subtotal, total) untuk dikonfirmasi.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Keranjang tidak kosong.
- Expected behavior: Layar konfirmasi menunjukkan total yang harus dibayar;
  pengguna dapat mengubah atau membatalkan sebelum pembayaran.
- Acceptance criteria: Total ditampilkan sebelum pembayaran; batal tidak
  membuat transaksi.
- Referensi: PROJECT_SCOPE.md S03
- Status: Web requirement

### 11.9 Transaksi Multibarang

**FR-POS-003** — Transaksi multibarang
- Deskripsi: Satu transaksi dapat berisi banyak produk dengan kuantitas
  berbeda, termasuk paket dengan komposisi.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Katalog produk dan komposisi paket tersedia.
- Expected behavior: Setiap item dalam transaksi dicatat dalam sale_item
  dengan historical_price dan subtotal; paket mengurangi stok sesuai komposisi
  (8 unit stok gabungan per paket).
- Acceptance criteria: Semua item dalam satu transaksi dicatat; stok
  berkurang sesuai komposisi paket; historical price tersimpan.
- Referensi: PROJECT_SCOPE.md S03, S05, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.10 Pembayaran Tunai

**FR-PAY-001** — Pembayaran tunai
- Deskripsi: Kasir menerima pembayaran tunai, sistem memvalidasi nominal
  cukup, menghitung kembalian. Kembalian hanya berasal dari tunai.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Transaksi telah dikonfirmasi; total tagihan diketahui.
- Expected behavior: received >= total; change = received - total; cash_amt =
  total. Transaksi dicatat dengan metode 'Tunai'.
- Alternative/error flow: received < total → error "Uang tunai kurang";
  transaksi tidak dibuat.
- Acceptance criteria: Kembalian dihitung dengan benar; stok berkurang hanya
  setelah transaksi sukses; nominal integer rupiah.
- Referensi: PROJECT_SCOPE.md S04, Aturan Bisnis #2
- Status: Web requirement

### 11.11 Pembayaran QRIS

**FR-PAY-002** — Pembayaran QRIS
- Deskripsi: Pembayaran QRIS penuh menggunakan nominal otomatis sesuai tagihan.
  Tidak ada input nominal manual untuk QRIS penuh. Tidak ada kembalian untuk
  QRIS. QRIS tidak dianggap berhasil hanya karena nominal sudah sesuai; kasir
  harus memeriksa keberhasilan pembayaran merchant.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Transaksi telah dikonfirmasi; total tagihan diketahui.
- Expected behavior: received == total; qr_amt = total; tidak ada kembalian;
  kasir mengonfirmasi penerimaan melalui mekanisme merchant; bukti QRIS dapat
  diunggah.
- Alternative/error flow: Nominal tidak sesuai tagihan → ditolak; pembayaran
  belum dikonfirmasi merchant → status belum pasti.
- Acceptance criteria: Nominal QRIS otomatis = total; tidak ada kembalian;
  konfirmasi merchant diperlukan sebelum status sukses; kasir dan owner dapat
  mengunggah bukti pembayaran untuk transaksi yang menjadi kewenangannya.
- Referensi: PROJECT_SCOPE.md S04, Aturan Bisnis #3, MIGRATION_AUDIT.md §19.5
- Status: Web requirement

### 11.12 Pembayaran Kombinasi

**FR-PAY-003** — Pembayaran kombinasi tunai–QRIS
- Deskripsi: Pembayaran dibagi antara tunai dan QRIS. Nominal QRIS harus lebih
  dari nol dan lebih kecil dari total; nominal cash mencukupi sisa; kembalian
  dihitung dari kelebihan tunai. Input tunai dan QRIS tersedia.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Transaksi telah dikonfirmasi; total tagihan diketahui.
- Expected behavior: qr > 0, qr < total, cash > 0, cash + qr >= total;
  change = cash - (total - qr); cash_amt dan qr_amt dicatat terpisah.
- Alternative/error flow: qr >= total → ditolak; cash < sisa → ditolak;
  total tidak terpenuhi → error.
- Acceptance criteria: Total pembayaran dan kembalian divalidasi backend;
  nominal QRIS input manual hanya pada kombinasi; kasir dan owner dapat
  mengunggah bukti pembayaran.
- Referensi: PROJECT_SCOPE.md S04, Aturan Bisnis #4, MIGRATION_AUDIT.md §19.6
- Status: Web requirement

### 11.13 Konfirmasi dan Struk Transaksi

**FR-PAY-004** — Konfirmasi dan struk transaksi
- Deskripsi: Setelah pembayaran sukses, sistem menampilkan struk dengan
  rincian transaksi menggunakan historical transaction snapshot.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Transaksi telah dicatat di server dengan status sukses.
- Expected behavior: Struk menunjukkan nomor transaksi, item, qty, harga
  historis, subtotal, total, metode pembayaran, kembalian, waktu.
- Acceptance criteria: Struk menggunakan data dari server response, bukan
  memori keranjang; data konsisten dengan database; bukti terkait dengan
  sale_id yang benar.
- Referensi: PROJECT_SCOPE.md S07, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.14 Pending Transaction dan Idempotency

**FR-PEND-001** — Pending transaction dan idempotency key
- Deskripsi: Transaksi dengan hasil yang belum pasti dapat dipulihkan secara
  aman menggunakan idempotency key. Browser refresh tidak menghilangkan
  informasi pending. Retry tidak menghasilkan transaksi ganda.
- Aktor: Kasir, Owner
- Prioritas: Must Have
- Preconditions: Transaksi sedang diproses atau hasil belum pasti.
- Expected behavior:
  1. Key baru dengan payload valid: proses transaksi.
  2. Key sama dan fingerprint identik: kembalikan hasil transaksi atau
     penolakan sebelumnya tanpa mutasi baru.
  3. Key sama dengan fingerprint berbeda: konflik, tidak diproses.
  4. Hasil belum pasti akibat gangguan jaringan: pertahankan pending journal.
  5. Penolakan definitif yang tervalidasi: selesaikan pending journal.
  6. Penolakan ambigu atau tidak dapat diverifikasi: jangan hapus pending
     journal.
  Pemulihan transaksi harus tetap dapat dilakukan ketika shift sudah ditutup
  atau katalog telah berubah. Jangan membuat UUID baru secara otomatis untuk
  transaksi dengan hasil belum pasti. Simpan payload transaksi asli untuk
  retry. Pending journal browser tidak boleh menyimpan password, token, atau
  kredensial.
- Alternative/error flow: Replay dengan key sama dan fingerprint identik mengembalikan hasil sebelumnya tanpa mutasi baru; key sama dengan fingerprint berbeda → konflik (409), tidak diproses; hasil belum pasti → mekanisme pemulihan tanpa keranjang terkunci permanen.
- Acceptance criteria: Tidak ada transaksi ganda dari retry; pending dapat
  dipulihkan setelah refresh; credential tidak disimpan dalam pending;
  pemulihan bekerja setelah shift ditutup atau katalog berubah.
- Referensi: PROJECT_SCOPE.md S03, Aturan Bisnis #5, MIGRATION_AUDIT.md §19.2 (BUG-04), §12.12
- Status: Web requirement

### 11.15 Inventori dan Mutasi Stok

**FR-INV-002** — Manajemen inventori dan mutasi stok
- Deskripsi: Sistem mencatat semua pergerakan stok (awal, masuk, keluar,
  penyesuaian) dengan actor, waktu, dan alasan. Stok tidak boleh negatif.
- Aktor: Owner, Kasir
- Prioritas: Must Have
- Preconditions: Katalog produk tersedia; shift aktif untuk transaksi keluar.
- Expected behavior: Setiap penjualan membuat stock_movement type 'keluar';
  delivery membuat type 'masuk'; penyesuaian membuat type 'penyesuaian' dengan
  otorisasi owner.
- Alternative/error flow: Stok tidak mencukupi → transaksi ditolak (409);
  stok negatif dicegah oleh trigger database.
- Acceptance criteria: Semua perubahan stok dapat ditelusuri; stok tidak
  negatif; stock_movement memiliki reference_id yang valid.
- Referensi: PROJECT_SCOPE.md S05, Aturan Bisnis #5, MIGRATION_AUDIT.md §9.3
- Status: Web requirement

### 11.16 Manajemen Katalog Produk

**FR-CATALOG-001** — Manajemen katalog produk
- Deskripsi: Owner menambah, mengedit, dan menonaktifkan produk dalam katalog
  dengan nama, harga, type (eceran/paket), unit, dan status aktif.
- Aktor: Owner
- Prioritas: Must Have
- Preconditions: Pengguna login sebagai owner.
- Expected behavior: Produk dapat ditambahkan/diupdate; produk nonaktif tidak
  muncul dalam katalog POS; historical price dipertahankan untuk transaksi
  lama.
- Acceptance criteria: Hanya owner yang dapat mengelola katalog; produk
  nonaktif tidak dapat dijual; data konsisten di database.
- Referensi: PROJECT_SCOPE.md S02, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.17 Foto Produk

**FR-PHOTO-001** — Foto produk (P1)
- Deskripsi: Owner dapat mengunggah, mengganti, dan menghapus foto produk; Owner dan Kasir dapat melihat foto pada katalog dan POS; Kasir tidak dapat mengubah foto; produk tanpa foto memakai placeholder.
- Aktor: Owner (pengelola), Kasir/Owner (pemeriksaan)
- Prioritas: Could Have (P1), target F8
- Preconditions: Katalog produk tersedia; endpoint foto tersedia.
- Expected behavior: Foto produk diunggah sebagai file (JPEG/PNG/WebP, max 5MB, 2048x2048); path disimpan di catalog.photo_ref; dapat ditampilkan di katalog dan POS; ganti/hapus tidak meninggalkan referensi rusak; foto tersedia setelah restart dan termasuk backup/restore; otorisasi foto produk terpisah dari bukti QRIS.
- Acceptance criteria: Foto tervalidasi MIME/magic bytes/ukuran/path; hanya Owner mengelola; Kasir hanya melihat; placeholder saat tanpa foto; ganti/hapus konsisten DB/file; backup/restore mencakup foto.
- Referensi: PROJECT_SCOPE.md S09, MIGRATION_AUDIT.md §8.3
- Status: Target F8 — teknis 19 Des 2026

### 11.18 Koreksi Transaksi

**FR-CORRECTION-001** — Koreksi transaksi dan stok
- Deskripsi: Owner dapat melakukan koreksi transaksi (batal dengan refund) dan
  penyesuaian stok dengan alasan, aktor, dan waktu. Koreksi menghasilkan audit
  trail.
- Aktor: Owner
- Prioritas: Must Have
- Preconditions: Transaksi atau mutasi stok tersedia; pengguna login sebagai owner.
- Expected behavior: Transaksi batal mendapatkan status 'batal'; stok dikembalikan
  sesuai aturan; correction dicatat dengan operation_id untuk idempotensi.
- Alternative/error flow: Transaksi sudah dibatalkan → tidak dapat dibatalkan
  lagi; stok tidak mencukupi untuk penyesuaian → ditolak.
- Acceptance criteria: Koreksi memiliki jejak audit lengkap; stok dikembalikan
  sesuai komposisi paket; operation_id mencegah koreksi ganda.
- Referensi: PROJECT_SCOPE.md §6 (detail pembatalan/refund), MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.19 Retur dan Refund

**FR-RETURN-001** — Retur dan refund
- Deskripsi: Owner dapat mencatat retur produk dengan refund tunai atau
  penyesuaian stok.
- Aktor: Owner
- Prioritas: Must Have
- Preconditions: Transaksi asli tersedia; produk dapat dikembalikan.
- Expected behavior: Retur mencatat produk yang dikembalikan, qty, alasan;
  stok dikembalikan jika berlaku; refund dicatat dalam koreksi.
- Acceptance criteria: Retur memiliki referensi ke transaksi asli; stok
  dikembalikan sesuai aturan; refund divalidasi backend.
- Referensi: PROJECT_SCOPE.md §6, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.20 Rekonsiliasi QRIS dan Bukti Pembayaran

**FR-RECON-001** — Rekonsiliasi QRIS dan bukti pembayaran
- Deskripsi: Owner melakukan rekonsiliasi QRIS per periode, membandingkan
  total POS dengan total merchant, mencatat selisih. Bukti pembayaran QRIS
  dapat diunggah dan ditinjau. Owner melakukan pemeriksaan bukti lintas
  transaksi.
- Aktor: Owner
- Prioritas: Must Have
- Preconditions: Transaksi QRIS tersedia; periode yang dipilih.
- Expected behavior: POS QRIS total dihitung dari transaksi; merchant QRIS
  total diinput owner; selisih dihitung dan dicatat; bukti QRIS dapat
  ditinjau.
- Alternative/error flow: Selisih besar → ditandai untuk peninjauan;
  bukti QRIS tidak tersedia → status belum diverifikasi.
- Acceptance criteria: Rekonsiliasi dicatat per periode; selisih dapat
  ditinjau; bukti QRIS terkait dengan sale_id yang benar; kegagalan upload
  bukti tidak menyebabkan transaksi penjualan dicatat dua kali.
- Referensi: PROJECT_SCOPE.md S04, S08, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.21 Riwayat Transaksi dan Shift

**FR-HISTORY-001** — Riwayat transaksi dan shift
- Deskripsi: Pengguna melihat riwayat transaksi dan shift. Kasir melihat
  miliknya; Owner melihat semua shift.
- Aktor: Owner, Kasir
- Prioritas: Must Have
- Preconditions: Transaksi dan shift tersimpan dalam database.
- Expected behavior: Riwayat dapat difilter per tanggal, shift, dan pengguna;
  detail transaksi dapat dilihat termasuk item dan metode pembayaran.
- Acceptance criteria: Riwayat konsisten dengan database; kasir tidak dapat
  melihat shift kasir lain.
- Referensi: PROJECT_SCOPE.md S07, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.22 Laporan Keuangan (P0)

**FR-REPORT-001** — Laporan keuangan harian dan bulanan
- Deskripsi: Owner melihat laporan harian dan bulanan (P0). Laporan menunjukkan omset tunai/QRIS, total, jumlah transaksi, dan stok untuk periode yang dipilih.
- Aktor: Owner
- Prioritas: Must Have
- Preconditions: Data transaksi tersedia untuk periode yang dipilih.
- Expected behavior: Laporan menampilkan omset tunai, omset QRIS, total, dan jumlah transaksi per periode; halaman Owner menampilkan grafik tren penjualan (bruto vs net per jam untuk filter tanggal, per hari untuk filter periode), perbandingan bruto vs net, komposisi pembayaran tunai aktual vs QRIS (kombinasi dialokasikan per komponen), top produk terlaris (kuantitas bruto sebelum retur), dan jumlah transaksi. Seluruh grafik memakai data `charts` dari backend F6 yang sama dengan ringkasan.
- Acceptance criteria: Laporan konsisten dengan data transaksi disimpan; filter per periode dan shift berfungsi; jumlah bucket grafik sama dengan ringkasan bruto, tunai, QRIS, refund, net, dan jumlah transaksi; periode kosong menampilkan nilai nol/empty state yang jelas; grafik responsive desktop/tablet/mobile tanpa overflow.
- Referensi: PROJECT_SCOPE.md S08, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.23 Ekspor PDF Laporan (P1)

**FR-REPORT-002** — Ekspor PDF laporan
- Deskripsi: Owner dapat mengekspor laporan harian/bulanan ke PDF; PDF memakai filter aktif dan data/calculati F6 yang sudah terverifikasi, tanpa formula laporan yang dibangun ulang.
- Aktor: Owner
- Prioritas: Could Have (P1), target F8
- Preconditions: Laporan keuangan (P0) tersedia; data transaksi untuk periode yang dipilih.
- Expected behavior: Ekspor PDF dapat diunduh melalui browser; PDF memuat identitas Dimsum Cihuy, cabang PLAJU, periode, tanggal cetak WIB, bruto, tunai, QRIS, refund, net, jumlah transaksi, rincian produk; format rupiah; A4, multipage, tidak terpotong; laporan kosong ditangani; tanpa layanan PDF eksternal berbayar. PDF memuat KPI cards, logo/brand Dimsum Cihuy, grafik tren, bruto vs net, komposisi pembayaran, produk terlaris, jumlah transaksi, tabel rincian produk, tabel koreksi/refund dengan header berulang, filter aktif, dan nomor halaman.
- Acceptance criteria: PDF dibuka/dicetak; data konsisten dengan preview laporan; filter aktif; multipage/empty valid; tidak ada clipping/overlap/teks terpotong; Kasir tidak dapat ekspor; perhitungan F6 tidak diulang di frontend.
- Referensi: PROJECT_SCOPE.md S10, MIGRATION_AUDIT.md §10
- Status: Target F8 — teknis 19 Des 2026

### 11.24 Manajemen Akun

**FR-ACCOUNT-001** — Manajemen akun pengguna
- Deskripsi: Owner dapat menambah, mengedit, dan menonaktifkan akun kasir dengan
  role dan status aktif.
- Aktor: Owner
- Prioritas: Must Have
- Preconditions: Pengguna login sebagai owner.
- Expected behavior: Akun baru dapat dibuat dengan kata sandi; role dapat
  diubah; akun nonaktif tidak dapat login.
- Acceptance criteria: Hanya owner yang dapat mengelola akun; kata sandi
  tidak disimpan dalam bentuk teks biasa; RBAC diterapkan di server.
- Referensi: PROJECT_SCOPE.md S01, MIGRATION_AUDIT.md §10
- Status: Web requirement

### 11.25 Backup dan Recovery

**FR-BACKUP-001** — Backup dan recovery database
- Deskripsi: Terdapat prosedur pencadangan dan pemulihan data SQLite sebelum
  penggunaan operasional.
- Aktor: Sistem / Owner
- Prioritas: Must Have
- Preconditions: Database SQLite tersedia.
- Expected behavior: Backup dapat dibuat dan diuji; recovery dapat
  memulihkan data ke titik tertentu.
- Acceptance criteria: Backup tersedia dan dapat diverifikasi; recovery memulihkan ke titik backup terakhir; target kehilangan data dan waktu pemulihan realistis (tidak janjikan nol kehilangan data tanpa mekanisme pendukung).
- Referensi: PROJECT_SCOPE.md §7 (Keandalan), MIGRATION_AUDIT.md §9.5
- Status: Web requirement
================================================================================
12. BUSINESS RULES
================================================================================

| ID | Aturan Bisnis | Sumber | Status |
|----|---------------|--------|--------|
| BR-STOCK-001 | Stok berkurang sesuai komposisi paket (8 unit stok gabungan per paket). | PROJECT_SCOPE.md §6 | Existing behavior verified |
| BR-STOCK-002 | Stok tidak boleh negatif akibat transaksi. | PROJECT_SCOPE.md §6 | Existing behavior verified |
| BR-STOCK-003 | Stok tidak di-reset ketika shift berganti. | PROJECT_SCOPE.md | Existing behavior verified |
| BR-PAY-001 | Pembayaran tunai: nominal diterima tidak boleh kurang dari tagihan; kembalian dihitung otomatis. | PROJECT_SCOPE.md §6 | Existing behavior verified |
| BR-PAY-002 | QRIS penuh: nominal otomatis sesuai total tagihan; tidak ada input nominal manual; tidak ada kembalian. | PROJECT_SCOPE.md §6 | Existing behavior verified |
| BR-PAY-003 | Kombinasi tunai–QRIS: QRIS > 0 dan < total; cash > 0; cash + qr >= total; kembalian dari kelebihan tunai. | PROJECT_SCOPE.md §6 | Existing behavior verified |
| BR-PAY-004 | Input QRIS manual hanya tersedia pada pembayaran kombinasi. | STAGE 3.1 | Existing behavior verified |
| BR-QRIS-001 | Nominal yang sesuai tidak berarti pembayaran telah terverifikasi otomatis; konfirmasi merchant diperlukan. | PROJECT_SCOPE.md §6, §8 | Existing behavior verified |
| BR-TXN-001 | Transaksi berhasil tercatat satu kali; percobaan ulang tidak menghasilkan transaksi ganda. | PROJECT_SCOPE.md §6 | Existing behavior verified |
| BR-TXN-002 | Transaksi gagal tidak mengurangi stok; transaksi berhasil mengurangi stok sesuai aturan. | STAGE 3.1 | Web requirement |
| BR-TXN-003 | Struk menggunakan historical transaction snapshot (data dari server response). | STAGE 3.1 | Web requirement |
| BR-SHIFT-001 | Maksimal satu shift aktif pada satu cabang dalam satu waktu. Slot Pagi dan Sore digunakan secara bergantian. | PROJECT_SCOPE.md §3 | Existing behavior verified |
| BR-SHIFT-002 | Owner dapat mencatat penjualan pada shift miliknya. | STAGE 3.1 | Existing behavior verified |
| BR-SHIFT-003 | Selisih stok atau kas saat penutupan shift dicatat dengan alasan, aktor, dan waktu; tidak dihilangkan otomatis. | PROJECT_SCOPE.md §6 | Existing behavior verified |
| BR-SHIFT-004 | Tidak ada penyesuaian stok otomatis tanpa otorisasi owner. Persetujuan penyesuaian tidak dapat diterapkan dua kali. | STAGE 3.1 (BUG-10) | Proposed business rule |
| BR-AUTH-001 | Pengguna hanya dapat melakukan tindakan sesuai otorisasi di server, bukan hanya pembatasan tampilan frontend. | PROJECT_SCOPE.md §6 | Existing behavior verified |
| BR-AUTH-002 | Session login tetap tersedia selama valid; logout dan pencabutan sesi berfungsi. | STAGE 3.1 | Web requirement |
| BR-CUR-001 | Nilai moneter internal berupa integer rupiah; format tampilan menggunakan pemisah ribuan (Rp0, Rp1.000, Rp20.000, Rp150.000, -Rp85.000). | PROJECT_SCOPE.md §3, STAGE 3.1 | Web requirement |

BUG-10 — Stock Discrepancy (Proposed business rule — baseline teknis APPROVED BY PROJECT DEVELOPER, kebijakan operasional PENDING MITRA APPROVAL):

Baseline yang disetujui pengembang:
- Kasir dapat menutup shift dengan selisih stok disertai alasan wajib.
- Stok sistem tidak otomatis mengikuti stok fisik.
- Temuan selisih memiliki audit trail.
- Owner meninjau dan menyetujui atau menolak penyesuaian.
- Penyesuaian yang disetujui menghasilkan mutasi stok.
- Penyesuaian tidak dapat diterapkan dua kali.
- Selisih yang belum diselesaikan terlihat pada dashboard owner.

Kebijakan operasional (PENDING MITRA APPROVAL):
- Definisikan penanganan ketika stok sistem berbeda dengan stok fisik dan koreksi belum selesai.
- Evaluasi risiko penjualan melebihi stok fisik yang tersedia.
- Jangan menetapkan kebijakan pembatasan penjualan secara sepihak apabila membutuhkan persetujuan mitra.
- Arsitektur harus mendukung pencatatan, pemeriksaan, dan koreksi tanpa mengunci kebijakan operasional yang belum disetujui.

================================================================================
13. NON-FUNCTIONAL REQUIREMENTS
================================================================================

| ID | Kategori | Deskripsi | Prioritas | Status |
|----|----------|-----------|-----------|--------|
| NFR-SEC-001 | Keamanan | Autentikasi dengan HttpOnly Cookie, SameSite, Secure pada HTTPS; proteksi CSRF; tidak menyimpan token di localStorage. | Must Have | Web requirement |
| NFR-SEC-002 | Keamanan | Otorisasi server-side untuk setiap endpoint; role dicek di backend, tidak hanya frontend. | Must Have | Web requirement |
| NFR-SEC-003 | Keamanan | Validasi input pada semua endpoint; upload file divalidasi (jenis, ukuran). | Must Have | Web requirement |
| NFR-SEC-004 | Keamanan | Rate limiting pada endpoint login (PROPOSED). | Should Have | Pending approval |
| NFR-SEC-005 | Keamanan | HTTPS untuk deployment publik. | Must Have | Web requirement |
| NFR-SEC-006 | Keamanan | XSS protection: sanitasi output, CSP (PROPOSED). | Should Have | Pending approval |
| NFR-SEC-007 | Keamanan | Upload file: validasi jenis dan ukuran (max 5MB, 2048x2048). | Must Have | Web requirement |
| NFR-PERF-001 | Performa | Respons utama (login, transaksi, dashboard) dalam < 2 detik pada jaringan LAN satu cabang. | Should Have | Web requirement |
| NFR-RESP-001 | Responsivitas | Aplikasi dapat digunakan pada HP, tablet, dan desktop tanpa kontrol utama terpotong. | Must Have | Web requirement |
| NFR-USAB-001 | Usabilitas | Alur kasir ringkas; tombol mudah digunakan; nominal konsisten; status loading/sukses/gagal/belum pasti dibedakan jelas. | Must Have | Web requirement |
| NFR-ACC-001 | Aksesibilitas | Kontras warna cukup, ukuran tombol yang sesuai untuk layar sentuh, label yang jelas. | Should Have | Web requirement |
| NFR-DI-001 | Integritas data | Transaksi, pembayaran, dan perubahan stok tervalidasi dan konsisten; kegagalan atau retry tidak menyebabkan duplikasi. | Must Have | Web requirement |
| NFR-REL-001 | Keandalan | Sistem dapat beroperasi selama satu shift tanpa gangguan; server tersedia untuk transaksi. | Must Have | Web requirement |
| NFR-MAINT-001 | Pemeliharaan | Struktur kode modular, dokumentasi, version control, dan pengujian dapat dijalankan ulang. | Should Have | Web requirement |
| NFR-ERR-001 | Error handling | Semua kegagalan API memberikan pesan error yang jelas dan dapat ditindaklanjuti; tidak ada loading tanpa akhir. | Must Have | Web requirement |
| NFR-AUD-001 | Auditability | Semua perubahan stok, transaksi, dan koreksi dapat ditelusuri dengan actor, waktu, dan alasan. | Must Have | Web requirement |
| NFR-BACKUP-001 | Backup dan recovery | Terdapat prosedur pencadangan dan pemulihan data SQLite sebelum penggunaan operasional. | Must Have | Web requirement |
| NFR-BROWSER-001 | Browser compatibility | Dapat diakses melalui browser modern (Chrome, Firefox, Edge, Safari) pada desktop dan mobile. | Should Have | Web requirement |

================================================================================
14. USER FLOW
================================================================================

### 14.1 Alur Kasir (Pagi/Sore)

1. Login (username + kata sandi) → Dashboard kasir
2. Buka shift (pilih slot Pagi/Sore, stok pembuka dari stok sistem terakhir, kas pembuka) — maksimal satu shift aktif per cabang
3. Lihat katalog produk → Tambah item ke keranjang → Sesuaikan kuantitas (tidak ada scroll reset)
4. Lihat subtotal dan total → Konfirmasi transaksi
5. Pilih metode pembayaran (Tunai / QRIS / Kombinasi)
   - Tunai: Input nominal terima → Sistem hitung kembalian (hanya dari tunai)
   - QRIS: Nominal otomatis sesuai total → Konfirmasi merchant → Unggah bukti (opsional; F4: upload UI belum tersedia, hanya `qr_photo_ref` opsional di API)
   - Kombinasi: Input tunai dan QRIS → Sistem validasi dan hitung kembalian
6. Transaksi sukses → Struk ditampilkan (historical snapshot)
7. Lakukan transaksi berikutnya atau tutup shift
8. Tutup shift (input stok fisik, pengeluaran, setoran) → Sistem hitung selisih → Input alasan jika ada selisih → Owner menyetujui atau menolak penyesuaian → Selesai
9. Logout

### 14.2 Alur Owner

1. Login → Dashboard owner (omset, stok, selisih belum diselesaikan)
2. Manajemen akun kasir (tambah/edit/nonaktifkan)
3. Manajemen katalog produk (tambah/edit/nonaktifkan)
4. Manajemen foto produk (unggah/ubah/hapus) — target F8
5. Penerimaan kiriman stok (delivery)
6. Rekonsiliasi QRIS (bandingkan POS vs merchant, catat selisih)
7. Koreksi transaksi dan stok (dengan audit trail)
8. Retur dan refund
9. Laporan harian dan bulanan — Ekspor PDF — target F8
10. Riwayat transaksi dan shift semua kasir
11. Logout

### 14.3 Alur Penanganan Selisih Stok (BUG-10)

1. Kasir menutup shift → Sistem hitung stok sistem vs stok fisik
2. Jika ada selisih → Tampilkan stok sistem, stok fisik, dan selisih sebelum konfirmasi, wajib input alasan
3. Simpan selisih sebagai temuan audit (stok sistem, stok fisik, selisih, alasan, aktor, waktu)
4. Owner meninjau selisih → Setujui atau tolak penyesuaian (tidak dapat diterapkan dua kali)
5. Jika disetujui → Koreksi menghasilkan mutasi stok dengan audit trail
6. Dashboard owner menampilkan selisih yang belum diselesaikan

================================================================================
15. UI/UX REQUIREMENTS
================================================================================

### 15.1 Daftar Halaman

| Halaman | Role | Deskripsi |
|---------|------|-----------|
| Login | Semua | Form username + kata sandi, tombol masuk |
| Dashboard Kasir | Kasir | Stok sistem, shift aktif, tombol POS, riwayat singkat |
| Dashboard Owner | Owner | Omset, total penjualan, stok, selisih belum diselesaikan, navigasi manajemen |
| Buka Shift | Kasir | Pilih slot, input stok dan kas pembuka |
| Katalog / POS | Kasir, Owner | Daftar produk, keranjang, kuantitas, subtotal, total |
| Konfirmasi Transaksi | Kasir, Owner | Rincian item, total, tombol konfirmasi/batal |
| Pembayaran | Kasir, Owner | Pilih metode (Tunai/QRIS/Kombinasi), input nominal, tombol bayar |
| Struk Transaksi | Kasir, Owner | Rincian lengkap transaksi, waktu, metode, kembalian |
| Tutup Shift | Kasir | Input stok fisik, pengeluaran, setoran, alasan selisih |
| Manajemen Katalog | Owner | Daftar produk, tambah/edit/nonaktifkan |
| Foto Produk | Owner | Unggah, ubah, tampilkan foto — target F8 |
| Manajemen Akun | Owner | Daftar kasir, tambah/edit/nonaktifkan |
| Riwayat Transaksi | Semua | Filter tanggal/shift/pengguna, detail transaksi |
| Laporan | Owner | Laporan harian/bulanan, ekspor PDF — target F8 |
| Rekonsiliasi QRIS | Owner | Bandingkan POS vs merchant, catat selisih, bukti pembayaran |
| Koreksi Transaksi | Owner | Batal transaksi, penyesuaian stok, audit trail |

### 15.2 Navigation Structure

- Sidebar atau bottom navigation untuk navigasi utama
- Halaman login sebagai entry point
- Logout tersedia dari setiap halaman utama
- Breadcrumbs untuk halaman nested (laporan, riwayat)

### 15.3 User Flow per Role

- **Kasir:** Login → Buka Shift → POS → Pembayaran → Struk → (ulang POS) → Tutup Shift → Logout
- **Owner:** Login → Dashboard → Manajemen (katalog/akun/foto) → Inventori (delivery) → Keuangan (laporan/rekonsiliasi) → Koreksi → Logout

### 15.4 Layout

- **Desktop:** Sidebar kiri + konten utama, tabel lebar, form pada modal atau halaman penuh
- **Tablet:** Navigasi atas atau sidebar collapse, kartu responsif
- **Mobile:** Stack vertikal, tombol besar, form dalam modal, navigasi bottom

### 15.5 States

- **Loading:** Indikator visual saat request ke backend (hindari loading tanpa akhir — BUG-01)
- **Empty:** Tampilan kosong dengan pesan yang jelas (misalnya: "Belum ada transaksi hari ini")
- **Error:** Pesan error yang dapat ditindaklanjuti, tombol coba lagi
- **Success:** Konfirmasi visual setelah transaksi sukses
- **Pending:** Status transaksi belum pasti, tombol coba lagi tersedia
- **Shift aktif / Shift tidak aktif:** Indikator status shift pada dashboard

### 15.6 Form Validation

- Nominal rupiah harus integer, tidak negatif
- Kuantitas produk antara 1 dan 1000
- Pembayaran tunai: received >= total
- Pembayaran QRIS: received == total (penuh), qr > 0 dan qr < total (kombinasi)
- Semua field wajib ditandai dan divalidasi sebelum submit; field wajib kosong tidak boleh otomatis dianggap nol

### 15.7 Dialog Konfirmasi

- Konfirmasi sebelum batal transaksi
- Konfirmasi sebelum tutup shift dengan selisih
- Konfirmasi sebelum nonaktifkan akun atau produk
- Konfirmasi sebelum hapus foto produk

### 15.8 Tabel, Filter, Pencarian, Pagination

- Tabel transaksi, riwayat shift, laporan dengan baris yang jelas
- Filter per tanggal, shift, pengguna, metode pembayaran
- Pencarian nama produk atau nomor transaksi
- Pagination untuk daftar panjang

### 15.9 Konsistensi Format Rupiah

- Semua nominal menggunakan format Indonesia: Rp0, Rp1.000, Rp20.000, Rp150.000, -Rp85.000
- Input dengan prefix Rp terpisah menggunakan angka berformat ribuan
- Nilai internal dan API tetap integer
- Pisahkan parser nominal uang dan kuantitas
- Format diterapkan pada input, output, dashboard, harga produk, struk, setoran, koreksi, rekonsiliasi, laporan, dan PDF

### 15.10 Visual Acceptance

- Desain responsive web pada desktop, tablet, dan mobile dilakukan menggunakan Google Stitch pada tahap terpisah
- Design system konsisten
- Struktur layout, tipografi, ikon, card, spacing, navigation, table, input dan footer sesuai desain
- Semua state utama harus tersedia: loading, empty, error, pending, success, shift aktif dan shift tidak aktif
- Tombol utama tidak boleh terpotong
- Tidak ada scroll reset ketika kuantitas berubah
- Jangan mengganti seluruh desain hanya dengan kumpulan button dan card generik
- Setiap layar harus dibandingkan dengan referensi Stitch pada state dan viewport setara
- Visual acceptance harus disertai screenshot aktual aplikasi
- Keberhasilan build atau automated test tidak membuktikan kesesuaian desain visual

================================================================================
16. DATA REQUIREMENTS
================================================================================

### 16.1 Database

- Jenis: SQLite (file tunggal), satu cabang PLAJU
- Skema: user_version=3, upgrade ke v4 oleh service.py init
- Tabel: branch, cashier, catalog, correction, delivery, duty, package_composition,
  qr_reconciliation, replay, sale, sale_item, session, site, stock_movement
- View: receipt, stock, summary

### 16.2 Entitas Utama

| Entitas | Atribut utama | Keterangan |
|---------|---------------|------------|
| cashier | user, role, is_active, salt, hash | Akun owner/kasir |
| catalog | id, name, price, type, unit, branch_id, is_active, photo_ref | Produk eceran/paket |
| duty | id, user, slot, opened, sys_open, phys_open, float_cash, closed, ... | Shift Pagi/Sore |
| sale | id, duty_id, seller, payment_method, cash_amount, qr_amount, status, ... | Transaksi |
| sale_item | sale_id, catalog_id, quantity, historical_price, subtotal | Item transaksi |
| stock_movement | id, catalog_id, type, quantity, actor, reference_id, reason | Mutasi stok |
| delivery | duty_id, receiver, ref, qty, source | Kiriman stok |
| correction | id, reference_type, reference_id, reason, actor, operation_id | Koreksi |
| qr_reconciliation | id, branch_id, period, pos_qr_total, merchant_qr_total, difference | Rekonsiliasi QRIS |
| session | digest, user, expires | Sesi autentikasi |
| replay | id, fingerprint, result | Idempotensi transaksi |

### 16.3 Integritas Data

- Semua operasi dibungkus BEGIN IMMEDIATE (transaksi SQLite)
- PRAGMA foreign_keys=on
- Trigger: one_open, check_stock_non_negative, check_sale_item_active
- Stok tidak boleh negatif; satu shift aktif per waktu

### 16.4 File Storage

- Foto produk dan bukti QRIS disimpan di file system server
- Path: .local/product_photos/ dan .local/qris_photos/
- Akses berdasarkan autentikasi dan hak akses

================================================================================
17. INTEGRATION REQUIREMENTS
================================================================================

| Integrasi | Deskripsi | Status |
|-----------|-----------|--------|
| Backend Python (service.py) | Endpoint REST JSON via /api, autentikasi bearer token (Android) / HttpOnly Cookie (web) | Existing, diadaptasi |
| Database SQLite | Penyimpanan data utama | Existing, dipertahankan |
| File system server | Penyimpanan foto produk dan bukti QRIS | Existing |
| Browser | Klien utama melalui responsive web | Baru (React) |
| Payment gateway otomatis | Tidak ada pada v1 | Out of Scope |
| Printer thermal/Bluetooth | Tidak ada pada v1 | Out of Scope |
| PWA / Offline | Tidak ada pada v1 | Out of Scope |

Arsitektur API:
- Development: React + Vite Dev Proxy → Python Backend → SQLite
- Production: Browser → HTTPS Reverse Proxy → React + Python Backend
- Jalur komunikasi: /api
- CORS: hanya jika origin berbeda (PROPOSED)

================================================================================
18. MIGRATION REQUIREMENTS
================================================================================

Strategi: Backend-First, Frontend-Rebuild (dari MIGRATION_AUDIT.md v1.1)

| Komponen | Kategori | Aksi |
|----------|----------|------|
| Backend service.py | REUSE | Pertahankan, tambah CORS, opsi bind address |
| Database SQLite | REUSE | Pertahankan, tidak ada migrasi data |
| Endpoint JSON (15) | REUSE | Expose untuk fetch() browser |
| Endpoint foto (5) | REUSE | Input file browser mengganti kamera Android |
| Skema SQL | REUSE | Pertahankan |
| Tes backend Python | REUSE | Jalankan sebagai regression |
| Autentikasi token | ADAPT | Strategi penyimpanan browser (HttpOnly Cookie) |
| Komponen UI | ADAPT | Re-implementasi sebagai React components |
| Format rupiah | ADAPT | Port ke JavaScript (Intl ID) |
| CORS | REBUILD | Tambahkan middleware |
| UI Aktivitas | REBUILD | Buat ulang dengan React + TypeScript |
| Jaringan (CentralWire) | REBUILD | Ganti dengan fetch() |
| Kamera QRIS | REBUILD | Input type="file" + kamera web API |
| Ekspor PDF | REBUILD | jsPDF / window.print |
| SharedPreferences | REBUILD | localStorage |
| AndroidManifest/build_demo.py | REMOVE | Tidak relevan web |
| Tes Android Java | REMOVE | Ganti dengan tes React |

Migrasi schema vs migrasi data: bedakan keduanya; tidak ada migrasi data
produksi pada tahap awal.

================================================================================
19. SECURITY REQUIREMENTS
================================================================================

| ID | Kebutuhan | Implementasi | Status |
|----|-----------|--------------|--------|
| SEC-001 | Autentikasi | Bearer token (Android internal), cookie HttpOnly, SameSite=Lax, Secure (HTTPS) untuk web | Web requirement |
| SEC-002 | Session | Expiration 12 jam, restoration setelah refresh, logout/revocation | Web requirement |
| SEC-003 | Otorisasi | Role dicek di server setiap endpoint owner-only | Web requirement |
| SEC-004 | CSRF | Proteksi jika menggunakan cookie | Web requirement |
| SEC-005 | Rate limiting | Pada endpoint login (PROPOSED) | Pending approval |
| SEC-006 | Input validation | Semua input divalidasi di backend | Web requirement |
| SEC-007 | XSS protection | Sanitasi output, CSP (PROPOSED) | Pending approval |
| SEC-008 | Upload file | Validasi jenis dan ukuran file (max 5MB, 2048x2048) | Web requirement |
| SEC-009 | HTTPS | Untuk deployment publik | Web requirement |
| SEC-010 | Credential | Tidak disimpan di localStorage; tidak ada sensitive data dalam pending | Web requirement |

================================================================================
20. ACCEPTANCE CRITERIA
================================================================================

| ID | Kriteria | Metode Verifikasi | Status |
|----|----------|-------------------|--------|
| AC01 | Login dan fungsi sesuai role; akses tidak sah ditolak server | Uji login RBAC | Web requirement |
| AC02 | Buka shift, transaksi, tutup shift sesuai aturan | Uji alur POS lengkap | Web requirement |
| AC03 | Transaksi tunai/QRIS/kombinasi valid berhasil; nominal tidak valid ditolak; total dan kembalian benar | Uji pembayaran | Web requirement |
| AC04 | Stok berkurang tepat; transaksi gagal/duplikat tidak mengurangi stok dua kali | Uji integritas stok | Web requirement |
| AC05 | Riwayat, struk, dashboard, laporan konsisten dengan data tersimpan | Uji konsistensi data | Web requirement |
| AC06 | Alur kasir dan owner pada HP, tablet, desktop tanpa kontrol terhalang | Uji responsivitas | Web requirement |
| AC07 | Format rupiah konsisten; kuantitas tidak negatif; status tidak ambigu; tidak ada loading tanpa akhir | Uji format dan error handling | Web requirement |
| AC08 | Skenario UAT inti lulus; tidak ada bug kritis keamanan, pembayaran, transaksi ganda, integritas stok | UAT | Web requirement |

Catatan: Kriteria ini adalah target pengujian, bukan klaim bahwa fitur telah diimplementasikan atau dinyatakan lulus (PROJECT_SCOPE.md §9).

================================================================================
21. RISK REGISTER
================================================================================

| Risiko | Dampak | Probabilitas | Mitigasi | Status |
|--------|--------|--------------|----------|--------|
| BUG-10: Selisih stok saat tutup shift tidak ditindaklanjuti | Tinggi (integritas data) | Tinggi | Catat selisih dengan audit trail, wajib alasan, owner menyetujui | PROPOSED |
| BUG-02: Session tidak persisten | Sedang | Sedang | Implementasi session restore dengan cookie HttpOnly | PROPOSED |
| BUG-04: Pending transaction terkunci | Tinggi | Sedang | Idempotency key, pemeriksaan status sebelum retry | PROPOSED |
| BUG-07: Crash saat ganti metode pembayaran | Tinggi | Sedang | Validasi state pembayaran di frontend dan backend | PROPOSED |
| Login tanpa rate limiting | Sedang | Tinggi | Terapkan rate limiting pada endpoint login | PROPOSED |
| CORS belum ada | Tinggi | Tinggi | Tambahkan middleware CORS sebelum akses browser | PROPOSED |
| Backend bind 127.0.0.1 | Tinggi | Tinggi | Opsi bind atau reverse proxy loopback | PROPOSED |
| ThreadingHTTPServer keterbatasan production | Sedang | Sedang | Evaluasi hardening/refactoring atau HTTP framework | PROPOSED |
| Role Admin belum dikonfirmasi | Sedang | Sedang | Keputusan Owner + Kasir untuk v1, Admin dipertimbangkan | PENDING APPROVAL |

================================================================================
22. DEPENDENCIES AND ASSUMPTIONS
================================================================================

Dependencies:
- Backend Python existing (service.py) tersedia dan dapat diadaptasi
- Database SQLite existing tersedia dengan skema v3/v4
- Repository Android (cihuy-android) tersedia sebagai referensi
- PROJECT_SCOPE.md dan MIGRATION_AUDIT.md v1.1 tersedia sebagai acuan

Assumptions:
- Satu cabang (PLAJU) untuk v1
- Dua shift (Pagi, Sore) dengan satu kasir aktif per shift
- Owner dan Kasir hanya (tidak ada role Admin terpisah pada v1)
- Koneksi server diperlukan untuk transaksi (tidak ada offline)
- Backend dapat diakses melalui browser (same-origin atau CORS)
- Foto disimpan di file system server (tidak ada cloud storage)

================================================================================
23. IMPLEMENTATION PRIORITIES
================================================================================

| Prioritas | Fitur | Justifikasi |
|-----------|-------|-------------|
| P0 (Must Have) | Autentikasi, RBAC, Buka/Tutup Shift, POS, Pembayaran (Tunai/QRIS/Kombinasi), Inventori, Katalog, Riwayat, Dashboard Owner, Manajemen Akun, Backup | Kebutuhan inti versi pertama (PROJECT_SCOPE.md S01-S08) |
| P1 (Could Have) | Foto produk, Ekspor laporan PDF — target F8 (teknis 19 Des 2026) | Kelengkapan setelah P0 stabil; F8 resmi masuk target Capstone dengan urutan F6 → F8 → F7 → UAT → deployment |
| Won't Have (v1) | Multi-cabang, Offline, Payment gateway otomatis, PWA, Printer thermal | Out of scope (PROJECT_SCOPE.md §8) |

================================================================================
24. OPEN QUESTIONS AND APPROVAL
================================================================================

Keputusan yang sudah disetujui pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2):
1. Role: Owner + Kasir (tidak ada Admin) untuk v1 — **APPROVED BY PROJECT DEVELOPER**
2. Autentikasi browser: cookie HttpOnly — **APPROVED BY PROJECT DEVELOPER**
3. BUG-10: catat selisih stok dengan jejak audit, owner menyetujui penyesuaian — **APPROVED BY PROJECT DEVELOPER** (baseline); kebijakan pembatasan penjualan — PENDING MITRA APPROVAL
4. Arsitektur API: same-origin dengan reverse proxy — **APPROVED BY PROJECT DEVELOPER**

Pertanyaan terbuka (belum diputuskan):
1. Apakah database SQLite cukup untuk produksi satu cabang, atau perlu PostgreSQL?
2. Apakah foto bukti QRIS tetap disimpan di file sistem server, atau pindah ke cloud storage?
3. Apakah ada estimasi jadwal dan siapa pemilik keputusan teknis?
4. Apakah PROJECT_SCOPE.md v1.0 Draft disetujui oleh tim dan dosen?
5. Persetujuan bisnis dan akademik atas PRD v1.2.1 — PENDING ACADEMIC APPROVAL

================================================================================
25. DEFINITION OF DONE
================================================================================

- Semua functional requirement P0 memiliki tes penerimaan yang dapat dijalankan
- Semua business rules diverifikasi terhadap MIGRATION_AUDIT.md v1.1
- Scope alignment dengan PROJECT_SCOPE.md terdokumentasi
- Keputusan PROPOSED/PENDING APPROVAL telah mendapatkan persetujuan pengguna
- Non-functional requirements (keamanan, performa, responsivitas) ditetapkan
- Risk register telah ditinjau dan mitigasi ditetapkan
- PRD disetujui oleh tim dan dosen pembimbing sebelum melanjutkan ke desain UI/UX (Google Stitch) dan implementasi


================================================================================
APPENDIX A — REGRESSION PREVENTION MATRIX
================================================================================

Matriks berikut memetakan setiap temuan bug/UI dari project Android ke requirement terkait, prevention rule, acceptance criteria web, dan skenario regression test. Semua implementasi web yang belum dibuat ditandai NOT IMPLEMENTED atau NOT TESTED. Historical PASS Android tidak digunakan sebagai bukti keberhasilan web.

| ID | Risiko | Deskripsi risiko | Requirement terkait | Prevention rule | Acceptance criteria web | Skenario regression test | Status implementasi web |
|----|--------|------------------|---------------------|-----------------|-------------------------|--------------------------|-------------------------|
| BUG-01 | Persistent loading | Loading "Menghubungi pusat..." tidak hilang setelah hasil tersedia | FR-AUTH-001, FR-PAY-001, NFR-ERR-001 | Setiap API call harus memiliki penutupan loading pada success dan failure; tidak ada loading tanpa akhir | Loading berhenti pada setiap response (sukses/gagal); tidak ada layar tertahan loading tanpa tombol coba lagi | Mulai transaksi, simulasikan jaringan lambat, verifikasi loading hilang setelah response | NOT IMPLEMENTED |
| BUG-02 | Session persistence | Sesi login tidak persisten setelah browser refresh | FR-AUTH-002, SEC-002 | Sesi dipulihkan melalui HttpOnly cookie + pemeriksaan ke backend; tidak melewati login ulang selama valid | Browser refresh mempertahankan sesi yang valid; sesi expired memaksa login ulang | Login, refresh halaman, verifikasi sesi masih aktif; logout, refresh, verifikasi diarahkan ke login | NOT IMPLEMENTED |
| BUG-03 | Global rupiah formatting and parsing | Input nominal rupiah tidak memiliki pemisah ribuan; parsing tidak aman | BR-CUR-001, NFR-USAB-001 | Satu utility format/parse rupiah (Rp0, Rp1.000, Rp20.000, Rp150.000, -Rp85.000); pisahkan parser nominal uang dan kuantitas; field wajib kosong tidak dianggap nol | Semua halaman (input, struk, laporan, dashboard) menggunakan format konsisten; parsing aman dari format titik ribuan | Input nominal dengan pemisah ribuan, verifikasi tampilan dan nilai terkirim ke backend | NOT IMPLEMENTED |
| BUG-04 | Definitive rejection recovery | Pending journal terkunci saat penolakan definitif + shift tidak aktif/reload gagal | FR-PEND-001, BR-TXN-001 | Idempotency key stabil; definitive rejection menyelesaikan pending hanya jika key dan fingerprint sesuai; generic error bukan definitive rejection | Tidak ada transaksi ganda dari retry; pending dapat dipulihkan setelah refresh; pemulihan bekerja setelah shift ditutup/katalog berubah | Simulasikan gangguan jaringan, verifikasi pending journal tidak terkunci, coba ulang dengan key sama | NOT IMPLEMENTED |
| BUG-05 | Scroll reset, negative quantity, dynamic cart banner | Scroll kembali ke atas setelah kuantitas berubah; kuantitas negatif; banner keranjang tidak dinamis | FR-POS-001, FR-POS-003 | Update keranjang in-place tanpa reset scroll; kuantitas dibatasi 1-1000; tombol minus nonaktif pada qty 0 | Kuantitas tidak negatif; tidak ada scroll reset saat mengubah kuantitas; banner total diperbarui secara real-time | Ubah kuantitas berulang kali, verifikasi tidak ada scroll reset dan kuantitas tidak negatif | NOT IMPLEMENTED |
| BUG-06 | Nested scrolling | ScrollView bersarang pada katalog menyebabkan scroll tidak terkontrol | FR-POS-001 | Hindari nested scrollable container; katalog dan keranjang dalam satu konteks scroll yang valid | Katalog dapat discroll tanpa gangguan dari elemen scroll lain | Buka katalog dengan banyak item, verifikasi scroll halus tanpa nested scroll issue | NOT IMPLEMENTED |
| BUG-07 | Payment method switching | Dugaan crash saat berganti metode pembayaran; nominal tidak sesuai, kembalian salah | FR-PAY-001, FR-PAY-002, FR-PAY-003, BR-PAY-001, BR-PAY-002, BR-PAY-003 | Reset state pembayaran saat ganti metode; validasi ulang nominal dan kembalian per metode; tombol Bayar diaktifkan hanya saat valid | Berpindah metode Tunai/QRIS/Kombinasi tidak menyebabkan nominal salah atau crash; tombol Bayar berfungsi pada setiap metode | Ganti metode pembayaran beberapa kali, verifikasi total dan kembalian sesuai metode terpilih | NOT IMPLEMENTED |
| BUG-08 | Tombol Bayar tidak dapat diakses | Tombol Bayar tidak terlihat atau tidak dapat diklik | FR-PAY-001, FR-PAY-002, FR-PAY-003 | Tombol pembayaran di-dock ke halaman utama, selalu terlihat dan dapat diakses | Tombol Bayar selalu terlihat dan dapat diklik setelah keranjang tidak kosong dan total valid | Buka POS, tambah item, verifikasi tombol Bayar terlihat dan dapat diklik | NOT IMPLEMENTED |
| BUG-09 | Layout Buka Shift tidak dapat digunakan | Tombol Buka Shift dan input Kas terpotong pada viewport kecil | FR-SHIFT-001 | Layout Buka Shift responsif pada mobile/tablet/desktop; input utama tidak terpotong | Buka shift dapat diakses pada semua viewport; input kas pembuka dan stok pembuka terlihat penuh | Buka halaman Buka Shift pada mobile, verifikasi semua input terlihat dan dapat diisi | NOT IMPLEMENTED |
| BUG-10 | Stock discrepancy handling | Shift ditutup dengan selisih stok fisik non-nol tanpa peringatan/mutasi | FR-SHIFT-002, BR-SHIFT-003, BR-SHIFT-004 | Tampilkan stok sistem, stok fisik, dan selisih sebelum konfirmasi; wajib input alasan; owner menyetujui/tolak; penyesuaian idempotent dengan audit trail | Selisih dicatat sebagai temuan audit; tidak ada penyesuaian otomatis tanpa otorisasi; dashboard owner menampilkan selisih belum diselesaikan | Tutup shift dengan stok fisik berbeda, verifikasi peringatan muncul dan selisih dicatat | NOT IMPLEMENTED |
| UI-01 | Global Stitch Design Fidelity | Desain final tidak sesuai referensi Google Stitch; tombol generik, scroll reset | NFR-RESP-001, NFR-USAB-001, Section 15.10 | Setiap layar dibandingkan dengan referensi Stitch pada state dan viewport setara; visual acceptance disertai screenshot aktual | Semua state tersedia (loading, empty, error, pending, success, shift aktif/tidak aktif); tombol utama tidak terpotong; tidak ada scroll reset | Bandingkan setiap layar dengan referensi Stitch, kumpulkan screenshot per viewport/state | NOT IMPLEMENTED |

Catatan: Semua status implementasi web di atas adalah NOT IMPLEMENTED karena aplikasi web belum dibangun pada tahap ini.

--- Akhir baseline PRD versi 1.2.1; Addendum F3-EXT v1.0 ditambahkan setelah baseline ---

================================================================================
26. ADDENDUM F3-EXT — INVENTORI MULTIPRODUK DAN PENERIMAAN KIRIMAN MULTI-ITEM
================================================================================

Status: DRAFT — keputusan desain teknis F3-EXT telah dikunci oleh pengembang proyek. Belum diklaim sebagai persetujuan mitra UMKM atau dosen pembimbing.
Berlaku untuk: implementasi web pada satu cabang PLAJU.
Dokumen ini memperinci S02 (Master Produk), S05 (Manajemen Inventori), dan S06 (Manajemen Shift). Jika uraian baseline sebelumnya masih menyebut satu qty per delivery atau satu angka stok untuk seluruh inventori, addendum ini menjadi acuan F3-EXT.

26.1 Keputusan desain yang dikunci

1. Satu nomor KRM mewakili tepat satu dokumen penerimaan kiriman.
2. Satu KRM memiliki satu atau lebih detail produk; setiap detail menyimpan produk, kuantitas, dan satuan.
3. Nomor KRM dibuat otomatis melalui alokasi F3-ENH-01. Pengguna tidak mengetik atau mengubah nomor KRM.
4. Satu KRM boleh berisi beberapa produk Independent dan/atau komponen stok Shared Pool.
5. Produk Untracked tidak dapat dimasukkan ke KRM dan tidak menghasilkan mutasi stok.
6. Penerimaan satu KRM dan seluruh mutasi stok detailnya harus berhasil atau gagal sebagai satu transaksi database.
7. Pengulangan operasi dengan operation_id dan payload identik bersifat idempoten. Payload berbeda dengan operation_id yang sama ditolak sebagai konflik.
8. Nomor khusus historis @open tetap menjadi referensi internal pembukaan shift dan tidak masuk urutan nomor KRM.

26.2 Model produk dan metode stok

Atribut type yang sudah ada (eceran/paket) tetap digunakan untuk klasifikasi cara produk dijual. Atribut tersebut tidak lagi menjadi penentu tunggal perilaku inventori. Perilaku inventori ditentukan oleh stock_mode.

| stock_mode | Arti | Penerimaan KRM | Penjualan |
|---|---|---|---|
| independent | Produk memiliki saldo stok sendiri | Diizinkan | Mengurangi saldo produk itu sendiri |
| shared_pool | Produk jual mengambil stok dari satu atau lebih komponen bersama | Produk jual tidak diterima langsung; komponen stoknya yang diterima | Mengurangi komponen berdasarkan package_composition |
| untracked | Produk tidak dikelola kuantitas stoknya | Ditolak | Tidak membuat mutasi dan tidak menjalankan validasi ketersediaan stok |

Atribut is_internal menandai item stok internal yang bukan produk jual POS. Contoh: catalog ID 5, Stok Gabungan Dimsum, menjadi stock holder internal dengan stock_mode=independent dan is_internal=1. Produk varian dimsum yang memakai komponen tersebut menggunakan stock_mode=shared_pool dan komposisi 8 buah per paket sesuai konfigurasi yang telah ada.

Keputusan final pengguna (15 Des 2026) — klasifikasi produk jual:

- Produk dimsum paket dengan komposisi canonical ke ID 5: `shared_pool`.
- Semua produk jual non-dimsum (mie ayam chili oil, kopi, chili oil cocolan, air mineral, dan produk kemasan/prepared lainnya): `untracked` secara default. Produk ini tetap masuk katalog dan laporan omzet, tidak membutuhkan komposisi/resep, tidak masuk KRM, tidak mengurangi stok, dan tidak masuk pemeriksaan stok fisik/discrepancy.
- `independent` pada produk jual hanya dipakai bila Owner secara eksplisit menetapkan produk kemasan yang memang dikelola stoknya sendiri (termasuk item internal ID 5). Penetapan ini adalah keputusan konfigurasi Owner, bukan default.
- Contoh API/inventori sebelumnya yang menempatkan Air Mineral sebagai independent digantikan keputusan ini: Air Mineral adalah `untracked`.

Aturan penting:
- Kategori produk hanya untuk pengelompokan tampilan/laporan; kategori tidak menentukan stock_mode.
- Item internal tidak ditampilkan sebagai produk yang dapat dibeli pelanggan.
- Produk shared_pool wajib memiliki komposisi yang valid dan mengarah ke item stock holder.
- Produk untracked tidak boleh memiliki saldo inventori yang ditampilkan seolah-olah 0; saldo/available quantity untuk mode ini bernilai null atau tidak ditampilkan.
- Untuk produk baru, Owner wajib menentukan kategori aktif. Penentuan stock_mode diwajibkan sebelum produk diaktifkan. Produk draft/nonaktif boleh disimpan dengan stock_mode NULL atau dengan salah satu nilai enum yang valid (independent, shared_pool, untracked). Perubahan stock_mode setelah terdapat histori penjualan atau mutasi tidak diperbolehkan melalui edit katalog biasa; diperlukan prosedur migrasi/koreksi terkontrol.
- Aktivasi produk wajib memeriksa stock_mode: create produk yang diminta aktif tanpa stock_mode valid (NULL atau di luar enum independent/shared_pool/untracked) wajib ditolak HTTP 400; mengubah produk nonaktif menjadi aktif dengan stock_mode NULL/ilegal juga ditolak HTTP 400. Produk draft/nonaktif boleh disimpan tanpa stock_mode (NULL) atau dengan mode valid. Form katalog Owner menyediakan pemilihan stock_mode (label: Independent — saldo stok sendiri; Shared Pool — stok komponen bersama; Untracked — tidak menghasilkan stock_movement) tanpa mengasumsikan default, dan backend adalah otoritas validasi independen.

26.3 Functional requirements F3-EXT

**FR-EXT-INV-001 — Kategori produk**
- Owner dapat memilih kategori ketika membuat atau mengubah produk.
- Kategori disimpan sebagai master data dan dapat dipilih ulang.
- Kategori tidak mengubah perhitungan stok.
- Produk historis boleh memiliki category_id null sampai dilakukan klasifikasi; produk baru wajib memiliki kategori aktif.

**FR-EXT-INV-002 — Konfigurasi metode stok**
- Owner menentukan stock_mode: independent, shared_pool, atau untracked.
- Sistem memvalidasi aturan komposisi dan status internal.
- Produk internal tidak dapat ditambahkan ke keranjang POS.
- Perubahan metode stok yang berpotensi mengubah histori ditolak oleh API katalog biasa.

**FR-EXT-INV-003 — Saldo dan ketersediaan inventori**
- Saldo dasar dihitung dari stock_movement untuk setiap item stock holder independent.
- Saldo bukan angka yang diedit langsung; setiap perubahan harus memiliki stock_movement.
- Ketersediaan produk shared_pool dihitung dari saldo komponen dan kuantitas komposisinya. Untuk satu komponen, available quantity = floor(saldo komponen / quantity komposisi). Untuk beberapa komponen, gunakan nilai minimum hasil pembagian seluruh komponen.
- Keputusan teknis F3-EXT (17 Des 2026, bukan persetujuan bisnis/akademik): paket shared_pool hanya dapat dijual bila seluruh komponen wajib ada, aktif, dan berstock_mode independent. Bila ada komponen nonaktif, tidak ditemukan, atau tidak valid, available_quantity menjadi 0 dan can_sell=false; saldo ledger komponen tetap dipertahankan dan produk nonaktif tetap ditampilkan untuk audit. Reaktivasi seluruh komponen memulihkan ketersediaan sesuai rumus yang sama.
- Produk untracked tidak memiliki saldo stok dan tidak mengurangi stok saat dijual.

**FR-EXT-DEL-001 — Penerimaan kiriman multi-item**
- Kasir atau owner dengan shift aktif dapat menerima satu KRM yang berisi beberapa produk.
- Setiap detail memiliki catalog_id, quantity, dan snapshot nama/satuan saat penerimaan.
- Item yang boleh diterima adalah stock holder independent, termasuk item internal seperti Stok Gabungan Dimsum.
- Produk shared_pool yang merupakan produk jual dan produk untracked tidak boleh menjadi detail penerimaan.
- Produk yang sama hanya boleh muncul satu kali dalam satu KRM. UI menggabungkan penambahan kuantitas produk yang sama; backend menolak catalog_id duplikat pada payload mentah.
- Setiap detail menghasilkan satu stock_movement bertipe masuk.
- Semua insert header, detail, mutasi, dan konsumsi alokasi KRM berada dalam satu transaksi BEGIN IMMEDIATE.

**FR-EXT-INV-004 — Integrasi penjualan**
- Independent: penjualan mengurangi stok produk itu sendiri.
- Shared Pool: penjualan mengurangi komponen berdasarkan package_composition.
- Untracked: penjualan tidak membuat stock_movement dan tidak memerlukan validasi stok.
- Validasi stok dilakukan di backend dalam transaksi yang sama dengan penyimpanan penjualan.
- Transaksi gagal, batal, atau duplikat tidak boleh menghasilkan mutasi stok ganda.
- Bila terdapat discrepancy pending pada komponen/holder, validasi memakai `safe_available` konservatif (FR-EXT-DISC-001), bukan `book_stock` mentah. Penjualan tetap boleh berjalan selama kebutuhan tidak melebihi stok aman.

**FR-EXT-POS-001 — POS sederhana (keputusan final pengguna)**

- F3-EXT mencakup POS web sederhana: pemilihan produk aktif, input kuantitas per baris, keranjang belanja, perhitungan subtotal dan total, penyelesaian transaksi (checkout), dan histori penjualan yang dapat dibaca kembali.
- Satu transaksi/keranjang dapat berisi produk `shared_pool` (dimsum) dan produk `untracked` (mis. kopi, mie ayam) sekaligus; dampak stok per baris mengikuti `stock_mode` baris tersebut dalam satu transaksi penjualan atomik.
- Produk `untracked` wajib dapat dijual tanpa komposisi dan tanpa mutasi stok; produk `is_internal=1` tidak pernah dapat dipilih/dijual.
- Metode pembayaran dan kebijakan pembayaran (pilihan metode yang diizinkan, uang diterima/kembalian, aturan kombinasi) telah diputuskan F4: Tunai/QRIS/Kombinasi, `received=cash_amount+qr_amount>=total`, kembalian `received-total`; `expected_total` wajib dan server menolak 409 `PRICE_CHANGED` bila total berbeda tanpa sale. OD-EXT-1 tidak lagi open.
- Pencatatan penjualan web (`POST /api/sale`) terimplementasi di backend web F4; endpoint ini bukan 501. Status requirement upload bukti QRIS di UI F4: belum tersedia (hanya field opsional `qr_photo_ref` di API/opsional); UI F4 belum mengimplementasikan upload. Ini requirement PRD/UI yang masih terbuka, bukan klaim F4 sudah lengkap.

**FR-EXT-SHIFT-001 — Audit stok per produk**
- Audit pembukaan dan penutupan shift mencatat stok sistem dan stok fisik untuk setiap stock holder independent, termasuk item internal. Pemeriksaan fisik pada BUKA shift wajib sama seperti tutup shift (keputusan final pengguna): sistem menampilkan stok aplikasi, operator menghitung fisik dan memasukkan hasil, sistem membandingkan; sama = shift berjalan normal, berbeda = discrepancy `pending` untuk Owner.
- Produk shared_pool tidak dihitung fisik secara terpisah karena stoknya berasal dari komponen bersama.
- Produk untracked tidak masuk audit inventori.
- Kolom legacy duty.sys_open, duty.phys_open, duty.sys_close, dan duty.phys_close tetap merepresentasikan item stok gabungan dimsum ID 5 selama masa kompatibilitas.
- Selisih tidak otomatis mengubah saldo. Selisih penutupan dicatat sebagai stock_discrepancy per item dan mengikuti alur pemeriksaan owner yang sudah ditetapkan.
- Data discrepancy minimal: stok aplikasi (`book_stock`/`projected_physical` sesuai FR-EXT-DISC-001), stok fisik, selisih, operator, shift, waktu pemeriksaan, alasan bila tersedia, dan status verifikasi.

**FR-EXT-DISC-001 — Penjualan saat discrepancy pending (keputusan final pengguna)**

Kasir tetap boleh membuka shift dan menjual dimsum meskipun ada discrepancy `pending`. Yang dilarang hanya perubahan stok aplikasi otomatis oleh sistem karena discrepancy. Model final D1-D3 (disetujui pengguna 15 Des 2026): satu discrepancy case aktif per produk/stock holder; pemeriksaan berikutnya memperbarui anchor case yang sama (histori pemeriksaan immutable); tidak ada dua pending case untuk produk yang sama. Definisi per holder (dihitung server):

```
book_stock          = saldo ledger stock_movement saat ini
anchor_physical     = hasil pemeriksaan fisik terakhir pada kasus aktif
anchor_book_stock   = book_stock pada saat anchor dibuat
projected_physical  = anchor_physical + (book_stock - anchor_book_stock)
pending_delta       = projected_physical - book_stock
                      (= anchor_physical - anchor_book_stock; konstan di antara pemeriksaan,
                       tidak berubah oleh penjualan/penerimaan)
safe_available      = max(0, min(book_stock, projected_physical))
sys_stock_at_audit  = projected_physical saat pemeriksaan yang menciptakan discrepancy
```

Bila tidak ada kasus aktif: `projected_physical = book_stock`, `pending_delta = 0`, `safe_available = book_stock` (clamp >= 0).

- Penerimaan KRM dan penjualan tetap mengurangi/menambah `book_stock` melalui ledger seperti biasa; keduanya TIDAK mengubah anchor maupun `pending_delta` — karena itu discrepancy tidak pernah terhitung dua kali: projected ikut bergerak sebesar mutasi yang sama dengan book.
- Pemeriksaan berikutnya membandingkan hasil hitung terhadap `projected_physical` dan memperbarui anchor case yang sama: sama dengan projected -> kasus tetap pending (D3); sama dengan `book_stock` -> kasus dapat ditutup `reconciled_without_adjustment` tanpa movement; berbeda dari keduanya -> anchor diperbarui ke observasi terbaru, kasus tetap aktif. Tidak ada discrepancy baru dibuat selama kasus lama aktif.
- REJECT oleh Owner (F5, §26.9) TIDAK menutup kasus dan TIDAK membuat movement: status menjadi `recount_required`, tercatat identitas Owner/waktu/alasan, dan `safe_available` TIDAK meningkat hanya karena penolakan. Pemeriksaan fisik ulang (recount) wajib sebelum kasus ditutup atau diajukan kembali — aturan D2 di §26.9.
- APPROVE oleh Owner (F5) mengikat versi anchor: approval membawa `case_version` yang dilihat Owner; bila anchor berubah sejak itu, approval ditolak 409 (stale) dan Owner wajib melihat nilai terbaru. Approve membuat tepat satu movement penyesuaian sebesar `pending_delta` efektif terbaru dan menutup kasus dalam satu transaksi atomik.
- Validasi stok dan penyimpanan penjualan dilakukan atomik di backend dalam transaksi yang sama; penjualan yang melampaui `safe_available` ditolak tanpa mutasi parsial.
- Owner dapat melihat jumlah/detail discrepancy pending (mekanisme existing `stock_discrepancy` list); koreksi saldo hanya melalui verifikasi dan persetujuan Owner.

**FR-EXT-HIST-001 — Riwayat KRM**
- Owner dapat melihat seluruh penerimaan cabang.
- Kasir hanya dapat melihat penerimaan pada shift yang menjadi kewenangannya.
- Daftar/detail menampilkan nomor KRM, tanggal, penerima, sumber/catatan, dan seluruh detail produk.
- Riwayat historis satu-produk tetap dapat ditampilkan setelah migrasi.

26.4 Business rules

| ID | Aturan |
|---|---|
| BR-EXT-001 | Satu KRM = satu header delivery dan minimal satu delivery_item. |
| BR-EXT-002 | Nomor KRM harus berasal dari delivery_reference_allocation yang cocok dengan operator, shift, dan operation_id. |
| BR-EXT-003 | KRM hanya menerima item stock_mode=independent. |
| BR-EXT-004 | is_internal=1 boleh diterima sebagai item stok, tetapi tidak boleh dijual di POS. |
| BR-EXT-005 | shared_pool mengambil stok dari komponen; produk jual shared_pool tidak boleh diterima sebagai stok langsung. |
| BR-EXT-006 | untracked tidak dapat diterima melalui KRM dan tidak membuat mutasi stok. |
| BR-EXT-007 | Quantity setiap detail adalah integer positif dalam satuan katalog; tidak boleh dijumlahkan lintas satuan pada header. |
| BR-EXT-008 | operation_id yang sama + fingerprint payload identik mengembalikan hasil sebelumnya; fingerprint berbeda menghasilkan HTTP 409. |
| BR-EXT-009 | Kegagalan satu detail membatalkan seluruh penerimaan dan tidak mengonsumsi alokasi KRM. |
| BR-EXT-010 | Riwayat delivery lama dan stock_movement lama tidak dihapus atau dihitung ulang saat migrasi. |

26.5 Acceptance criteria

| ID | Kriteria penerimaan |
|---|---|
| AC-EXT-01 | Owner dapat membuat produk Independent, Shared Pool, dan Untracked dengan konfigurasi valid. |
| AC-EXT-02 | Produk Untracked tidak muncul sebagai pilihan item penerimaan KRM. |
| AC-EXT-03 | Satu KRM dapat menerima item stok gabungan dimsum dan beberapa produk Independent dalam satu submit. |
| AC-EXT-04 | Satu submit menghasilkan satu header KRM, beberapa detail, dan satu mutasi masuk per detail. |
| AC-EXT-05 | Retry payload identik tidak menambah saldo untuk kedua kalinya. |
| AC-EXT-06 | Retry operation_id yang sama dengan isi berbeda ditolak 409 tanpa mutasi. |
| AC-EXT-07 | Jika satu item tidak valid atau gagal disimpan, tidak ada header/detail/mutasi parsial dan alokasi tidak dikonsumsi. |
| AC-EXT-08 | Penjualan Independent, Shared Pool, dan Untracked menghasilkan dampak stok sesuai stock_mode. |
| AC-EXT-09 | Audit shift mencatat semua stock holder independent dan tidak menghitung produk Untracked/Shared Pool sebagai saldo mandiri. |
| AC-EXT-10 | Data penerimaan, saldo stok, dan histori sebelum migrasi tetap konsisten setelah migrasi. |
| AC-EXT-11 | Penjualan satu paket dimsum mengurangi Stok Gabungan sejumlah komposisinya (canonical 8) tepat satu kali. |
| AC-EXT-12 | Penjualan kopi (untracked) tercatat di histori/omzet tanpa stock_movement dan tanpa komposisi. |
| AC-EXT-13 | Penjualan mie ayam (untracked) tidak membutuhkan komposisi dan tidak mengurangi stok apa pun. |
| AC-EXT-14 | Satu keranjang/transaksi berisi dimsum (shared_pool) dan kopi/mie ayam (untracked) tersimpan sebagai satu transaksi sah dengan dampak stok per mode barisnya. |
| AC-EXT-15 | Satu KRM berhasil menyimpan beberapa detail produk inventory-tracked dalam satu penerimaan. |
| AC-EXT-16 | Kegagalan satu detail KRM membatalkan seluruh penerimaan (tidak ada header/detail/movement parsial, alokasi tidak terkonsumsi). |
| AC-EXT-17 | Pemeriksaan stok buka/tutup dengan hasil sama tidak menghasilkan discrepancy baru. |
| AC-EXT-18 | Pemeriksaan stok berbeda menghasilkan discrepancy `pending` berisi stok aplikasi, stok fisik, selisih, operator, shift, waktu, alasan bila ada, status verifikasi. |
| AC-EXT-19 | Kasir tetap dapat menjual dimsum saat discrepancy komponen berstatus pending. |
| AC-EXT-20 | Penjualan dibatasi `safe_available`: kebutuhan melebihi stok aman ditolak atomik tanpa mutasi; kebutuhan dalam stok aman diterima. |
| AC-EXT-21 | Pemeriksaan berikutnya membandingkan terhadap `projected_physical` sehingga discrepancy pending yang sama tidak terhitung dua kali. |
| AC-EXT-22 | Persistensi persetujuan Owner atas discrepancy tercatat (F3-EXT); penerapan koreksi sebagai mutasi penyesuaian tercatat di histori adalah tanggung jawab F5 (AC-EXT-22b/F5, §26.9). |
| AC-EXT-23 | Penjualan dan penerimaan konkuren tidak menghasilkan stok negatif dan tidak menggandakan mutasi. |
| AC-EXT-24 | Paket shared_pool aktif dengan seluruh komponen aktif/valid dapat dijual; bila ada komponen nonaktif/tidak ditemukan/tidak valid, available=0 dan can_sell=false tanpa menghapus ledger; reaktivasi memulihkan. |
| AC-EXT-25 | Produk untracked tidak pernah muncul di stock_movement, KRM, maupun audit stok fisik/discrepancy. |
| AC-EXT-26 | Hanya satu kasus discrepancy aktif per produk; audit berikutnya saat kasus aktif memperbarui anchor kasus yang sama dan tidak membuat kasus kedua (tercakup di matriks §26.11). |
| AC-EXT-27 | Reject Owner mencatat identitas/waktu/alasan, status menjadi `recount_required`, dan `safe_available` tidak meningkat; recount sama dengan book menutup kasus sebagai `reconciled_without_adjustment` tanpa movement. |
| AC-EXT-28 | Approval dengan `case_version` usang ditolak 409 tanpa movement; approval versi terbaru membuat tepat satu movement penyesuaian dan menutup kasus secara atomik. |

26.6 Batasan F3-EXT

- Tetap satu cabang PLAJU; tidak menambahkan konsolidasi multi-cabang.
- Tidak mencakup purchase order, pembayaran supplier, hutang supplier, atau modul akuntansi pembelian.
- Tidak mencakup produksi/recipe management umum di luar komposisi stok yang dibutuhkan untuk Shared Pool.
- Tidak mengubah integrasi pembayaran QRIS.
- Tidak melakukan penyesuaian stok otomatis hanya karena hasil hitung fisik berbeda.
- Kategori awal belum dikunci namanya; master kategori harus dapat dikonfigurasi Owner dan tidak boleh mengasumsikan daftar kategori yang belum dikonfirmasi mitra.

26.7 Ketentuan migrasi dan regresi

- Migrasi harus mempertahankan seluruh row delivery historis, nomor ref, penerima, sumber, waktu, dan qty asal.
- Setiap delivery lama dipetakan menjadi satu header dan satu detail item stok gabungan dimsum (catalog ID 5). Tabel arsip delivery_legacy dipertahankan read-only sebagai bukti sumber.
- Migrasi tidak membuat stock_movement baru untuk histori yang sudah memiliki mutasi; hal itu akan menggandakan stok.
- Jika relasi detail historis ke stock_movement tidak dapat dipastikan secara unik, stock_movement_id historis boleh null dan sumber audit tetap delivery_legacy + stock_movement asli.
- Semua produk existing harus diklasifikasikan secara eksplisit. Migrasi diblokir jika ada produk aktif yang belum memiliki stock_mode yang dapat diverifikasi. Aturan klasifikasi default keputusan final: paket dimsum canonical -> `shared_pool`, ID 5 -> internal `independent`, produk jual non-dimsum lain -> `untracked`; `independent` untuk produk jual hanya bila Owner menetapkannya secara eksplisit.
- Kolom `stock_mode` ditambahkan sebagai nullable secara fisik (kontrak R1, disetujui 16 Des 2026: tanpa rebuild tabel catalog), diisi oleh klasifikasi eksplisit di atas, lalu divalidasi startup EXT fail-closed (menolak null/di luar enum untuk produk aktif; produk nonaktif boleh NULL). Aktivasi produk wajib memeriksa stock_mode valid (create aktif tanpa mode valid ditolak HTTP 400; draft/nonaktif boleh NULL) dan backend adalah otoritas validasi; perubahan stock_mode setelah produk memiliki histori mengikuti aturan di atas. ADD COLUMN NOT NULL tanpa default dilarang.
- Urutan trigger migrasi wajib: rename `delivery` -> `delivery_legacy` (trigger `delivery_guard` ikut pindah ke tabel arsip), buat tabel delivery/delivery_item baru TANPA guard, backfill header+detail, baru pasang `delivery_guard` baru — memasang guard sebelum backfill terbukti menolak histori duty tertutup.
- Jalankan foreign_key_check, integrity_check, verifikasi saldo per catalog_id, verifikasi jumlah header/detail, serta regression seluruh fitur F3 sebelum acceptance.

--- Akhir Addendum F3-EXT PRD ---

26.8 POS sederhana (ringkasan kontrak; detail di API_CONTRACT §13.11)

POS web F3-EXT adalah pencatatan penjualan sederhana satu cabang: pilih produk aktif yang dapat dijual (shared_pool/untracked/independent-penjualan, bukan internal), atur kuantitas, tampilkan subtotal per baris dan total, selesaikan transaksi secara atomik di backend (`POST /api/sale`), dan tampilkan histori penjualan. Validasi stok, perhitungan dampak per mode, dan penyimpanan sale+sale_item+mutasi terjadi dalam satu transaksi backend; kegagalan satu baris membatalkan seluruh transaksi. Metode dan kebijakan pembayaran belum diputuskan (OD-EXT-1).

26.9 Owner verification dan dependensi F5 (keputusan final pengguna)

Roadmap existing menempatkan approval dan penyesuaian stok (stock adjustment) di F5: DATABASE_DESIGN baseline menyatakan "Approval selisih stok dan penyesuaian stok tetap F5" dan `backend/schema.py` mencatat hal yang sama. Pembagian scope yang konsisten dan tidak memindahkan alokasi F5 secara diam-diam:

- F3-EXT: pencatatan discrepancy per item pada pemeriksaan buka/tutup, visibilitas Owner atas discrepancy pending (list existing digeneralisasi per item), perhitungan `pending_delta`/`projected_physical`/`safe_available`, dan penolakan penjualan melebihi stok aman.
- F5: keputusan verifikasi Owner (approve/reject) yang menerapkan koreksi — pembuatan stock_movement penyesuaian yang tercatat dalam histori, penyelesaian `pending_delta`, dan efeknya pada `projected_physical`. AC-EXT-22 dipecah: 22 (pencatatan keputusan Owner) menjadi prasyarat F5; 22b (koreksi tercatat di histori) adalah kriteria F5. Semantik final D1-D3:
  - APPROVE: hanya dari status `pending`, mengikat `case_version` yang dilihat Owner; anchor berubah sejak halaman dibuka -> 409 stale, Owner wajib melihat ulang nilai terbaru. Sukses: tepat satu movement penyesuaian sebesar `pending_delta` efektif terbaru + status `approved` + `book_stock` menjadi sama dengan `projected_physical` sebelum approval, dalam satu transaksi atomik. Dua Owner bersamaan: yang pertama menang; yang kedua menerima 409 (kasus sudah berubah status/versi).
  - REJECT: tidak ada movement; status -> `recount_required` (tercatat Owner, waktu, alasan); kasus TIDAK ditutup; `safe_available` tidak meningkat karena penolakan. Dua Owner bersamaan: hanya transisi pertama yang berlaku, berikutnya 409.
  - RECOUNT (pemeriksaan fisik ulang sesudah reject): (1) fisik == `book_stock` -> tutup `reconciled_without_adjustment`, tanpa movement; (2) fisik == `projected_physical` (≠ book) -> kasus kembali `pending` dengan anchor diperbarui, perbedaan terkonfirmasi untuk diajukan ulang; (3) fisik berbeda dari keduanya -> anchor diperbarui ke observasi terbaru, status kembali `pending`, histori audit lama immutable; (4) hasil recount masih ≠ book -> Owner dapat mengajukan kembali approval berdasarkan `pending_delta` efektif terbaru (dengan `case_version` baru).
- Selama koreksi belum diterapkan F5, discrepancy berstatus pending terus masuk `pending_delta`; tidak ada penyesuaian otomatis oleh F3-EXT dalam bentuk apa pun.
- Status implementasi F5 (18 Des 2026): backend/UI approval-reject-recount, koreksi/retur/refund, dan manajemen akun telah diimplementasikan pada `feature/f5`; full backend, F1 integration, Vitest, dan Playwright gate teknis lulus. UAT final, UAT perangkat nyata, dan persetujuan bisnis/akademik tetap pending dan tidak diklaim.

26.10 Open decisions (belum disepakati — jangan diasumsikan)

| ID | Keputusan | Status |
|---|---|---|
| OD-EXT-1 | Metode pembayaran yang diizinkan dan kebijakannya (tunai/QRIS/kombinasi, uang diterima & kembalian, pencatatan selisih pembayaran) untuk POS web | Diterapkan F4: Tunai/QRIS/Kombinasi; `expected_total` + 409 `PRICE_CHANGED`; field baseline tidak lagi mengikat |
| OD-EXT-2 | Produk kemasan apa saja (jika ada) yang ditetapkan Owner sebagai independent tracked di luar internal ID 5 | Belum ada daftar; default seluruh non-dimsum untracked |
| OD-EXT-3 | Jadwal penerapan F5 untuk approval+adjustment (AC-EXT-22b) dan perlakuan discrepancy pending yang menumpuk sampai F5 | Mengikuti roadmap F5; `safe_available` berlaku sejak F3-EXT |

--- Akhir keputusan final F3-EXT 15 Des 2026 ---

26.11 Lifecycle kasus discrepancy dan matriks numerik (D1-D3 final)

Status kasus: `pending` -> `approved` (F5, dengan movement) | `pending` -> `recount_required` (F5 reject) -> recount -> `pending` (anchor baru, diajukan ulang) atau `reconciled_without_adjustment` (recount == book, tanpa movement). Status legacy `rejected` pada row historis tetap terbaca sebagai histori dan tidak dipakai untuk kasus EXT baru. Kasus adalah per katalog (bukan per shift) sehingga tetap aktif lintas pergantian shift; setiap observasi terikat duty pemeriksanya di `duty_inventory_count`.

Matriks (awal tiap baris book=100 kecuali disebut lain; anchor ditulis fisik/book-saat-anchor; movement = movement stok yang terjadi):

| # | Skenario | Book | Anchor | pending_delta | Projected | Safe | Movement | Status kasus |
|---|---|---|---|---|---|---|---|---|
| 1 | Approve: audit fisik 90 -> kasus; Owner approve versi terkini | 100->90 | 90/100 | -10 -> 0 | 90 | 90 | penyesuaian -10 | approved |
| 2 | Reject: audit 90; Owner reject (alasan tercatat) | 100 | 90/100 | -10 (tetap) | 90 | 90 (tidak naik) | tidak ada | recount_required |
| 3 | Recount sesudah reject, fisik 90 (= projected) | 100 | 90/100 (anchor baru tercatat) | -10 | 90 | 90 | tidak ada | pending (diajukan ulang) |
| 4 | Recount sesudah reject, fisik 100 (= book) | 100 | — | -10 -> 0 | 90 -> 100 | 90 -> 100 | tidak ada | reconciled_without_adjustment |
| 5 | Recount berbeda keduanya: sesudah kasus2, recount fisik 85 | 100 | 85/100 | -15 | 85 | 85 | tidak ada | pending (anchor 85) |
| 6 | Audit ulang biasa, fisik == projected: kasus -10 (anchor 90/100), audit fisik 90 | 100 | 90/100 -> 90/100 | -10 | 90 | 90 | tidak ada | pending (anchor diperbarui, histori lama immutable) |
| 7 | Audit ulang == book: kasus -10, audit fisik 100 | 100 | — | -10 -> 0 | 90 -> 100 | 90 -> 100 | tidak ada | reconciled_without_adjustment |
| 8 | Penjualan di antara audit: kasus -10 (90/100), jual 10, audit fisik 85 | 90 | 85/90 | -5 | 85 | 85 | keluar 10 (penjualan sah) | pending (anchor 85/90) |
| 9 | Penerimaan KRM di antara audit: kasus -10 (90/100), terima +20, audit fisik 112 | 120 | 112/120 | -8 | 112 | 112 | masuk 20 (KRM) | pending (anchor 112/120) |
| 10 | Jual+terima bersamaan sesudah kasus: jual 10 dan terima 20 diserialisasi backend; book 110, anchor tetap 90/100 | 110 | 90/100 | -10 | 100 | 100 | keluar 10 + masuk 20, masing-masing sekali | pending (tidak berubah oleh konkurensi) |
| 11 | Stale approval: Owner membuka kasus v1 (anchor 90/100); audit baru memperbarui anchor (v2, fisik 85); Owner approve dengan v1 | 100 | 85/100 | -15 | 85 | 85 | tidak ada (approve ditolak) | approval 409 stale; kasus tetap pending v2 |
| 12 | Dua Owner approve bersamaan (keduanya v terkini): transaksi pertama menang | 100->90 | 90/100 | -10 -> 0 | 90 | 90 | tepat satu penyesuaian -10 | approved; Owner kedua 409 |
|   | Dua audit bersamaan: diserialisasi BEGIN IMMEDIATE; audit kedua membandingkan terhadap projected sesudah audit pertama dan memperbarui anchor yang sama | 100 | fisik audit kedua | delta terhadap projected terbaru | = fisik terakhir | mengikuti projected | tidak ada movement audit | tepat satu kasus aktif |
| 13 | Pergantian shift: kasus aktif dari shift sebelumnya; shift berikut dibuka (audit buka wajib) dengan fisik == projected | book shift baru | jangkar diperbarui oleh audit buka shift baru | tetap | = fisik | tetap dibatasi selama kasus aktif | tidak ada oleh pergantian itu sendiri | pending lintas shift (per katalog, bukan per shift) |

--- Akhir §26.11 ---

---

## Status implementasi F6 (catatan teknis, 18 Des 2026)

F6-01 sampai F6-05 diimplementasikan pada cabang `feature/f6` dengan schema
teknis `user_version=7` dan marker `f6_schema_marker(revision=1)`. Riwayat/
detail/shift, laporan F6 (plus endpoint legacy untuk dashboard), rekonsiliasi
QRIS manual, bukti QRIS, dan backup/restore terisolasi memiliki backend, UI,
test API/E2E, dan dokumentasi sinkron. UAT final, persetujuan bisnis, dan
persetujuan akademik tetap pending; angka RPO/RTO, toleransi selisih QRIS,
retensi, dan kebijakan atribusi tidak diklaim sebagai kesepakatan bisnis.
