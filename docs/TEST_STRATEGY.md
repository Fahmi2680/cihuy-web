# TEST_STRATEGY.md — Versi 1.1 Draft

# STAGE 4 — TEST STRATEGY
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | TEST_STRATEGY — Dimsum Mentai Cihuy Web POS & Inventory |
| Versi | 1.1 Draft |
| Status | Draft untuk review |
| Tanggal | 11 Des 2026 |
| Repository target | C:\capstone\cihuy-web |
| File output | C:\capstone\cihuy-web\docs\TEST_STRATEGY.md |
| Referensi wajib | PROJECT_SCOPE.md (v1.0 Draft), MIGRATION_AUDIT.md (v1.1), PRD.md (v1.2.1), SYSTEM_ARCHITECTURE.md (v1.1), DATABASE_DESIGN.md (v1.1), API_CONTRACT.md (v1.1) |
| Pemilik dokumen | Tim pengembang capstone |

================================================================================
2. TEST LEVELS
================================================================================

| Level | Cakupan | Alat yang direkomendasikan | Status |
|-------|---------|---------------------------|--------|
| Unit Testing | Currency utility, payment calculation, state transition, validation, package composition | Vitest | Direkomendasikan |
| Backend Integration Testing | Authentication, RBAC, resource ownership, CSRF, session lifecycle, transaction atomicity, idempotency, concurrent sales, stock movement, correction, file upload, backup and recovery | Python unittest (existing) | Existing |
| Frontend Integration Testing | Login restore, cart state, payment method switching, global format rupiah, route protection, API error handling, pending recovery | Vitest + React Testing Library | Direkomendasikan |
| End-to-End Testing | Login kasir, buka shift, penjualan multibarang, pembayaran tunai/QRIS/kombinasi, struk, tutup shift, dashboard owner, manajemen katalog, koreksi transaksi, riwayat dan laporan | Playwright / Cypress | Direkomendasikan |
| Visual Testing | Mobile, tablet, desktop; loading, empty, error, pending, success, shift aktif, shift tidak aktif | Playwright + screenshot comparison | Direkomendasikan |
| API Contract Testing | Existing API contract verification, web API adapter verification, cookie authentication, CSRF, session expired/revoked | Python + manual | Direkomendasikan |

================================================================================
3. TEST ENVIRONMENT
================================================================================

| Komponen | Deskripsi |
|----------|-----------|
| Database test | SQLite temporary database (tempfile.TemporaryDirectory), tidak menyentuh database operasional Android |
| Backend test | Python unittest, berjalan pada localhost |
| Frontend test | Vitest + React Testing Library, berjalan pada localhost dengan Vite dev server |
| E2E test | Playwright/Cypress, browser Chrome/Firefox/Edge, via reverse proxy localhost |
| Visual test | Screenshot per viewport (mobile, tablet, desktop) dan per state (loading, empty, error, pending, success, shift aktif/tidak aktif) |
| API contract test | Backend central/service.py dijalankan pada localhost, frontend melalui fetch() dengan HttpOnly Cookie |

================================================================================
4. FIXTURE STRATEGY
================================================================================

- Semua tes menggunakan database temporary/fixture, tidak ada database operasional Android yang disentuh.
- Fixture mencakup: cashier (owner, kasir), catalog (produk eceran dan paket), duty (shift Pagi/Sore), sale (transaksi contoh), sale_item, stock_movement, session, replay, rejected_uuid.
- Fixture direset sebelum setiap tes untuk memastikan isolasi.

================================================================================
5. REGRESSION PREVENTION MATRIX
================================================================================

Digunakan regression prevention matrix dari PRD.md (Appendix A). Setiap temuan bug
(BUG-01 sampai BUG-10, UI-01) memiliki prevention rule, acceptance criteria web,
dan skenario regression test.

| ID | Risiko | Requirement terkait | Prevention rule | Acceptance criteria web | Skenario regression test | Status |
|----|--------|---------------------|-----------------|-------------------------|--------------------------|--------|
| BUG-01 | Persistent loading | FR-AUTH-001, FR-PAY-001, NFR-ERR-001 | Setiap API call harus memiliki penutupan loading pada success dan failure | Loading berhenti pada setiap response | Mulai transaksi, simulasikan jaringan lambat, verifikasi loading hilang | NOT IMPLEMENTED |
| BUG-02 | Session persistence | FR-AUTH-002, SEC-002 | Sesi dipulihkan melalui HttpOnly cookie + pemeriksaan ke backend | Browser refresh mempertahankan sesi yang valid | Login, refresh halaman, verifikasi sesi masih aktif | NOT IMPLEMENTED |
| BUG-03 | Global rupiah formatting and parsing | BR-CUR-001, NFR-USAB-001 | Satu utility format/parse rupiah; pisahkan parser nominal uang dan kuantitas | Semua halaman menggunakan format konsisten | Input nominal dengan pemisah ribuan, verifikasi tampilan dan nilai terkirim | NOT IMPLEMENTED |
| BUG-04 | Definitive rejection recovery | FR-PEND-001, BR-TXN-001 | Idempotency key stabil; definitive rejection hanya jika key dan fingerprint sesuai | Tidak ada transaksi ganda dari retry; pending dapat dipulihkan setelah refresh | Simulasikan gangguan jaringan, verifikasi pending journal tidak terkunci | NOT IMPLEMENTED |
| BUG-05 | Scroll reset, negative quantity, dynamic cart banner | FR-POS-001, FR-POS-003 | Update keranjang in-place tanpa reset scroll; kuantitas dibatasi 1-1000 | Kuantitas tidak negatif; tidak ada scroll reset | Ubah kuantitas berulang kali, verifikasi tidak ada scroll reset | NOT IMPLEMENTED |
| BUG-06 | Nested scrolling | FR-POS-001 | Hindari nested scrollable container | Katalog dapat discroll tanpa gangguan | Buka katalog dengan banyak item, verifikasi scroll halus | NOT IMPLEMENTED |
| BUG-07 | Payment method switching | FR-PAY-001/002/003, BR-PAY-001/002/003 | Reset state pembayaran saat ganti metode; validasi ulang nominal dan kembalian | Berpindah metode tidak menyebabkan nominal salah atau crash | Ganti metode pembayaran beberapa kali, verifikasi total dan kembalian | NOT IMPLEMENTED |
| BUG-08 | Tombol Bayar tidak dapat diakses | FR-PAY-001/002/003 | Tombol pembayaran di-dock ke halaman utama, selalu terlihat | Tombol Bayar selalu terlihat dan dapat diklik | Buka POS, tambah item, verifikasi tombol Bayar terlihat | NOT IMPLEMENTED |
| BUG-09 | Layout Buka Shift tidak dapat digunakan | FR-SHIFT-001 | Layout Buka Shift responsif pada mobile/tablet/desktop | Buka shift dapat diakses pada semua viewport | Buka halaman Buka Shift pada mobile, verifikasi semua input terlihat | NOT IMPLEMENTED |
| BUG-10 | Stock discrepancy handling | FR-SHIFT-002, BR-SHIFT-003/004 | Tampilkan stok sistem, stok fisik, dan selisih sebelum konfirmasi; wajib alasan | Selisih dicatat sebagai temuan audit; tidak ada penyesuaian otomatis | Tutup shift dengan stok fisik berbeda, verifikasi peringatan muncul | NOT IMPLEMENTED |
| UI-01 | Global Stitch Design Fidelity | NFR-RESP-001, NFR-USAB-001 | Setiap layar dibandingkan dengan referensi Stitch pada state dan viewport setara | Semua state tersedia; tombol utama tidak terpotong; tidak ada scroll reset | Bandingkan setiap layar dengan referensi Stitch, kumpulkan screenshot | NOT IMPLEMENTED |

Catatan: Semua status implementasi web adalah NOT IMPLEMENTED karena aplikasi web belum dibangun pada tahap ini. Historical PASS Android tidak digunakan sebagai bukti keberhasilan web.

================================================================================
6. ACCEPTANCE TEST SCENARIOS
================================================================================

6.1 Kasir (Pagi/Sore)

| # | Skenario | Precondition | Expected result |
|---|----------|--------------|-----------------|
| AT-K-01 | Login kasir dengan kredensial valid | Akun kasir aktif | Dashboard kasir ditampilkan, sesi dibuat |
| AT-K-02 | Login kasir dengan kata sandi salah | Akun kasir aktif | Error 401, tidak ada session dibuat |
| AT-K-03 | Buka shift Pagi | Tidak ada shift aktif pada cabang | Shift Pagi dibuka, sys_open dan float_cash dicatat |
| AT-K-04 | Buka shift saat sudah ada shift aktif | Shift Pagi aktif | Error "Masih ada shift aktif" |
| AT-K-05 | Penjualan tunggal tunai | Shift aktif, katalog ada | Transaksi sukses, stok berkurang, struk ditampilkan |
| AT-K-06 | Penjualan paket | Shift aktif, paket ada | Stok berkurang sesuai komposisi paket (8 unit gabungan) |
| AT-K-07 | Pembayaran tunai dengan kembalian | Transaksi dikonfirmasi | Kembalian dihitung dengan benar |
| AT-K-08 | Pembayaran QRIS penuh | Transaksi dikonfirmasi | Nominal otomatis = total, tidak ada kembalian, konfirmasi merchant diperlukan |
| AT-K-09 | Pembayaran kombinasi tunai+QRIS | Transaksi dikonfirmasi | QRIS > 0 dan < total, cash mencukupi sisa, kembalian dari tunai |
| AT-K-10 | Tutup shift tanpa selisih | Shift aktif, transaksi selesai | Shift ditutup, setoran dicatat |
| AT-K-11 | Tutup shift dengan selisih stok | Shift aktif, stok fisik != stok sistem | Peringatan selisih, wajib alasan, temuan audit dicatat |
| AT-K-12 | Logout | Sesi aktif | Sesi dicabut, diarahkan ke login |

6.2 Owner

| # | Skenario | Precondition | Expected result |
|---|----------|--------------|-----------------|
| AT-O-01 | Login owner | Akun owner aktif | Dashboard owner ditampilkan |
| AT-O-02 | Manajemen akun kasir (tambah/edit/nonaktifkan) | Login owner | Akun kasir dapat ditambahkan/diubah/dinonaktifkan |
| AT-O-03 | Manajemen katalog produk (tambah/edit/nonaktifkan) | Login owner | Produk dapat ditambahkan/diubah/dinonaktifkan |
| AT-O-04 | Penerimaan kiriman stok (delivery) | Shift aktif, katalog ada | Stok sistem bertambah sesuai kiriman |
| AT-O-05 | Rekonsiliasi QRIS | Transaksi QRIS ada | Selisih POS vs merchant dihitung dan dicatat |
| AT-O-06 | Koreksi transaksi (batal dengan refund) | Transaksi sukses ada | Transaksi batal, stok dikembalikan, audit trail dicatat |
| AT-O-07 | Laporan harian dan bulanan | Transaksi ada | Laporan menampilkan omset tunai/QRIS, total, jumlah transaksi |
| AT-O-08 | Riwayat transaksi dan shift | Transaksi ada | Riwayat dapat difilter per tanggal/shift/pengguna |

6.3 Integritas data

| # | Skenario | Precondition | Expected result |
|---|----------|--------------|-----------------|
| AT-I-01 | Transaksi tidak dicatat dua kali (idempotensi) | Transaksi dengan idempotency key sama | Hasil sebelumnya dikembalikan, tidak ada mutasi baru |
| AT-I-02 | Stok tidak negatif | Stok tidak mencukupi | Transaksi ditolak (409), stok tidak negatif |
| AT-I-03 | Transaksi gagal tidak mengurangi stok | Transaksi gagal | Stok tidak berkurang |
| AT-I-04 | Retry tidak menyebabkan transaksi ganda | Gangguan jaringan saat transaksi | Hasil sebelumnya dikembalikan, tidak ada duplikasi |
| AT-I-05 | RBAC: kasir tidak boleh endpoint owner | Login kasir, akses endpoint owner | Error 403 |

6.4 API Contract & Security (backend integration)

| # | Skenario | Precondition | Expected result |
|---|----------|--------------|-----------------|
| AT-A-01 | Existing API contract verification | central/service.py berjalan | Semua 20 endpoint existing merespons sesuai source |
| AT-A-02 | Web API adapter verification | Backend + cookie auth | Root-level ok format, rejected_key pada error |
| AT-A-03 | Cookie authentication | Login berhasil | HttpOnly Cookie diterima, token tidak di-expose dalam JSON |
| AT-A-04 | CSRF protection | Request state-changing (POST) | Header X-CSRF-Token divalidasi |
| AT-A-05 | Session expired | Session lebih dari 12 jam | Error 401, diarahkan ke login |
| AT-A-06 | Session revoked | Logout dilakukan | Cookie dihapus, request berikutnya ditolak |
| AT-A-07 | Resource ownership | Kasir mengakses photo milik kasir lain | Error 403 atau 404 |
| AT-A-08 | Same-key replay (same fingerprint) | Transaksi dengan key sama + fingerprint sama | Hasil sebelumnya dikembalikan, tidak ada mutasi baru |
| AT-A-09 | Different-fingerprint conflict | Transaksi dengan key sama + fingerprint berbeda | Error 409 conflict, tidak diproses |
| AT-A-10 | Definitive rejection | rejected_uuid atau replay.rejected=1 | Error 409, tidak dapat dicoba lagi |
| AT-A-11 | Generic error vs definitive rejection | Generic error (400/503) | Bukan definitive rejection, masuk recovery flow |
| AT-A-12 | Browser refresh dengan pending | Pending journal di IndexedDB, refresh halaman | Pending journal dipertahankan, status dicek ke backend |
| AT-A-13 | Multi-tab pending coordination | Dua tab dengan pending yang sama | Satu sukses, yang lain mendapat replay hasil |
| AT-A-14 | Storage failure sebelum submit | IndexedDB tidak tersedia sebelum submit | Jangan mengirim transaksi; pertahankan cart; tampilkan error penyimpanan; berikan tindakan pemulihan aman; tidak menggunakan React State sebagai pengganti pending journal |
| AT-A-15 | Stock discrepancy approval | Temuan audit dengan status pending | Owner setujui/tolak, mutasi stok dibuat secara atomik |
| AT-A-16 | Duplicate approval | Approval dengan idempotency key sama | Hasil sebelumnya dikembalikan, tidak ada mutasi baru |
| AT-A-17 | Stock changed before approval | Stok berubah setelah discrepancy dicatat | Sistem evaluasi terhadap kondisi terbaru, tidak menimpa snapshot lama |
| AT-A-18 | QRIS murni | Pembayaran QRIS penuh | Nominal = total, tidak ada input manual, tidak ada kembalian |
| AT-A-19 | QRIS kombinasi | Pembayaran kombinasi | QRIS > 0 dan < total, cash > 0, cash + qr >= total |
| AT-A-20 | Global rupiah | Input nominal dengan pemisah ribuan | Format konsisten pada semua halaman |
| AT-A-21 | Backup consistency | Backup SQLite + file storage | Konsisten setelah restore |
| AT-A-22 | Backup restore | Backup file tersedia | Dapat dipulihkan ke titik backup terakhir |
| AT-A-23 | Recovery setelah shift ditutup | Pending journal ada, shift sudah ditutup | Recovery tetap tersedia via /api/state?key=, status transaksi dicek ke backend |
| AT-A-24 | Recovery setelah katalog berubah | Pending journal ada, katalog sudah berubah | Recovery tetap tersedia, tidak menggunakan snapshot katalog lama |
| AT-A-25 | Definitive rejection dengan fingerprint tidak cocok | Key sama, fingerprint berbeda | Error 409, tidak dianggap definitive rejection, pending dipertahankan |
| AT-A-26 | Penjualan sah setelah stock discrepancy dicatat | Stok sistem berubah setelah discrepancy | Sistem evaluasi terhadap kondisi terbaru (82 - 5 = 77), tidak langsung overwrite (bukan 82 vs 80 = -2) |
| AT-A-27 | Re-audit ketika snapshot tidak valid | Kondisi berubah setelah audit | Tandai sebagai membutuhkan pemeriksaan ulang, tidak auto-apply |
| AT-A-28 | YAML parsing valid | OPENAPI.yaml dapat dibaca | Single document, tidak ada error parsing |
| AT-A-29 | OpenAPI semantic validation valid | OPENAPI.yaml diverifikasi | Semua schema, path, ref valid sesuai OpenAPI 3.1 |
| AT-A-30 | Login response tidak mengandung session token | Login berhasil | Body JSON hanya {ok: true}, token hanya via Set-Cookie cookie |

================================================================================
7. REQUIREMENT TRACEABILITY
================================================================================

| Requirement ID | Test scenario ID | Keterangan |
|----------------|------------------|------------|
| FR-AUTH-001 | AT-K-01, AT-K-02 | Login |
| FR-AUTH-002 | AT-K-01 (refresh), AT-A-05, AT-A-06 | Session persistence, expired, revoked |
| FR-AUTH-003 | AT-K-12 | Logout |
| FR-RBAC-001 | AT-I-05, AT-A-07 | RBAC 403, resource ownership |
| FR-SHIFT-001 | AT-K-03, AT-K-04 | Buka shift |
| FR-SHIFT-002 | AT-K-10, AT-K-11 | Tutup shift + audit setoran |
| FR-POS-003 | AT-K-05, AT-K-06 | Transaksi multibarang |
| FR-PAY-001 | AT-K-07, AT-A-18 | Pembayaran tunai |
| FR-PAY-002 | AT-K-08 | Pembayaran QRIS |
| FR-PAY-003 | AT-K-09, AT-A-19 | Pembayaran kombinasi |
| FR-PAY-004 | AT-K-05/06/07/08/09 | Struk transaksi |
| FR-PEND-001 | AT-I-01, AT-I-04, AT-A-08, AT-A-09, AT-A-10, AT-A-12, AT-A-13, AT-A-23, AT-A-24 | Pending transaction + idempotency |
| FR-INV-001 | AT-O-04 | Penerimaan kiriman stok |
| FR-INV-002 | AT-I-02, AT-I-03 | Mutasi stok |
| FR-CATALOG-001 | AT-O-03 | Manajemen katalog |
| FR-CORRECTION-001 | AT-O-06 | Koreksi transaksi |
| FR-RETURN-001 | AT-O-06 | Retur dan refund |
| FR-RECON-001 | AT-O-05 | Rekonsiliasi QRIS |
| FR-HISTORY-001 | AT-O-08 | Riwayat transaksi |
| FR-REPORT-001 | AT-O-07 | Laporan keuangan |
| FR-REPORT-002 | — | Ekspor PDF (P1, belum ada endpoint) |
| FR-ACCOUNT-001 | AT-O-02 | Manajemen akun |
| FR-DASH-001 | AT-K-01 | Dashboard kasir |
| FR-DASH-002 | AT-O-01 | Dashboard owner |
| FR-POS-001 | AT-K-05 | Katalog dan keranjang |
| FR-POS-002 | AT-K-06 | Konfirmasi transaksi |
| FR-BACKUP-001 | AT-A-21, AT-A-22 | Backup dan recovery database |
| FR-PHOTO-001 | — | Foto produk (P1, deferred) |
| BR-CUR-001 | AT-A-20 | Global rupiah formatting |
| BR-SHIFT-003/004 | AT-K-11, AT-A-15, AT-A-16, AT-A-17, AT-A-25, AT-A-26, AT-A-27 | Stock discrepancy |
| SEC-002 | AT-A-03, AT-A-04, AT-A-30 | Cookie auth, CSRF, no token in JSON |
| NFR-SEC-001 | AT-A-28, AT-A-29 | YAML parsing, OpenAPI validation |

Semua requirement P0 memiliki tes penerimaan yang dapat dijalankan.

================================================================================
8. UAT APPROACH
================================================================================

- UAT dilakukan oleh mitra UMKM Dimsum Mentai Cihuy dan tim pengembang.
- Skenario UAT dari CHECKLIST_UAT.md dan UAT_TEST_REPORT.md (39 item: 33 PASS, 2 PARTIAL, 4 NOT TESTED) dapat digunakan kembali untuk web (disesuaikan).
- NOT TESTED di Android (perlu perhatian web): UAT-05, UAT-07, UAT-12, UAT-36.
- UAT dilakukan pada emulator/perangkat uji (CihuyQA emulator-5554), tidak pada emulator utama user (Medium_Phone_API_36.1).
- Tidak ada klaim UAT PASS karena aplikasi web belum diimplementasikan.

================================================================================
9. RELEASE GATE
================================================================================

| Syarat | Keterangan |
|--------|------------|
| Semua functional requirement P0 memiliki tes penerimaan yang dapat dijalankan | Wajib |
| Semua business rules diverifikasi terhadap MIGRATION_AUDIT.md v1.1 | Wajib |
| Scope alignment dengan PROJECT_SCOPE.md terdokumentasi | Wajib |
| Keputusan PROPOSED/PENDING APPROVAL telah mendapatkan persetujuan pengguna | Wajib |
| Non-functional requirements (keamanan, performa, responsivitas) ditetapkan | Wajib |
| Risk register telah ditinjau dan mitigasi ditetapkan | Wajib |
| PRD disetujui oleh tim dan dosen pembimbing | Wajib sebelum desain UI/UX dan implementasi |

Tidak ada klaim automated test atau UAT PASS tanpa eksekusi. Tes belum dieksekusi pada tahap ini.

--- Akhir dokumen TEST_STRATEGY.md versi 1.1 Draft ---
