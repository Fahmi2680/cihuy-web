# ARCHITECTURE_DECISIONS.md — Versi 1.0 Draft

# STAGE 4 — ARCHITECTURE DECISION RECORDS (ADR)
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | ARCHITECTURE_DECISIONS — Dimsum Mentai Cihuy Web POS & Inventory |
| Versi | 1.1 Draft |
| Status | Draft untuk review |
| Tanggal | 11 Des 2026 |
| Repository target | C:\capstone\cihuy-web |
| File output | C:\capstone\cihuy-web\docs\ARCHITECTURE_DECISIONS.md |
| Referensi wajib | PROJECT_SCOPE.md (v1.0 Draft), MIGRATION_AUDIT.md (v1.1), PRD.md (v1.2), SYSTEM_ARCHITECTURE.md |
| Pemilik dokumen | Tim pengembang capstone |

Keterangan status ADR:
| Label | Arti |
|-------|------|
| PROPOSED | Keputusan diusulkan, belum disetujui |
| APPROVED BY PROJECT DEVELOPER | Disetujui eksplisit oleh pengembang proyek (baseline teknis) |
| PENDING MITRA APPROVAL | Menunggu konfirmasi mitra UMKM |
| PENDING ACADEMIC APPROVAL | Menunggu konfirmasi dosen pembimbing |
| SUPERSEDED | Digantikan oleh keputusan lain |
| DEPRECATED | Tidak lagi direkomendasikan |

================================================================================
2. ADR-001: STRATEGI MIGRASI — BACKEND-FIRST, FRONTEND-REBUILD
================================================================================

Status: APPROVED BY PROJECT DEVELOPER

## 2.1 Context

Project Android existing (cihuy-android) memiliki backend Python yang kokoh dan
teruji, tetapi frontend Android (Java Native UI) tidak dapat dipakai langsung
di web. Perlu strategi migrasi ke React Web tanpa membangun ulang komponen yang
masih dapat digunakan.

## 2.2 Decision

Strategi migrasi: Backend-first, Frontend-rebuild.
- Backend Python existing (service.py) dipertahankan (REUSE AS IS).
- Database SQLite existing dipertahankan (REUSE AS IS).
- Endpoint JSON (15) dan foto (5) dipertahankan (REUSE AS IS).
- Frontend UI Android dibangun ulang sepenuhnya sebagai React + TypeScript (REBUILD).
- Komponen non-UI (format rupiah, logika presentasi) diadaptasi (REUSE WITH ADAPTATION).

## 2.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| Rebuild backend + frontend (full rewrite) | Kontrol penuh atas arsitektur baru | Tinggi risiko, menulis ulang logika bisnis yang sudah teruji, hilang bukti keakuratan existing | Tidak efisien untuk skala satu cabang |
| Adaptasi backend + adaptasi frontend (UI native dipakai paksa) | Lebih cepat awal | UI Android tidak bisa berjalan di browser, teknologi tidak kompatibel | Tidak memungkinkan secara teknis |
| Backend-first, Frontend-rebuild (dipilih) | Pertahankan backend teruji, risiko regresi rendah, frontend dibangun untuk web | Frontend harus dibangun dari nol | Memenuhi kebutuhan migrasi Android → Web |

## 2.4 Rationale

Backend Python existing sudah lengkap, teruji (150+ tes HISTORICAL PASS), dan
semua logika bisnis inti ada di sana. Endpoint berbasis REST/JSON kompatibel
dengan React Web. Hanya perlu adaptor minimal: CORS, opsi bind address, dan
strategi autentikasi browser.

## 2.5 Consequences

- Positif: Risiko regresi rendah, backend sudah teruji, cepat dikembangkan.
- Negatif: Frontend harus dibangun sepenuhnya dari nol, lebih banyak pekerjaan frontend.

## 2.6 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2 / PRD.md v1.2).

================================================================================
3. ADR-002: FRONTEND STACK — REACT + TYPESCRIPT + VITE
================================================================================

Status: APPROVED BY PROJECT DEVELOPER

## 3.1 Context

Frontend web perlu dibangun untuk browser (HP, tablet, desktop). Teknologi
harus mendukung responsive design, type safety, dan pengujian yang mudah.

## 3.2 Decision

- Framework: React (TypeScript direkomendasikan)
- Build tool: Vite
- Bahasa: TypeScript

## 3.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| React + TypeScript + Vite (dipilih) | Ekosistem besar, type safety, build cepat, mudah diuji | Perlu pembelajaran jika tim belum menguasai | Disetujui dalam PROJECT_SCOPE.md §10 |
| Vue.js | Kurang boilerplate, mudah dipelajari | Ekosistem lebih kecil dari React | Tidak disetujui baseline |
| Angular | Framework lengkap, bawaan TypeScript | Kurva pembelajaran tinggi, overengineering untuk satu cabang | Tidak diperlukan |

## 3.4 Rationale

PROJECT_SCOPE.md §10 merekomendasikan React (TypeScript direkomendasikan).
Vite memberikan build tool cepat dan dev server dengan proxy /api untuk
development same-origin.

## 3.5 Consequences

- Positif: Type safety, ekosistem besar, mudah diuji, responsive design didukung.
- Negatif: Perlu pembelajaran TypeScript untuk tim, setup build tool baru.

## 3.6 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2).

================================================================================
4. ADR-003: DATABASE — SQLITE UNTUK SATU CABANG
================================================================================

Status: APPROVED BY PROJECT DEVELOPER

## 4.1 Context

Database existing SQLite (user_version=3) sudah lengkap dan teruji untuk satu
cabang (PLAJU). Apakah cukup untuk produksi atau perlu beralih ke
PostgreSQL/MySQL?

## 4.2 Decision

SQLite untuk satu cabang. Tidak langsung beralih ke PostgreSQL/MySQL.

## 4.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| SQLite (dipilih) | File tunggal, sudah teruji, tidak perlu server terpisah, cukup untuk satu cabang | Tidak cocok untuk multi-cabang atau concurrensi tinggi | Satu cabang hanya, sudah ada dan teruji |
| PostgreSQL | Cocok untuk multi-cabang, concurrensi tinggi | Perlu server terpisah, migrasi data, overengineering untuk satu cabang | Diluar scope v1 |
| MySQL | Populer, banyak dukungan | Perlu server terpisah, migrasi data | Diluar scope v1 |

## 4.4 Rationale

SQLite cukup untuk skala satu cabang. Tidak perlu migrasi data. Jika di masa
depan perlu multi-cabang, dapat dipertimbangkan pindah ke PostgreSQL/MySQL.

## 4.5 Consequences

- Positif: Tidak ada migrasi data, setup sederhana, sudah teruji.
- Negatif: Tidak cocok untuk multi-cabang (diluar scope v1).

## 4.6 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2).

================================================================================
5. ADR-004: AUTHENTIKASI BROWSER — HTTPONLY COOKIE
================================================================================

Status: APPROVED BY PROJECT DEVELOPER

## 5.1 Context

Frontend web perlu menyimpan token autentikasi. Opsi: localStorage atau
HttpOnly Cookie. LocalStorage rentan XSS, HttpOnly Cookie lebih aman.
Backend existing menggunakan bearer token (secrets.token_urlsafe(32)) yang
disimpan sebagai sha256 digest di tabel session. Untuk web target, token
tidak boleh dikembalikan dalam body JSON response login; session token hanya
dikirim melalui Set-Cookie header (HttpOnly, SameSite=Lax, Secure, Path=/).

## 5.2 Decision

Autentikasi browser: HttpOnly Cookie, SameSite=Lax, Secure (pada HTTPS).
Login response JSON hanya berisi {ok: true}, tidak ada session token.
Session token dikirim melalui Set-Cookie dan dikelola oleh browser secara
otomatis. Tidak menyimpan token di localStorage/sessionStorage/IndexedDB.
Logout mencabut session di server dan menghapus cookie via Set-Cookie dengan
Expires di masa lalu.

## 5.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| HttpOnly Cookie (dipilih) | Lebih aman dari XSS, token tidak accessible via JavaScript | Perlu proteksi CSRF, sedikit lebih kompleks | Disetujui dalam STAGE 3.2 A2 |
| localStorage | Mudah diimplementasi, tidak perlu CSRF | Rentan XSS, token accessible via JavaScript | Tidak aman untuk token autentikasi |

## 5.4 Rationale

HttpOnly Cookie memberikan proteksi XSS yang lebih baik. Token tidak
disimpan di localStorage/sessionStorage/IndexedDB.

## 5.5 Consequences

- Positif: Keamanan lebih baik dari XSS.
- Negatif: Perlu implementasi CSRF protection, cookie management lebih kompleks.

## 5.6 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2).

================================================================================
6. ADR-005: ARSITEKTUR API — SAME-ORIGIN + REVERSE PROXY
================================================================================

Status: APPROVED BY PROJECT DEVELOPER

## 6.1 Context

Frontend React dan backend Python perlu berkomunikasi. Opsi: same-origin
(melalui reverse proxy) atau CORS (origin berbeda).

## 6.2 Decision

Arsitektur API: Same-origin melalui reverse proxy. CORS tidak diperlukan.

## 6.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| Same-origin + Reverse Proxy (dipilih) | Tidak perlu CORS, lebih sederhana, lebih aman | Perlu konfigurasi reverse proxy | Disetujui dalam STAGE 3.2 A2 |
| CORS (origin berbeda) | Lebih fleksibel untuk deployment terpisah | Perlu implementasi CORS, risiko keamanan lebih tinggi | Tidak diperlukan untuk satu server |

## 6.4 Rationale

Same-origin melalui reverse proxy menghindari kompleksitas CORS dan lebih aman.
Backend bind pada 127.0.0.1 (loopback), hanya dapat diakses lewat reverse proxy.

## 6.5 Consequences

- Positif: Tidak perlu CORS, arsitektur lebih sederhana.
- Negatif: Perlu konfigurasi reverse proxy (Nginx/Caddy).

## 6.6 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2).

================================================================================
7. ADR-006: PENYIMPANAN FOTO — FILE SYSTEM SERVER
================================================================================

Status: APPROVED BY PROJECT DEVELOPER

## 7.1 Context

Foto produk dan bukti QRIS perlu disimpan. Opsi: file system server atau cloud
storage.

## 7.2 Decision

Penyimpanan foto: File system server. Cloud storage belum diperlukan scope awal.

## 7.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| File system server (dipilih) | Sederhana, sudah ada di existing, tidak perlu layanan eksternal | Terbatas pada satu server, backup harus terpisah | Disetujui dalam STAGE 3.2 A2 |
| Cloud storage (S3, dll.) | Skalabel, tersedia dari mana saja | Biaya tambahan, integrasi lebih kompleks, diluar scope v1 | Tidak diperlukan scope awal |

## 7.4 Rationale

File system server sudah digunakan oleh existing. Tidak perlu layanan eksternal
untuk satu cabang.

## 7.5 Consequences

- Positif: Sederhana, tidak ada biaya layanan eksternal.
- Negatif: Terbatas pada satu server, backup file harus terpisah dari database.

## 7.6 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2).

================================================================================
8. ADR-007: ROLE — OWNER DAN KASIR (TIDAK ADA ADMIN)
================================================================================

Status: APPROVED BY PROJECT DEVELOPER

## 8.1 Context

PROJECT_SCOPE.md bagian 4 menyebutkan role Admin, tetapi existing hanya memiliki
Owner dan Kasir. Apakah v1 perlu role Admin?

## 8.2 Decision

Role: Owner dan Kasir. Tidak ada role Admin terpisah pada v1. Fungsi
administrasi ditangani Owner.

## 8.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| Owner + Kasir (dipilih) | Sederhana, sesuai existing, tidak perlu role baru | Admin sebagai role terpisah tidak tersedia | Disetujui dalam STAGE 3.2 A2 |
| Owner + Admin + Kasir | Lebih detail role, sesuai PROJECT_SCOPE.md | Perlu implementasi role baru, belum ada di existing | Belum disetujui mitra, diluar scope v1 |

## 8.4 Rationale

Existing hanya memiliki Owner dan Kasir. Kasir Pagi dan Kasir Sore menggunakan
role Kasir dengan akun masing-masing. Admin sebagai role aplikasi diusulkan
dalam PROJECT_SCOPE.md tetapi bukan jabatan tambahan yang dinyatakan oleh mitra.

## 8.5 Consequences

- Positif: Sederhana, sesuai existing, tidak perlu implementasi role baru.
- Negatif: Admin sebagai role terpisah tidak tersedia di v1 (PENDING MITRA APPROVAL).

## 8.6 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2). Kebijakan
operasional terkait role masih PENDING MITRA APPROVAL.

================================================================================
9. ADR-008: PENDING TRANSACTION PERSISTENCE
================================================================================

Status: APPROVED BY PROJECT DEVELOPER

## 9.1 Context

Pending transaction perlu disimpan di browser untuk survive browser refresh,
multi-tab, dan gangguan jaringan. Opsi: IndexedDB, state React, atau
localStorage. Backend (SQLite, tabel replay + rejected_uuid) adalah sumber
kewenangan untuk status transaksi definitif.

## 9.2 Decision

Larangan teknis (APPROVED):
- IndexedDB: persistent pending journal (payload asli, idempotency key, fingerprint)
- React State: cart dan state UI sementara saja (hilang saat refresh)
- HttpOnly Cookie: authentication session (bukan pending data)
- SQLite (replay + rejected_uuid): authoritative transaction status

Tidak ada credential, password, token sesi, atau data sensitif yang disimpan
dalam pending journal (IndexedDB atau state React).

## 9.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| IndexedDB (dipilih untuk pending journal) | Terstruktur, ukuran besar, survive browser refresh, multi-tab accessible | Lebih kompleks, perlu evaluasi implementasi | Pending technical evaluation untuk implementasi detail |
| State React (cart/UI state) | Sederhana, mudah diimplementasi | Hilang saat refresh, tidak cocok untuk pending journal | Digunakan untuk cart/UI state, bukan pending journal |
| localStorage (hindari) | Mudah, survive refresh | Rentan XSS, tidak cocok untuk data sensitif | Tidak dipakai untuk pending transaction |

## 9.4 Rationale

Pending transaction perlu survive browser refresh dan multi-tab. IndexedDB
dipilih sebagai pending journal terstruktur. State React digunakan untuk
cart dan UI state sementara. HttpOnly Cookie untuk autentikasi. SQLite
(replay + rejected_uuid) adalah sumber kebenaran untuk status transaksi.

## 9.5 Consequences

- Positif: Pending transaction survive browser refresh, tidak ada transaksi ganda, multi-tab support
- Negatif: Perlu implementasi IndexedDB, manajemen storage quota/eviction, sinkronisasi dengan backend

## 9.6 Pending Journal Rules (backend source of truth)

| Kondisi | Aksi |
|---------|------|
| Same key + same fingerprint | Replay: kembalikan hasil sebelumnya dari replay, tanpa mutasi baru |
| Same key + different fingerprint | Conflict (409), tidak diproses |
| Generic error (400/503) | Bukan definitive rejection, masuk recovery flow |
| Definitive rejection (rejected_uuid atau replay.rejected=1) | Hanya jika tervalidasi, selesaikan pending journal |
| Unknown transaction result | Tidak membuat UUID baru, cek status ke backend via /api/state?key= |
| Browser refresh dengan pending | Pending journal dipertahankan di IndexedDB, status dicek ke backend |
| Multi-tab | Setiap tab memiliki akses ke IndexedDB yang sama, koordinasi melalui idempotency key |
| Storage failure | Jangan kirim transaksi, pertahankan cart, tampilkan error penyimpanan, berikan pemulihan aman |
| Browser storage eviction | Recovery dari backend via /api/state dengan idempotency key |
| Logout dengan pending | Pending journal dipertahankan (diasosiasikan dengan pengguna), tidak dihapus otomatis |
| Login akun lain | Pending journal lama tidak dapat diakses oleh akun baru (account scoping) |
| Cleanup setelah hasil definitif | Hapus entri pending journal dari IndexedDB setelah status APPROVED/REJECTED |
| Recovery dari server | Jika data lokal hilang, ambil status transaksi dari backend via /api/state |

## 9.7 Audit keterbatasan rejected_uuid existing

- rejected_uuid adalah tombstone terpisah dari replay karena replay punya FK ke sale(id), tidak boleh insert sebelum ada sale.
- rejected_key saja tidak cukup sebagai bukti definitive rejection: tidak membuktikan idempotency key, fingerprint payload asli, atau pemilik transaksi.
- Definitive rejection hanya tervalidasi jika terdapat metadata lengkap: idempotency key, server-computed fingerprint, authorized transaction owner, definitive rejection status, error code, dan timestamp.
- Server wajib memverifikasi key, fingerprint, dan ownership sebelum mengizinkan pending cleanup.
- Generic HTTP 400/409 dan fingerprint conflict tidak boleh otomatis menghapus pending journal.
- ErrorResponse yang menyuruh client mencabut pending berdasarkan rejected_key saja DILARANG.
- Server-side recovery tetap memungkinkan ketika browser kehilangan idempotency key, melalui mekanisme pencarian transaksi yang terotorisasi (misal: /api/state dengan otorisasi yang benar).
- Semua schema perubahan terkait definitive rejection tetap PROPOSED.

## 9.8 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2).

================================================================================
10. ADR-009: BACKEND ADAPTATION STRATEGY
================================================================================

Status: APPROVED BY PROJECT DEVELOPER

## 10.1 Context

Backend Python existing (service.py) perlu disesuaikan untuk web. Apakah perlu
adapter HTTP API baru atau adaptasi minimal?

## 10.2 Decision

Adaptasi minimal Python existing (CORS, opsi bind address, opsi autentikasi
browser). Tidak perlu adapter HTTP API baru.

## 10.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| Adaptasi minimal (dipilih) | Cepat, mempertahankan logika bisnis teruji, risiko regresi rendah | Backend tetap sebagai monolit tunggal | Disetujui dalam STAGE 3.2 A2 / MIGRATION_AUDIT.md §15.4 |
| Wrapper API ringan | Arsitektur lebih terpisah | Menambah lapisan, overengineering untuk satu cabang | Tidak efisien untuk satu cabang |
| Rewrite backend (Flask/FastAPI) | Kontrol penuh, arsitektur modern | Menulis ulang logika bisnis, hilang bukti keakuratan | Tidak perlu untuk satu cabang |

## 10.4 Rationale

Membangun ulang backend berarti menulis ulang semua logika bisnis dan tes
yang sudah teruji. Adaptasi memakan waktu jauh lebih sedikit dan mempertahankan
bukti keakuratan existing.

## 10.5 Consequences

- Positif: Risiko regresi rendah, cepat dikembangkan, bukti keakuratan existing
  terpertahankan.
- Negatif: Backend tetap sebagai monolit tunggal, ThreadingHTTPServer perlu
  evaluasi untuk production.

## 10.6 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2 / MIGRATION_AUDIT.md §15.4).

================================================================================
11. ADR-010: BUG-10 HANDLING — STOCK DISCREPANCY
================================================================================

Status: APPROVED BY PROJECT DEVELOPER (baseline teknis), PENDING MITRA APPROVAL (kebijakan operasional)

## 11.1 Context

Selisih stok fisik dan stok sistem saat tutup shift merupakan risiko integritas
data. Apakah selisih dicatat dengan audit trail atau shift diblokir?

## 11.2 Decision

Baseline teknis (APPROVED):
- Kasir dapat menutup shift dengan selisih stok disertai alasan wajib.
- Stok sistem tidak otomatis mengikuti stok fisik.
- Temuan selisih memiliki audit trail.
- Owner meninjau dan menyetujui atau menolak penyesuaian.
- Penyesuaian yang disetujui menghasilkan mutasi stok.
- Penyesuaian tidak dapat diterapkan dua kali.
- Selisih yang belum diselesaikan terlihat pada dashboard owner.

Kebijakan operasional (PENDING MITRA APPROVAL):
- Definisikan penanganan ketika stok sistem berbeda dengan stok fisik dan
  koreksi belum selesai.
- Evaluasi risiko penjualan melebihi stok fisik yang tersedia.
- Jangan menetapkan kebijakan pembatasan penjualan secara sepihak apabila
  membutuhkan persetujuan mitra.

## 11.3 Alternatives

| Alternatif | Kelebihan | Kekurangan | Alasan tidak dipilih |
|------------|-----------|------------|----------------------|
| Catat selisih dengan audit trail (dipilih baseline) | Kelangsungan operasional terjaga, integritas data melalui audit trail | Perlu konfirmasi mitra untuk kebijakan operasional | Disetujui dalam STAGE 3.2 A2/A3 |
| Blokir shift jika selisih belum diselesaikan | Integritas data terjaga sepenuhnya | Operasi terhenti jika selisih tidak diselesaikan, risiko operasional | Tidak dipilih untuk mempertahankan kelangsungan operasional |

## 11.4 Rationale

Mempertahankan kelangsungan operasional sambil menjaga integritas data melalui
audit trail. Kebijakan operasional masih PENDING MITRA APPROVAL.

## 11.5 Consequences

- Positif: Kelangsungan operasional, audit trail untuk selisih stok.
- Negatif: Kebijakan operasional masih menunggu konfirmasi mitra.

## 11.6 Approval source

Pengembang proyek (APPROVED BY PROJECT DEVELOPER, STAGE 3.2 A2/A3). Kebijakan
operasional PENDING MITRA APPROVAL.

================================================================================
3. SUMMARY TABLE
================================================================================

| ADR | Judul | Status | Approval source |
|-----|-------|--------|-----------------|
| ADR-001 | Strategi migrasi: Backend-first, Frontend-rebuild | APPROVED BY PROJECT DEVELOPER | Pengembang proyek |
| ADR-002 | Frontend stack: React + TypeScript + Vite | APPROVED BY PROJECT DEVELOPER | Pengembang proyek |
| ADR-003 | Database: SQLite untuk satu cabang | APPROVED BY PROJECT DEVELOPER | Pengembang proyek |
| ADR-004 | Autentikasi browser: HttpOnly Cookie | APPROVED BY PROJECT DEVELOPER | Pengembang proyek |
| ADR-005 | Arsitektur API: Same-origin + Reverse Proxy | APPROVED BY PROJECT DEVELOPER | Pengembang proyek |
| ADR-006 | Penyimpanan foto: File system server | APPROVED BY PROJECT DEVELOPER | Pengembang proyek |
| ADR-007 | Role: Owner dan Kasir (tidak ada Admin) | APPROVED BY PROJECT DEVELOPER | Pengembang proyek |
| ADR-008 | Pending transaction persistence | APPROVED BY PROJECT DEVELOPER | Pengembang proyek |
| ADR-009 | Backend adaptation strategy | APPROVED BY PROJECT DEVELOPER | Pengembang proyek |
| ADR-010 | BUG-10 handling: Stock discrepancy | APPROVED BY PROJECT DEVELOPER (baseline), PENDING MITRA APPROVAL (kebijakan operasional) | Pengembang proyek |

================================================================================
4. PENDING DECISIONS
================================================================================

| Keputusan | Status | Keterangan |
|-----------|--------|------------|
| Kebijakan operasional BUG-10 (batasan penjualan ketika stok fisik < stok sistem) | PENDING MITRA APPROVAL | Butuh konfirmasi mitra UMKM |
| Persetujuan bisnis dan akademik atas PRD v1.2 | PENDING ACADEMIC APPROVAL | Butuh dosen pembimbing dan mitra UMKM |
| HTTP framework alternatif untuk production | Pending technical evaluation | Belum diputuskan |
| Rate limiting library | Pending technical evaluation | Belum diputuskan |
| IndexedDB vs localStorage untuk pending journal | Pending technical evaluation | Belum diputuskan |
| Database: SQLite cukup atau perlu PostgreSQL | Pertanyaan terbuka | Untuk produksi satu cabang |

--- Akhir dokumen ARCHITECTURE_DECISIONS.md versi 1.0 Draft ---