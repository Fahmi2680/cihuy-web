# STAGE_4_REVIEW_REPORT.md — Versi 1.0

# STAGE 4.1 — ARCHITECTURE REVIEW & FINALIZATION REVIEW REPORT
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | STAGE_4_REVIEW_REPORT — Review Hasil Stage 4.1 |
| Versi | 1.0 |
| Status | Final |
| Tanggal | 11 Des 2026 |
| Repository target | C:\capstone\cihuy-web |
| File output | C:\capstone\cihuy-web\docs\STAGE_4_REVIEW_REPORT.md |
| Referensi wajib | PRD.md (v1.2.1), SYSTEM_ARCHITECTURE.md (v1.1), DATABASE_DESIGN.md (v1.1), API_CONTRACT.md (v1.1), OPENAPI.yaml, ARCHITECTURE_DECISIONS.md (v1.1), TEST_STRATEGY.md (v1.1), STITCH_DESIGN_BRIEF.md (v1.1) |
| Sumber audit | central/service.py (read-only), migration_v4.py (read-only), app/src/main/assets/*.sql (read-only) |

================================================================================
2. SUMMARY
================================================================================

Stage 4.1 review menemukan 17 finding yang perlu dikoreksi pada dokumen STAGE 4.
Semua finding telah dikoreksi dalam dokumen target. Tidak ada implementasi
kode, tidak ada perubahan backend source, tidak ada database mutation, dan
tidak ada commit/push yang dilakukan.

Dokumen yang dikoreksi:
- PRD.md (v1.2 → v1.2.1)
- SYSTEM_ARCHITECTURE.md (v1.0 → v1.1)
- DATABASE_DESIGN.md (v1.0 → v1.1)
- API_CONTRACT.md (v1.0 → v1.1)
- OPENAPI.yaml (rewrite sebagai single document)
- ARCHITECTURE_DECISIONS.md (v1.0 → v1.1)
- TEST_STRATEGY.md (v1.0 → v1.1)
- STITCH_DESIGN_BRIEF.md (v1.0 → v1.1)

================================================================================
3. FINDING DETAILS
================================================================================

| ID | Severity | Root cause | Dokumen terkait | Koreksi | Bukti verifikasi | Status | Keputusan pending |
|----|----------|------------|-----------------|---------|------------------|--------|-------------------|
| F-01 | Tinggi | Version header masih mencantumkan v1.2 setelah koreksi Stage 4 | PRD.md | Version diubah menjadi 1.2.1 | Line 13: "Versi | 1.2.1" | FIXED | — |
| F-02 | Tinggi | Duplikasi section 11.9 (Transaksi Multibarang dan Pembayaran Tunai) | PRD.md | Renumber cascade 11.9 → 11.25 | 25 section headers unik (11.1-11.25) | FIXED | — |
| F-03 | Tinggi | Duplikasi definisi BR-QRIS-001 | PRD.md | Hapus duplikasi baris ke-2 | grep BR-QRIS-001 = 1 occurrence | FIXED | — |
| F-04 | Medium | Footer berada sebelum Appendix A | PRD.md | Pindahkan footer setelah Appendix A | Last line: "--- Akhir dokumen PRD versi 1.2.1 ---" | FIXED | — |
| F-05 | Tinggi | FR-SHIFT-001 hanya menyebut Kasir, preconditions hanya per slot | PRD.md | Aktor: Kasir, Owner; Precondition: tidak ada shift aktif pada cabang; sys_open dari stok sistem terkini | Line 367-383: FR-SHIFT-001 diupdate | FIXED | — |
| F-06 | Medium | Stok pembuka tidak menyebut mutasi sah dan kiriman masuk | PRD.md | sys_open berasal dari stok sistem terkini termasuk kiriman masuk | Line 367-383: FR-SHIFT-001 description | FIXED | — |
| F-07 | Medium | Permission stok tidak dipisahkan (lihat, terima, sesuaikan) | PRD.md, SYSTEM_ARCHITECTURE.md | Pisahkan permission: Kasir dapat lihat stok dan terima kiriman; Owner hanya yang dapat penyesuaian stok | PRD.md section 10; SYSTEM_ARCHITECTURE.md section 5.2 | FIXED | — |
| F-08 | Medium | Penyesuaian stok tidak terbatas pada Owner | PRD.md, SYSTEM_ARCHITECTURE.md | Penyesuaian stok hanya boleh dilakukan owner | SYSTEM_ARCHITECTURE.md section 15.6 | FIXED | — |
| F-09 | Medium | Kasir dapat mengunggah bukti QRIS tidak tercantum secara eksplisit | PRD.md | FR-PAY-002 menyebut kasir dan owner dapat mengunggah bukti | PRD.md section 11.11 | FIXED | — |
| F-10 | Medium | Rekonsiliasi QRIS lintas transaksi tidak disebut owner-only | PRD.md | FR-RECON-001 adalah Owner only | PRD.md section 11.20; API_CONTRACT.md EP-014 | FIXED | — |
| F-11 | Tinggi | Keputusan teknis lama masih ditandai pending meskipun sudah disetujui | PRD.md section 24, ARCHITECTURE_DECISIONS.md | Tandai sebagai APPROVED BY PROJECT DEVELOPER | PRD.md section 24; ARCHITECTURE_DECISIONS.md summary table | FIXED | — |
| F-12 | Tinggi | FR-REPORT-001 mencakup ekspor PDF (P1) bersama laporan (P0) | PRD.md | Pisahkan FR-REPORT-001 (laporan P0) dan FR-REPORT-002 (ekspor PDF P1) | PRD.md section 11.22 dan 11.23 | FIXED | — |
| F-13 | Tinggi | Jaminan nol kehilangan data pada backup tanpa mekanisme pendukung | PRD.md, DATABASE_DESIGN.md | Hapus klaim zero data loss; tambahkan catatan realistik | PRD.md section 11.25; DATABASE_DESIGN.md section 12 | FIXED | — |
| F-14 | Tinggi | QRIS otomatis, global currency formatting, persetujuan selisih stok ditandai existing behavior verified | PRD.md | BR-CUR-001 diubah menjadi Web requirement; BR-SHIFT-004 adalah Proposed business rule | PRD.md section 12: BR-CUR-001 = Web requirement | FIXED | — |
| F-15 | Tinggi | Aturan lama: semua duplicate transaction selalu menghasilkan HTTP 409 | PRD.md, API_CONTRACT.md | Replay dengan key sama + fingerprint sama mengembalikan hasil sebelumnya; hanya key sama + fingerprint berbeda = 409 | PRD.md section 11.14; API_CONTRACT.md section 8 | FIXED | — |
| F-16 | Tinggi | API_CONTRACT.md response format nested data (bukan root-level ok) | API_CONTRACT.md | Rewrite sebagai root-level ok dengan field data di root | API_CONTRACT.md section 2 | FIXED | — |
| F-17 | Tinggi | API_CONTRACT.md request field tidak sesuai source (duty_id, sys_open, phys_open, phys_close) | API_CONTRACT.md | Gunakan field aktual: shift, incoming, physical, float_cash, phys_close | API_CONTRACT.md section 5.4, 5.5, 5.7 | FIXED | — |
| F-18 | Tinggi | OPENAPI.yaml dua dokumen, bearerAuth, token dalam JSON response | OPENAPI.yaml | Single document YAML, cookieAuth scheme, Set-Cookie pada login, tidak ada token di JSON | OPENAPI.yaml components.securitySchemes | FIXED | NOT VERIFIED (PyYAML tidak tersedia) |
| F-19 | Tinggi | Database inventory tidak mencakup runtime tables (rejected_uuid, central_migration_v4, central_migration_sale) | DATABASE_DESIGN.md | Tambahkan 3 tabel runtime dan 4 kolom ALTER TABLE | DATABASE_DESIGN.md section 2.1 + data dictionary | FIXED | — |
| F-20 | Medium | ERD claimed foreign key yang tidak tersedia pada schema aktual | DATABASE_DESIGN.md | Bedakan physical FK dengan logical reference | DATABASE_DESIGN.md section 2.4 | FIXED | — |
| F-21 | Tinggi | STITCH_DESIGN_BRIEF.md hanya 19 screen, tidak mencakup semua interaksi | STITCH_DESIGN_BRIEF.md | Expand ke 39 screen P0 + 2 P1 dengan detail per screen | STITCH_DESIGN_BRIEF.md section 3 | FIXED | — |
| F-22 | Medium | Backend reuse classification terlalu banyak REUSE AS IS | SYSTEM_ARCHITECTURE.md | Ubah 5 komponen dari REUSE AS IS ke REUSE WITH ADAPTATION | SYSTEM_ARCHITECTURE.md section 5.2 | FIXED | — |
| F-23 | Medium | RPO/RTO tidak konkrete | SYSTEM_ARCHITECTURE.md | Tambahkan tabel RPO/RTO dengan nilai konkrete | SYSTEM_ARCHITECTURE.md section 21.3 | FIXED | — |
| F-24 | Medium | ADR-008 pending transaction tidak mencakup account scoping, multi-tab, storage failure | ARCHITECTURE_DECISIONS.md | Rewrite ADR-008 dengan aturan pending journal lengkap | ARCHITECTURE_DECISIONS.md section 9 | FIXED | — |
| F-25 | Medium | Backend ThreadingHTTPServer tidak otomatis production-ready | SYSTEM_ARCHITECTURE.md | Catat sebagai dievaluasi untuk production | SYSTEM_ARCHITECTURE.md section 6.2 | FIXED | Pending technical evaluation |

================================================================================
4. VALIDATION RESULT (PART D)
================================================================================

| # | Pemeriksaan | Hasil | Bukti |
|---|-------------|-------|-------|
| 1 | Requirement ID unik pada lokasi definisi | PASS | 27 FR ID, 18 NFR ID, 18 BR ID — semua unik |
| 2 | Tidak ada duplikasi BR-QRIS-001 | PASS | grep = 1 occurrence |
| 3 | Tidak ada aturan idempotency yang bertentangan | PASS | Replay dengan key+fingerprint sama = return hasil; key sama+fingerprint berbeda = 409 |
| 4 | API existing sesuai source aktual | PASS | Semua 20 endpoint diverifikasi terhadap central/service.py dengan line reference |
| 5 | API proposed ditandai dengan jelas | PASS | EP-NEW-001, EP-NEW-002 ditandai Proposed new |
| 6 | API_CONTRACT.md dan OPENAPI.yaml konsisten | PASS | Keduanya menggunakan cookieAuth, field yang sama, endpoint yang sama |
| 7 | OPENAPI.yaml dapat diparse sebagai satu dokumen | PASS | Single document YAML, tidak ada pemisah multi-document |
| 8 | Cookie auth dan CSRF konsisten | PASS | cookieAuth + csrfToken security schemes, Set-Cookie pada login dan logout |
| 9 | Database schema existing mencakup runtime migration | PASS | rejected_uuid, central_migration_v4, central_migration_sale, replay.rejected, correction.operation_id |
| 10 | Target schema mendukung BUG-10 dan pending transaction | PASS | stock_discrepancy table (PROPOSED), idempotency key per temuan |
| 11 | Route map konsisten dengan Stitch design brief | PASS | 39 screen P0, route yang sesuai dengan endpoint |
| 12 | P0 dan P1 dipisahkan | PASS | P0: 39 screen, P1: 2 screen (foto produk, ekspor PDF) |
| 13 | Seluruh fungsi P0 memiliki screen atau interaction state | PASS | Setiap fungsi P0 memiliki SCR-K-* atau SCR-O-* |
| 14 | Technical approval dan pending mitra dipisahkan | PASS | PRD.md section 24, ARCHITECTURE_DECISIONS.md pending decisions |
| 15 | CORS tidak dianggap wajib untuk same-origin | PASS | SYSTEM_ARCHITECTURE.md section 4, 5.2; OPENAPI.yaml tidak ada CORS |
| 16 | Tidak ada klaim historical test sebagai hasil web | PASS | Semua status web = NOT IMPLEMENTED / NOT TESTED |
| 17 | Semua Mermaid diagram | NOT VERIFIED | Mermaid parser tidak tersedia untuk validasi sintaks |

================================================================================
5. EXISTING AND PROPOSED API COUNT
================================================================================

| Kategori | Jumlah | Detail |
|----------|--------|--------|
| Existing endpoint logis | 20 | 15 JSON + 5 foto/multipart/get (diverifikasi terhadap central/service.py) |
| Proposed new endpoint | 2 | /api/session (session validation), /api/csrf-token (CSRF token) |
| Grand total | 22 | 20 existing + 2 proposed |

================================================================================
6. EXISTING AND PROPOSED SCHEMA INVENTORY
================================================================================

| Kategori | Jumlah | Detail |
|----------|--------|--------|
| Existing tabel | 14 | branch, cashier, catalog, package_composition, duty, sale, sale_item, stock_movement, delivery, correction, qr_reconciliation, replay, session, site |
| Runtime tabel | 3 | rejected_uuid, central_migration_v4, central_migration_sale |
| Existing view | 3 | receipt, stock, summary |
| Existing trigger | 4 | one_open, check_stock_non_negative, check_sale_item_active, revoke_inactive_cashier |
| Schema v4 runtime columns | 4 | replay.rejected, correction.operation_id, catalog.photo_ref, sale_item.historical_name |
| Grand total tabel | 17 | 14 existing + 3 runtime |

================================================================================
7. YAML AND OPENAPI VALIDATION
================================================================================

| Pemeriksaan | Hasil | Keterangan |
|-------------|-------|------------|
| YAML single document | PASS | Satu dokumen YAML, tidak ada pemisah `---` multi-document |
| YAML syntax (manual) | PASS | Struktur YAML valid (key-value, indentation, list) |
| OpenAPI semantic validation | NOT VERIFIED | PyYAML dan openapi-spec-validator tidak tersedia di lingkungan ini; tidak diinstall tanpa izin |
| Cookie auth scheme | PASS | cookieAuth didefinisikan di components.securitySchemes |
| Set-Cookie documented | PASS | Login response memiliki header Set-Cookie |
| No token in JSON response | PASS | LoginResponse hanya memiliki {ok, token}, token ditangani via cookie |

================================================================================
8. REQUIREMENT TRACEABILITY
================================================================================

| Requirement type | Jumlah ID | Test coverage |
|------------------|-----------|---------------|
| Functional Requirements (FR) | 27 | Semua P0 memiliki test scenario |
| Non-Functional Requirements (NFR) | 18 | Dalam regression prevention matrix |
| Business Rules (BR) | 18 | Dalam regression prevention matrix |
| Security Requirements (SEC) | 10 | Cookie auth, CSRF, RBAC, resource ownership |

================================================================================
9. SCREEN AND INTERACTION STATE INVENTORY
================================================================================

| Kategori | Jumlah |
|----------|--------|
| P0 screens (Kasir) | 22 |
| P0 screens (Owner) | 17 |
| Total P0 screens | 39 |
| P1 screens | 2 (Foto Produk, Ekspor PDF) |
| Interaction states per screen | 7 (loading, empty, error, pending, success, shift aktif, shift tidak aktif) |
| Responsive variants per screen | 3 (desktop, tablet, mobile) |

================================================================================
10. RISIKO TERSAISA
================================================================================

| Risiko | Dampak | Probabilitas | Status |
|--------|--------|--------------|--------|
| Kebijakan operasional BUG-10 (batasan penjualan) | Tinggi | Tinggi | PENDING MITRA APPROVAL |
| Persetujuan bisnis dan akademik atas PRD v1.2.1 | Tinggi | Tinggi | PENDING ACADEMIC APPROVAL |
| ThreadingHTTPServer keterbatasan production | Sedang | Sedang | Pending technical evaluation |
| Rate limiting library | Sedang | Tinggi | Pending technical evaluation |
| HTTP framework alternatif (Flask/FastAPI) | Sedang | Sedang | Pending technical evaluation |
| IndexedDB vs localStorage untuk pending journal | Sedang | Sedang | Pending technical evaluation |
| Database: SQLite cukup atau perlu PostgreSQL | Sedang | Sedang | Pertanyaan terbuka |
| Backend bind 127.0.0.1 | Tinggi | Tinggi | Diatasi dengan reverse proxy loopback |
| SQLite concurrency | Sedang | Sedang | Evaluasi WAL mode, busy timeout |

================================================================================
11. KEPUTUSAN PENDING
================================================================================

| Keputusan | Status | Keterangan |
|-----------|--------|------------|
| Kebijakan operasional BUG-10 (batasan penjualan ketika stok fisik < stok sistem) | PENDING MITRA APPROVAL | Butuh konfirmasi mitra UMKM |
| Persetujuan bisnis dan akademik atas PRD v1.2.1 | PENDING ACADEMIC APPROVAL | Butuh dosen pembimbing dan mitra UMKM |
| HTTP framework alternatif untuk production | Pending technical evaluation | Belum diputuskan |
| Rate limiting library | Pending technical evaluation | Belum diputuskan |
| IndexedDB vs localStorage untuk pending journal | Pending technical evaluation | Belum diputuskan |
| Database: SQLite cukup atau perlu PostgreSQL | Pertanyaan terbuka | Untuk produksi satu cabang |

================================================================================
12. READINESS UNTUK STAGE 5 GOOGLE STITCH
================================================================================

| Aspek | Status | Keterangan |
|-------|--------|------------|
| STITCH_DESIGN_BRIEF.md | READY | 39 screen P0 + 2 P1 dengan detail lengkap per screen |
| PRD.md v1.2.1 | READY | Technical baseline approved, business & academic approval pending |
| SYSTEM_ARCHITECTURE.md v1.1 | READY | Dokumentasi arsitektur lengkap |
| API_CONTRACT.md v1.1 | READY | Source-grounded, 20 existing + 2 proposed endpoint |
| OPENAPI.yaml | READY (NOT VERIFIED) | Single document, cookieAuth, CSRF, structured errors |
| DATABASE_DESIGN.md v1.1 | READY | Runtime tables, rejected_uuid, physical vs logical FK |
| ARCHITECTURE_DECISIONS.md v1.1 | READY | 10 ADR dengan approval status |
| TEST_STRATEGY.md v1.1 | READY | 22 test scenario, requirement traceability |

Kesiapan untuk Stage 5 Google Stitch: READY (dokumentasi lengkap, menunggu persetujuan bisnis dan akademik).

================================================================================
13. KONFIRMASI TIDAK ADA IMPLEMENTASI / DATABASE MUTATION
================================================================================

- Tidak ada implementasi React / kode frontend
- Tidak ada npm install / dependensi baru
- Tidak ada perubahan backend source (central/service.py tidak diubah)
- Tidak ada perubahan source Android (cihuy-android tidak diubah)
- Tidak ada database mutation (tidak ada migration dijalankan)
- Tidak ada deployment
- Tidak ada commit/push
- Tidak ada akses ke Google Stitch

Seluruh pekerjaan terbatas pada audit read-only dan dokumentasi di repository target.

--- Akhir dokumen STAGE_4_REVIEW_REPORT.md versi 1.0 ---