# MIGRATION_AUDIT.md — Versi 1.1

TAHAP 2.1 — MIGRATION AUDIT VALIDATION & REVISION
Migrasi Dimsum Mentai Cihuy POS dari Native Android ke React Web (TypeScript)

================================================================================
1. DOCUMENT VERSION AND REVISION HISTORY
================================================================================

| Versi | Tanggal | Perubahan | Penulis |
|-------|---------|-----------|---------|
| 1.0 | 11 Des 2026 | Audit awal Tahap 2 | Hermes Agent |
| 1.1 | 11 Des 2026 | Revisi berdasarkan PROJECT_SCOPE.md, koreksi path repository, klasifikasi ulang komponen migrasi, validasi endpoint API, pemisahan status pengujian, alignment scope, keputusan teknis, dan syarat kesiapan PRD | Hermes Agent |

Status dokumen: REVISI SELESAI, siap untuk review.
File tujuan: C:\capstone\cihuy-web\docs\MIGRATION_AUDIT.md
Referensi scope: C:\capstone\cihuy-web\docs\PROJECT_SCOPE.md (VERIFIED, 158 baris, 12.736 byte)

================================================================================
2. EXECUTIVE SUMMARY
================================================================================

Project Android Dimsum Mentai Cihuy (lokal: C:\capstone\cihuy-android, branch
fix/business-logic-restoration, commit f4cdc4a, working tree ada perubahan
belum di-commit) adalah aplikasi POS & Inventori satu cabang (PLAJU) berbasis
Native Android (Java, tanpa Gradle) yang terhubung ke backend Python stdlib
(ThreadingHTTPServer) di port 127.0.0.1:8765 melalui SQLite.

Backend existing LAYAK dipertahankan sebagai inti bisnis karena semua aturan
penting (validasi stok, pembayaran Tunai/QRIS/Kombinasi, buka/tutup shift,
RBAC, koreksi, rekonsiliasi QRIS) sudah teruji dan terlindungi oleh tes
automatis. Backend perlu adaptor minimal untuk React Web: CORS, autentikasi
bearer token dengan strategi penyimpanan browser, dan opsi bind address.

Database SQLite existing LAYAK dipertahankan untuk skala satu cabang; skema
v3 (user_version=3, upgrade ke v4 saat service.py init) lengkap dan konsisten.
Tidak perlu migrasi data.

Frontend Android (UI native, kamera, SharedPreferences, PendingSales jurnal
lokal, ImageLoader) harus REBUILD sepenuhnya sebagai React Web — tidak ada
kode UI yang bisa dipakai ulang. Komponen non-UI (model data, payload JSON,
konstanta metode pembayaran) bisa ADAPT.

Dokumen ini adalah versi 1.1, hasil validasi dan revisi dari versi 1.0.
Koreksi utama: path repository benar (cihuy-android, bukan cihuy-windows),
PROJECT_SCOPE.md ditemukan dan diverifikasi, klasifikasi migrasi dikoreksi
(REUSE: 7, ADAPT: 6, REBUILD: 7, REMOVE: 2, total 22), endpoint API
dikoreksi (15 JSON + 5 foto = 20), dan pengujian dipisahkan antara
HISTORICAL vs benar-benar dijalankan pada tahap audit.

Tidak ada implementasi, tidak ada instal React, tidak ada perubahan source
Android, tidak ada commit pada Tahap 2.1.

================================================================================

================================================================================
3. SOURCE REPOSITORY AND AUDIT BASELINE
================================================================================

3.1 Repository sumber (Android existing)

| Atribut | Nilai |
|---------|-------|
| Lokasi lokal | C:\capstone\cihuy-android (WSL: /mnt/c/capstone/cihuy-android) |
| Remote GitHub | https://github.com/Fahmi2680/cihuy-android.git (origin) |
| Branch aktif | fix/business-logic-restoration (lokal + origin) |
| Branch lainnya | main (lokal + origin) |
| Commit HEAD | f4cdc4a — "fix(pos): stabilize catalog scrolling, quantity state and checkout footer" (10 Des 2026) |
| Remote sinkron | Ya, branch lokal sinkron dengan origin/fix/business-logic-restoration |
| Working tree | ADA PERUBAHAN BELUM DI-COMMIT |
| Berkas ter-modifikasi | .idea/caches/deviceStreaming.xml, BUG_REPORT.md, app/src/main/java/id/cihuy/plaju/latihan/PusatNew.java, app/src/main/java/id/cihuy/plaju/latihan/StitchUi.java, tests/test_catalog_layout.py |
| Berkas untracked | RUPIAH_FORMAT_AUDIT.md, STITCH_IMPLEMENTATION_ROADMAP.md, STITCH_VISUAL_AUDIT.md, evidence/payment-acceptance-20261209/*, tests/test_currency_format.py |
| Repositori diutamakan | Ya, karena mungkin memiliki perubahan terbaru belum di-push |
| Perubahan working tree | TIDAK diubah pada tahap ini |

3.2 Repository target (React Web)

| Atribut | Nilai |
|---------|-------|
| Lokasi | C:\capstone\cihuy-web (WSL: /mnt/c/capstone/cihuy-web) |
| Struktur saat ini | backend/, docs/, frontend/, tests/ (semua kosong) |
| Dokumen scope | docs/PROJECT_SCOPE.md — VERIFIED |
| Deliverable Tahap 2.1 | docs/MIGRATION_AUDIT.md (berkas ini, versi 1.1) |

3.3 Dokumen acuan utama

PROJECT_SCOPE.md ditemukan di C:\capstone\cihuy-web\docs\PROJECT_SCOPE.md.
File readable, 158 baris, 12.736 byte. Status blocker "PROJECT_SCOPE.md tidak
tersedia" dari versi 1.0 Dihapus — berkas berhasil dibaca dan diverifikasi.
Versi scope: 1.0 (Draft), status: Usulan untuk validasi tim dan dosen.

================================================================================
4. EXISTING PROJECT OVERVIEW
================================================================================

4.1 Nama dan versi

- Aplikasi: Cihuy Plaju — latihan Android 0.3 (README), versi APK 0.4-kiriman
  (AndroidManifest versionCode 4, versionName 0.4-kiriman)
- Cabang operasional: PLAJU (Dimsum Mentai Cihuy Plaju)
- Mode: latihan/lokal, satu cabang

4.2 Fungsi singkat

- Kasir: login, buka shift, catat penjualan (tunai/QRIS/kombinasi), tutup shift
  + setoran, lihat riwayat
- Owner: dashboard, laporan, manajemen akun kasir, katalog, komposisi paket,
  koreksi, rekonsiliasi QRIS, riwayat mutasi stok
- Foto bukti QRIS (kamera) dan foto produk (kamera/galeri) diunggah ke server

4.3 Lokasi utama berkas

| Path | Keterangan |
|------|------------|
| app/src/main/java/id/cihuy/plaju/latihan/PusatNew.java | Aktivitas utama, semua UI dan logika presentasi (2157 baris) |
| app/src/main/java/id/cihuy/plaju/latihan/StitchUi.java | Komponen presentasi bersama, format rupiah (959 baris) |
| app/src/main/java/id/cihuy/plaju/latihan/CentralWire.java | HTTP client Android, enum operasi API (73 baris) |
| app/src/main/java/id/cihuy/plaju/latihan/ImageLoader.java | Pemuatan foto produk async (187 baris) |
| app/src/main/java/id/cihuy/plaju/latihan/PhotoWire.java | Upload foto QRIS multipart (52 baris) |
| app/src/main/java/id/cihuy/plaju/latihan/PendingFingerprint.java | Validasi sidik jari transaksi (82 baris) |
| app/src/main/java/id/cihuy/plaju/latihan/PendingSales.java | Jurnal pending lokal SQLite (32 baris) |
| app/src/main/java/id/cihuy/plaju/latihan/QrCaptureProvider.java | ContentProvider kamera QRIS (39 baris) |
| app/src/main/java/id/cihuy/plaju/latihan/Password.java | PBKDF2 lokal Android (9 baris) |
| app/src/main/assets/ledger.sql | Skema transaksi (v2) |
| app/src/main/assets/shift.sql | Skema shift (v3) |
| app/src/main/assets/delivery.sql | Skema delivery (v3) |
| app/src/main/assets/mvp.sql | Migrasi skema v2→v3, user_version=3 |
| app/src/main/AndroidManifest.xml | Konfigurasi Android, minSdk 23, targetSdk 32 |
| central/service.py | Backend Python (63.701 byte, 1155 baris) |
| central/migration_v4.py | Migrasi skema v0→v4 (16.246 byte) |
| build_demo.py | Build APK tanpa Gradle (1.978 byte) |
| tests/ | 37 berkas uji Python + 2 tes Java |
| .local/plaju-central.sqlite | Database operasional, user_version=3 |

================================================================================
5. EXISTING TECHNOLOGY STACK
================================================================================

5.1 Frontend (Android Native)

- Bahasa: Java (release 8 via javac --release 8)
- Framework: Tidak ada (tidak ada Gradle, tidak ada Compose, tidak ada
  library UI eksternal). UI dibangun secara imperatif dengan Android Widget
  (LinearLayout, ScrollView, TextView, Button, EditText, Spinner, ImageView,
  ProgressBar)
- Build tool: Android SDK build-tools 36.1.0 (aapt2, d8, zipalign, apksigner),
  platform android-36.1, JDK Android Studio jbr
- minSdkVersion: 23, targetSdkVersion: 32
- Komunikasi jaringan: CentralWire.java (HttpURLConnection, loopback
  127.0.0.1:8765, JSON, multipart/form-data untuk foto)
- Penyimpanan lokal: PendingSales (SQLiteOpenHelper, DB "pusat-kiriman.db",
  tabel pending), SharedPreferences ("qris-<owner>"), cache foto produk, file
  kamera di cache dir
- Kamera: MediaStore.ACTION_IMAGE_CAPTURE via QrCaptureProvider (FileProvider,
  authorities id.cihuy.plaju.latihan.qris.capture, exported=false)
- PDF: android.graphics.pdf.PdfDocument via SAF (ACTION_CREATE_DOCUMENT)
- Kriptografi: Password.java (PBKDF2WithHmacSHA1, 160.000 iterasi, 256 bit)
  — backend menggunakan PBKDF2WithHmacSHA256 600.000 iterasi, berbeda

5.2 Backend

- Bahasa: Python 3 (stdlib saja, tidak ada framework web eksternal)
- Server: http.server.ThreadingHTTPServer, bind 127.0.0.1:8765 (loopback)
- Database: sqlite3 (modul stdlib), file .local/plaju-central.sqlite,
  PRAGMA user_version=3 (upgrade ke v4 oleh service.py init)
- Auth: Bearer token (sha256 hex digest), tabel session (digest, user,
  expires 12 jam), password PBKDF2-HMAC-SHA256 600.000 iterasi, salt 16 byte
- Format pertukaran: application/json (endpoint API), multipart/form-data
  (upload foto QRIS dan foto produk)
- Gambar: PIL/Pillow untuk validasi produk foto (JPEG/PNG/WebP, max
  2048x2048, max 5 MB); validasi header JPEG kamera manual
- Dependensi Python: PIL (Pillow) — satu-satunya dependensi eksternal

5.3 Database

- Jenis: SQLite (file tunggal), mode lokal per cabang
- Skema: user_version=3, upgrade otomatis ke v4 saat service.py init
  (migration_v4.py)
- Tabel: branch, cashier, catalog, correction, delivery, duty,
  package_composition, qr_reconciliation, replay, sale, sale_item, session,
  site, stock_movement
- View: receipt, stock, summary
- Kolom photo_ref di catalog dan operation_id di correction ditambahkan oleh
  service.py init saat runtime (belum ada di file DB fisik user_version=3)

5.4 DevOps / Tooling

- Build APK: build_demo.py (tidak ada Gradle), output
  dist/Cihuy-Plaju-Latihan.apk (signed v1/v2/v3, kunci demo.p12)
- Uji: python -m unittest discover -s tests -v
- Emulator UAT: CihuyQA (emulator-5554); CihuyAudit5b8 (port 5582) untuk
  UAT terdahulu; Medium_Phone_API_36.1 adalah emulator utama user (jangan
  gunakan)

================================================================================
6. EXISTING ARCHITECTURE
================================================================================

6.1 Arsitektur keseluruhan (2 lapis)

[Android Client (PusatNew Activity, StitchUi components)]
      | HTTP JSON + multipart (loopback 127.0.0.1:8765)
      v
[Python Backend (central/service.py, ThreadingHTTPServer)]
      | sqlite3
      v
[SQLite Database (.local/plaju-central.sqlite) + file foto
 (product_photos/, qris_photos/)]

6.2 Frontend Android

- Satu Activity (PusatNew) menangani semua layar: login, dashboard kasir/
  owner, katalog, pembayaran, review, buka/tutup shift, laporan, koreksi,
  rekonsiliasi QRIS, manajemen akun/katalog
- StitchUi: komponen presentasi bersama (card, tombol, field, metricCard,
  bottomSummaryBar, dockedActionBar, productCard, currency formatter)
- CentralWire: satu-satunya jalur jaringan, enum operasi (LOGIN, STATE,
  OPEN, SALE, DELIVERY, CLOSE, PREVIEW_CLOSE, LOGOUT, CORRECTION,
  QR_RECONCILIATION, REPORT, CASHIER, CATALOG, STOCK_MOVEMENT,
  PACKAGE_COMPOSITION), mapping ke path /api/<op>
- PendingSales: jurnal kiriman lokal (SQLite) untuk mencegah transaksi ganda
  saat penolakan server
- PendingFingerprint: validasi struktural sidik jari transaksi (owner, shift,
  metode, item, nominal) untuk mencegah replay yang tidak cocok
- ImageLoader: pemuatan foto produk async (LruCache + disk cache), auth token
  bearer
- Logika pembayaran dan validasi nominal ada di PusatNew.java (frontend),
  sementara validasi ketat (stok, saldo, nominal, idempotensi) ada di
  backend dispatch()

6.3 Backend

- Tunggal file service.py dengan fungsi dispatch(d, op, b, token) yang
  mengelola semua operasi API
- Setiap permintaan dibungkus BEGIN IMMEDIATE (transaksi SQLite)
- Autentikasi: token dicek setiap request (kecuali login/logout), role dicek
  untuk endpoint owner-only
- Operasi foto: multipart upload, disimpan file di server, path disimpan di
  DB (qr_photo_ref, catalog.photo_ref)
- Tidak ada WebSocket, tidak ada GraphQL, tidak ada middleware, tidak ada ORM

6.4 Database

- Satu cabang (PLAJU), semua tabel berkaitan dengan branch_id='PLAJU'
- duty (shift) ← sale (transaksi) ← sale_item (item detail)
- stock_movement mencatat semua pergerakan stok (awal, masuk, keluar,
  penyesuaian) dengan reference_id ke sale atau correction
- replay menyimpan sidik jari + hasil transaksi untuk idempotensi
- session untuk autentikasi token
- correction untuk koreksi transaksi/stok
- qr_reconciliation untuk pencocokan POS vs merchant QRIS

================================================================================
7. FEATURE INVENTORY
================================================================================

| # | Fitur | Lokasi logika (frontend/backend) | Berkas utama |
|---|-------|----------------------------------|--------------|
| 1 | Autentikasi login (user/password, PBKDF2, token 12 jam) | Backend + Android UI | service.py:134, PusatNew.java:405 |
| 2 | Logout (revoke session) | Backend | service.py:155, PusatNew.java:432 |
| 3 | RBAC role owner/kasir, is_active | Backend | service.py:159, mvp.sql |
| 4 | Manajemen akun kasir (list, add, update aktif/nonaktif) | Backend | service.py:166, PusatNew.java:1362 |
| 5 | Buka shift (slot Pagi/Sore, stok pembuka, kas pembuka) | Backend | service.py:243, PusatNew.java:1207 |
| 6 | Catat penjualan (katalog, keranjang, kuantitas) | Frontend (cart) + Backend | PusatNew.java:640, service.py:270 |
| 7 | Pembayaran Tunai (validasi cukup, kembalian) | Frontend + Backend | PusatNew.java:758, service.py:355 |
| 8 | Pembayaran QRIS (nominal harus sama total) | Frontend + Backend | PusatNew.java:758, service.py:359 |
| 9 | Pembayaran Kombinasi (tunai+QRIS, validasi split) | Frontend + Backend | PusatNew.java:758, service.py:363 |
|10 | Validasi nominal pembayaran | Frontend + Backend | StitchUi.java:896, service.py:120 |
|11 | Perhitungan kembalian | Frontend + Backend | PusatNew.java:792, service.py:395 |
|12 | Pengurangan stok otomatis (per paket, 8 unit stok gabungan) | Backend | service.py:393, mvp.sql |
|13 | Manajemen inventori (kiriman/stok masuk, delivery) | Backend | service.py:252, PusatNew.java:1247 |
|14 | Tutup shift + setoran (preview-close, close) | Backend | service.py:401, PusatNew.java:1290 |
|15 | Validasi setoran (expected vs deposit, cash_diff) | Backend | service.py:409-416 |
|16 | Riwayat shift (per kasir / semua untuk owner) | Backend | service.py:238, PusatNew.java:1330 |
|17 | Dashboard owner (omset tunai/QRIS, total, stok) | Backend | service.py:589, PusatNew.java:568 |
|18 | Laporan penjualan (filter periode/tanggal/shift_id) | Backend | service.py:589, PusatNew.java:1756 |
|19 | Riwayat transaksi (detail per nomor, struk) | Backend | service.py:209, PusatNew.java:380 |
|20 | Foto bukti QRIS (kamera, upload multipart) | Frontend + Backend | PusatNew.java:1103, service.py:765 |
|21 | Foto produk (kamera/galeri, upload, hapus) | Frontend + Backend | PusatNew.java:1447, service.py:835 |
|22 | Manajemen katalog (add/update, aktif/nonaktif, foto) | Backend | service.py:432, PusatNew.java:1412 |
|23 | Komposisi paket (paket → komponen + qty) | Backend | service.py:459, PusatNew.java:2052 |
|24 | Koreksi transaksi (batal dengan refund) dan stok (penyesuaian/retur) | Backend | service.py:470, PusatNew.java:1932 |
|25 | Rekonsiliasi QRIS (POS vs merchant, selisih) | Backend | service.py:652, PusatNew.java:1984 |
|26 | Penyimpanan pending journal lokal (anti-duplikasi) | Frontend | PendingSales.java |
|27 | Pemulihan transaksi pending (status check, resubmit) | Frontend + Backend | PusatNew.java:380, service.py:285 |
|28 | Replay fingerprint struktural (anti-transaksi ganda) | Backend + Frontend | service.py:285, PendingFingerprint.java |
|29 | Ekspor PDF laporan bulanan (SAF) | Frontend | PusatNew.java:1810 |
|30 | UI format rupiah (pemisah ribuan, parse aman) | Frontend | StitchUi.java:878 |

Fitur TIDAK tersedia: pengembalian tunai mandiri, mutasi lain selain koreksi,
persetujuan koreksi owner, pembatasan jadwal shift (hanya label), sinkronisasi
multi-perangkat secara real-time.

================================================================================
8. BACKEND AUDIT
================================================================================

8.1 Bahasa dan framework

Python 3, stdlib saja (http.server, sqlite3, json, hmac, hashlib, secrets,
uuid, PIL/Pillow untuk gambar). Tidak ada framework web (Flask/Django/FastAPI),
tidak ada ORM, tidak ada async framework.

8.2 Mekanisme komunikasi frontend ↔ backend

Android CentralWire.java mengirim HTTP POST ke
http://127.0.0.1:8765/api/<op> dengan body JSON dan header
Authorization: Bearer <token>. Foto dikirim sebagai multipart/form-data ke
/api/photo-upload dan /api/catalog-photo-upload. Respons JSON dengan field
ok (boolean) dan data, atau {ok:false, error}. Status HTTP: 200 sukses,
400 validasi, 401 auth, 403 RBAC, 404 tidak ditemukan, 409 konflik,
503 DB tidak tersedia. Timeout koneksi Android: connect 5 detik, read 10 detik.

8.3 Inventarisasi endpoint API (dispatch di service.py:132)

15 operasi JSON via dispatch():

| Operasi | Path | Method | Auth | Role | Fungsi |
|---------|------|--------|------|------|--------|
| login | /api/login | POST | Tidak | Semua | Autentikasi, buat session, kembalikan token |
| logout | /api/logout | POST | Ya | Semua | Hapus session |
| state | /api/state | POST | Ya | Semua | Dashboard: stok, shift aktif, riwayat, role; query transaksi by key |
| open | /api/open | POST | Ya | Semua | Buka shift |
| delivery | /api/delivery | POST | Ya | Semua | Terima kiriman stok |
| sale | /api/sale | POST | Ya | Semua | Catat penjualan (Tunai/QRIS/Kombinasi) |
| close | /api/close | POST | Ya | Semua | Tutup shift |
| preview-close | /api/preview-close | POST | Ya | Semua | Pratinjau tutup shift tanpa mengubah data |
| catalog | /api/catalog | POST | Ya | Semua (add/update owner-only) | Lihat/tambah/update katalog |
| package-composition | /api/package-composition | POST | Ya | Semua (add owner-only) | Lihat/tambah komposisi paket |
| correction | /api/correction | POST | Ya | Semua | Lihat/tambah koreksi transaksi/stok |
| report | /api/report | POST | Ya | Semua (owner-only untuk semua data) | Laporan penjualan |
| cashier | /api/cashier | POST | Ya | Owner only | Manajemen akun kasir |
| qr-reconciliation | /api/qr-reconciliation | POST | Ya | Owner only | Rekonsiliasi QRIS |
| stock-movement | /api/stock-movement | POST | Ya | Semua | Riwayat mutasi stok |

5 operasi foto/multipart/get:

| Operasi | Path | Method | Auth | Role | Fungsi |
|---------|------|--------|------|------|--------|
| photo-upload | /api/photo-upload | POST (multipart) | Ya | Pemilik transaksi | Upload foto bukti QRIS |
| catalog-photo-upload | /api/catalog-photo-upload | POST (multipart) | Ya | Owner only | Upload foto produk |
| catalog-photo-delete | /api/catalog-photo-delete | POST (JSON) | Ya | Owner only | Hapus foto produk |
| catalog-photo-download | /api/catalog-photo/<file> | GET | Ya | Kasir/owner | Unduh foto produk |
| photo-download | /api/photo/<file> | GET | Ya | Owner/pemilik | Unduh foto bukti QRIS |

Total: 20 endpoint logis (15 JSON + 5 foto).

Evaluasi REST: semua operasi berbasis HTTP JSON stateless per request dengan
token bearer, respons JSON seragam, dapat dipanggil fetch() dari browser.
Endpoint foto menggunakan multipart/form-data dan GET untuk unduhan file.
Semua endpoint memenuhi pola REST sederhana, bukan REST lengkap (tidak ada
hateoas, versioning, atau content negotiation).

8.4 Evaluasi kompatibilitas dengan React Web dan browser

- Kompatibel: endpoint berbasis REST/JSON, stateless per request dengan token
  bearer, respons JSON seragam
- Perlu adaptasi:
  * CORS: belum diimplementasikan (browser akan blokir cross-origin)
  * Bind 127.0.0.1 loopback: opsi bind ke 0.0.0.0 untuk LAN, atau reverse
    proxy loopback untuk development same-origin
  * Autentikasi: bearer token bisa dipakai browser, strategi penyimpanan
    (cookie HttpOnly vs localStorage) perlu diputuskan; session 12 jam berlaku
  * Foto: input file browser mengganti Android kamera/ContentProvider; endpoint
    multipart sudah ada dan dapat dipakai ulang
  * Tidak ada WebSocket/polling real-time; model request/response cukup untuk web

8.5 Kebutuhan HTTP REST API, CORS, autentikasi, session, keamanan

- REST API: endpoint existing sudah berbasis REST (JSON over HTTP POST),
  cukup untuk web
- CORS: BELUM ADA — harus ditambahkan jika origin berbeda
- Autentikasi: Bearer token (sha256 hash disimpan di session), cocok untuk web;
  pertimbangkan cookie HttpOnly untuk keamanan lebih baik dari localStorage
- Session: server-side (tabel session, expires 12 jam), cukup untuk web
- Keamanan: FLAG_SECURE (Android) tidak relevan web; HTTPS perlu dipertimbangkan
  untuk produksi; PBKDF2 600.000 iterasi kuat; input divalidasi ketat di backend

8.6 Komponen yang bergantung pada Android (TIDAK bisa dipakai langsung di web)

- PusatNew.java (Activity, semua UI), StitchUi.java (widget Android)
- CentralWire.java (HttpURLConnection Android) → diganti fetch()
- ImageLoader (Bitmap, LruCache Android) → diganti  + cache browser
- QrCaptureProvider (FileProvider, MediaStore kamera) → diganti input
  type="file" / kamera web API
- PendingSales (SQLiteOpenHelper lokal "pusat-kiriman.db") → diganti state
  React / IndexedDB optional
- Password.java (PBKDF2 SHA1 Android) → tidak diperlukan (backend handles auth)
- PdfDocument + SAF (ekspor PDF) → diganti library PDF browser (jsPDF /
  window.print)
- SharedPreferences → localStorage / state React
- AndroidManifest, permission CAMERA, INTERNET → tidak relevan web

9. DATABASE AUDIT
================================================================================

9.1 Jenis database

SQLite (file tunggal), .local/plaju-central.sqlite, PRAGMA user_version=3
(upgrade ke v4 oleh service.py init via migration_v4.py). Satu file untuk satu
cabang (PLAJU).

9.2 Tabel/entitas dan relasi

| Tabel | Kunci utama | Relasi | Keterangan |
|-------|-------------|--------|------------|
| branch | branch_id (PK) | — | Cabang default PLAJU |
| cashier | user (PK) | — | Akun kasir/owner, role, is_active, salt, hash |
| catalog | id (PK) | branch_id → branch | Produk, harga, type (eceran/paket), unit, is_active, photo_ref |
| package_composition | (package_id, component_id) PK | package_id → catalog, component_id → catalog | Resep paket (8 unit stok gabungan id=5) |
| duty | id (PK) | user → cashier, branch_id → branch | Shift (Pagi/Sore), buka/tutup, saldo kas |
| sale | id (PK) | duty_id → duty, seller → cashier, branch_id → branch | Transaksi, metode, tunai/qr, qr_photo_ref, status |
| sale_item | (sale_id, catalog_id) PK | sale_id → sale, catalog_id → catalog | Item detail, historical_price, subtotal |
| stock_movement | id (PK) | branch_id → branch, catalog_id → catalog, actor → cashier | Pergerakan stok (awal/masuk/keluar/penyesuaian), reference_id |
| delivery | (duty_id, ref) PK | duty_id → duty, receiver → cashier | Kiriman stok owner |
| correction | id (PK) | — | Koreksi transaksi/stok, reference_type/reference_id, operation_id |
| qr_reconciliation | id (PK) | branch_id → branch | Pencocokan QRIS per periode |
| replay | id (PK) REFERENCES sale(id) | — | Sidik jari + hasil transaksi untuk idempotensi |
| session | digest (PK) | user → cashier | Session token, expires |
| site | branch_id (PK) | — | Metadata situs |

View:
- stock: sisa stok gabungan dimsum (katalog id=5) dari stock_movement
- summary: rekap shift (cash_sales, qr_sales, expected, phys_diff, cash_diff)
- receipt: struk transaksi dengan item dan nama historis

9.3 Konsistensi data dan integritas transaksi

- Semua operasi backend dibungkus BEGIN IMMEDIATE (transaksi SQLite) — konsisten
- PRAGMA foreign_keys=on di setiap koneksi
- Trigger integritas: one_open (satu shift aktif), check_stock_non_negative
  (stok tidak negatif), check_sale_item_active (produk aktif),
  revoke_inactive_cashier (hapus session saat nonaktif)
- Integritas terverifikasi oleh tes: test_concurrent (race condition stok),
  test_correction (batal + stok kembali), test_qr_reconciliation
- Risiko: phys_diff pada tutup shift hanya dihitung, tidak dibuat
  stock_movement dan tidak menyesuaikan stock.remaining (BUG-10, BELUM
  DITANGANI) — bisa menyebabkan stok sistem dan fisik tidak sinkron tanpa
  jejak audit

9.4 Kemungkinan penggunaan kembali database existing

LAYAK DIGUNAKAN KEMBALI untuk skala satu cabang. Skema lengkap, teruji, dengan
migrasi v0→v4 terdefinisi. Tidak perlu migrasi data; cukup expose lewat HTTP
API. Untuk produksi multi-cabang perlu perbaikan (branch_id sudah ada tapi
beberapa logika masih dihardcode 'PLAJU').

9.5 Kebutuhan migrasi database

- Tidak ada migrasi data untuk web (SQLite tetap sebagai backend storage)
- Jika ingin pindah ke PostgreSQL/MySQL untuk produksi: perlu adaptasi layer
  akses DB (service.py menggunakan sqlite3 langsung)
- Perlu penambahan CORS dan mungkin pengaturan WAL mode untuk akses konkuren
  dari browser
- Bedakan migrasi schema dengan migrasi data

================================================================================
10. BUSINESS LOGIC AUDIT
================================================================================

Logika bisnis terbagi antara frontend Android (validasi UI, presentasi, jurnal
pending lokal) dan backend (validasi ketat, transaksi, integritas). Backend
adalah otoritas tunggal.

| Area bisnis | Lokasi logika utama | Detail |
|-------------|---------------------|--------|
| Autentikasi dan otorisasi | Backend (service.py login/dispatch) | PBKDF2, token bearer, role owner/kasir, is_active, endpoint owner-only (403) |
| Role Owner, Kasir | Backend (cashier.role: owner/kasir) | Tidak ada role "admin" terpisah di existing; hanya owner dan kasir |
| Manajemen produk dan foto produk | Backend (op catalog, catalog-photo-*) | Add/update catalog, foto produk JPEG/PNG/WebP max 5MB 2048x2048 |
| Penjualan eceran dan paket | Backend (op sale) | Paket wajib komposisi, stok gabungan 8 unit per paket |
| Manajemen keranjang | Frontend (PusatNew.cart Map) | Backend hanya menerima daftar item pada saat sale |
| Pembayaran Cash (Tunai) | Backend (op sale) | received >= total, change = received - total, cash_amt = total |
| Pembayaran QRIS | Backend (op sale) | received == total, qr_amt = total, tidak ada kembalian |
| Pembayaran kombinasi | Backend (op sale) | qr > 0, qr < total, cash > 0, cash+qr >= total, change dari cash |
| Validasi nominal pembayaran | Backend + Frontend | Integer, batas, parsing aman dari format titik ribuan |
| Perhitungan kembalian | Backend + Frontend | received - total (Tunai/Kombinasi), 0 (QRIS) |
| Pengurangan stok otomatis | Backend (stock_movement keluar) | Per paket, qty * per_unit (8 untuk paket) |
| Manajemen inventori | Backend (op delivery, stock_movement) | Stok masuk (kiriman), stok awal, penyesuaian |
| Buka shift dan tutup shift | Backend (op open/close/preview-close) | Satu shift aktif per waktu, sys_open/phys_open/float_cash |
| Validasi setoran | Backend (op close) | expected = float_cash + cash_sales - expenses, cash_diff = deposit - expected |
| Dashboard owner | Backend (op report) | Omset tunai/QRIS, total, jumlah transaksi, stok |
| Laporan penjualan | Backend (op report) | Filter periode (YYYY-MM), tanggal (YYYY-MM-DD), shift_id, zona WIB (UTC+7) |
| Riwayat transaksi | Backend (op state key) | Detail transaksi, item, metode, nominal, struk |

Kesimpulan: Logika bisnis inti (validasi stok, pembayaran, shift, RBAC,
koreksi, laporan) ada di BACKEND (service.py). Frontend Android menangani
presentasi, keranjang sementara, jurnal pending lokal, dan kamera. Hal ini
sangat menguntungkan migrasi ke React Web karena backend bisa dipakai ulang
dengan adaptor minimal.

Role existing: hanya owner dan kasir. PROJECT_SCOPE.md bagian 4 menyebutkan
role Admin sebagai "role aplikasi yang diusulkan berdasarkan cakupan proyek
existing, bukan jabatan tambahan yang dinyatakan oleh mitra." Kasir pagi dan
kasir sore menggunakan role Kasir dengan akun masing-masing. Keputusan role
untuk versi web: Owner dan Kasir (PROPOSED, menunggu persetujuan pengguna).

================================================================================
11. BUG AND TECHNICAL DEBT
================================================================================

11.1 Daftar bug resmi (BUG_REPORT.md, TEST_REPORT.md)

| Bug | Definisi | Status | Bukti / Verifikasi |
|-----|----------|--------|--------------------|
| BUG-01 | Loading "Menghubungi pusat..." tidak hilang | TERPENUHI | PusatNew.request() captura referensi loading, hapus sebelum hasil. UAT PASS |
| BUG-02 | Session login tidak persisten | BELUM DITANGANI | Tidak ada perubahan kode, tidak ada verifikasi UAT |
| BUG-03 | Input nominal rupiah tidak memiliki pemisah ribuan | TERPENUHI (source) | StitchUi formatRupiah/formatAmount/parseAmount/attachCurrencyFormatter; test_currency_format.py 11 tes PASS |
| BUG-04 | Pending journal terkunci saat penolakan definitif + shift tidak aktif/reload gagal | BELUM DITANGANI | Tidak ada perubahan kode, tidak ada verifikasi UAT |
| BUG-05 | Scroll kembali ke atas setelah kuantitas berubah | TERPENUHI | onQuantityChanged update in-place, safeQty, tombol minus nonaktif di qty 0 |
| BUG-06 | ScrollView bersarang pada katalog | TERPENUHI | saleForm tidak buat nested ScrollView, SOURCE VERIFIED + UI dump |
| BUG-07 | Dugaan crash saat berganti metode pembayaran | BELUM DITANGANI | Tidak ada perubahan kode, tidak ada verifikasi UAT |
| BUG-08 | Tombol Bayar tidak terlihat | TERPENUHI | Bottom bar di-dock ke pageFrame, SOURCE VERIFIED + UI dump, MANUAL PASS |
| BUG-09 | Tombol Buka Shift dan input Kas terpotong viewport kecil | TERPENUHI (pendukung) | Docked action bar ke pageFrame |
| BUG-10 | Shift ditutup dengan selisih stok fisik non-nol tanpa peringatan/mutasi | BELUM DITANGANI | service.py close tidak buat stock_movement untuk phys_diff |

11.2 Bedakan bug terbukti, dugaan, dan diperbaiki

- Terbukti (terverifikasi via tes/UAT): BUG-01, BUG-05, BUG-06, BUG-08, BUG-03
- Belum ditangani (dugaan, belum verifikasi): BUG-02, BUG-04, BUG-07
- Teridentifikasi risiko audit (belum dalam BUG_REPORT): BUG-10

11.3 Risiko transaksi ganda

Terlindungi oleh: rejected_uuid (tombstone UUID definitif), replay fingerprint,
idempotensi operation_id pada correction, PRIMARY KEY sale.id, delivery
(duty_id,ref). Teruji: test_structural_replay, test_concurrent.

11.4 Risiko inkonsistensi stok

BUG-10: tutup shift tidak menyesuaikan stock.remaining berdasarkan phys_close.
Stok gabungan (katalog id=5) untuk semua paket. stock_movement type
'penyesuaian' dapat memicu stok negatif (dicegah trigger hanya untuk keluar
katalog id=5).

11.5 Konsistensi format rupiah

Terstandarisasi di StitchUi.java (formatRupiah long, formatAmount long,
parseAmount String, attachCurrencyFormatter EditText). PusatNew.rp() dan
value() delegate ke StitchUi. 11 tes regression test_currency_format.py PASS.

11.6 Risiko keamanan

- Login tanpa rate limiting (risiko brute force)
- Token bearer di header Authorization (simpan di cookie HttpOnly lebih aman)
- HTTP cleartext (loopback) — untuk produksi web perlu HTTPS
- Tidak ada CSRF protection (relevan jika menggunakan cookie)
- Foto disimpan di server dengan path terduga, otorisasi dicek di backend
- PBKDF2 600.000 iterasi (backend) kuat

11.7 Kebijakan untuk migrasi

BUG-02, BUG-04, BUG-07, BUG-10 harus dievaluasi dan ditangani sebelum
implementasi web, tidak dibawa tanpa evaluasi.

================================================================================
12. MIGRATION CLASSIFICATION MATRIX
================================================================================

Kategori: REUSE = dapat digunakan kembali; ADAPT = dengan penyesuaian;
REBUILD = dibuat ulang; REMOVE = tidak diperlukan web.

Total: 22 komponen (REUSE: 7, ADAPT: 6, REBUILD: 7, REMOVE: 2)

| # | Komponen | Lokasi file sumber | Fungsi existing | Kategori | Alasan | Dependency | Risiko | Rekomendasi |
|---|----------|-------------------|-----------------|----------|--------|------------|--------|-------------|
| 1 | Backend service.py (dispatch, semua operasi) | central/service.py | Logika bisnis inti, autentikasi, transaksi, foto | REUSE | Semua aturan bisnis sudah teruji, cocok untuk web via HTTP | SQLite, PIL | Sedang | Pertahankan, tambah CORS, opsi bind address |
| 2 | Database SQLite (skema v3→v4) | .local/plaju-central.sqlite, migration_v4.py | Penyimpanan data, integritas | REUSE | Cukup untuk satu cabang, teruji | sqlite3 | Rendah | Tidak ada migrasi data |
| 3 | Endpoint REST JSON (15 operasi) | central/service.py dispatch | API komunikasi | REUSE | Sudah berbasis REST/JSON | — | Rendah | Expose untuk fetch() browser |
| 4 | Endpoint foto multipart (upload/download/hapus) | central/service.py | Foto QRIS dan produk | REUSE | Sudah support multipart, otorisasi terdefinisi | PIL, file sistem | Sedang | Input file browser mengganti kamera Android |
| 5 | Skema SQL (ledger/shift/delivery/mvp) | app/src/main/assets/*.sql | Definisi tabel | REUSE | Sudah lengkap dan teruji | SQLite | Rendah | Pertahankan |
| 6 | Tes backend Python | tests/test_central.py, test_delivery.py, dll. | Uji API backend | REUSE | Dapat dijalankan untuk memverifikasi backend yang sama | Python, unittest | Rendah | Pertahankan, jalankan sebagai regression |
| 7 | Foto produk (file sistem) | .local/product_photos/, .local/qris_photos/ | Penyimpanan foto | REUSE | Sudah terisolasi per DB | File sistem | Rendah | Pertahankan |
| 8 | Autentikasi Bearer token + session | central/service.py (login, session) | Keamanan akses | ADAPT | Token cocok web, tetapi strategi penyimpanan browser (cookie/localStorage) perlu diputuskan | — | Sedang | Pertimbangkan cookie HttpOnly |
| 9 | Komponen UI (StitchUi) | StitchUi.java | Card, tombol, field, metric, currency | ADAPT | Logika presentasi (format rupiah, cart summary) bisa diadaptasi | Android View | Sedang | Re-implementasi sebagai React components |
| 10 | Jurnal pending lokal (PendingSales) | PendingSales.java | Anti-duplikasi lokal | ADAPT | Konsep anti-duplikasi relevan, implementasi SQLite Android tidak | SQLite Android | Sedang | State React / IndexedDB optional |
| 11 | PendingFingerprint (validasi replay) | PendingFingerprint.java | Anti-transaksi ganda | ADAPT | Logika sidik jari relevan, diimplementasikan ulang di frontend; backend sudah ada | — | Sedang | Backend sudah menangani, frontend hanya kirim body as-is |
| 12 | Format rupiah (StitchUi) | StitchUi.java | Format/parse mata uang | ADAPT | Logika formatting relevan untuk web | — | Rendah | Port ke JavaScript utility (Intl.id-ID) |
| 13 | Tes format mata uang | tests/test_currency_format.py | Uji format rupiah | ADAPT | Logika porting ke JavaScript perlu tes ekuivalen | Python | Rendah | Buat tes JS ekuivalen |
| 14 | CORS | — | Tidak ada | REBUILD | Harus ditambahkan untuk browser | — | Tinggi | Tambahkan middleware CORS |
| 15 | UI Aktivitas (semua layar) | PusatNew.java (2157 baris) | Presentasi POS | REBUILD | Kode UI Android tidak dapat dipakai di web | Android Widget | Tinggi | Buat ulang dengan React + TypeScript |
| 16 | Jaringan (CentralWire) | CentralWire.java | HTTP client Android | REBUILD | HttpURLConnection Android tidak relevan web | — | Tinggi | Ganti dengan fetch() / axios |
| 17 | Pemuatan gambar (ImageLoader) | ImageLoader.java | Cache foto produk | REBUILD | Bitmap/LruCache Android tidak relevan web | — | Rendah |  + cache browser |
| 18 | Kamera QRIS (QrCaptureProvider, MediaStore) | QrCaptureProvider.java, PusatNew.java | Foto bukti QRIS | REBUILD | ContentProvider Android, kamera native | Android Kamera | Tinggi | Input type="file" + kamera web API |
| 19 | Ekspor PDF (PdfDocument + SAF) | PusatNew.java (exportPdf) | Laporan PDF | REBUILD | Android PDF API tidak relevan web | Android PdfDocument | Rendah | jsPDF / window.print |
| 20 | SharedPreferences | PusatNew.java | Penyimpanan preferensi lokal | REBUILD | Android-specific | — | Rendah | localStorage |
| 21 | AndroidManifest, permission, build_demo.py | AndroidManifest.xml, build_demo.py | Konfigurasi build Android | REMOVE | Tidak relevan web | Android SDK | Rendah | Hapus, ganti dengan vite/webpack config |
| 22 | Tes Android (Java) | tests/PasswordTest.java, PendingFingerprintTest.java | Uji komponen Android | REMOVE | Tidak dapat berjalan di web | JUnit Android | Rendah | Hapus, ganti dengan tes React |

Perhitungan ulang: REUSE (7) + ADAPT (6) + REBUILD (7) + REMOVE (2) = 22.
Versi 1.0 sebelumnya menyebut REUSE: 8, ADAPT: 7, REBUILD: 6, REMOVE: 1.
Perubahan: Autentikasi dipindahkan dari REUSE ke ADAPT (strategi penyimpanan
browser perlu diputuskan), Tes format mata uang dipindahkan dari REUSE ke
ADAPT (butuh ekuivalen JavaScript), dan AndroidManifest/build_demo.py serta
Tes Android dipisahkan menjadi 2 entri REMOVE (sebelumnya digabung 1).

Persentase jumlah komponen jangan disamakan dengan persentase kode atau
estimasi pekerjaan migrasi.

================================================================================
13. TESTING AND UAT AUDIT
================================================================================

13.1 Automated test existing — verifikasi status

| Test Suite | Jumlah Test Case | Status | Sumber Bukti | Keterangan |
|------------|-----------------|--------|--------------|------------|
| Unit/Integration (python -m unittest discover) | 91 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Tes backend: login, RBAC, sale, close, correction, qr-reconciliation, concurrent, delivery, ledger, shift |
| Independent Acceptance (VERIFY_AUDIT) | 9 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Replay struktural, kombinasi, historical snapshot, rejected key |
| test_return_history | 8 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Batal + stok kembali |
| test_photo_flow | 4 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Alur foto |
| test_android_photo_contract | 4 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Kontrak foto Android |
| test_structural_replay | 4 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Replay fingerprint flat/nested, kombinasi, expected_total |
| test_audit_findings | 31 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Temuan audit, RBAC |
| test_uat_fixture | 8 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Fixture UAT |
| test_central / delivery / ledger / shift / migration / audit_ops | 34 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Backend inti |
| test_currency_format | 11 | HISTORICAL PASS | UAT_TEST_REPORT.md bagian 4 | Format rupiah (BUG-03) |
| PasswordTest.java, PendingFingerprintTest.java | 2 | NOT RELEVANT WEB | Tes Java Android | Tidak dapat berjalan di platform web |
| **Total tes Python terverifikasi** | **~150** | **HISTORICAL PASS** | UAT_TEST_REPORT.md | Tidak ada klaim tes baru dijalankan pada tahap audit |

Catatan penting:
- Semua hasil di atas adalah HISTORICAL (dari laporan UAT existing), bukan
  hasil eksekusi ulang pada tahap audit ini. Tidak ada klaim pengujian
  terbaru berhasil apabila hanya membaca laporan historis.
- Semua tes menggunakan database temporary/fixture (tempfile.TemporaryDirectory),
  tidak menyentuh .local/plaju-central.sqlite operasional.
- Tidak ada penghitungan ganda: test_central/delivery/ledger/shift/migration/
  audit_ops (34) adalah suite terpisah dari 91 tes discover, tidak digandakan.
- Tes Android (Java) tidak relevan untuk platform web, tidak dihitung dalam
  total tes Python.

13.2 Skenario UAT yang dapat digunakan kembali (CHECKLIST_UAT.md, UAT_TEST_REPORT.md)

Total 39 item UAT: 33 PASS, 2 PARTIAL, 4 NOT TESTED.

Dapat digunakan untuk web (disesuaikan):
- Login kasir/owner, kata sandi salah, RBAC owner-only (403)
- Buka/tutup shift, preview close, validasi setoran
- Penjualan tunai/QRIS/kombinasi, validasi nominal, kembalian, stok berkurang
- Pembatalan transaksi dengan refund, penyesuaian stok
- Laporan harian/bulanan/per shift
- Rekonsiliasi QRIS
- Foto bukti QRIS upload/tampilkan
- Riwayat mutasi stok, manajemen katalog, komposisi paket
- Ekspor PDF

NOT TESTED di Android (perlu perhatian web): UAT-05 (owner buat akun kasir
UI), UAT-07 (nonaktifkan kasir shift aktif), UAT-12 (owner cross-shift sale),
UAT-36 (riwayat rekonsiliasi UI)

13.3 Pengujian Android-specific yang harus dibuat ulang untuk web

- Kamera MediaStore/ContentProvider → input file kamera browser
- SAF PdfDocument → window.print/jsPDF
- SharedPreferences → localStorage
- PendingSales SQLite lokal → state React/IndexedDB
- ImageLoader disk/memory cache → cache browser
- UI dump/ScrollView tes → tidak relevan (web DOM)
- APK build/signing → tidak relevan (build web)

13.4 Kebutuhan pengujian React Web

- Tes endpoint API (Vitest/Jest + supertest) untuk semua 15 operasi JSON +
  5 foto
- Tes RBAC (kasir tidak boleh endpoint owner)
- Tes idempotensi transaksi (replay, rejected_uuid)
- Tes validasi pembayaran kombinasi, tunai, QRIS
- Tes format rupiah JavaScript (ekivalen test_currency_format.py)
- Tes komponen React (React Testing Library): keranjang, bottom bar, form
  pembayaran
- Tes integrasi end-to-end: login → buka shift → jual → tutup shift → laporan
- Tes CORS dan autentikasi browser

13.5 Area kritis wajib diuji selama migrasi

1. Transaksi jangan dicatat dua kali (idempotensi, rejected_uuid)
2. Stok tidak boleh negatif (race condition concurrent sale)
3. Pembayaran kombinasi: qr > 0, qr < total, cash > 0, cash+qr >= total
4. QRIS: nominal harus sama total, tidak ada kembalian
5. Tunai: received >= total, kembalian benar
6. Tutup shift: validasi setoran, phys_diff (BUG-10 perlu ditangani)
7. RBAC: endpoint owner-only (403 untuk kasir)
8. Format rupiah konsisten (tidak ada error pada teks terformat)
9. Foto bukti QRIS terupload hanya setelah transaksi sukses
10. Sesi token berlaku, logout revoke session

================================================================================
14. SECURITY AND MIGRATION RISKS
================================================================================

14.1 Risiko keamanan existing

- Login tanpa rate limiting (risiko brute force) — perlu ditambahkan untuk web
- Token bearer di header Authorization (cocok web, simpan di cookie HttpOnly
  lebih aman dari localStorage)
- HTTP cleartext (loopback) — untuk produksi web perlu HTTPS
- Path foto terduga (photo/<sale_key>.jpg), otorisasi sudah dicek di backend
- Tidak ada CSRF protection (relevan jika menggunakan cookie)
- FLAG_SECURE (Android) tidak ada ekuivalen bawaan web

14.2 Risiko migrasi

- BUG-10 (selisih stok saat tutup shift tidak ditindaklanjuti) dapat
  menyebabkan stok sistem dan fisik tidak sinkron di web
- BUG-02 (session tidak persisten), BUG-04 (pending journal terkunci),
  BUG-07 (crash ganti metode pembayaran) belum ditangani di Android; ekuivalen
  web harus dicegah
- CORS belum ada — browser akan blokir panggilan API jika tidak ditambahkan
- Bind 127.0.0.1 — browser di perangkat lain tidak dapat mengakses; perlu
  opsi bind atau reverse proxy
- Skema SQLite user_version=3, upgrade ke v4 di service.py init — perlu
  dipastikan tidak merusak data existing
- Data foto di file sistem (.local/product_photos, qris_photos) — perlu akses
  yang sama dari backend web

14.3 Blokir sebelum implementasi (prioritas PRD vs implementasi)

Blokir untuk PRD:
1. PROJECT_SCOPE.md — SUDAH DIVERIFIKASI (tidak lagi blokir)
2. Keputusan role (Owner, Kasir; tidak ada Admin) — PROPOSED, butuh persetujuan
3. Strategi autentikasi browser (cookie HttpOnly vs localStorage) — PROPOSED

Blokir untuk implementasi/deployment (tidak menghalangi PRD):
4. Backend bind 127.0.0.1 → opsi bind atau reverse proxy loopback
5. CORS belum diimplementasikan di service.py
6. BUG-10 belum ditangani (selisih stok saat tutup shift)

14.4 Rekomendasi mitigasi

- Terapkan CORS sebelum mengizinkan browser mengakses API
- Terapkan rate limiting pada endpoint login
- Terapkan HTTPS untuk produksi
- Tangani BUG-10 (buat stock_movement untuk phys_diff saat tutup shift, atau
  peringatan wajib)
- Gunakan cookie HttpOnly untuk token jika memungkinkan, atau localStorage
  dengan pengamanan XSS

================================================================================
15. MIGRATION FEASIBILITY
================================================================================

15.1 Apakah backend existing layak dipertahankan?

YA. Backend Python stdlib sudah lengkap, teruji (150+ tes HISTORICAL PASS),
dan semua logika bisnis inti ada di sana. Endpoint berbasis REST/JSON
kompatibel dengan React Web. Hanya perlu adaptor minimal: CORS, opsi bind
address, dan strategi autentikasi browser.

15.2 Apakah database existing layak dipertahankan?

YA. SQLite skema v3 (upgrade ke v4) lengkap, konsisten, dengan integritas
transaksi (BEGIN IMMEDIATE, foreign_keys, trigger). Cukup untuk skala satu
cabang. Tidak perlu migrasi data.

15.3 Apakah backend membutuhkan adapter HTTP API?

TIDAK perlu adapter baru — endpoint sudah ada dan berbasis HTTP JSON. Perlu
hanya penambahan CORS dan opsi bind address. Jika ingin arsitektur lebih
terpisah, dapat dibuat wrapper API ringan, tetapi tidak efisien untuk proyek
skala satu cabang.

15.4 Adaptasi atau pembangunan ulang backend?

ADAPTASI lebih efisien. Membangun ulang backend berarti menulis ulang semua
logika bisnis dan tes yang sudah teruji. Adaptasi (CORS, bind, opsi
autentikasi) memakan waktu jauh lebih sedikit dan mempertahankan bukti
keakuratan existing.

15.5 Risiko utama migrasi

1. BUG-10 (stok tidak sinkron saat tutup shift) — risiko data
2. CORS dan bind address — risiko akses browser
3. Autentikasi browser (token penyimpanan) — risiko keamanan
4. Kamera/foto Android → input file browser — risiko UX
5. Arsitektur same-origin vs CORS — keputusan arsitektur perlu ditetapkan

15.6 Strategi migrasi paling rasional (mata kuliah skala satu cabang)

- Pertahankan backend Python + SQLite sebagai inti (REUSE)
- Tambahkan CORS dan opsi bind address pada service.py (ADAPT minimal)
- Buat ulang frontend sebagai React + TypeScript (REBUILD UI, ADAPT logika
  presentasi/currency)
- Gunakan endpoint existing via fetch() dari browser
- Foto: input file browser ke endpoint multipart yang sudah ada
- Jalankan tes backend existing sebagai regression setelah setiap perubahan

================================================================================
16. SCOPE ALIGNMENT MATRIX
================================================================================

Perbandingan PROJECT_SCOPE.md (C:\capstone\cihuy-web\docs\PROJECT_SCOPE.md)
dengan fitur existing yang ditemukan.

| ID | Requirement (PROJECT_SCOPE.md) | Existing Implementation | Evidence | Status | Gap | Recommendation |
|----|-------------------------------|------------------------|----------|--------|-----|----------------|
| S01 | Autentikasi dan otorisasi: login, logout, pembatasan akses berdasarkan role, pengelolaan akun | Login/logout, token bearer, role owner/kasir, is_active, manajemen akun kasir | service.py:134-206, PusatNew.java:405-432 | ALIGNED | Role Admin di scope belum ada di existing (hanya owner/kasir) | Keputusan role untuk web: Owner + Kasir, Admin dipertimbangkan di PRD |
| S02 | Master produk: nama, kategori, harga, status, eceran/paket, keterkaitan stok | Katalog, type eceran/paket, is_active, package_composition | service.py:432-458, mvp.sql | ALIGNED | Foto produk (P1) belum diimplementasikan sepenuhnya di Android | Pertahankan foto produk sebagai P1 di web |
| S03 | Point of Sale: katalog, keranjang, kuantitas, subtotal, total, konfirmasi, eceran/paket | Katalog, keranjang, sale dengan item, komposisi paket | PusatNew.java:640, service.py:270 | ALIGNED | Keranjang hanya di frontend Android, tidak tersimpan di server | Implementasi keranjang React dengan state lokal |
| S04 | Pembayaran: Tunai, QRIS dengan konfirmasi, kombinasi tunai–QRIS | Tunai, QRIS, Kombinasi dengan validasi split | service.py:355-363, PusatNew.java:758 | ALIGNED | QRIS konfirmasi merchant manual, tidak ada verifikasi otomatis | Pertahankan konfirmasi manual, tidak ada payment gateway otomatis |
| S05 | Manajemen inventori: stok awal, stok masuk, pengurangan otomatis, stok akhir, penyesuaian, riwayat | stock_movement, delivery, stok gabungan 8 unit/paket | service.py:252, mvp.sql | ALIGNED | phys_diff saat tutup shift tidak menyesuaikan stok (BUG-10) | Tangani BUG-10 di PRD: catat selisih, jejak audit |
| S06 | Manajemen shift: buka/tutup, kas dan stok, serah terima, selisih | duty, open, close, preview-close, summary view | service.py:243-417 | ALIGNED | Tidak ada pembatasan jadwal shift (hanya label Pagi/Sore) | Pertahankan label shift, jadwal di PRD jika diperlukan |
| S07 | Riwayat transaksi dan struk: riwayat, rincian, struk browser | sale, sale_item, receipt view, query by key | service.py:209-215 | ALIGNED | Struk hanya tampilan Android, belum PDF browser | Implementasi struk HTML/PDF di web |
| S08 | Dashboard dan laporan: ringkasan, metode pembayaran, stok, harian, bulanan, shift | report endpoint, filter periode/tanggal/shift_id | service.py:589-651 | ALIGNED | Laporan per shift untuk owner bagianIAL | Pertahankan dashboard owner di web |
| S09 | Foto produk: unggah, ubah, tampilkan (P1) | catalog-photo-upload/delete, photo_ref | service.py:835-868 | PARTIALLY ALIGNED | Foto produk di Android belum fully UAT-tested | Implementasi foto produk di web sebagai P1 |
| S10 | Ekspor laporan: unduh format yang disepakati (P1) | PdfDocument + SAF (Android) | PusatNew.java:1810 | PARTIALLY ALIGNED | PDF ekspor hanya Android, belum browser | Implementasi ekspor PDF browser (jsPDF/window.print) |
| — | Aturan bisnis: nominal dihitung oleh server | server sumber kebenaran perhitungan | service.py dispatch | ALIGNED | — | Pertahankan backend sebagai otoritas |
| — | Aturan bisnis: tunai received >= total, kembalian otomatis | divalidasi di backend | service.py:355 | ALIGNED | — | Pertahankan |
| — | Aturan bisnis: QRIS penuh nominal = total, tidak input bebas | divalidasi di backend | service.py:359 | ALIGNED | — | Pertahankan |
| — | Aturan bisnis: kombinasi tunai+QRIS memenuhi total | divalidasi di backend | service.py:363 | ALIGNED | — | Pertahankan |
| — | Aturan bisnis: transaksi satu kali, tidak ganda | replay, rejected_uuid, operation_id | service.py:285, 513-520 | ALIGNED | — | Pertahankan idempotensi |
| — | Aturan bisnis: stok tidak negatif, paket mengurangi sesuai komposisi | trigger check_stock_non_negative, package_composition | service.py, mvp.sql | ALIGNED | — | Pertahankan |
| — | Aturan bisnis: selisih stok/kas saat tutup shift dicatat, tidak dihapus otomatis | summary view, phys_diff dihitung | service.py:401-416 | CONFLICT | phys_diff tidak membuat stock_movement, tidak ada jejak audit selisih | Tangani BUG-10: catat selisih dengan alasan, aktor, waktu |
| — | Aturan bisnis: otorisasi di server, bukan hanya frontend | role dicek setiap request | service.py dispatch | ALIGNED | — | Pertahankan RBAC server-side |
| — | Multi-cabang | branch_id ada tapi hardcode 'PLAJU' | DATABASE AUDIT | OUT OF SCOPE | Multi-cabang di luar scope v1 | Jangan implementasikan multi-cabang v1 |
| — | Role Admin | Tidak ada di existing | cashier.role CHECK (owner/kasir) | CONFLICT | PROJECT_SCOPE.md menyebut Admin, existing hanya owner/kasir | Keputusan: Owner + Kasir untuk v1, Admin dipertimbangkan PRD |
| — | Transaksi offline | Tidak ada | — | OUT OF SCOPE | Tidak ada jaminan offline versi awal | Tidak implementasikan offline v1 |
| — | PWA installable | Tidak ada | — | OUT OF SCOPE | Opsional setelah inti stabil | Evaluasi nanti |
| — | Integrasi payment gateway otomatis / QRIS dinamis | Tidak ada | — | OUT OF SCOPE | Konfirmasi merchant manual | Tidak implementasikan gateway otomatis v1 |

Fitur existing yang belum tercantum dalam PROJECT_SCOPE.md:
- Rekonsiliasi QRIS (tersedia di existing, tidak ada di scope modul S01-S10) — direkomendasikan ditambahkan ke scope atau dipertimbangkan P1
- Koreksi transaksi/stok (tersedia di existing, tidak ada di scope) — direkomendasikan ditambahkan ke scope

Aturan bisnis yang perlu dipertahankan: semua 7 aturan di PROJECT_SCOPE.md bagian 6.
Aturan bisnis yang perlu diperbaiki: selisih stok saat tutup shift (BUG-10) perlu jejak audit.

================================================================================
17. AUDIT CORRECTIONS (v1.0 → v1.1)
================================================================================

| # | Area | Masalah v1.0 | Koreksi v1.1 | Status |
|---|------|-------------|--------------|--------|
| 1 | Path repository | Sebut `cihuy-windows` di bagian 2.1 | Diperbaiki menjadi `cihuy-android` | CONFIRMED |
| 2 | PROJECT_SCOPE.md | Dikatakan tidak ditemukan (UNVERIFIED) | Ditemukan di C:\capstone\cihuy-web\docs\PROJECT_SCOPE.md, berhasil dibaca 158 baris | VERIFIED |
| 3 | Klasifikasi migrasi | REUSE: 8, ADAPT: 7, REBUILD: 6, REMOVE: 1 = 22 | Dikoreksi: REUSE: 7, ADAPT: 6, REBUILD: 7, REMOVE: 2 = 22 | VERIFIED |
| 4 | Endpoint API | 15 JSON + 4 foto = 19 total | Dikoreksi: 15 JSON + 5 foto = 20 total (photo-upload, catalog-photo-upload, catalog-photo-delete, catalog-photo/<file> GET, photo/<file> GET) | VERIFIED |
| 5 | Pengujian | Klaim "150+ tes PASS" tanpa memisahkan HISTORICAL vs aktual | Dipisahkan: semua HISTORICAL dari UAT_TEST_REPORT.md, tidak ada eksekusi ulang pada tahap audit | VERIFIED |
| 6 | Blokir scope | PROJECT_SCOPE.md sebagai blokir | Dihapus dari blokir (berkas ditemukan dan diverifikasi) | RESOLVED |
| 7 | Role | Tidak ada diskusi role Admin vs Kasir | Ditambahkan: existing hanya owner/kasir, PROJECT_SCOPE.md menyebut Admin sebagai usulan, keputusan PROPOSED Owner + Kasir | PROPOSED |

================================================================================
18. PROPOSED TECHNICAL DECISIONS
================================================================================

18.1 Frontend

| Keputusan | Nilai | Status |
|---------|-------|--------|
| Framework | React | PROPOSED |
| Bahasa | TypeScript | PROPOSED |
| Build tool | Vite | PROPOSED |
| Platform | Responsive Web (desktop, tablet, smartphone) | PROPOSED |
| Bahasa antarmuka | Indonesia | PROPOSED |
| Format mata uang | Rupiah (pemisah ribuan) | PROPOSED |
| UI | Dibangun ulang sepenuhnya (tidak ada kode Android yang dipakai ulang) | PROPOSED |
| Desain UI/UX | Google Stitch pada tahap terpisah | PROPOSED |

18.2 Backend

| Keputusan | Nilai | Status |
|---------|-------|--------|
| Backend | Pertahankan Python existing (service.py) | PROPOSED |
| Business logic | Pertahankan yang masih layak | PROPOSED |
| Pembangunan ulang backend | Hindari tanpa alasan teknis yang kuat | PROPOSED |
| ThreadingHTTPServer | Evaluasi keterbatasan untuk production | PROPOSED |
| Hardening/refactoring | Evaluasi apabila diperlukan | PROPOSED |
| Sumber kebenaran | Backend untuk transaksi, pembayaran, stok, autentikasi, hak akses | PROPOSED |

18.3 Database

| Keputusan | Nilai | Status |
|---------|-------|--------|
| Database | SQLite untuk satu cabang | PROPOSED |
| PostgreSQL/MySQL | Tidak langsung beralih | PROPOSED |
| DB development/testing | Terpisah dari operasional Android | PROPOSED |
| DB operasional Android | Jangan gunakan langsung untuk pengembangan web | PROPOSED |
| Backup/restore | Evaluasi | PROPOSED |
| Migrasi schema v3→v4 | Evaluasi pengujian | PROPOSED |
| Integritas data/transaksi | Pastikan terjaga | PROPOSED |

18.4 API Architecture

| Keputusan | Nilai | Status |
|---------|-------|--------|
| Arsitektur | Same-origin prioritas | PROPOSED |
| Development | React + Vite Dev Proxy → Python Backend → SQLite | PROPOSED |
| Production | Browser → HTTPS Reverse Proxy → React + Python Backend | PROPOSED |
| Jalur komunikasi | /api | PROPOSED |
| CORS | Hanya jika origin berbeda | PROPOSED |
| Bind backend | Tidak harus 0.0.0.0 jika reverse proxy via loopback | PROPOSED |
| Akses jaringan | Jangan buka ke seluruh jaringan tanpa kebutuhan dan konfigurasi keamanan | PROPOSED |
| Multi-perangkat | Evaluasi akses dari beberapa perangkat dalam satu cabang | PROPOSED |

18.5 Authentication and Security

| Keputusan | Nilai | Status |
|---------|-------|--------|
| Cookie | HttpOnly, SameSite, Secure (HTTPS) | PROPOSED |
| CSRF | Proteksi jika menggunakan cookie | PROPOSED |
| Session | Expiration, restoration setelah refresh, logout/revocation | PROPOSED |
| localStorage | Hindari token jangka panjang jika ada alternatif lebih aman | PROPOSED |
| Rate limiting | Evaluasi pada login | PROPOSED |
| Input validation | Evaluasi kebutuhan | PROPOSED |
| Backend authorization | Evaluasi kebutuhan | PROPOSED |
| XSS protection | Evaluasi kebutuhan | PROPOSED |
| Upload file validation | Evaluasi kebutuhan | PROPOSED |
| HTTPS | Evaluasi untuk production | PROPOSED |

18.6 File Storage

| Keputusan | Nilai | Status |
|---------|-------|--------|
| Penyimpanan foto | File system server (pertahankan existing) | PROPOSED |
| Endpoint foto | Existing setelah diverifikasi | PROPOSED |
| Akses file | Berdasarkan autentikasi dan hak akses | PROPOSED |
| Cloud storage | Belum diperlukan scope awal | PROPOSED |

18.7 Project Boundaries

| Batas | Nilai | Status |
|-------|-------|--------|
| Cabang | Satu cabang PLAJU | PROPOSED |
| Shift | Pagi dan Sore | PROPOSED |
| Multi-cabang | Ditunda | PROPOSED |
| PWA | Opsional setelah inti stabil | PROPOSED |
| Transaksi offline | Tidak termasuk scope awal | PROPOSED |
| Payment gateway otomatis | Tidak termasuk scope awal | PROPOSED |
| Native Android/iOS baru | Tidak ada | PROPOSED |

Semua keputusan di atas berstatus PROPOSED, membutuhkan persetujuan pengguna
sebelum diadopsi dalam PRD.

================================================================================
19. CRITICAL BUSINESS REQUIREMENTS
================================================================================

19.1 BUG-10 — Stock Discrepancy

Selisih stok fisik dan stok sistem saat tutup shift merupakan risiko integritas
data. Alternatif penyelesaian:

1. Tampilkan selisih stok sebelum tutup shift, berikan peringatan jelas, wajib
   mencatat alasan apabila terjadi selisih. Selisih harus dapat
   ditindaklanjuti, koreksi stok memiliki otorisasi dan jejak audit. Simpan
   informasi stok sistem, stok fisik, selisih, alasan, aktor, dan waktu.
   Jangan otomatis menghapus selisih atau mengubah stok tanpa otorisasi.
2. Blokir penutupan shift apabila selisih belum diselesaikan, atau izinkan
   lanjut dengan status selisih yang ditandai belum diselesaikan.

Rekomendasi: Pilih alternatif 1 (catat selisih dengan jejak audit, jangan
blokir penutupan shift tetapi tandai sebagai belum diselesaikan) untuk
mempertahankan kelangsungan operasional sambil menjaga integritas data. Harus
diverifikasi dengan mitra dan direkam di PRD.

19.2 BUG-04 — Pending Transaction

- Gunakan identitas transaksi yang konsisten (idempotency key)
- Pertahankan idempotency key saat retry
- Jangan menghasilkan transaksi ganda
- Browser refresh tidak boleh menghilangkan informasi transaksi pending
- Evaluasi IndexedDB atau mekanisme penyimpanan lokal yang sesuai untuk
  jurnal pending
- Jangan menyimpan credential atau data sensitif yang tidak diperlukan
- Lakukan pemeriksaan status transaksi ke backend sebelum retry
- Bedakan transaksi berhasil, ditolak secara definitif, dan belum dapat
  dipastikan
- Sediakan mekanisme pemulihan pending transaction tanpa membuat keranjang
  terkunci permanen

19.3 BUG-07 — Payment Method Switching

Pastikan state metode sebelumnya tidak menyebabkan nominal tidak sesuai,
perhitungan kembalian salah, tombol pembayaran tidak berfungsi, loading tanpa
akhir, transaksi ganda, atau error/crash antarmuka. Berlaku untuk Cash, QRIS,
dan Kombinasi.

19.4 BUG-02 — Session Persistence

Sesi pengguna harus dapat dipulihkan secara aman setelah browser refresh selama
sesi masih valid. Session restoration tidak boleh melewati proses validasi
autentikasi dan otorisasi backend.

19.5 QRIS Payment

- QRIS penuh tidak memerlukan input nominal manual (otomatis mengikuti total)
- Tidak ada kembalian untuk QRIS penuh
- Nominal yang sesuai tidak berarti pembayaran telah terverifikasi otomatis
- Pertahankan mekanisme konfirmasi pembayaran sesuai aturan bisnis
- Evaluasi penggunaan bukti pembayaran QRIS berdasarkan kebutuhan existing
- Jangan mengklaim integrasi payment gateway otomatis apabila belum tersedia

19.6 Combination Payment

- Mendukung pembagian nominal Cash dan QRIS
- Nominal QRIS harus lebih dari nol dan lebih kecil dari total transaksi
- Nominal cash harus mencukupi sisa pembayaran
- Kembalian dihitung dari kelebihan pembayaran cash
- Total pembayaran dan kembalian harus divalidasi oleh backend

19.7 Currency Formatting

Seluruh nominal pada aplikasi web harus konsisten menggunakan format Rupiah
(contoh: Rp5.000, Rp25.000, Rp150.000, Rp1.250.000). Berlaku untuk harga
produk, input pembayaran, total transaksi, subtotal, kembalian, kas pembuka,
setoran, selisih kas, dashboard, laporan, struk transaksi, riwayat transaksi.
Gunakan nilai integer untuk perhitungan nominal rupiah dan pisahkan
representasi numerik dari format tampilan.

19.8 Transaction Integrity

- Transaksi gagal tidak boleh mengurangi stok
- Transaksi berhasil harus mengurangi stok sesuai aturan bisnis
- Stok tidak boleh negatif
- Penjualan paket mengurangi stok berdasarkan komposisi produk
- Retry tidak boleh menyebabkan transaksi ganda
- Seluruh perubahan stok harus dapat ditelusuri
- Backend merupakan otoritas utama untuk validasi transaksi
- Evaluasi risiko transaksi bersamaan dari beberapa perangkat

================================================================================
20. REMAINING BLOCKERS AND OPEN QUESTIONS
================================================================================

Blocker untuk PRD:
1. Keputusan role (Owner + Kasir, tidak ada Admin) — PROPOSED, butuh persetujuan pengguna
2. Strategi autentikasi browser (cookie HttpOnly vs localStorage) — PROPOSED, butuh persetujuan
3. BUG-10 penanganan selisih stok — rekomendasi ada, butuh konfirmasi mitra

Blocker untuk implementasi/deployment (tidak menghalangi PRD):
4. Backend bind 127.0.0.1 — opsi bind atau reverse proxy loopback
5. CORS belum diimplementasikan di service.py
6. Arsitektur same-origin vs CORS — keputusan arsitektur perlu ditetapkan

Pertanyaan terbuka:
1. Apakah database SQLite cukup untuk produksi satu cabang, atau perlu PostgreSQL?
2. Apakah token disimpan di cookie HttpOnly atau localStorage?
3. Apakah BUG-10 diperbaiki sebelum atau selama implementasi web?
4. Apakah foto bukti QRIS tetap disimpan di file sistem server, atau pindah ke cloud storage?
5. Apakah ada estimasi jadwal dan siapa pemilik keputusan teknis?

================================================================================
21. READINESS FOR PRD
================================================================================

Status: READY WITH CONDITIONS

Alasan penilaian:
- Audit existing lengkap dan diverifikasi (PROJECT_SCOPE.md ditemukan, source code dibaca, database diperiksa)
- Klasifikasi migrasi dikoreksi dan validasi (22 komponen)
- Endpoint API dikoreksi dan diverifikasi (20 endpoint)
- Pengujian dipisahkan antara HISTORICAL vs aktual (tidak ada klaim palsu)
- Scope Alignment Matrix melengkapi perbandingan scope vs existing
- Keputusan teknis direkomendasikan dengan status PROPOSED
- Critical Business Requirements (BUG-10, BUG-04, BUG-07, BUG-02, QRIS, kombinasi, format rupiah, integritas transaksi) terdokumentasi

Bloker yang telah diselesaikan:
- PROJECT_SCOPE.md ditemukan dan diverifikasi (tidak lagi blokir)

Bloker yang masih tersisa (untuk PRD):
- Keputusan role (Owner + Kasir vs Admin) — butuh persetujuan pengguna
- Strategi autentikasi browser — butuh persetujuan pengguna
- BUG-10 penanganan — butuh konfirmasi mitra

Konflik antara scope dan implementasi existing:
- PROJECT_SCOPE.md bagian 4 menyebutkan role Admin, tetapi existing hanya memiliki owner dan kasir. Direkomendasikan Owner + Kasir untuk v1, Admin dipertimbangkan di PRD.
- PROJECT_SCOPE.md tidak mencantumkan Rekonsiliasi QRIS dan Koreksi transaksi dalam modul S01-S10, tetapi existing keduanya tersedia. Direkomendasikan ditambahkan ke scope atau dipertimbangkan P1.

Keputusan yang membutuhkan persetujuan pengguna:
1. Role: Owner + Kasir (tidak ada Admin) untuk v1
2. Autentikasi browser: cookie HttpOnly vs localStorage
3. Arsitektur API: same-origin dengan reverse proxy vs CORS
4. BUG-10: catat selisih stok dengan jejak audit vs blokir penutupan shift

Risiko yang harus dimasukkan ke dalam PRD:
- BUG-10: risiko stok sistem dan fisik tidak sinkron saat tutup shift
- BUG-02/04/07: risiko sesi dan pending transaction dari Android yang harus dicegah di web
- Keamanan: login tanpa rate limiting, CSRF jika cookie, HTTPS untuk produksi
- Arsitektur: ThreadingHTTPServer keterbatasan untuk production

Rekomendasi langkah berikutnya:
1. Persetujuan pengguna atas blokir dan keputusan PROPOSED di atas
2. Lanjutkan ke Tahap 3 — Product Requirements Document (PRD.md)
3. Tentukan arsitektur, tech stack, kontrak API, dan model data
4. Desain UI/UX desktop, tablet, dan mobile di Google Stitch
5. Susun AGENTS.md, IMPLEMENTATION_PLAN.md, dan TEST_PLAN.md

Catatan: Masalah implementasi (CORS, bind address, BUG-10 perbaikan kode) tidak
harus menghalangi penyusunan PRD apabila sudah terdokumentasi dengan jelas
sebagai blocker yang perlu diatasi pada tahap implementasi.

================================================================================
22. CONCLUSION AND NEXT STEPS
================================================================================

22.1 Kesimpulan

Project Android Dimsum Mentai Cihuy memiliki backend yang kokoh, teruji, dan
layak dipakai ulang untuk React Web. Frontend harus dibuat ulang sepenuhnya.
Database SQLite cukup untuk satu cabang. Strategi rasional: adaptasi backend
minimal (CORS, opsi bind, autentikasi browser) + rebuild frontend React +
TypeScript. Tidak ada implementasi pada Tahap 2.1.

22.2 File hasil audit

- Lokasi: C:\capstone\cihuy-web\docs\MIGRATION_AUDIT.md (versi 1.1)
- WSL: /mnt/c/capstone/cihuy-web/docs/MIGRATION_AUDIT.md
- Referensi scope: C:\capstone\cihuy-web\docs\PROJECT_SCOPE.md (VERIFIED)

22.3 Langkah berikutnya (menunggu instruksi)

1. Review dan persetujuan dokumen audit versi 1.1
2. Keputusan atas blokir dan pertanyaan terbuka (Bagian 20)
3. Keputusan PROPOSED yang membutuhkan persetujuan pengguna (Bagian 21)
4. Tahap berikutnya: PRD, desain, atau implementasi (belum dimulai, tidak ada komitmen)

22.4 Peringatan

- Tidak ada implementasi React yang dilakukan pada tahap ini
- Tidak ada dependensi baru yang diinstal
- Tidak ada source code Android yang diubah
- Tidak ada source code backend yang diubah
- Tidak ada commit/push pada repository Android
- Tidak ada database yang diubah
- Tidak ada file existing yang dihapus
- Tidak ada proses lain yang dihentikan
- Tidak ada password, API key, token, atau credential sensitif yang ditampilkan
- Semua informasi yang tidak dapat diverifikasi ditandai UNVERIFIED/PROPOSED/HISTORICAL

--- Akhir dokumen audit versi 1.1 ---
