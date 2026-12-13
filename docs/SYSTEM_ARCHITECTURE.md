# SYSTEM_ARCHITECTURE.md — Versi 1.0 Draft

# STAGE 4 — SYSTEM ARCHITECTURE
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | SYSTEM_ARCHITECTURE — Dimsum Mentai Cihuy Responsive Web POS & Inventory |
| Versi | 1.1 Draft |
| Status | Draft untuk review |
| Tanggal | 11 Des 2026 |
| Repository target | C:\capstone\cihuy-web |
| File output | C:\capstone\cihuy-web\docs\SYSTEM_ARCHITECTURE.md |
| Referensi wajib | PROJECT_SCOPE.md (v1.0 Draft), MIGRATION_AUDIT.md (v1.1), PRD.md (v1.2) |
| Pemilik dokumen | Tim pengembang capstone |

Histori revisi:
| Versi | Tanggal | Perubahan | Penulis | Status |
|-------|---------|-----------|---------|--------|
| 1.0 Draft | 11 Des 2026 | Dokumen arsitektur awal STAGE 4 berdasarkan PRD.md v1.2 dan MIGRATION_AUDIT.md v1.1 | Hermes Agent | Draft untuk review |

Keterangan klasifikasi komponen:
| Label | Arti |
|-------|------|
| REUSE AS IS | Komponen existing dapat digunakan tanpa perubahan |
| REUSE WITH ADAPTATION | Komponen existing dapat digunakan dengan penyesuaian |
| REBUILD | Komponen harus dibuat ulang untuk web |
| REMOVE FROM WEB TARGET | Komponen tidak diperlukan pada versi web |
| DEFERRED | Komponen ditunda ke versi mendatang |

================================================================================
2. ARCHITECTURE OBJECTIVES
================================================================================

1. Mempertahankan business logic yang valid dari Android existing (backend adalah sumber kebenaran).
2. Mengurangi risiko regresi dengan mempertahankan backend dan database yang sudah teruji.
3. Memisahkan frontend (React), backend (Python), dan data storage (SQLite + file system).
4. Memenuhi kebutuhan satu cabang UMKM Dimsum Mentai Cihuy (Plaju).
5. Menghindari overengineering (tidak ada microservices, tidak ada multi-cabang pada v1).
6. Memiliki batas keamanan yang jelas (HttpOnly Cookie, SameSite, Secure, CSRF, RBAC server-side).
7. Mudah dikembangkan dan diuji (struktur modular, pengujian dapat dijalankan ulang).
8. Dapat diimplementasikan bertahap (P0 terlebih dahulu, P1 kemudian).

================================================================================
3. APPROVED BASELINE
================================================================================

Keputusan teknis yang disetujui eksplisit oleh pengembang proyek (APPROVED BY PROJECT DEVELOPER, dari PRD.md v1.2):

| # | Keputusan | Nilai disetujui | Sumber |
|---|---------|-----------------|--------|
| ADR-001 | Strategi migrasi | Backend-first, Frontend-rebuild | PRD.md v1.2, MIGRATION_AUDIT.md v1.1 |
| ADR-002 | Frontend stack | React + TypeScript + Vite | PRD.md v1.2 |
| ADR-003 | Database | SQLite untuk satu cabang | PRD.md v1.2 |
| ADR-004 | Autentikasi browser | HttpOnly Cookie | PRD.md v1.2 |
| ADR-005 | Arsitektur API | Same-origin + Reverse Proxy (CORS tidak diperlukan) | PRD.md v1.2 |
| ADR-006 | Penyimpanan foto | File system server | PRD.md v1.2 |
| ADR-007 | Role | Owner dan Kasir (tidak ada Admin pada v1) | PRD.md v1.2 |
| ADR-008 | Pending transaction | Penyimpanan pending di browser (IndexedDB/state) | PRD.md v1.2 |
| ADR-009 | Backend adaptation | Adaptasi minimal Python existing (CORS, bind address, opsi autentikasi) | PRD.md v1.2 |
| ADR-010 | BUG-10 handling | Pencatatan selisih stok dengan audit trail, persetujuan owner | PRD.md v1.2 |

Keputusan yang tetap PENDING (belum disetujui):
- Kebijakan operasional BUG-10 (batasan penjualan ketika stok fisik < stok sistem) — PENDING MITRA APPROVAL
- Persetujuan bisnis dan akademik atas PRD v1.2 — PENDING

================================================================================
4. ARCHITECTURE CONSTRAINTS
================================================================================

| Batasan | Keterangan |
|---------|------------|
| Satu cabang (PLAJU) | Implementasi v1 hanya untuk satu cabang |
| Dua shift (Pagi, Sore) | Maksimal satu shift aktif per cabang dalam satu waktu |
| Owner dan Kasir hanya | Tidak ada role Admin terpisah pada v1 |
| Koneksi server diperlukan | Tidak ada transaksi offline |
| Backend bind loopback | Backend dapat tetap bind pada 127.0.0.1; reverse proxy untuk akses browser |
| Tidak ada CORS (same-origin) | Frontend dan backend served dari origin yang sama via reverse proxy |
| Tidak ada payment gateway otomatis | Konfirmasi QRIS dilakukan manual oleh kasir/merchant |
| Tidak ada PWA / offline | Tidak ada installable PWA atau sinkronisasi offline |
| Tidak ada printer thermal/Bluetooth | Struk ditampilkan di browser (window.print) |
| Tidak ada multi-cabang | Ditunda ke versi mendatang |
| Tidak ada source code production pada tahap ini | Dokumentasi arsitektur dan kontrak teknis saja |

================================================================================
5. EXISTING ARCHITECTURE AUDIT
================================================================================

5.1 Arsitektur existing (2 lapis)

[Android Client (PusatNew Activity, StitchUi components)]
      | HTTP JSON + multipart (loopback 127.0.0.1:8765)
      v
[Python Backend (central/service.py, ThreadingHTTPServer)]
      | sqlite3
      v
[SQLite Database (.local/plaju-central.sqlite) + file foto (product_photos/, qris_photos/)]

5.2 Komponen existing dan klasifikasi migrasi

| # | Komponen | Lokasi file sumber | Fungsi existing | Klasifikasi | Alasan |
|---|----------|-------------------|-----------------|-------------|--------|
| 1 | Backend service.py (dispatch, semua operasi) | central/service.py | Logika bisnis inti, autentikasi, transaksi, foto | REUSE WITH ADAPTATION | Logika bisnis inti dipertahankan, tetapi strategi autentikasi berubah dari Bearer token ke HttpOnly Cookie, error response diseragamkan, dan bind address perlu opsi untuk reverse proxy |
| 2 | Database SQLite (skema v3→v4) | .local/plaju-central.sqlite, migration_v4.py | Penyimpanan data, integritas | REUSE WITH ADAPTATION | Cukup untuk satu cabang, teruji, tetapi skema v4 dengan kolom baru (rejected, operation_id, photo_ref, historical_name) dan tabel runtime (rejected_uuid) memerlukan adaptasi |
| 3 | Endpoint REST JSON (15 operasi) | central/service.py dispatch | API komunikasi | REUSE WITH ADAPTATION | Sudah berbasis REST/JSON, tetapi autentikasi berubah ke cookie dan format response perlu disesuaikan untuk web (root-level ok, rejected_key) |
| 4 | Endpoint foto multipart (5 operasi) | central/service.py | Foto QRIS dan produk | REUSE WITH ADAPTATION | Sudah support multipart, otorisasi terdefinisi, tetapi autentikasi berubah ke cookie |
| 5 | Skema SQL (ledger/shift/delivery/mvp) | app/src/main/assets/*.sql | Definisi tabel | REUSE WITH ADAPTATION | Sudah lengkap dan teruji, tetapi perubahan skema v4 (kolom baru, tabel runtime) memerlukan adaptasi |
| 6 | Tes backend Python | tests/test_central.py, dll. | Uji API backend | REUSE AS IS | Dapat dijalankan untuk memverifikasi backend yang sama |
| 7 | Foto produk (file sistem) | .local/product_photos/, .local/qris_photos/ | Penyimpanan foto | REUSE AS IS | Sudah terisolasi |
| 8 | Autentikasi Bearer token + session | central/service.py (login, session) | Keamanan akses | REUSE WITH ADAPTATION | Token cocok web, strategi penyimpanan browser berubah menjadi HttpOnly Cookie |
| 9 | Komponen UI (StitchUi) | StitchUi.java | Card, tombol, field, metric, currency | REUSE WITH ADAPTATION | Logika presentasi (format rupiah, cart summary) bisa diadaptasi ke React |
| 10 | Jurnal pending lokal (PendingSales) | PendingSales.java | Anti-duplikasi lokal | REUSE WITH ADAPTATION | Konsep anti-duplikasi relevan, implementasi SQLite Android diganti state React/IndexedDB |
| 11 | PendingFingerprint (validasi replay) | PendingFingerprint.java | Anti-transaksi ganda | REUSE WITH ADAPTATION | Logika sidik jari relevan; backend sudah menangani, frontend hanya kirim body as-is |
| 12 | Format rupiah (StitchUi) | StitchUi.java | Format/parse mata uang | REUSE WITH ADAPTATION | Logika formatting port ke JavaScript utility |
| 13 | Tes format mata uang | tests/test_currency_format.py | Uji format rupiah | REUSE WITH ADAPTATION | Buat tes JS ekuivalen |
| 14 | CORS | — | Tidak ada | REBUILD | Harus ditambahkan jika diperlukan (tidak diperlukan same-origin) |
| 15 | UI Aktivitas (semua layar) | PusatNew.java (2157 baris) | Presentasi POS | REBUILD | Kode UI Android tidak dapat dipakai di web |
| 16 | Jaringan (CentralWire) | CentralWire.java | HTTP client Android | REBUILD | HttpURLConnection Android diganti fetch() |
| 17 | Pemuatan gambar (ImageLoader) | ImageLoader.java | Cache foto produk | REBUILD | Bitmap/LruCache Android diganti cache browser |
| 18 | Kamera QRIS (QrCaptureProvider, MediaStore) | QrCaptureProvider.java, PusatNew.java | Foto bukti QRIS | REBUILD | ContentProvider Android, kamera native diganti input type="file" + kamera web API |
| 19 | Ekspor PDF (PdfDocument + SAF) | PusatNew.java (exportPdf) | Laporan PDF | REBUILD | Android PdfDocument diganti jsPDF / window.print |
| 20 | SharedPreferences | PusatNew.java | Penyimpanan preferensi lokal | REBUILD | Diganti localStorage / state React |
| 21 | AndroidManifest, permission, build_demo.py | AndroidManifest.xml, build_demo.py | Konfigurasi build Android | REMOVE FROM WEB TARGET | Tidak relevan web |
| 22 | Tes Android (Java) | tests/PasswordTest.java, PendingFingerprintTest.java | Uji komponen Android | REMOVE FROM WEB TARGET | Tidak dapat berjalan di platform web |

Total: 22 komponen (REUSE AS IS: 2, REUSE WITH ADAPTATION: 11, REBUILD: 7, REMOVE: 2)

5.3 Endpoint existing (dari central/service.py dispatch)

15 operasi JSON:
| Operasi | Path | Method | Auth | Role | Fungsi |
|---------|------|--------|------|------|--------|
| login | /api/login | POST | Tidak | Semua | Autentikasi, buat session |
| logout | /api/logout | POST | Ya | Semua | Hapus session |
| state | /api/state | POST | Ya | Semua | Dashboard, query transaksi by key |
| open | /api/open | POST | Ya | Semua | Buka shift |
| delivery | /api/delivery | POST | Ya | Semua | Terima kiriman stok |
| sale | /api/sale | POST | Ya | Semua | Catat penjualan (Tunai/QRIS/Kombinasi) |
| close | /api/close | POST | Ya | Semua | Tutup shift |
| preview-close | /api/preview-close | POST | Ya | Semua | Pratinjau tutup shift |
| catalog | /api/catalog | POST | Ya | Semua (add/update owner-only) | Lihat/tambah/update katalog |
| package-composition | /api/package-composition | POST | Ya | Semua (add owner-only) | Lihat/tambah komposisi paket |
| correction | /api/correction | POST | Ya | Semua | Lihat/tambah koreksi |
| report | /api/report | POST | Ya | Semua (owner-only semua data) | Laporan penjualan |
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

Total: 20 endpoint logis.

5.4 Database existing

Tabel: branch, cashier, catalog, correction, delivery, duty, package_composition,
qr_reconciliation, replay, sale, sale_item, session, site, stock_movement
View: receipt, stock, summary
PRAGMA user_version=3 (upgrade ke v4 oleh service.py init)
Trigger: one_open, check_stock_non_negative, check_sale_item_active

================================================================================
6. TECHNOLOGY STACK
================================================================================

6.1 Frontend

| Teknologi | Versi | Justifikasi | Status |
|-----------|-------|-------------|--------|
| React | 18+ | Library UI deklaratif, ekosistem besar, mudah diuji | Approved |
| TypeScript | 5+ | Type safety, reduksi bug runtime, mudah dipelihara | Approved |
| Vite | 5+ | Build tool cepat, dev server dengan HMR, proxy /api | Approved |
| React Router | 6+ | Client-side routing untuk multi-halaman | Recommended |
| TanStack Query (React Query) | 5+ | Server state management, caching, retry, synchronisasi | Recommended |
| Zustand / Context API | — | Local UI state ringkas (cart, pembayaran, pending) | Recommended |
| React Hook Form + Zod | — | Form validation dengan skema yang jelas | Recommended |
| date-fns / luxon | — | Manipulasi tanggal zona WIB (UTC+7) | Recommended |
| Vitest + React Testing Library | — | Unit dan component testing | Approved |
| Playwright / Cypress | — | End-to-end testing | Recommended |

Tidak ada PWA, tidak ada service worker, tidak ada transaksi offline pada v1.

6.2 Backend

| Teknologi | Versi | Justifikasi | Status |
|-----------|-------|-------------|--------|
| Python 3 (stdlib) | 3.12+ | Backend existing service.py, tidak ada framework eksternal | Approved (adaptasi) |
| http.server.ThreadingHTTPServer | stdlib | HTTP server existing, cukup untuk satu cabang | Approved (dievaluasi untuk production) |
| sqlite3 | stdlib | Database existing, file tunggal | Approved |
| PIL/Pillow | — | Validasi gambar produk (JPEG/PNG/WebP, max 2048x2048, 5 MB) | Approved (existing dependency) |
| hmac, hashlib, secrets, uuid | stdlib | Autentikasi, session, idempotency | Approved |

Evaluasi: ThreadingHTTPServer layak untuk development dan satu cabang lokal. Untuk production publik, perlu evaluasi hardening/refactoring atau HTTP framework ringan (Flask/FastAPI) — tidak diputuskan pada tahap ini.

6.3 Infrastructure

| Komponen | Teknologi | Justifikasi | Status |
|----------|-----------|-------------|--------|
| Reverse proxy | Nginx / Caddy | HTTPS termination, same-origin serving frontend + backend, loopback ke backend | Approved |
| HTTPS | Let's Encrypt / self-signed (dev) | Keamanan cookie Secure, produksi publik | Approved |
| Environment configuration | .env / variabel lingkungan | Konfigurasi port, path database, path file storage | Approved |
| Persistent storage | SQLite file + file system folder | Database dan foto disimpan di server | Approved |
| Backup | Skrip backup SQLite + file folder | Pemulihan data sebelum operasional | Approved |
| Process management | systemd / supervisord | Restart otomatis backend proses | Recommended |

6.4 Dependency classification

| Kategori | Teknologi | Keterangan |
|----------|-----------|------------|
| Approved (disetujui baseline) | React, TypeScript, Vite, Python stdlib, SQLite, PIL/Pillow | Sudah disetujui dalam PRD v1.2 |
| Recommended (direkomendasikan) | React Router, TanStack Query, Vitest, Playwright | Perlu evaluasi tim sebelum implementasi |
| Pending technical evaluation | HTTP framework alternatif (Flask/FastAPI), rate limiting library | Belum diputuskan |

Tidak ada dependency yang diinstal pada tahap dokumentasi ini.

================================================================================
7. SYSTEM CONTEXT DIAGRAM
================================================================================

```mermaid
flowchart TD
    subgraph Client ["Client (Browser)"]
        Kasir["Kasir (Pagi/Sore)"]
        Owner["Owner"]
    end

    subgraph WebPOS ["Dimsum Mentai Cihuy Web POS"]
        FE["Frontend (React + TypeScript)"]
        BE["Backend (Python)"]
        DB[("Database SQLite")]
        FS["File Storage"]
    end

    subgraph External ["External"]
        Merchant["QRIS Merchant App"]
    end

    Kasir -->|Akses via browser| FE
    Owner -->|Akses via browser| FE
    FE -->|API via /api| BE
    BE -->|SQLite SQL| DB
    BE -->|File system I/O| FS
    Owner -->|Konfirmasi manual QRIS| Merchant
```

Relasi kasir dan owner dengan merchant berada di luar sistem (konfirmasi manual), tidak ada integrasi otomatis payment gateway.

================================================================================
8. CONTAINER DIAGRAM
================================================================================

```mermaid
flowchart TD
    subgraph Client ["Client (Browser)"]
        Kasir["Kasir"]
        Owner["Owner"]
    end

    subgraph WebPOS ["Dimsum Mentai Cihuy Web POS"]
        FE["Frontend SPA<br/>React, TypeScript, Vite"]
    end

    subgraph Server ["Server (Satu mesin, satu cabang)"]
        Nginx["Reverse Proxy Nginx<br/>HTTPS termination, loopback"]
        BE["Backend API<br/>Python ThreadingHTTPServer"]
        DB[("Database SQLite<br/>.local/plaju-central.sqlite")]
        FS["File Storage<br/>Foto produk & bukti QRIS"]
    end

    subgraph External ["External"]
        Merchant["QRIS Merchant App<br/>Konfirmasi manual"]
    end

    Kasir -->|HTTPS| FE
    Owner -->|HTTPS| FE
    FE -->|HTTPS| Nginx
    Nginx -->|HTTP loopback| FE
    Nginx -->|HTTP loopback /api| BE
    BE -->|SQLite| DB
    BE -->|File system| FS
    Owner -->|Manual| Merchant
```

Deployment notes:
- Backend bind pada 127.0.0.1 (loopback), hanya dapat diakses lewat reverse proxy.
- Tidak ada CORS karena frontend dan backend served dari origin yang sama.
- SQLite tidak diakses langsung oleh frontend; seluruh operasi data melalui backend.

================================================================================
9. FRONTEND ARCHITECTURE
================================================================================

9.1 Domain structure

Frontend dibangun modular berdasarkan feature/domain:

| Domain | Tanggung jawab | Role |
|--------|---------------|------|
| auth | Login, logout, session restore, cookie manajemen | Kasir, Owner |
| dashboard | Ringkasan stok, shift aktif, omset (owner), riwayat singkat (kasir) | Kasir, Owner |
| shift | Buka shift, tutup shift, audit setoran, selisih stok | Kasir, Owner |
| pos | Katalog, keranjang, konfirmasi transaksi | Kasir, Owner |
| payment | Pembayaran tunai, QRIS, kombinasi, struk | Kasir, Owner |
| transactions | Riwayat transaksi, detail per nomor | Kasir, Owner |
| inventory | Stok masuk (delivery), mutasi stok, penyesuaian | Kasir, Owner |
| catalog | Manajemen produk (tambah/edit/nonaktifkan) | Owner |
| users | Manajemen akun kasir | Owner |
| corrections | Koreksi transaksi dan stok | Owner |
| reconciliation | Rekonsiliasi QRIS POS vs merchant | Owner |
| reports | Laporan harian dan bulanan | Owner |
| backup | Backup dan recovery database | Owner |
| shared | Komponen UI bersama, currency utility, API client | Semua |

9.2 Application shell

- Sidebar atau bottom navigation untuk navigasi utama.
- Halaman login sebagai entry point (public).
- Logout tersedia dari setiap halaman utama.
- Breadcrumbs untuk halaman nested (laporan, riwayat).
- Role guard pada route: owner-only route ditolak untuk kasir di frontend (UX), tetapi otorisasi final dicek di backend.

9.3 Routing

- Routing client-side dengan React Router.
- Public route: /login.
- Authenticated shared routes: /dashboard, /shift/open, /shift/close, /pos, /pos/payment, /transactions/:id, /history.
- Owner routes: /owner/dashboard, /owner/catalog, /owner/catalog/new, /owner/catalog/:id/edit, /owner/inventory, /owner/users, /owner/corrections, /owner/reconciliation, /owner/reports, /owner/backup.

9.4 State ownership dan lifecycle

| State | Sumber | Scope | Lifecycle |
|-------|--------|-------|-----------|
| Authentication (cookie) | Backend (HttpOnly cookie) | Global | Dibuat saat login, dihapus saat logout/expired |
| Server state (data transaksi, katalog, stok) | Backend via API | Per halaman | Di-fetch saat mount, di-invalidate saat mutasi |
| Cart state | Local (Zustand/Context) | Sesion POS | Dibuat saat buka POS, dihapus setelah transaksi/batal |
| Payment state | Local | Session pembayaran | Dibuat saat masuk halaman pembayaran, dihapus setelah selesai |
| Pending transaction state | Local (IndexedDB optional) | Sesion transaksi | Pertahan sampai hasil pasti, dihapus setelah commit/reject |
| Form input state | Local (React Hook Form) | Per form | Direset setelah submit/batal |

Frontend role guard hanya untuk UX, bukan pengganti server authorization. Setiap endpoint owner-only dicek ulang di backend.

9.5 Error handling

- Setiap API call ditangani dengan error response yang konsisten.
- Loading state ditampilkan selama request berlangsung.
- Error state menampilkan pesan yang dapat ditindaklanjuti dengan tombol coba lagi.
- Unknown transaction result masuk recovery flow, bukan generic retry.

================================================================================
10. BACKEND ARCHITECTURE
================================================================================

10.1 Modularisasi konseptual

Backend service.py diadaptasi dengan pemisahan konseptual berikut (tidak ada rewrite tanpa kebutuhan):

| Modul konseptual | Tanggung jawab | Lokasi existing |
|------------------|---------------|-----------------|
| HTTP transport | Terima request, routing /api/<op>, respons JSON | service.py dispatch |
| Authentication middleware | Cek token session setiap request (kecuali login/logout) | service.py dispatch |
| Authorization middleware | Cek role untuk endpoint owner-only (403) | service.py dispatch |
| Request validation | Validasi input, nominal, kuantitas, metode pembayaran | service.py dispatch |
| Application services | Logika bisnis per domain (sale, shift, catalog, dll.) | service.py dispatch |
| Business rules | Validasi stok, pembayaran, kombinasi, idempotensi | service.py dispatch |
| Database transactions | BEGIN IMMEDIATE, commit/rollback per operasi | service.py |
| Data access | Query SQLite, insert/update/delete | service.py |
| File storage | Simpan/baca foto produk dan bukti QRIS | service.py |
| Audit logging | Catat perubahan stok, transaksi, koreksi | service.py (stock_movement, correction, replay) |
| Error mapping | Map error ke HTTP status dan pesan yang konsisten | service.py |

10.2 Bagian service.py yang dipertahankan

- Fungsi dispatch(d, op, b, token) sebagai entry point semua operasi.
- Semua 15 operasi JSON dan 5 operasi foto.
- Transaksi BEGIN IMMEDIATE per request.
- Validasi RBAC (role owner/kasir, is_active).
- Validasi stok, pembayaran, kombinasi, idempotensi (replay, operation_id).
- Manajemen session (tabel session, expires 12 jam).
- Upload/download foto (multipart/form-data, GET file).

10.3 Bagian yang harus diadaptasi

- Autentikasi: bearer token digunakan secara internal oleh backend (disimpan sebagai digest di tabel session), frontend tidak pernah menangani token secara langsung; session dikirim melalui HttpOnly Cookie (dari backend Set-Cookie) bukan localStorage.
- CORS: tidak diperlukan (same-origin), tetapi opsi bind address perlu ditambahkan untuk reverse proxy.
- Error response: diseragamkan ke format JSON yang konsisten untuk frontend.

10.4 Sumber kebenaran (backend)

Backend tetap menjadi sumber kebenaran untuk:
- Harga produk (historical price di sale_item).
- Total transaksi dan nominal pembayaran.
- Stok dan stock_movement.
- Komposisi paket (package_composition).
- Status shift (duty).
- Validasi pembayaran (tunai/QRIS/kombinasi).
- Permission dan RBAC.
- Status transaksi dan idempotency (replay).

10.5 Hindari

- Rewrite backend tanpa kebutuhan.
- Duplikasi business logic pada frontend dan backend.
- Validasi yang hanya dilakukan pada frontend (validasi final harus di backend).
- Microservices atau distributed architecture yang tidak diperlukan.

================================================================================
11. DATABASE ARCHITECTURE
================================================================================

11.1 Existing database schema (user_version=3)

| Tabel | Kunci utama | Relasi | Keterangan |
|-------|-------------|--------|------------|
| branch | branch_id (PK) | — | Cabang default PLAJU |
| cashier | user (PK) | — | Akun kasir/owner, role, is_active, salt, hash |
| catalog | id (PK) | branch_id → branch | Produk, harga, type (eceran/paket), unit, is_active, photo_ref |
| package_composition | (package_id, component_id) PK | package_id → catalog, component_id → catalog | Resep paket (8 unit stok gabungan) |
| duty | id (PK) | user → cashier, branch_id → branch | Shift (Pagi/Sore), buka/tutup, saldo kas |
| sale | id (PK) | duty_id → duty, seller → cashier, branch_id → branch | Transaksi, metode, tunai/qr, qr_photo_ref, status |
| sale_item | (sale_id, catalog_id) PK | sale_id → sale, catalog_id → catalog | Item detail, historical_price, subtotal |
| stock_movement | id (PK) | branch_id → branch, catalog_id → catalog, actor → cashier | Pergerakan stok (awal/masuk/keluar/penyesuaian), reference_id |
| delivery | (duty_id, ref) PK | duty_id → duty, receiver → cashier | Kiriman stok |
| correction | id (PK) | — | Koreksi transaksi/stok, reference_type/reference_id, operation_id |
| qr_reconciliation | id (PK) | branch_id → branch | Pencocokan QRIS per periode |
| replay | id (PK) REFERENCES sale(id) | — | Sidik jari + hasil transaksi untuk idempotensi |
| session | digest (PK) | user → cashier | Session token, expires |
| site | branch_id (PK) | — | Metadata situs |

View:
- receipt: struk transaksi dengan item dan nama historis
- stock: sisa stok gabungan dimsum
- summary: rekap shift (cash_sales, qr_sales, expected, phys_diff, cash_diff)

11.2 Integritas data

- Semua operasi dibungkus BEGIN IMMEDIATE (transaksi SQLite).
- PRAGMA foreign_keys=on pada setiap koneksi.
- Trigger: one_open (satu shift aktif), check_stock_non_negative (stok tidak negatif), check_sale_item_active (produk aktif), revoke_inactive_cashier (hapus session saat nonaktif).
- Stok tidak boleh negatif; satu shift aktif per waktu per cabang.

11.3 Transaction boundaries

- Setiap operasi API dibungkus dalam satu transaksi SQLite (BEGIN IMMEDIATE).
- Penjualan, sale_item, pembayaran, dan stock_movement atomik dalam satu transaksi.
- Stok tidak diperbarui jika transaksi gagal.
- Idempotensi melalui replay table dan operation_id (correction).

11.4 Proposed schema changes (PROPOSED, belum diterapkan)

| Tabel | Kolom baru | Keterangan | Status |
|-------|------------|------------|--------|
| stock_movement | adjustment_reason | Alasan penyesuaian stok (BUG-10) | PROPOSED |
| duty | phys_diff, cash_diff | Selisih stok dan kas saat tutup shift | PROPOSED (sudah ada sebagian) |
| correction | approval_status | Status persetujuan owner (disetujui/ditolak) | PROPOSED |
| session | csrf_token | Token CSRF proteksi (jika cookie) | PROPOSED |

Perubahan schema berstatus PROPOSED sampai implementasi disetujui. Tidak ada migration dijalankan pada tahap ini.

11.5 Backup and recovery

- Backup SQLite file dan file storage folder secara terpisah.
- Backup sebelum operasi write massal.
- Recovery dapat memulihkan ke titik backup terakhir.
- Target kehilangan data dan waktu pemulihan realistis (tidak janjikan nol kehilangan data tanpa mekanisme pendukung).

11.6 Concurrency

- Evaluasi SQLite journal mode (WAL) untuk akses konkuren dari browser.
- Busy timeout dan transaction locking untuk mencegah overselling.
- Tidak ada konfigurasi diaktifkan pada tahap ini.

================================================================================
12. AUTHENTICATION AND SECURITY ARCHITECTURE
================================================================================

12.1 Approved baseline

- Autentikasi: Bearer token (secrets.token_urlsafe(32), session 12 jam). Digest disimpan sebagai sha256 hex digest di tabel session.
- Penyimpanan browser: HttpOnly Cookie (APPROVED), tidak ada token di localStorage/sessionStorage/IndexedDB.
- Cookie atribut: HttpOnly, SameSite=Lax, Secure (pada HTTPS), Path=/.
- Arsitektur: Same-origin melalui reverse proxy, tidak perlu CORS.
- Server-side RBAC: role dicek di backend setiap endpoint owner-only.
- Password hashing: PBKDF2-HMAC-SHA256 600.000 iterasi, salt 16 byte (existing).

12.2 Session lifecycle

| Tahap | Deskripsi |
|-------|-----------|
| Login request | Pengguna kirim username + kata sandi via POST /api/login |
| Session creation | Backend buat session di tabel session, tidak mengembalikan token dalam JSON response, hanya set HttpOnly cookie via Set-Cookie header |
| Session cookie | Browser simpan cookie otomatis, dikirim pada setiap request |
| Session expiration | Session expired setelah 12 jam, backend menolak request |
| Session restoration | Setelah browser refresh, backend cek cookie, jika valid pertahankan sesi |
| Session revocation | Logout via POST /api/logout, hapus session di server |
| Logout | Hapus cookie, arahkan ke halaman login |

12.3 CSRF defense

- Proteksi CSRF jika menggunakan cookie (APPROVED, perlu implementasi).
- Token CSRF disimpan di cookie atau header, divalidasi pada request state-changing (POST/PUT/DELETE).

12.4 Rate limiting

- Rate limiting pada endpoint login (PROPOSED, perlu implementasi).
- Mencegah brute-force login.

12.5 Session failure modes

| Kondisi | Penanganan |
|---------|------------|
| Session expired | Arahkan ke halaman login, tampilkan pesan sesi kedaluwarsa |
| Session revoked | Arahkan ke halaman login, token tidak valid |
| User inactive | Akun nonaktif tidak dapat login (403) |
| Backend unavailable | Tampilkan error server, tidak langsung dianggap sesi invalid |
| Network failure | Masuk recovery flow, pending journal dipertahankan |

12.6 Security risks and mitigation

| Risiko | Mitigasi |
|--------|----------|
| XSS | Sanitasi output, CSP (PROPOSED) |
| CSRF | Proteksi CSRF pada cookie (APPROVED) |
| SQL injection | Parameterized query via sqlite3, validasi input |
| Session hijacking | HttpOnly, SameSite, Secure cookie |
| Broken access control | RBAC server-side setiap endpoint |
| Unauthorized photo access | Otorisasi dicek di backend pada endpoint foto |
| Path traversal | Validasi nama file, tidak expose path direktori |
| File upload attacks | Validasi MIME type, ukuran (max 5 MB), dimensi (2048x2048) |
| Brute-force login | Rate limiting pada endpoint login (PROPOSED) |
| Sensitive data exposure | Tidak simpan password/token di localStorage, tidak ada sensitive data dalam pending |

12.7 Backup dan restore security

- Backup dan restore memiliki batas otorisasi yang ketat.
- Tidak otomatis menjadi endpoint publik.
- Hanya owner yang dapat mengakses fungsi backup/recovery.

================================================================================
13. TRANSACTION INTEGRITY ARCHITECTURE
================================================================================

13.1 Lifecycle state transaksi

| State | Deskripsi |
|-------|-----------|
| DRAFT | Transaksi sedang disusun dalam keranjang, belum dikirim ke server |
| READY | Transaksi siap dikirim, payload telah divalidasi frontend |
| SUBMITTING | Transaksi sedang diproses oleh server, hasil belum diketahui |
| RESULT_UNKNOWN | Hasil transaksi belum dapat dipastikan (gangguan jaringan) |
| COMMITTED | Transaksi berhasil dicatat di server, stok terkurangi |
| DEFINITIVELY_REJECTED | Transaksi ditolak secara definitif oleh server, tidak akan diproses |

13.2 Transisi state yang valid

- DRAFT → READY: saat pengguna mengonfirmasi transaksi sebelum pembayaran
- READY → SUBMITTING: saat payload dikirim ke server
- SUBMITTING → COMMITTED: server mengembalikan respons sukses
- SUBMITTING → DEFINITIVELY_REJECTED: server mengembalikan respons penolakan definitif (4xx)
- SUBMITTING → RESULT_UNKNOWN: timeout atau gagal jaringan, hasil tidak diketahui
- RESULT_UNKNOWN → COMMITTED: pemeriksaan status ke server mengembalikan sukses
- RESULT_UNKNOWN → DEFINITIVELY_REJECTED: pemeriksaan status ke server mengembalikan penolakan

13.3 Persyaratan idempotency dan pending

1. Satu transaksi memiliki idempotency key yang stabil.
2. Payload asli disimpan sebelum submit.
3. Payload retry tidak dibangun ulang dari cart yang berubah (gunakan payload asli).
4. Key sama dan fingerprint identik: kembalikan hasil transaksi atau penolakan sebelumnya tanpa mutasi baru.
5. Key sama dengan fingerprint berbeda: conflict, tidak diproses.
6. Hasil belum pasti mempertahankan pending journal.
7. Status transaksi diperiksa ke backend sebelum retry apabila hasil belum diketahui.
8. Definitive rejection hanya menyelesaikan pending jika key dan fingerprint sesuai.
9. Generic error tidak boleh dianggap definitive rejection.
10. Pemulihan tetap tersedia ketika shift sudah ditutup.
11. Pemulihan tetap tersedia ketika katalog berubah.
12. Tidak ada auto-resubmit yang membuat transaksi baru.
13. Browser refresh atau tab ditutup tidak menghilangkan informasi pending.
14. Pending transaksi tidak boleh bocor atau dipulihkan oleh akun lain tanpa otorisasi.

13.4 State diagram

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> READY : Konfirmasi transaksi
    READY --> SUBMITTING : Kirim payload ke server
    SUBMITTING --> COMMITTED : Respons sukses (200)
    SUBMITTING --> DEFINITIVELY_REJECTED : Respons penolakan (4xx)
    SUBMITTING --> RESULT_UNKNOWN : Timeout / gagal jaringan
    RESULT_UNKNOWN --> COMMITTED : Cek status server = sukses
    RESULT_UNKNOWN --> DEFINITIVELY_REJECTED : Cek status server = penolakan
    COMMITTED --> [*]
    DEFINITIVELY_REJECTED --> [*]
```

13.5 Sequence diagram — pending recovery

```mermaid
sequenceDiagram
    participant User
    participant Frontend
    participant Backend
    
    User->>Frontend: Mulai transaksi
    Frontend->>Backend: POST /api/sale (idempotency key K1)
    Backend-->>Frontend: Timeout / error jaringan
    User->>Frontend: Coba ulang transaksi sama
    Frontend->>Backend: POST /api/sale (idempotency key K1, fingerprint sama)
    Backend-->>Frontend: Kembalikan hasil sebelumnya (COMMITTED/REJECTED)
    
    alt Hasil belum pasti
        Frontend-->>User: Tampilkan status "Belum dapat dipastikan"
        Frontend->>Backend: GET /api/state?key=K1
        Backend-->>Frontend: Status transaksi
        Frontend-->>User: Tampilkan hasil akhir
    end
```

13.6 Evaluasi IndexedDB

IndexedDB dievaluasi sebagai penyimpanan pending journal terstruktur di browser. Alternatif: state React + localStorage. Jika memilih alternatif, berikan alasan. Tidak ada implementasi pada tahap ini.

================================================================================
14. PAYMENT ARCHITECTURE
================================================================================

14.1 Pembayaran Tunai

- Input nominal terformat (Rp dengan pemisah ribuan).
- Validasi integer, received >= total.
- Pembayaran kurang ditolak.
- Kembalian dihitung otomatis: change = received - total.
- Net cash = cash_amt = total.

14.2 Pembayaran QRIS Murni

- Nominal otomatis sesuai total tagihan (received == total).
- Tidak ada input nominal manual.
- Tidak ada input tunai.
- Tidak ada quick cash.
- Tidak ada kembalian.
- Kasir memeriksa keberhasilan pembayaran merchant.
- Tidak ada klaim verifikasi otomatis.
- Bukti QRIS dapat diunggah (opsional).

14.3 Pembayaran Kombinasi

- Input tunai dan QRIS.
- QRIS > 0 dan QRIS < total.
- Tunai memenuhi sisa tagihan: cash + qr >= total.
- Kembalian berasal dari bagian tunai: change = cash - (total - qr).
- Net cash ditambah QRIS sama dengan total penjualan.

14.4 Global Currency Utility

Satu utility format dan parse rupiah:

| Nilai | Format tampilan |
|-------|-----------------|
| 0 | Rp0 |
| 1000 | Rp1.000 |
| 20000 | Rp20.000 |
| 150000 | Rp150.000 |
| -85000 | -Rp85.000 |

- Input dengan prefix Rp terpisah menggunakan angka berformat ribuan.
- Nilai internal tetap integer.
- Evaluasi batas integer aman JavaScript (Number.MAX_SAFE_INTEGER) terhadap batas nominal backend.
- Field kosong wajib tidak boleh dianggap nol.
- Parser uang dan parser kuantitas dipisahkan.
- Format dan parser konsisten pada seluruh halaman, struk, laporan, dan ekspor PDF.

14.5 Sequence diagram — pembayaran tunai

```mermaid
sequenceDiagram
    participant Kasir
    participant Frontend
    participant Backend
    
    Kasir->>Frontend: Input nominal terima (Rp)
    Frontend->>Frontend: Validasi received >= total
    alt received < total
        Frontend-->>Kasir: Error "Uang tunai kurang"
    else received >= total
        Frontend->>Backend: POST /api/sale (metode Tunai, cash_amt=total)
        Backend-->>Frontend: Respons sukses (COMMITTED)
        Frontend->>Frontend: Hitung kembalian = received - total
        Frontend-->>Kasir: Tampilkan struk + kembalian
    end
```

14.6 Sequence diagram — pembayaran QRIS

```mermaid
sequenceDiagram
    participant Kasir
    participant Frontend
    participant Merchant
    participant Backend
    
    Kasir->>Frontend: Konfirmasi total tagihan
    Frontend->>Frontend: Nominal otomatis = total (received == total)
    Kasir->>Merchant: Verifikasi pembayaran QRIS
    Merchant-->>Kasir: Konfirmasi penerimaan (manual)
    Kasir->>Frontend: Konfirmasi pembayaran berhasil
    Frontend->>Backend: POST /api/sale (metode QRIS, qr_amt=total)
    Backend-->>Frontend: Respons sukses
    Frontend-->>Kasir: Tampilkan struk (tidak ada kembalian)
```

14.7 Sequence diagram — pembayaran kombinasi

```mermaid
sequenceDiagram
    participant Kasir
    participant Frontend
    participant Backend
    
    Kasir->>Frontend: Input tunai dan QRIS
    Frontend->>Frontend: Validasi qr > 0, qr < total, cash > 0, cash + qr >= total
    alt validasi gagal
        Frontend-->>Kasir: Error pembayaran tidak valid
    else validasi berhasil
        Frontend->>Backend: POST /api/sale (cash_amt, qr_amt)
        Backend-->>Frontend: Respons sukses
        Frontend->>Frontend: Hitung kembalian = cash - (total - qr)
        Frontend-->>Kasir: Tampilkan struk + kembalian
    end
```

14.8 Kegagalan upload bukti

Kegagalan upload bukti pembayaran QRIS tidak boleh menyebabkan transaksi penjualan dicatat dua kali. Transaksi tetap dicatat sekali; bukti dapat diunggah ulang atau ditandai pending.

================================================================================
15. SHIFT AND INVENTORY ARCHITECTURE
================================================================================

15.1 Stok dan komponen

| Komponen | Deskripsi |
|----------|-----------|
| Stok awal sistem | Sys_open diambil dari stok akhir shift sebelumnya |
| Stok fisik pembuka | Phys_open input manual kasir, diverifikasi owner |
| Stok kiriman | Delivery menambah stok sistem |
| Penjualan eceran | Pengurangan stok per item |
| Penjualan paket | Pengurangan stok sesuai komposisi paket (8 unit gabungan per paket) |
| Komposisi paket | package_composition tabel (package_id → komponen + qty) |
| Pengurangan stok | stock_movement type 'keluar' per transaksi |
| Stok akhir sistem | Stok sistem setelah semua transaksi shift |
| Stok fisik akhir | Hasil audit fisik saat tutup shift |
| Selisih stok | Stok sistem vs stok fisik |
| Kas pembuka | float_cash saat buka shift |
| Pengeluaran | Pengeluaran kas selama shift |
| Setoran | Deposit kas yang disetor |
| Selisih kas | Expected vs deposit, cash_diff |

15.2 Aturan stok

- Stok tidak di-reset ketika shift berganti.
- Stok tidak boleh negatif (dicegah trigger database).
- Perubahan stok harus menghasilkan audit trail (stock_movement dengan actor, waktu, alasan).
- Penjualan, sale_item, pembayaran, dan stock_movement atomik dalam satu transaksi database.

15.3 Lifecycle shift

| State | Deskripsi |
|-------|-----------|
| NO_ACTIVE_SHIFT | Tidak ada shift aktif |
| OPEN | Shift aktif (Pagi atau Sore) |
| CLOSING_PREVIEW | Pratinjau tutup shift tanpa mengubah data |
| CLOSED | Shift ditutup |

15.4 Lifecycle audit selisih (BUG-10)

Audit selisih dicek secara terpisah dari lifecycle shift:
1. Kasir input stok fisik saat tutup shift.
2. Sistem hitung selisih stok (sistem vs fisik) dan selisih kas (expected vs deposit).
3. Tampilkan selisih sebelum konfirmasi, wajib input alasan.
4. Simpan sebagai temuan audit (stok sistem, stok fisik, selisih, alasan, aktor, waktu).
5. Owner meninjau: setujui atau tolak penyesuaian (tidak dapat diterapkan dua kali).
6. Jika disetujui: koreksi menghasilkan mutasi stok dengan audit trail.
7. Dashboard owner menampilkan selisih yang belum diselesaikan.

15.5 Penanganan stok setelah selisih dicatat

- Pertimbangkan perubahan stok yang terjadi setelah selisih dicatat tetapi sebelum owner menyetujui penyesuaian.
- Jangan menggunakan snapshot lama untuk menimpa stok terbaru.
- Kebijakan operasional yang belum disetujui mitra ditandai PENDING MITRA APPROVAL.
- Arsitektur mendukung pencatatan, pemeriksaan, dan koreksi tanpa mengunci kebijakan operasional yang belum disetujui.

15.6 Desain Stock Discrepancy (BUG-10)

15.6.1 Evaluasi struktur penyimpanan

Dievaluasi dua opsi:

A. Tabel khusus stock_discrepancy (direkomendasikan)
   Tabel terpisah yang menyimpan temuan audit selisih stok sebagai entitas mandiri. Kelebihan: lifecycle audit terpisah dari shift, status pemeriksaan jelas, idempotency key per temuan, tidak mengganggu tabel existing.

B. Penambahan kolom pada tabel existing (duty, stock_movement)
   Kurang direkomendasikan karena memadukan temuan audit dengan data operasional, sulit melacak status pemeriksaan terpisah, dan risiko menimpa data stok terbaru.

Pilihan: Tabel khusus stock_discrepancy (PROPOSED).

15.6.2 Skema stock_discrepancy (PROPOSED)

| Kolom | Tipe | Nullable | Keterangan |
|-------|------|----------|------------|
| id | INTEGER | Tidak | Primary key |
| duty_id | INTEGER | Tidak | FK ke duty (shift asal) |
| sys_stock_at_audit | INTEGER | Tidak | Stok sistem saat audit |
| phys_stock_at_audit | INTEGER | Tidak | Stok fisik saat audit |
| diff | INTEGER | Tidak | Selisih (phys - sys) |
| reason | TEXT | Tidak | Alasan selisih (input kasir) |
| reporter | TEXT | Tidak | FK ke cashier (pelapor) |
| reported_at | TEXT | Tidak | Waktu pelaporan |
| check_status | TEXT | Tidak | 'pending' / 'approved' / 'rejected' |
| checker | TEXT | Ya | FK ke cashier (pemeriksa owner) |
| checked_at | TEXT | Ya | Waktu pemeriksaan |
| decision_reason | TEXT | Ya | Alasan keputusan owner |
| correction_ref_id | TEXT | Ya | Referensi ke correction/mutasi stok |
| idempotency_key | TEXT | Tidak | Unique operation reference, tidak dapat diterapkan dua kali |

15.6.3 Aturan persetujuan dan mutasi stok

- Persetujuan owner dan mutasi stok harus konsisten secara atomik (satu transaksi database).
- Persetujuan yang sama (idempotency key sama) tidak boleh diterapkan dua kali.
- Jika check_status sudah 'approved' atau 'rejected', permintaan persetujuan baru dengan idempotency key sama mengembalikan hasil sebelumnya tanpa mutasi baru.
- Penyesuaian stok tidak boleh menimpa stok terbaru menggunakan snapshot lama. Sistem harus mengevaluasi selisih terhadap kondisi stok terbaru saat pemeriksaan owner dilakukan.

15.6.4 Contoh pengujian

- Stok sistem saat audit: 85
- Stok fisik saat audit: 80
- Selisih: -5
- Penjualan sah setelah audit: 3
- Stok sistem terbaru: 82
- Jika audit tetap valid, adjustment tetap -5; sistem tidak membandingkan stok sistem terbaru dengan stok fisik snapshot lama.
- Stok setelah approval: 82 - 5 = 77 (bukan 82 vs 80 = -2, bukan overwrite stok menjadi 80).
- Jika selisih sudah tidak valid atau stok berubah secara signifikan, pemeriksaan ulang diperlukan sebelum owner menyetujui.

15.6.5 Lifecycle audit selisih

| State | Deskripsi |
|-------|-----------|
| PENDING | Temuan dicatat, menunggu pemeriksaan owner |
| APPROVED | Owner menyetujui, mutasi stok dibuat |
| REJECTED | Owner menolak, tidak ada mutasi stok |

Transisi:
- PENDING → APPROVED: owner menyetujui, membuat correction + stock_movement dengan audit trail
- PENDING → REJECTED: owner menolak, tidak ada mutasi
- APPROVED → (terminal): tidak dapat diubah kembali
- REJECTED → (terminal): tidak dapat diubah kembali

15.6.6 API review/approve/reject (PROPOSED NEW ENDPOINT)

Endpoint: POST /api/stock-discrepancy/{id} (PROPOSED NEW ENDPOINT, action: detail|approve|reject)

Request:
```json
{
  "discrepancy_id": "integer",
  "action": "approve|reject",
  "decision_reason": "string",
  "idempotency_key": "string (uuid)"
}
```

Response:
```json
{
  "ok": true,
  "check_status": "approved|rejected",
  "correction_id": "integer|null",
  "stock_after": "integer|null"
}
```

Validasi:
- Hanya owner yang dapat approve/reject
- Idempotency key unik per review; duplikat mengembalikan hasil sebelumnya
- Tidak dapat approve/reject jika check_status sudah terminal (approved/rejected)
- Jika approve, membuat correction dan stock_movement secara atomik
- Tidak ada pembatasan penjualan selama audit belum selesai (kebijakan operasional PENDING MITRA APPROVAL)

================================================================================
16. FILE STORAGE ARCHITECTURE
================================================================================

16.1 Pemisahan penyimpanan

| Jenis | Lokasi | Keterangan |
|-------|--------|------------|
| Product photos | .local/product_photos/ | Foto katalog produk |
| QRIS payment evidence | .local/qris_photos/ | Bukti pembayaran QRIS |
| Backup files | .local/backup/ | Backup database dan file |
| Temporary uploads | .local/tmp/ | Upload sementara sebelum konfirmasi |

16.2 File management

| Aspek | Deskripsi |
|-------|-----------|
| File naming | File identifier unik (UUID), bukan nama asli |
| Database reference | Path disimpan di DB (catalog.photo_ref, sale.qr_photo_ref) |
| Upload validation | Validasi MIME type dan file signature (bukan hanya filename) |
| File size limit | Maksimum 5 MB |
| Dimension limit | Maksimum 2048x2048 pixel |
| Authorization | Akses berdasarkan autentikasi dan hak akses |
| Read access | Hanya pengguna berwenang yang dapat mengakses file |
| Replacement | File baru menimpa lama dengan file identifier baru |
| Deletion | Hapus file fisik dan referensi DB |
| Orphan file cleanup | Bersihkan file yang tidak memiliki referensi DB |
| Cache invalidation | Invalidate cache saat file diupdate/hapus |
| Backup integration | Backup database dan file storage harus konsisten |

16.3 Keamanan file

- Jangan mempercayai filename atau MIME type dari browser sebagai satu-satunya validasi.
- Jangan expose direktori bukti QRIS secara publik.
- Kegagalan upload bukti tidak boleh menyebabkan penjualan dicatat dua kali.
- Backup database dan file storage harus konsisten.

================================================================================
17. REPORTING ARCHITECTURE
================================================================================

17.1 Jenis laporan

| Laporan | Role | Deskripsi |
|---------|------|-----------|
| Dashboard kasir | Kasir | Stok sistem, shift aktif, riwayat singkat |
| Dashboard owner | Owner | Omset tunai/QRIS, total penjualan, stok, selisih belum diselesaikan |
| Penjualan harian | Owner | Ringkasan penjualan per hari |
| Penjualan bulanan | Owner | Ringkasan penjualan per bulan |
| Penjualan per shift | Owner | Ringkasan penjualan per shift |
| Pembayaran tunai | Owner | Total pembayaran tunai per periode |
| Pembayaran QRIS | Owner | Total pembayaran QRIS per periode |
| Pembayaran kombinasi | Owner | Total pembayaran kombinasi per periode |
| Refund dan koreksi | Owner | Transaksi batal dan koreksi stok |
| Stock movements | Owner | Riwayat mutasi stok |
| Selisih stok dan kas | Owner | Selisih saat tutup shift |
| QRIS reconciliation | Owner | Pencocokan POS vs merchant |

17.2 Sumber data

Perhitungan laporan harus bersumber dari data server. Tidak ada perhitungan laporan yang dibangun ulang di frontend sehingga preview dan hasil ekspor tidak berbeda.

17.3 Transaksi batal dan refund

Penanganan transaksi batal dan refund berdasarkan aturan existing yang telah diverifikasi (koreksi menghasilkan mutasi stok dengan audit trail).

17.4 Timezone

Timezone bisnis Asia/Jakarta (UTC+7). Batas periode laporan ditetapkan berdasarkan WIB. Evaluasi dampak timezone database existing.

17.5 Ekspor PDF (P1)

- Ekspor PDF merupakan P1 (Could Have), setelah P0 stabil.
- Rancang ekspor menggunakan data laporan yang sama dengan preview.
- Preview dan hasil ekspor harus konsisten (sama data sumber).
- Implementasi: jsPDF / window.print (tidak ada Android PdfDocument).

================================================================================
18. ERROR HANDLING AND LOGGING
================================================================================

18.1 Error taxonomy

| Error code | Kategori | Deskripsi | HTTP status | Retryable |
|------------|----------|-----------|-------------|-----------|
| VALIDATION_ERROR | Validation | Input tidak valid | 400 | Tidak |
| AUTH_ERROR | Authentication | Kredensial salah / tidak terautentikasi | 401 | Tidak |
| AUTHZ_ERROR | Authorization | Tidak memiliki hak akses | 403 | Tidak |
| BUSINESS_RULE_CONFLICT | Business rule | Melanggar aturan bisnis (stok, shift, dll.) | 409 | Tidak |
| INSUFFICIENT_STOCK | Business rule | Stok tidak mencukupi | 409 | Tidak |
| INVALID_SHIFT | Business rule | Shift tidak aktif / tidak ditemukan | 409 | Tidak |
| IDEMPOTENCY_CONFLICT | Business rule | Key sama, fingerprint berbeda | 409 | Tidak |
| DEFINITIVE_REJECTION | Business rule | Transaksi ditolak secara definitif | 409 | Tidak |
| NETWORK_ERROR | Network | Gangguan jaringan | - | Ya |
| UNKNOWN_TRANSACTION_RESULT | Business rule | Hasil transaksi tidak dapat dipastikan | - | Ya (cek status) |
| SERVER_ERROR | Server | Kesalahan server internal | 500 | Ya (terbatas) |

18.2 Structured error response

Setiap error response memiliki:
- Error code.
- User-facing message (bahasa Indonesia, dapat ditindaklanjuti).
- HTTP status.
- Retryability (apakah aman untuk dicoba ulang).
- Correlation ID (untuk pelacakan).
- Transaction key (jika relevan, untuk idempotensi).

18.3 Logging policy

- Jangan membocorkan stack trace, password, token, atau data sensitif kepada pengguna.
- Logging server-side untuk audit dan debugging.
- Loading harus berhenti pada success dan failure.
- Unknown transaction result harus masuk recovery flow, bukan generic retry.

================================================================================
19. REPOSITORY STRUCTURE
================================================================================

19.1 Proposed directory structure

```
cihuy-web/
  backend/
    service.py              # Backend Python existing (adaptasi)
    migration_v4.py         # Migrasi skema SQLite
    requirements.txt        # Dependensi Python (PIL/Pillow)
    .env                    # Environment configuration
    tests/                  # Tes backend Python
  frontend/
    src/
      components/           # Komponen UI bersama (shared)
      domains/              # Domain-based features (auth, dashboard, pos, dll.)
      lib/                  # Utility (currency, API client, validation)
      types/                # TypeScript type definitions
      App.tsx               # Application root
      main.tsx              # Entry point
    index.html
    vite.config.ts          # Konfigurasi Vite + proxy /api
    package.json            # Dependensi frontend
    tsconfig.json           # Konfigurasi TypeScript
  docs/
    PROJECT_SCOPE.md
    MIGRATION_AUDIT.md
    PRD.md
    SYSTEM_ARCHITECTURE.md
    DATABASE_DESIGN.md
    API_CONTRACT.md
    OPENAPI.yaml
    ARCHITECTURE_DECISIONS.md
    TEST_STRATEGY.md
    STITCH_DESIGN_BRIEF.md
  tests/
    e2e/                    # Tes end-to-end (Playwright/Cypress)
  .gitignore
  README.md
```

19.2 Lokasi database dan file storage

- Database: di luar version control (contoh: .local/plaju-central.sqlite atau path yang dikonfigurasi via .env).
- File storage: di luar version control (contoh: .local/product_photos/, .local/qris_photos/).
- Backup: di luar version control.

19.3 .gitignore requirements

- node_modules/
- dist/
- build/
- .env
- *.sqlite
- *.sqlite3
- .local/
- .DS_Store
- *.log

Tidak ada folder implementasi atau source placeholder yang dibuat pada tahap ini.

================================================================================
20. TESTING ARCHITECTURE
================================================================================

20.1 Test levels

| Level | Cakupan | Alat yang direkomendasikan |
|-------|---------|---------------------------|
| Unit Testing | Currency utility, payment calculation, state transition, validation, package composition | Vitest |
| Backend Integration Testing | Authentication, RBAC, resource ownership, CSRF, session lifecycle, transaction atomicity, idempotency, concurrent sales, stock movement, correction, file upload, backup and recovery | Python unittest (existing) |
| Frontend Integration Testing | Login restore, cart state, payment method switching, global format rupiah, route protection, API error handling, pending recovery | Vitest + React Testing Library |
| End-to-End Testing | Login kasir, buka shift, penjualan multibarang, pembayaran tunai/QRIS/kombinasi, struk, tutup shift, dashboard owner, manajemen katalog, koreksi transaksi, riwayat dan laporan | Playwright / Cypress |
| Visual Testing | Mobile, tablet, desktop; loading, empty, error, pending, success, shift aktif, shift tidak aktif | Playwright + screenshot comparison |

20.2 Regression prevention matrix

Digunakan regression prevention matrix dari PRD.md (Appendix A). Setiap temuan bug (BUG-01 sampai BUG-10, UI-01) memiliki prevention rule, acceptance criteria web, dan skenario regression test.

20.3 Traceability

Requirement → Design component → API → Test scenario. Setiap requirement P0 harus memiliki tes penerimaan yang dapat dijalankan.

20.4 Tidak ada klaim PASS

Tidak ada klaim automated test atau UAT PASS karena baru membuat test plan pada tahap ini. Tes belum dieksekusi.

================================================================================
21. DEPLOYMENT ARCHITECTURE
================================================================================

21.1 Target awal

Satu server untuk satu cabang (Plaju).

| Komponen | Deskripsi |
|----------|-----------|
| Frontend production build | Static file yang diserve oleh reverse proxy |
| HTTPS reverse proxy | Nginx, HTTPS termination, loopback ke backend |
| Python backend process | Berjalan pada 127.0.0.1:8765 (loopback) |
| SQLite persistent storage | File database pada server |
| File storage | Folder foto produk dan bukti QRIS |
| Environment variables | Konfigurasi via .env |
| Process restart | systemd / supervisord |
| Health checks | Endpoint health check pada backend |
| Log rotation | Rotasi log backend dan reverse proxy |
| Backup scheduling | Backup berkala database dan file storage |
| Restore procedure | Prosedur pemulihan dari backup |

21.2 Lokal vs cloud/VPS

| Aspek | Lokal | Cloud/VPS |
|-------|-------|-----------|
| Akses perangkat | Mudah (LAN lokal) | Perlu internet dan konfigurasi jaringan |
| Koneksi internet | Tidak diperlukan untuk operasi lokal | Diperlukan |
| Keamanan | Terjaga dalam jaringan lokal | Perlu HTTPS dan firewall yang lebih ketat |
| Biaya | Rendah (perangkat existing) | Berlangganan |
| Reliability | Bergantung perangkat lokal | Bergantung provider |
| Backup | Manual / skrip lokal | Otomatis (provider) |
| Maintenance | Dikelola sendiri | Dikelola bersama provider |

Deployment environment final dapat diputuskan pada tahap deployment.

21.3 RPO dan RTO

| Parameter | Nilai rekomendasi | Keterangan |
|-----------|-------------------|------------|
| RPO (Recovery Point Objective) | Maksimal 24 jam | Backup harian; kehilangan data maksimal satu hari transaksi |
| RTO (Recovery Time Objective) | Maksimal 4 jam | Waktu untuk memulihkan database dan file storage dari backup |
| Frekuensi backup database | Harian (malam hari) | SQLite file (.local/plaju-central.sqlite) |
| Frekuensi backup file storage | Harian (malam hari) | Foto produk (.local/product_photos/) dan bukti QRIS (.local/qris_photos/) |
| Retensi backup | 7 hari harian, 4 minggu mingguan | Simpan backup harian 7 hari, mingguan 4 minggu |
| Lokasi penyimpanan backup | Server lokal + lokasi sekunder | Backup di lokasi berbeda dari database operational |
| Konsistensi backup | SQLite + file storage secara terpisah | Backup database dan file storage dijalankan berurutan; verifikasi konsistensi setelah restore |
| Restore verification | Uji restore minimal 1x per bulan | Verifikasi bahwa backup dapat dipulihkan dengan benar |
| Risiko kehilangan data | Transaksi antara dua backup dapat hilang | Jika kegagalan terjadi antara jadwal backup, transaksi sejak backup terakhir dapat hilang |
| Mekanisme pendukung | Tidak ada janjikan nol kehilangan data | Zero data loss memerlukan real-time replication (diluar scope v1) |

Konsekuensi kehilangan data: Jika server gagal pada hari Rabu dan backup terakhir adalah Selasa malam, semua transaksi Rabu (penjualan, tutup shift, koreksi, rekonsiliasi) dapat hilang dan harus diinput ulang secara manual.

================================================================================
22. ARCHITECTURE RISKS
================================================================================

| Risiko | Dampak | Probabilitas | Mitigasi | Status |
|--------|--------|--------------|----------|--------|
| BUG-10: Selisih stok saat tutup shift | Tinggi | Tinggi | Catat selisih dengan audit trail, wajib alasan, owner menyetujui | PROPOSED |
| BUG-02: Session tidak persisten | Sedang | Sedang | Implementasi session restore dengan HttpOnly Cookie | PROPOSED |
| BUG-04: Pending transaction terkunci | Tinggi | Sedang | Idempotency key, pemeriksaan status sebelum retry | PROPOSED |
| BUG-07: Crash saat ganti metode pembayaran | Tinggi | Sedang | Validasi state pembayaran frontend dan backend | PROPOSED |
| Login tanpa rate limiting | Sedang | Tinggi | Terapkan rate limiting pada endpoint login | PROPOSED |
| ThreadingHTTPServer keterbatasan production | Sedang | Sedang | Evaluasi hardening/refactoring atau HTTP framework | PROPOSED |
| Backend bind 127.0.0.1 | Tinggi | Tinggi | Opsi bind atau reverse proxy loopback | PROPOSED |
| SQLite concurrency | Sedang | Sedang | Evaluasi WAL mode, busy timeout | PROPOSED |
| Role Admin belum dikonfirmasi | Sedang | Sedang | Keputusan Owner + Kasir untuk v1 | PENDING APPROVAL |

================================================================================
23. OPEN DECISIONS
================================================================================

| Keputusan | Status | Keterangan |
|-----------|--------|------------|
| Kebijakan operasional BUG-10 (batasan penjualan ketika stok fisik < stok sistem) | PENDING MITRA APPROVAL | Butuh konfirmasi mitra UMKM |
| Persetujuan bisnis dan akademik atas PRD v1.2.1 | PENDING | Butuh dosen pembimbing dan mitra UMKM |
| HTTP framework alternatif untuk production | Pending technical evaluation | Belum diputuskan |
| Rate limiting library | Pending technical evaluation | Belum diputuskan |
| IndexedDB vs localStorage untuk pending journal | Pending technical evaluation | Belum diputuskan |
| Database: SQLite cukup atau perlu PostgreSQL | Pertanyaan terbuka | Untuk produksi satu cabang |

================================================================================
24. TRACEABILITY
================================================================================

| Requirement | Design component | API endpoint | Test scenario |
|-------------|-----------------|--------------|---------------|
| FR-AUTH-001 | Domain auth | /api/login | Uji login RBAC |
| FR-SHIFT-001 | Domain shift | /api/open | Uji buka shift |
| FR-PAY-001 | Domain payment | /api/sale | Uji pembayaran tunai |
| FR-PAY-002 | Domain payment | /api/sale | Uji pembayaran QRIS |
| FR-PAY-003 | Domain payment | /api/sale | Uji pembayaran kombinasi |
| FR-PEND-001 | Domain pos/payment | /api/sale, /api/state | Uji idempotensi |
| FR-INV-002 | Domain inventory | /api/stock-movement | Uji integritas stok |
| FR-RECON-001 | Domain reconciliation | /api/qr-reconciliation | Uji rekonsiliasi QRIS |
| FR-REPORT-001 | Domain reports | /api/report | Uji laporan |
| NFR-SEC-001 | Auth, cookie | /api/login | Uji cookie HttpOnly |
| NFR-DI-001 | Backend transaction | Semua operasi | Uji atomicity |
| BR-STOCK-001 | Backend business rule | /api/sale | Uji pengurangan stok paket |
| BR-SHIFT-003/004 | Domain shift/inventory | /api/stock-discrepancy | Uji approval selisih stok |
| FR-PEND-001 | Domain pos/payment | /api/sale, /api/state | Uji idempotensi, recovery |

Semua requirement P0 memiliki architecture mapping.

================================================================================
25. ARCHITECTURE ACCEPTANCE CRITERIA
================================================================================

| ID | Kriteria | Metode Verifikasi |
|----|----------|-------------------|
| AAC01 | Backend existing dapat diakses melalui browser (same-origin) | Uji endpoint /api/login dari frontend |
| AAC02 | Autentikasi dengan HttpOnly Cookie bekerja | Uji login, refresh halaman, sesi tetap aktif |
| AAC03 | RBAC server-side dicek setiap endpoint owner-only | Uji kasir mengakses endpoint owner (harus 403) |
| AAC04 | Transaksi tidak dicatat dua kali (idempotensi) | Uji retry dengan idempotency key sama |
| AAC05 | Stok tidak negatif | Uji penjualan melebihi stok tersedia |
| AAC06 | Format rupiah konsisten pada seluruh halaman | Uji input, struk, laporan, dashboard |
| AAC07 | Aplikasi responsif pada HP, tablet, desktop | Uji tampilan pada berbagai viewport |
| AAC08 | Tidak ada loading tanpa akhir | Uji response sukses dan gagal |
| AAC09 | Backup dan recovery dapat dijalankan | Uji backup SQLite dan pemulihan |
| AAC10 | Semua requirement P0 memiliki architecture mapping | Review traceability matrix |

Catatan: Kriteria ini adalah target, bukan klaim bahwa arsitektur telah diimplementasikan atau diuji.

--- Akhir dokumen SYSTEM_ARCHITECTURE.md versi 1.0 Draft ---
