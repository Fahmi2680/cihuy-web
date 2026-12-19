# IMPLEMENTATION_PLAN.md — Versi 1.0

# STAGE 6 — IMPLEMENTATION PLANNING & DESIGN HANDOFF
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. EXECUTIVE SUMMARY
================================================================================

Stage 6 produces one actionable implementation plan connecting the existing
Android backend (central/service.py, read-only), the approved web technical
architecture (Stage 4.2 complete), PRD v1.2.1, API Contract v1.1, OpenAPI 3.1,
Database Design v1.1, Test Strategy v1.1, and all 42 Google Stitch design
entries into a phased implementation roadmap.

Stage 7 is NOT authorized yet. This plan prepares F0–F8 without writing
production code, installing dependencies, or modifying backend/Android sources.

Scope decision 18 Desember 2026: F8 (foto produk dan ekspor PDF) resmi
dimasukkan kembali ke target Capstone dengan urutan F6 → F8 → F7 → UAT final →
deployment. F8 tetap P1/Could Have secara prioritas, tetapi target teknis
19 Desember 2026 pukul 12.00 WIB. Keputusan sebelumnya yang menempatkan F8
di luar target tetap dicatat sebagai historis. Implementasi F8 dan F7 menunggu
persetujuan eksplisit.

Repository target: C:\capstone\cihuy-web
Documentation: C:\capstone\cihuy-web\docs\
Design reference: C:\capstone\cihuy-web\design\stitch\

Status: READY WITH CONDITIONS (pending business and academic approval)

================================================================================
2. PRE-FLIGHT VERIFICATION (TASK 01)
================================================================================

2.1 Required documentation existence and state

| File | Path | Status | Version |
|------|------|--------|---------|
| PROJECT_SCOPE.md | docs/PROJECT_SCOPE.md | EXISTS | v1.0 Draft |
| MIGRATION_AUDIT.md | docs/MIGRATION_AUDIT.md | EXISTS | v1.1 |
| PRD.md | docs/PRD.md | EXISTS | v1.2.1 |
| SYSTEM_ARCHITECTURE.md | docs/SYSTEM_ARCHITECTURE.md | EXISTS | v1.1 Draft |
| DATABASE_DESIGN.md | docs/DATABASE_DESIGN.md | EXISTS | v1.1 Draft |
| API_CONTRACT.md | docs/API_CONTRACT.md | EXISTS | v1.1 Draft |
| OPENAPI.yaml | docs/OPENAPI.yaml | EXISTS | 3.1.0 |
| ARCHITECTURE_DECISIONS.md | docs/ARCHITECTURE_DECISIONS.md | EXISTS | v1.1 Draft |
| TEST_STRATEGY.md | docs/TEST_STRATEGY.md | EXISTS | v1.1 Draft |
| STITCH_DESIGN_BRIEF.md | docs/STITCH_DESIGN_BRIEF.md | EXISTS | v1.1 Draft |
| FINAL_TECHNICAL_CLOSURE_REPORT.md | docs/FINAL_TECHNICAL_CLOSURE_REPORT.md | EXISTS | v1.0 |

2.2 Stage 4.2 residual fixes verification (actual results)

| Fix | Requirement | Actual Result | Status |
|-----|-------------|---------------|--------|
| F-01 | Cookie + CSRF security AND condition | 19 AND blocks, 0 OR blocks in OPENAPI.yaml | PASS |
| F-02 | No unsafe React State fallback for pending transactions | ARCHITECTURE_DECISIONS.md §9.6 updated; AT-A-14 correct | PASS |
| F-03 | BUG-10 example produces 77 not 80 | SYSTEM_ARCHITECTURE.md §15.6.4: 82 - 5 = 77 | PASS |
| F-04 | Definitive rejection metadata (key, fingerprint, owner, status, error code, timestamp) | OPENAPI.yaml ErrorResponse + DATABASE_DESIGN.md §5.13 + API_CONTRACT.md §8 | PASS |
| F-05 | API Contract and OpenAPI consistency | API_CONTRACT.md EP-NEW-004 = /api/stock-discrepancy/{id}; no separate approve/reject paths | PASS |
| F-06 | FR traceability coverage | 28/28 FR IDs in TEST_STRATEGY.md §7 | PASS |

2.3 OPENAPI.yaml actual validation

Command:
```
python3 -c "import yaml; from openapi_spec_validator import validate_spec; doc = yaml.safe_load(open('OPENAPI.yaml')); validate_spec(doc)"
```

Results:
- YAML single-document parsing: PASS (1 document)
- Duplicate key detection: PASS
- OpenAPI 3.1 semantic validation: PASS (openapi-spec-validator)
- Local reference resolution: PASS (33 refs, all resolved)
- Operation ID uniqueness: PASS (24 operationIds)
- Path count: 24 (20 existing + 4 proposed)
- Schema count: 38

Blocker: None.

================================================================================
3. SOURCE AND TARGET REPOSITORY INVENTORY
================================================================================

3.1 Source repository (read-only reference)

C:\capstone\cihuy-android

| Asset | Description |
|-------|-------------|
| central/service.py | Backend dispatch (20 endpoints, Python stdlib HTTP+SQLite) |
| migration_v4.py | Schema migration to v4 |
| app/src/main/assets/*.sql | SQL asset definitions |
| .local/plaju-central.sqlite | Operational database (DO NOT TOUCH) |

3.2 Target repository (empty scaffolding)

C:\capstone\cihuy-web

| Directory | Entries | Purpose |
|-----------|---------|---------|
| backend/ | 0 | Reserved for adapted backend shim (not production source) |
| frontend/ | 0 | Reserved for React + Vite application |
| tests/ | 0 | Reserved for test fixtures |
| docs/ | 13 | All documentation above |
| design/stitch/ | 44 entries (43 dirs + 1 file) | Google Stitch design reference (read-only) |

3.3 Design reference inventory

| Item | Count |
|------|-------|
| Cashier design entries (SCR-K-01 to SCR-K-22) | 22 |
| Owner design entries (SCR-O-01 to SCR-O-18) | 18 |
| P1 design entries (SCR-P1-01, SCR-P1-02) | 2 |
| Total HTML design entries | 42 |
| Design system Markdown | dimsum_mentai_cihuy_design_system.md |
| Logo asset | cihuy_logo_321771.jpg |

All design entries are HTML files with Tailwind CSS CDN references and demonstration JavaScript. Treated as read-only visual reference only — not production source.

================================================================================
4. COMPLETE 42-ENTRY DESIGN MAPPING (TASK 03)
================================================================================

4.1 Cashier screens (22)

| Screen ID | HTML Path | Screen Name | Priority | Type | Route | Role | Shift State | Related FR | API Operations | Reusable Components | States | Test Scenario | Phase | Known Limitation |
|-----------|-----------|-------------|----------|------|-------|------|-------------|------------|----------------|---------------------|--------|---------------|-------|------------------|
| SCR-K-01 | design/stitch/scr_k_01_login/code.html | Login | P0 | page | /login | Kasir, Owner | n/a | FR-AUTH-001 | /api/login | AppShell, Button, CurrencyInput | loading, empty, error, success | AT-K-01, AT-K-02 | F2 | Login CSRF + brute force protection needed |
| SCR-K-02 | design/stitch/scr_k_02_dashboard_kasir_shift_aktif/code.html | Dashboard Kasir (shift aktif) | P0 | page | /dashboard | Kasir | aktif | FR-DASH-001 | /api/state | AppShell, CashierSidebar, SummaryCard, DataTable | loading, empty, error, success | AT-K-01 (refresh) | F2 | Data must come from backend, not mock |
| SCR-K-03 | design/stitch/scr_k_03_dashboard_kasir_shift_tidak_aktif/code.html | Dashboard Kasir (tidak ada shift aktif) | P0 | page | /dashboard | Kasir | tidak aktif | FR-DASH-001 | /api/state | AppShell, CashierSidebar, SummaryCard, EmptyState | loading, empty, error, success | AT-K-01 (refresh) | F2 | Share layout with SCR-K-02 |
| SCR-K-04 | design/stitch/scr_k_04_buka_shift/code.html | Buka Shift | P0 | page | /shift/open | Kasir, Owner | n/a → aktif | FR-SHIFT-001 | /api/open | AppShell, FormField, IntegerInput, CurrencyInput, Button | loading, empty, error, success | AT-K-03, AT-K-04 | F3 | one_open trigger enforced server-side |
| SCR-K-05 | design/stitch/scr_k_05_katalog_pos_keranjang_kosong/code.html | Katalog POS (cart kosong) | P0 | page | /pos | Kasir, Owner | aktif | FR-POS-001 | /api/catalog | AppShell, CashierSidebar, ProductCard, CartPanel, QuantityStepper | loading, empty, error, success | AT-K-05 | F3, F4 | Empty cart is state of one POS page |
| SCR-K-06 | design/stitch/scr_k_06_katalog_pos_keranjang_terisi/code.html | Katalog POS (cart terisi) | P0 | page | /pos | Kasir, Owner | aktif | FR-POS-001 | /api/catalog | AppShell, CashierSidebar, ProductCard, CartPanel, QuantityStepper | loading, empty, error, success | AT-K-05 | F3, F4 | Same page as SCR-K-05, different state |
| SCR-K-07 | design/stitch/scr_k_07_konfirmasi_transaksi/code.html | Konfirmasi Transaksi | P0 | page/modal | /pos/confirm | Kasir, Owner | aktif | FR-POS-002 | /api/sale | AppShell, PaymentSummary, ConfirmationDialog | loading, empty, error, success | AT-K-05/06/07 | F4 | Confirmation before payment |
| SCR-K-08 | design/stitch/scr_k_08_pembayaran_tunai/code.html | Pembayaran Tunai | P0 | page/modal | /pos/payment | Kasir, Owner | aktif | FR-PAY-001 | /api/sale | AppShell, PaymentMethodSelector, CurrencyInput, PaymentSummary | loading, empty, error, success | AT-K-07 | F4 | received >= total validated |
| SCR-K-09 | design/stitch/scr_k_09_pembayaran_qris_murni/code.html | Pembayaran QRIS Murni | P0 | page/modal | /pos/payment | Kasir, Owner | aktif | FR-PAY-002 | /api/sale | AppShell, PaymentMethodSelector, PaymentSummary, PendingRecoveryPanel | loading, empty, error, pending, success | AT-K-08 | F4 | Nominal auto = total, no manual input |
| SCR-K-10 | design/stitch/scr_k_10_pembayaran_kombinasi/code.html | Pembayaran Kombinasi | P0 | page/modal | /pos/payment | Kasir, Owner | aktif | FR-PAY-003 | /api/sale | AppShell, PaymentMethodSelector, CurrencyInput, PaymentSummary | loading, empty, error, success | AT-K-09 | F4 | QRIS > 0 && < total, cash covers sisa |
| SCR-K-11 | design/stitch/scr_k_11_pembayaran_kurang/code.html | Pembayaran Kurang | P0 | page/modal | /pos/payment | Kasir, Owner | aktif | FR-PAY-001 | /api/sale | AppShell, PaymentSummary, ErrorState | loading, empty, error | (validation state) | F4 | received < total → error |
| SCR-K-12 | design/stitch/scr_k_12_konfirmasi_pembayaran/code.html | Konfirmasi Pembayaran | P0 | modal | /pos/payment | Kasir, Owner | aktif | FR-PAY-002, FR-PAY-003 | /api/sale | AppShell, ConfirmationDialog, PendingRecoveryPanel | loading, pending, success | AT-K-08, AT-K-09 | F4 | Merchant confirmation before success |
| SCR-K-13 | design/stitch/scr_k_13_pending_transaction_recovery/code.html | Pending Transaction Recovery | P0 | page | /pos/recovery | Kasir, Owner | n/a | FR-PEND-001 | /api/state | AppShell, PendingRecoveryPanel, Button | loading, empty, error, pending, success | AT-A-12, AT-A-23, AT-A-24 | F4 | Recovery via POST /api/state body {key} |
| SCR-K-14 | design/stitch/scr_k_14_struk_transaksi/code.html | Struk Transaksi | P0 | page | /transactions/:id/receipt | Kasir, Owner | n/a | FR-PAY-004 | /api/state | AppShell, Receipt | loading, empty, error, success | AT-K-05/06/07/08/09 | F4 | Historical snapshot via POST /api/state body {key} |
| SCR-K-15 | design/stitch/scr_k_15_upload_bukti_qris/code.html | Upload Bukti QRIS | P0 | modal | /pos/payment | Kasir, Owner | aktif | FR-PAY-002, FR-PAY-003 | /api/photo-upload | AppShell, ConfirmationDialog | loading, empty, error, success | (validation) | F4 | Max 5MB, JPEG/PNG/PDF |
| SCR-K-16 | design/stitch/scr_k_16_upload_bukti_qris_gagal/code.html | Upload Bukti QRIS Gagal | P0 | modal | /pos/payment | Kasir, Owner | aktif | FR-PAY-002 | /api/photo-upload | AppShell, ErrorState | loading, empty, error | (validation) | F4 | Upload failure does not duplicate sale |
| SCR-K-17 | design/stitch/scr_k_17_terima_kiriman_stok/code.html | Terima Kiriman Stok | P0 | page | /inventory/delivery | Kasir, Owner | aktif | FR-INV-001 | /api/delivery | AppShell, FormField, IntegerInput, Button | loading, empty, error, success | AT-O-04 | F3 | ref unik per (duty_id, ref) |
| SCR-K-18 | design/stitch/scr_k_18_tutup_shift/code.html | Tutup Shift | P0 | page | /shift/close | Kasir, Owner | aktif | FR-SHIFT-002 | /api/close, /api/preview-close | AppShell, FormField, IntegerInput, CurrencyInput, Button | loading, empty, error, success | AT-K-10, AT-K-11 | F3 | Selisih stok wajib alasan |
| SCR-K-19 | design/stitch/scr_k_19_pratinjau_tutup_shift/code.html | Pratinjau Tutup Shift | P0 | modal | /shift/close | Kasir, Owner | aktif | FR-SHIFT-002 | /api/preview-close | AppShell, SummaryCard | loading, empty, error, success | AT-K-10 | F3 | Read-only preview |
| SCR-K-20 | design/stitch/scr_k_20_selisih_stok_dan_kas/code.html | Selisih Stok/Kas | P0 | page/modal | /shift/close | Kasir, Owner | aktif | FR-SHIFT-002, BR-SHIFT-003/004 | /api/close | AppShell, StatusBadge, ConfirmationDialog | loading, empty, error, pending | AT-A-15, AT-A-26 | F3 | Approval + mutasi atomik |
| SCR-K-21 | design/stitch/scr_k_21_riwayat_transaksi_dan_detail/code.html | Riwayat Transaksi dan Detail | P0 | page | /history | Kasir | aktif | FR-HISTORY-001 | /api/state | AppShell, DataTable, MobileRecordCard | loading, empty, error, success | AT-O-08 (kasir scope) | F6 | Kasir hanya lihat miliknya |
| SCR-K-22 | design/stitch/scr_k_22_logout_kasir/code.html | Logout Kasir | P0 | action | — | Kasir, Owner | n/a | FR-AUTH-003 | /api/logout | AppShell, ConfirmationDialog | success | AT-K-12 | F1 | Session revoked server-side |

4.2 Owner screens (18)

| Screen ID | HTML Path | Screen Name | Priority | Type | Route | Role | Shift State | Related FR | API Operations | Reusable Components | States | Test Scenario | Phase | Known Limitation |
|-----------|-----------|-------------|----------|------|-------|------|-------------|------------|----------------|---------------------|--------|---------------|-------|------------------|
| SCR-O-01 | design/stitch/scr_o_01_dashboard_owner_shift_tidak_aktif/code.html | Dashboard Owner (tidak ada shift aktif) | P0 | page | /owner/dashboard | Owner | tidak aktif | FR-DASH-002 | /api/report, /api/state | AppShell, OwnerSidebar, SummaryCard, DataTable | loading, empty, error, success | AT-O-01 | F2 | Share layout with SCR-O-02 |
| SCR-O-02 | design/stitch/scr_o_02_dashboard_owner_shift_aktif/code.html | Dashboard Owner (dengan shift aktif) | P0 | page | /owner/dashboard | Owner | aktif | FR-DASH-002 | /api/report, /api/state | AppShell, OwnerSidebar, SummaryCard, DataTable | loading, empty, error, success | AT-O-01 | F2 | Same page as SCR-O-01, different state |
| SCR-O-03 | design/stitch/scr_o_03_pos_owner/code.html | POS Owner | P0 | page | /pos | Owner | aktif | FR-POS-001 | /api/catalog, /api/sale | AppShell, OwnerSidebar, ProductCard, CartPanel | loading, empty, error, success | AT-K-05 | F3, F4 | Same components as cashier POS |
| SCR-O-04 | design/stitch/scr_o_04_manajemen_katalog/code.html | Manajemen Katalog | P0 | page | /owner/catalog | Owner | n/a | FR-CATALOG-001 | /api/catalog | AppShell, OwnerSidebar, DataTable, ProductCard | loading, empty, error, success | AT-O-03 | F3 | Owner-only |
| SCR-O-05 | design/stitch/scr_o_05_tambah_produk/code.html | Tambah Produk | P0 | page/modal | /owner/catalog/new | Owner | n/a | FR-CATALOG-001 | /api/catalog | AppShell, FormField, CurrencyInput, Button | loading, empty, error, success | AT-O-03 | F3 | Share form with SCR-O-06 |
| SCR-O-06 | design/stitch/scr_o_06_edit_produk/code.html | Edit Produk | P0 | page/modal | /owner/catalog/:id/edit | Owner | n/a | FR-CATALOG-001 | /api/catalog | AppShell, FormField, CurrencyInput, Button | loading, empty, error, success | AT-O-03 | F3 | Same form as SCR-O-05 |
| SCR-O-07 | design/stitch/scr_o_07_komposisi_paket/code.html | Komposisi Paket | P0 | page | /owner/catalog | Owner | n/a | (BR-STOCK-001) | /api/package-composition | AppShell, OwnerSidebar, DataTable | loading, empty, error, success | (validation) | F3 | 8 unit gabungan per paket |
| SCR-O-08 | design/stitch/scr_o_08_inventori_dan_mutasi_stok/code.html | Inventori dan Mutasi Stok | P0 | page | /owner/inventory | Owner | n/a | FR-INV-002 | /api/stock-movement | AppShell, OwnerSidebar, DataTable | loading, empty, error, success | AT-I-02, AT-I-03 | F3, F6 | Stok tidak negatif |
| SCR-O-09 | design/stitch/scr_o_09_manajemen_akun/code.html | Manajemen Akun | P0 | page | /owner/users | Owner | n/a | FR-ACCOUNT-001 | /api/cashier | AppShell, OwnerSidebar, DataTable, FormField | loading, empty, error, success | AT-O-02 | F1 | Owner-only, role dicek server |
| SCR-O-10 | design/stitch/scr_o_10_koreksi_transaksi/code.html | Koreksi Transaksi | P0 | page | /owner/corrections | Owner | n/a | FR-CORRECTION-001 | /api/correction | AppShell, OwnerSidebar, DataTable, ConfirmationDialog | loading, empty, error, success | AT-O-06 | F5 | Audit trail, operation_id |
| SCR-O-11 | design/stitch/scr_o_11_retur_dan_refund/code.html | Retur dan Refund | P0 | page/modal | /owner/corrections | Owner | n/a | FR-RETURN-001 | /api/correction | AppShell, OwnerSidebar, ConfirmationDialog | loading, empty, error, success | AT-O-06 | F5 | Referensi ke transaksi asli |
| SCR-O-12 | design/stitch/scr_o_12_rekonsiliasi_qris/code.html | Rekonsiliasi QRIS | P0 | page | /owner/reconciliation | Owner | n/a | FR-RECON-001 | /api/qr-reconciliation | AppShell, OwnerSidebar, FormField, CurrencyInput, DataTable | loading, empty, error, success | AT-O-05 | F6 | POS vs merchant selisih |
| SCR-O-13 | design/stitch/scr_o_13_pemeriksaan_selisih_stok/code.html | Pemeriksaan Selisih Stok | P0 | page | /owner/corrections | Owner | n/a | FR-SHIFT-002 | /api/stock-discrepancy | AppShell, OwnerSidebar, DataTable | loading, empty, error, pending | AT-A-15 | F5 | List stock discrepancies |
| SCR-O-14 | design/stitch/scr_o_14_persetujuan_atau_penolakan_selisih/code.html | Approve/Reject Discrepancy | P0 | modal | /owner/corrections | Owner | n/a | FR-SHIFT-002 | /api/stock-discrepancy/{id} | AppShell, ConfirmationDialog, StatusBadge | loading, pending, success | AT-A-16, AT-A-26 | F5 | Action enum: approve/reject |
| SCR-O-15 | design/stitch/scr_o_15_laporan_harian_dan_bulanan/code.html | Laporan Harian/Bulanan | P0 | page | /owner/reports | Owner | n/a | FR-REPORT-001 | /api/report | AppShell, OwnerSidebar, DataTable, ReportLayout | loading, empty, error, success | AT-O-07 | F6 | Preview dan PDF konsisten |
| SCR-O-16 | design/stitch/scr_o_16_riwayat_shift/code.html | Riwayat Shift | P0 | page | /owner/reports | Owner | n/a | FR-HISTORY-001 | /api/state | AppShell, OwnerSidebar, DataTable | loading, empty, error, success | AT-O-08 | F6 | Owner lihat semua shift |
| SCR-O-17 | design/stitch/scr_o_17_backup_dan_recovery/code.html | Backup/Recovery | P0 | page | /owner/backup | Owner | n/a | FR-BACKUP-001 | — | AppShell, OwnerSidebar, Button, ConfirmationDialog | loading, empty, error, success | AT-A-21, AT-A-22 | F6 | Sistem-level, tidak mengubah DB operasional |
| SCR-O-18 | design/stitch/scr_o_18_logout_owner/code.html | Logout Owner | P0 | action | — | Owner | n/a | FR-AUTH-003 | /api/logout | AppShell, ConfirmationDialog | success | AT-K-12 | F1 | Session revoked server-side |

4.3 P1 screens (2)

| Screen ID | HTML Path | Screen Name | Priority | Type | Route | Role | Related FR | API Operations | Reusable Components | States | Test Scenario | Phase | Known Limitation |
|-----------|-----------|-------------|----------|------|-------|------|------------|----------------|---------------------|--------|---------------|-------|------------------|
| SCR-P1-01 | design/stitch/scr_p1_01_manajemen_foto_produk/code.html | Foto Produk | P1 | page/modal | /owner/catalog/:id/photo | Owner | FR-PHOTO-001 | /api/catalog-photo-upload, /api/catalog-photo-delete, /api/catalog-photo-download | AppShell, OwnerSidebar, Button, ConfirmationDialog | loading, empty, error, success | — | F8 | External CDN dependencies in prototype |
| SCR-P1-02 | design/stitch/scr_p1_02_ekspor_pdf_laporan/code.html | Ekspor PDF Laporan | P1 | action | /owner/reports | Owner | FR-REPORT-002 | — | AppShell, ReportLayout, Button | loading, empty, error, success | — | F8 | Does not block P0 reporting |

4.4 Component consolidation rules (do not create 42 separate pages)

- Empty cart and filled cart = one POS page (SCR-K-05/K-06), different state.
- Cash, QRIS, and combination payments = one payment module (SCR-K-08/09/10/11/12).
- Cashier POS and Owner POS = shared components (SCR-K-05/K-06 and SCR-O-03).
- Active and inactive dashboards = shared layouts (K-02/K-03, O-01/O-02).
- Logout Kasir and Logout Owner = one logout dialog (SCR-K-22/O-18).
- Insufficient payment = validation state (SCR-K-11).
- Product add and edit = one form component (SCR-O-05/O-06).
- Approve and reject discrepancy = one endpoint with action enum (/api/stock-discrepancy/{id}).

================================================================================
5. REQUIREMENT TRACEABILITY
================================================================================

| Requirement ID | Type | Priority | Test Scenario IDs | Related Screen IDs | Phase |
|----------------|------|----------|-------------------|-------------------|-------|
| FR-AUTH-001 | FR | Must Have | AT-K-01, AT-K-02 | SCR-K-01, SCR-O-01 | F2 |
| FR-AUTH-002 | FR | Must Have | AT-K-01 (refresh), AT-A-05, AT-A-06 | SCR-K-01, SCR-O-01 | F2 |
| FR-AUTH-003 | FR | Must Have | AT-K-12 | SCR-K-22, SCR-O-18 | F1 |
| FR-RBAC-001 | FR | Must Have | AT-I-05, AT-A-07 | SCR-O-09..O-17 | F1, F5 |
| FR-SHIFT-001 | FR | Must Have | AT-K-03, AT-K-04 | SCR-K-04 | F3 |
| FR-SHIFT-002 | FR | Must Have | AT-K-10, AT-K-11 | SCR-K-18, SCR-K-19, SCR-K-20 | F3 |
| FR-DASH-001 | FR | Must Have | AT-K-01 | SCR-K-02, SCR-K-03 | F2 |
| FR-DASH-002 | FR | Must Have | AT-O-01 | SCR-O-01, SCR-O-02 | F2 |
| FR-POS-001 | FR | Must Have | AT-K-05, AT-K-06 | SCR-K-05, SCR-K-06, SCR-O-03 | F3, F4 |
| FR-POS-002 | FR | Must Have | AT-K-05/06/07 | SCR-K-07 | F4 |
| FR-POS-003 | FR | Must Have | AT-K-05, AT-K-06 | SCR-K-05, SCR-K-06 | F3 |
| FR-PAY-001 | FR | Must Have | AT-K-07, AT-A-18 | SCR-K-08, SCR-K-11 | F4 |
| FR-PAY-002 | FR | Must Have | AT-K-08 | SCR-K-09, SCR-K-12 | F4 |
| FR-PAY-003 | FR | Must Have | AT-K-09, AT-A-19 | SCR-K-10, SCR-K-12 | F4 |
| FR-PAY-004 | FR | Must Have | AT-K-05/06/07/08/09 | SCR-K-14 | F4 |
| FR-PEND-001 | FR | Must Have | AT-I-01, AT-I-04, AT-A-08, AT-A-09, AT-A-10, AT-A-12, AT-A-13, AT-A-23, AT-A-24 | SCR-K-13 | F4 |
| FR-INV-001 | FR | Must Have | AT-O-04 | SCR-K-17 | F3 |
| FR-INV-002 | FR | Must Have | AT-I-02, AT-I-03 | SCR-O-08 | F3, F6 |
| FR-CATALOG-001 | FR | Must Have | AT-O-03 | SCR-O-04, SCR-O-05, SCR-O-06 | F3 |
| FR-PHOTO-001 | FR | Could Have (P1) | — | SCR-P1-01 | F8 |
| FR-CORRECTION-001 | FR | Must Have | AT-O-06 | SCR-O-10, SCR-O-11 | F5 |
| FR-RETURN-001 | FR | Must Have | AT-O-06 | SCR-O-11 | F5 |
| FR-RECON-001 | FR | Must Have | AT-O-05 | SCR-O-12 | F6 |
| FR-HISTORY-001 | FR | Must Have | AT-O-08 | SCR-K-21, SCR-O-16 | F6 |
| FR-REPORT-001 | FR | Must Have | AT-O-07 | SCR-O-15 | F6 |
| FR-REPORT-002 | FR | Could Have (P1) | — | SCR-P1-02 | F8 |
| FR-ACCOUNT-001 | FR | Must Have | AT-O-02 | SCR-O-09 | F1 |
| FR-BACKUP-001 | FR | Must Have | AT-A-21, AT-A-22 | SCR-O-17 | F6 |
| BR-CUR-001 | BR | Must Have | AT-A-20 | All pages | F2 |
| BR-SHIFT-003/004 | BR | Must Have | AT-K-11, AT-A-15..17, AT-A-25..27 | SCR-K-20, SCR-O-13, SCR-O-14 | F3, F5 |
| SEC-002 | SEC | Must Have | AT-A-03, AT-A-04, AT-A-30 | SCR-K-01 | F1 |

Total: 28 unique FR IDs, all covered.

================================================================================
6. FRONTEND ARCHITECTURE PLAN (TASK 04)
================================================================================

6.1 Tech stack (React + TypeScript + Vite, approved STAGE 3.2 A2)

| Layer | Dependency | Justification |
|-------|-----------|---------------|
| Framework | React 18 + TypeScript | Approved baseline, team capability |
| Build tool | Vite | Fast dev, optimized production build |
| Routing | React Router DOM v6 | Declarative, role-based route guards |
| Styling | Tailwind CSS (installed, NOT CDN) | Design system tokens, production-ready |
| Server state | TanStack Query v5 | Cookie-authenticated fetch, caching, retry |
| Forms | React Hook Form + Zod | Schema validation, Zod shared with API types |
| State (ephemeral) | Zustand / React useState | Cart, UI temporary state only |
| Persistent pending journal | idb (IndexedDB wrapper) | Durable pending record before submit |
| Currency | Custom utility (Intl ID) | Rp formatting, strict integer parser |
| Unit testing | Vitest + React Testing Library | Component + utility tests |
| E2E testing | Playwright | Browser E2E at 4 viewports |
| Lint/format | ESLint + Prettier | Code consistency |

6.2 Folder structure

```
frontend/
├── index.html
├── vite.config.ts
├── tsconfig.json
├── tailwind.config.js
├── postcss.config.js
├── src/
│   ├── main.tsx
│   ├── App.tsx
│   ├── routes.tsx
│   ├── design/
│   │   ├── tokens.ts          # Design system color/spacing/radius
│   │   └── theme.ts           # Tailwind theme mapping
│   ├── assets/
│   │   └── logo.jpg           # Local cihuy_logo_321771.jpg
│   ├── api/
│   │   ├── client.ts          # Fetch wrapper with cookie + CSRF
│   │   ├── endpoints.ts       # API operation definitions
│   │   └── schemas.ts         # Zod validation schemas
│   ├── auth/
│   │   ├── cookie.ts          # HttpOnly cookie helpers (read-only from JS)
│   │   ├── csrf.ts            # CSRF token management
│   │   └── session.ts         # Session validation via /api/session
│   ├── components/
│   │   ├── shell/             # AppShell, OwnerSidebar, CashierSidebar, ResponsiveDrawer, Header
│   │   ├── ui/                # Button, CurrencyInput, IntegerInput, FormField, StatusBadge, Alert, Modal, ConfirmationDialog, LoadingSkeleton, EmptyState, ErrorState
│   │   ├── pos/               # ProductCard, QuantityStepper, CartPanel, PaymentMethodSelector, PaymentSummary, PendingRecoveryPanel, Receipt
│   │   ├── owner/             # SummaryCard, DataTable, MobileRecordCard, ReportLayout
│   │   └── layout/            # Responsive grid, page containers
│   ├── features/
│   │   ├── auth/              # Login page, logout action
│   │   ├── shift/             # Buka shift, tutup shift, preview close
│   │   ├── pos/               # Catalog, cart, payment, receipt
│   │   ├── inventory/         # Delivery, stock movement, catalog management
│   │   ├── discrepancy/       # List, detail, approve/reject stock discrepancy
│   │   ├── history/           # Transaction and shift history
│   │   ├── reports/           # Daily/monthly reports
│   │   ├── account/           # Cashier management
│   │   └── backup/            # Backup/recovery UI
│   ├── journal/
│   │   ├── store.ts           # IndexedDB pending journal
│   │   └── types.ts           # Pending transaction record
│   ├── lib/
│   │   ├── currency.ts        # Rupiah format/parse utility
│   │   ├── validation.ts      # Stock quantity validation
│   │   └── utils.ts
│   ├── store/
│   │   ├── cart.ts            # Ephemeral cart state (Zustand/useState)
│   │   └── ui.ts              # UI temporary state
│   ├── types/
│   │   └── index.ts           # Shared TypeScript types
│   └── tests/
│       ├── unit/              # Vitest unit tests
│       └── e2e/               # Playwright E2E tests
```

6.3 State separation

| State Type | Storage | Lifetime | Examples |
|------------|---------|----------|----------|
| Ephemeral UI state | React useState / Zustand | Session only | Cart contents, form input, modal open/close |
| Server-authoritative state | TanStack Query + HttpOnly cookie | Server-controlled | Session validity, shift status, stock levels, transaction results |
| Persistent pending journal | IndexedDB (idb) | Durable until definitive result | Pending transaction records, idempotency key, original payload |

================================================================================
7. BACKEND IMPLEMENTATION PLAN (TASK 06)
================================================================================

7.1 Reuse classification

| Component | Classification | Action |
|-----------|---------------|--------|
| central/service.py business logic | REUSE WITH ADAPTATION | Keep domain logic, adapt transport for cookie auth + JSON root format |
| SQLite database (v3/v4) | REUSE | Keep schema, no data migration |
| 15 JSON endpoints (EP-001 to EP-015) | REUSE WITH ADAPTATION | Expose via fetch(), cookie auth instead of Bearer |
| 5 photo endpoints (EP-016 to EP-020) | REUSE WITH ADAPTATION | Browser file input replaces Android camera |
| Existing Python tests | REUSE | Run as regression against temp DB |
| HTTP transport (ThreadingHTTPServer) | EVALUATE | Keep for dev, evaluate production alternative |
| CORS | NOT NEEDED | Same-origin architecture; Vite dev proxy + production reverse proxy; no cross-origin middleware |
| Auth strategy | ADAPT | Bearer token → HttpOnly Cookie + CSRF |
| UI activities | REBUILD | React + TypeScript components |
| Network layer (CentralWire) | REBUILD | fetch() with cookie + CSRF |
| SharedPreferences | REPLACE | IndexedDB for pending journal, cookie for session |
| QRIS camera | REBUILD | input type="file" + camera web API |
| PDF export | REBUILD | jsPDF / window.print (P1) |
| AndroidManifest/build_demo.py | REMOVE | Not relevant to web |
| Android Java tests | REMOVE | Replace with React tests |

7.2 Backend implementation sequence

1. Verify central/service.py runs on localhost:8765 (loopback)
2. Add /api/session GET (session validation, proposed)
3. Add /api/csrf-token GET (CSRF token, proposed)
4. Add stock_discrepancy table migration v4.1 (PROPOSED, test fixtures only) — required before shift closure flow (F3)
5. Add rejected_uuid metadata migration v4.2 (PROPOSED, test fixtures only) — required before F4 transaction implementation
6. Add /api/stock-discrepancy POST (list, proposed)
7. Add /api/stock-discrepancy/{id} POST (detail/approve/reject, proposed)
8. Adapt all 20 existing endpoints for cookie auth + root-level ok format
9. Add CSRF middleware for state-changing POST requests
10. Run existing Python unittest suite against temp DB as regression

7.3 Proposed schema migrations (test fixtures only, never operational DB)

| Migration | Table | Columns | Prerequisite |
|-----------|-------|---------|--------------|
| v4.1 | stock_discrepancy | id, duty_id, sys_stock_at_audit, phys_stock_at_audit, diff, reason, reporter, reported_at, check_status, checker, checked_at, decision_reason, correction_ref_id, idempotency_key | BUG-10 baseline approved |
| v4.2 | rejected_uuid (extend) | idempotency_key, fingerprint, owner, rejection_status, error_code, rejected_at | Definitive rejection metadata (PROPOSED) |

================================================================================
8. PROPOSED PROJECT STRUCTURE
================================================================================

C:\capstone\cihuy-web\
├── backend/                    # Reserved, no production source changes
├── frontend/                   # React + Vite application (see section 6.2)
├── tests/                      # Test fixtures (temp DB only)
├── docs/                       # All documentation (read-only reference)
├── design/stitch/              # Google Stitch design reference (read-only)
└── IMPLEMENTATION_PLAN.md      # This document

================================================================================
9. DEPENDENCY RECOMMENDATIONS
================================================================================

| Category | Package | Version rationale |
|----------|---------|-------------------|
| Framework | react, react-dom, typescript | Approved baseline |
| Build | vite | Fast dev server, production build |
| Routing | react-router-dom | Role-based route guards |
| Styling | tailwindcss, postcss, autoprefixer | Design system tokens (NOT CDN) |
| Server state | @tanstack/react-query | Cookie auth, caching, retry, mutation |
| Forms | react-hook-form, zod | Schema validation, shared types |
| Persistent journal | idb | IndexedDB wrapper for pending transactions |
| Currency | (custom utility) | No dependency, Intl ID wrapper |
| Testing | vitest, @testing-library/react, jsdom | Unit + component |
| E2E | playwright | Browser E2E at 4 viewports |
| Lint | eslint, prettier | Code consistency |

Do not install dependencies yet (Stage 6 constraint).

================================================================================
10. DESIGN SYSTEM IMPLEMENTATION PLAN (TASK 05)
================================================================================

10.1 Locked visual identity (from dimsum_mentai_cihuy_design_system.md)

| Token | Value | Usage |
|-------|-------|-------|
| Primary | #C0000A | Primary CTAs, active nav, focus rings |
| Primary hover | #A90007 | Button hover states |
| Primary container | #FFEDEA | Primary background accents |
| Surface | #F8F9FA | Canvas background |
| Surface container lowest | #FFFFFF | Elevated cards |
| Border | #E4E4E7 | 1px hairline borders |
| Text | #18181B | Body text |
| Success | #15803D | Success states |
| Warning | #B45309 | Warning states |
| Error | #B91C1C | Error states |
| Info | #0369A1 | Info states |
| Font family | Plus Jakarta Sans | Headlines + body |
| Mono font | Source Code Pro | Transaction codes, shift IDs, receipt refs |
| Button radius | 8px | Buttons and inputs |
| Card radius | 12px | Cards and alert panels |
| Dialog radius | 16px | Modals and login containers |
| Spacing | 4px/8px scale | Layout gutters |
| Touch target | 44px minimum | Interactive elements |

10.2 Reusable components

| Component | Purpose | Used by screens |
|-----------|---------|-----------------|
| AppShell | Layout shell with sidebar/header | All pages |
| OwnerSidebar | Owner navigation | SCR-O-01 to O-18 |
| CashierSidebar | Cashier navigation | SCR-K-01 to K-22 |
| ResponsiveDrawer | Mobile drawer navigation | All mobile views |
| Header | Top contextual header | All pages |
| Button | Primary/secondary actions | All screens |
| CurrencyInput | Rupiah input with formatting | Payment, shift, catalog |
| IntegerInput | Quantity input (field-specific constraints) | Cart, delivery, stock |
| FormField | Labeled input with validation | All forms |
| StatusBadge | Status pills (pending, approved, rejected) | Discrepancy, shift |
| Alert | Error/info/warning messages | All screens |
| SummaryCard | Metric cards | Dashboards |
| DataTable | Data tables | History, reports, catalog |
| MobileRecordCard | Mobile record view | Mobile history |
| Modal | Generic modal wrapper | Confirmation, payment |
| ConfirmationDialog | Destructive action confirmation | Logout, delete, reject |
| LoadingSkeleton | Loading placeholders | All data views |
| EmptyState | Empty data views | Empty cart, history |
| ErrorState | Error states with retry | API failures |
| ProductCard | Product display | Catalog, POS |
| QuantityStepper | Qty increment/decrement | Cart, delivery |
| CartPanel | Cart sidebar/drawer | POS |
| PaymentMethodSelector | Tunai/QRIS/Kombinasi | Payment |
| PaymentSummary | Total, change, breakdown | Payment |
| PendingRecoveryPanel | Pending transaction recovery | SCR-K-13 |
| Receipt | Transaction receipt | SCR-K-14 |
| ReportLayout | Report page layout | SCR-O-15 |

10.3 Asset strategy

- Logo: cihuy_logo_321771.jpg (local, bundled)
- Fonts: Plus Jakarta Sans and Source Code Pro (bundled, evaluate licensing)
- No Tailwind CDN in production
- No temporary Google Stitch image URLs
- Photos: file system server (.local/product_photos/, .local/qris_photos/)

================================================================================
11. ROUTING AND COMPONENT ARCHITECTURE
================================================================================

11.1 Route map

| Route | Component | Role | Auth | Shift State |
|-------|-----------|------|------|-------------|
| /login | LoginPage | Kasir, Owner | Public | n/a |
| /dashboard | DashboardPage | Kasir, Owner | Cookie + CSRF | aktif/tidak aktif |
| /shift/open | OpenShiftPage | Kasir, Owner | Cookie + CSRF | n/a → aktif |
| /shift/close | CloseShiftPage | Kasir, Owner | Cookie + CSRF | aktif |
| /pos | PosPage | Kasir, Owner | Cookie + CSRF | aktif |
| /pos/confirm | ConfirmTransactionModal | Kasir, Owner | Cookie + CSRF | aktif |
| /pos/payment | PaymentPage | Kasir, Owner | Cookie + CSRF | aktif |
| /pos/recovery | PendingRecoveryPage | Kasir, Owner | Cookie + CSRF | n/a |
| /transactions/:id/receipt | ReceiptPage | Kasir, Owner | Cookie + CSRF | n/a |
| /history | HistoryPage | Kasir (own), Owner (all) | Cookie + CSRF | n/a |
| /owner/dashboard | OwnerDashboardPage | Owner | Cookie + CSRF | aktif/tidak aktif |
| /owner/catalog | CatalogPage | Owner | Cookie + CSRF | n/a |
| /owner/catalog/new | ProductFormPage | Owner | Cookie + CSRF | n/a |
| /owner/catalog/:id/edit | ProductFormPage | Owner | Cookie + CSRF | n/a |
| /owner/inventory | InventoryPage | Owner | Cookie + CSRF | n/a |
| /owner/users | AccountPage | Owner | Cookie + CSRF | n/a |
| /owner/corrections | CorrectionsPage | Owner | Cookie + CSRF | n/a |
| /owner/reconciliation | ReconciliationPage | Owner | Cookie + CSRF | n/a |
| /owner/reports | ReportsPage | Owner | Cookie + CSRF | n/a |
| /owner/backup | BackupPage | Owner | Cookie + CSRF | n/a |

11.2 Route guards

- Public: /login
- Authenticated shared: /dashboard, /shift/open, /shift/close, /pos, /pos/payment, /transactions/:id, /history
- Owner-only: /owner/*
- Frontend role guard is UX only; backend enforces final authorization (403)
- Role guard on route: owner-only routes rejected for kasir at frontend (UX), final check at backend

================================================================================
12. API INTEGRATION MAPPING
================================================================================

| Screen ID | Operation | API Endpoint | Method | Auth | Request | Response | Phase |
|-----------|-----------|--------------|--------|------|---------|----------|-------|
| SCR-K-01 | Login | /api/login | POST | Public | {user, password} | {ok: true} | F2 |
| SCR-K-01 | Session validate | /api/session | GET | Cookie | — | {ok: true, role} | F2 |
| SCR-K-02/03 | Dashboard | /api/state | POST | Cookie | {} | {ok: true, stock, role, active, history} | F2 |
| SCR-K-04 | Open shift | /api/open | POST | Cookie | {slot, incoming, physical, float_cash} | {ok: true, stock} | F3 |
| SCR-K-05/06 | Catalog list | /api/catalog | POST | Cookie | {action: "list"} | {ok: true, catalog: [...]} | F3 |
| SCR-K-07 | Confirm | /api/sale | POST | Cookie | {shift, key, confirmed, method, received, items, ...} | {ok: true, stock, change_due, key, total, items} | F4 |
| SCR-K-08/09/10/11 | Payment | /api/sale | POST | Cookie | {shift, key, confirmed, method, received, items, cash_amount, qr_amount, ...} | {ok: true, ...} | F4 |
| SCR-K-12 | Payment confirm | /api/sale | POST | Cookie | Same as payment | {ok: true, ...} | F4 |
| SCR-K-13 | Recovery | /api/state | POST | Cookie | {key} | {ok: true, sale: {...}} | F4 |
| SCR-K-14 | Receipt | /api/state | POST | Cookie | {key} | {ok: true, sale: {...}} | F4 |
| SCR-K-15/16 | QRIS photo | /api/photo-upload | POST (multipart) | Cookie | {sale_key, photo} | {ok: true, photo_ref} | F4 |
| SCR-K-17 | Delivery | /api/delivery | POST | Cookie | {shift, qty, ref} | {ok: true, stock} | F3 |
| SCR-K-18 | Close shift | /api/close | POST | Cookie | {shift, physical, expenses, deposit} | {ok: true, expected, cash_diff, phys_diff} | F3 |
| SCR-K-19 | Preview close | /api/preview-close | POST | Cookie | {shift} | {ok: true, expected, cash_sales, qr_sales, float_cash, expenses, stock} | F3 |
| SCR-K-20 | Selisih Stok/Kas (part of close shift) | /api/close | POST | Cookie | {shift, physical, expenses, deposit} | {ok: true, expected, cash_diff, phys_diff} | F3 |
| SCR-K-21 | History | /api/history | POST | Cookie + CSRF | {action, date?, period?, shift_id?, operator?, payment_method?, status?, limit?, offset?} | {ok: true, items, total, limit, offset, scope} | F6 |
| SCR-K-22 | Logout | /api/logout | POST | Cookie | {} | {} | F1 |
| SCR-O-01/02 | Owner dashboard | /api/report + /api/state | POST | Cookie | {} | {ok: true, report: {...}} | F2 |
| SCR-O-03 | Owner POS | /api/catalog + /api/sale | POST | Cookie | See cashier POS | See cashier POS | F3, F4 |
| SCR-O-04 | Catalog manage | /api/catalog | POST | Cookie | {action: "add|update", ...} | {ok: true, id} | F3 |
| SCR-O-05/06 | Product form | /api/catalog | POST | Cookie | {action: "add|update", ...} | {ok: true, id} | F3 |
| SCR-O-07 | Package composition | /api/package-composition | POST | Cookie | {action: "add", package_id, component_id, quantity} | {ok: true} | F3 |
| SCR-O-08 | Stock movement | /api/stock-movement | POST | Cookie | {limit, offset} | {ok: true, stock_movement: [...]} | F3, F6 |
| SCR-O-09 | Account manage | /api/cashier | POST | Cookie | {action: "list|add|update", ...} | {ok: true} | F1 |
| SCR-O-10 | Correction | /api/correction | POST | Cookie | {action: "add", reference_type, reference_id, reason, act_koreksi, qty_kembali, operation_id} | {ok: true} | F5 |
| SCR-O-11 | Return/refund | /api/correction | POST | Cookie | {action: "add", act_koreksi: "retur", ...} | {ok: true} | F5 |
| SCR-O-12 | QRIS reconciliation | /api/qr-reconciliation | POST | Cookie | {action: "add", period, merchant_qr_total, note} | {ok: true, pos_qr_total, difference} | F6 |
| SCR-O-13 | List discrepancies | /api/stock-discrepancy | POST | Cookie | {action: "list", branch_id, check_status} | {ok: true, discrepancies: [...]} | F5 |
| SCR-O-14 | Approve/reject | /api/stock-discrepancy/{id} | POST | Cookie | {action: "approve|reject", discrepancy_id, decision_reason, idempotency_key} | {ok: true, check_status, correction_id, stock_after} | F5 |
| SCR-O-15 | Reports | /api/report | POST | Cookie | {period, date, shift_id, branch_id} | {ok: true, report: {...}} | F6 |
| SCR-O-16 | Shift history | /api/shift-history | POST | Cookie + CSRF | {date?, period?, shift_id?, operator?, slot?, status?, limit?, offset?} | {ok: true, items, total, limit, offset} | F6 |
| SCR-O-17 | Backup | /api/backup | POST | Cookie + CSRF | {action, backup_path?, target_path?} | {ok: true, backup/list/restore} | F6 |
| SCR-O-18 | Logout | /api/logout | POST | Cookie | {} | {} | F1 |
| SCR-P1-01 | Photo upload | /api/catalog-photo-upload | POST (multipart) | Cookie | {catalog_id, photo} | {ok: true, photo_ref} | F8 |
| SCR-P1-02 | PDF export | — | — | Cookie | — | — | F8 |

================================================================================
13. DATABASE MIGRATION SEQUENCE
================================================================================

| Step | Migration | Table | Columns | Prerequisite | Test Fixture |
|------|-----------|-------|---------|--------------|--------------|
| 1 | v4.1 | stock_discrepancy | id PK, duty_id FK, sys_stock_at_audit, phys_stock_at_audit, diff, reason, reporter, reported_at, check_status, checker, checked_at, decision_reason, correction_ref_id, idempotency_key UNIQUE | BUG-10 baseline approved | Temp DB |
| 2 | v4.2 | rejected_uuid (extend) | idempotency_key, fingerprint, owner, rejection_status, error_code, rejected_at | Definitive rejection metadata (PROPOSED) | Temp DB |

Constraints:
- idempotency_key unique on stock_discrepancy
- duty_id + idempotency_key unique on stock_discrepancy
- Approval + mutasi stok in one SQLite transaction (BEGIN IMMEDIATE)
- Never use or modify Android operational database (.local/plaju-central.sqlite)

================================================================================
14. IMPLEMENTATION PHASES (TASK 09)
================================================================================

14.1 F0 — Environment and Project Foundation

| Attribute | Value |
|-----------|-------|
| Objective | Repository structure, isolated dev database, toolchain, dev proxy, test foundation |
| Prerequisites | None |
| Modules | frontend/ scaffold, backend/ reserved, tests/ fixtures |
| Related FR | — |
| Related screens | — |
| API operations | — |
| Database changes | Temp SQLite DB only |
| Deliverables | Vite + React + TS scaffold, Tailwind config, ESLint/Prettier, Vitest config, dev proxy to localhost:8765 |
| Test requirements | Scaffold builds, lint passes, Vitest can run |
| Acceptance gate | `npm run build` succeeds (no install yet — plan only) |
| Definition of done | Project structure created, configs validated |

14.2 F1 — Backend and Authentication Foundation

| Attribute | Value |
|-----------|-------|
| Objective | Existing backend adaptation, sessions, cookie + CSRF, RBAC, DB migration preparation |
| Prerequisites | F0 |
| Modules | /api/session, /api/csrf-token, cookie auth middleware, CSRF middleware, role guard |
| Related FR | FR-AUTH-001, FR-AUTH-002, FR-AUTH-003, FR-RBAC-001, FR-ACCOUNT-001 |
| Related screens | SCR-K-01, SCR-K-22, SCR-O-01, SCR-O-09, SCR-O-18 |
| API operations | /api/login, /api/logout, /api/session, /api/csrf-token, /api/cashier |
| Database changes | None (read-only verification) |
| Deliverables | Backend running on localhost:8765, cookie auth working, CSRF protection active |
| Test requirements | AT-A-01, AT-A-02, AT-A-03, AT-A-04, AT-A-05, AT-A-06, AT-A-30, AT-I-05 |
| Acceptance gate | Login sets HttpOnly cookie, session validation works, logout revokes |
| Definition of done | Auth flows verified against temp DB |

14.3 F2 — Frontend Foundation

| Attribute | Value |
|-----------|-------|
| Objective | React app shell, shared UI, design tokens, login, role-based navigation, dashboard foundations |
| Prerequisites | F0 (UI foundations); real authenticated integration depends on F1 |
| Modules | AppShell, OwnerSidebar, CashierSidebar, ResponsiveDrawer, Header, design tokens, LoginPage, DashboardPage |
| Related FR | FR-AUTH-001, FR-AUTH-002, FR-DASH-001, FR-DASH-002, BR-CUR-001 |
| Related screens | SCR-K-01, SCR-K-02, SCR-K-03, SCR-O-01, SCR-O-02 |
| API operations | /api/login, /api/session, /api/state |
| Database changes | None |
| Deliverables | Login page, dashboard shells, design token system, currency utility |
| Test requirements | AT-K-01, AT-K-02, AT-O-01, AT-A-20 |
| Acceptance gate | Login redirects to role dashboard, currency formatting consistent |
| Definition of done | Shell + auth UI complete, design tokens applied |

14.4 F3 — Shift, Inventory and Catalog

| Attribute | Value |
|-----------|-------|
| Objective | Shift operations, stock movements, catalog, product management |
| Prerequisites | F1, F2 |
| Modules | OpenShiftPage, CloseShiftPage, PreviewCloseModal, PosPage (catalog view), DeliveryPage, Catalog management, Package composition |
| Related FR | FR-SHIFT-001, FR-SHIFT-002, FR-INV-001, FR-INV-002, FR-CATALOG-001, BR-STOCK-001/002/003, BR-SHIFT-001 |
| Related screens | SCR-K-04, SCR-K-05, SCR-K-06, SCR-K-17, SCR-K-18, SCR-K-19, SCR-O-03, SCR-O-04, SCR-O-05, SCR-O-06, SCR-O-07, SCR-O-08 |
| API operations | /api/open, /api/close, /api/preview-close, /api/catalog, /api/delivery, /api/package-composition, /api/stock-movement |
| Database changes | None (existing tables) |
| Deliverables | Shift open/close, catalog, delivery, product management |
| Test requirements | AT-K-03, AT-K-04, AT-K-05, AT-K-06, AT-K-10, AT-K-11, AT-O-03, AT-O-04, AT-I-02, AT-I-03 |
| Acceptance gate | One active shift per branch, stock non-negative, delivery updates stock |
| Definition of done | Shift and inventory flows verified |

14.5 F4 — POS and Payment

| Attribute | Value |
|-----------|-------|
| Objective | Cart, cash, QRIS, combination, idempotency, pending recovery, receipt, QRIS evidence |
| Prerequisites | F1, F2, F3 |
| Modules | CartPanel, QuantityStepper, PaymentMethodSelector, PaymentSummary, PendingRecoveryPanel, Receipt, QRIS photo upload |
| Related FR | FR-POS-001, FR-POS-002, FR-POS-003, FR-PAY-001, FR-PAY-002, FR-PAY-003, FR-PAY-004, FR-PEND-001, BR-PAY-001/002/003/004, BR-QRIS-001, BR-TXN-001/002/003 |
| Related screens | SCR-K-05 to SCR-K-16, SCR-K-13, SCR-K-14 |
| API operations | /api/sale, /api/state, /api/photo-upload |
| Database changes | None |
| Deliverables | POS cart, payment methods, idempotency, pending recovery, receipt, QRIS photo |
| Test requirements | AT-K-07, AT-K-08, AT-K-09, AT-A-08, AT-A-09, AT-A-10, AT-A-11, AT-A-12, AT-A-13, AT-A-14, AT-A-18, AT-A-19, AT-I-01, AT-I-04, AT-A-26 |
| Acceptance gate | No double transactions, QRIS amount auto = total, combination validated, pending recovery works |
| Definition of done | POS and payment flows verified |

14.6 F5 — Owner Management

| Attribute | Value |
|-----------|-------|
| Objective | Accounts, corrections, returns, stock discrepancy review, backup and recovery |
| Prerequisites | F1, F3, F4 |
| Modules | CorrectionsPage, Returns, Discrepancy list/approve/reject, BackupPage |
| Related FR | FR-CORRECTION-001, FR-RETURN-001, FR-SHIFT-002, FR-BACKUP-001, BR-SHIFT-003/004 |
| Related screens | SCR-O-10, SCR-O-11, SCR-O-13, SCR-O-14, SCR-O-17 |
| API operations | /api/correction, /api/stock-discrepancy, /api/stock-discrepancy/{id} |
| Database changes | stock_discrepancy table (PROPOSED, temp DB) |
| Deliverables | Correction flow, discrepancy approval/rejection, backup UI |
| Test requirements | AT-O-06, AT-A-15, AT-A-16, AT-A-17, AT-A-25, AT-A-27, AT-A-21, AT-A-22 |
| Acceptance gate | Discrepancy approval atomic + idempotent, adjustment = 77 not 80 |
| Definition of done | Owner management flows verified |

14.7 F6 — History, Reports and Reconciliation

| Attribute | Value |
|-----------|-------|
| Objective | Transaction history, shift history, reports, QRIS reconciliation |
| Prerequisites | F1, F3, F4 |
| Modules | HistoryPage, ReportsPage, ReconciliationPage |
| Related FR | FR-HISTORY-001, FR-REPORT-001, FR-RECON-001 |
| Related screens | SCR-K-21, SCR-O-12, SCR-O-15, SCR-O-16 |
| API operations | /api/state, /api/report, /api/qr-reconciliation |
| Database changes | None |
| Deliverables | History, reports, reconciliation |
| Test requirements | AT-O-05, AT-O-07, AT-O-08 |
| Acceptance gate | Reports consistent with database, QRIS reconciliation computed |
| Definition of done | Reporting flows verified |

14.8 F7 — Integration, Responsive and Security Hardening

| Attribute | Value |
|-----------|-------|
| Objective | Browser integration, design fidelity, responsive testing, regression, security, UAT preparation |
| Prerequisites | F1–F6 |
| Modules | E2E tests, visual comparison, security tests, responsive fixes |
| Related FR | NFR-RESP-001, NFR-SEC-001/002/003, NFR-ERR-001, UI-01 |
| Related screens | All |
| API operations | All |
| Database changes | None |
| Deliverables | E2E test suite, visual regression baseline, security hardening |
| Test requirements | All AT scenarios, BUG-01 to BUG-10, UI-01 |
| Acceptance gate | E2E passes at 4 viewports, no security gaps |
| Definition of done | Ready for UAT |

14.9 F8 — Foto Produk dan Ekspor PDF

| Attribute | Value |
|-----------|-------|
| Objective | Product photos and PDF report export |
| Prerequisites | F0–F6 complete; F8 starts after F6 gate; F7 waits for F8 |
| Modules | Product photo management, PDF export |
| Related FR | FR-PHOTO-001, FR-REPORT-002 |
| Related screens | SCR-P1-01, SCR-P1-02 |
| API operations | `/api/catalog-photo-upload`, `/api/catalog-photo-delete`, `/api/catalog-photo-download`, `/api/report/export-pdf` |
| Database changes | None required for `catalog.photo_ref` (existing v7 column); backup/restore file coverage updated |
| Deliverables | Photo upload/replace/delete with placeholder, PDF export with filters/empty/multipage |
| Test requirements | F8_EXECUTION_PLAN.md test matrix; F6 regression, backup/restore, desktop/mobile |
| Acceptance gate | F8 technical closure by 19 Dec 2026 12:00 WIB; F7 starts after F8 |
| Definition of done | F8 technically closed; UAT final/business/academic approval still pending |

14.10 Ringkasan status implementasi (18 Des 2026)

| Fase | Status ringkas | Catatan |
|---|---|---|
| F0–F2 | Selesai sesuai laporan kegiatan | Fondasi, backend/auth, frontend basis |
| F3 — Shift, Inventory and Catalog | Selesai | Termasuk pemeriksaan/rekonsiliasi shift, katalog, stock_mode |
| F3-EXT — Delivery, Inventory read-only, shared_pool, recovery 409 | SIAP COMMIT / FINAL; F3 TECHNICALLY CLOSED setelah verifikasi push | Dokumen: `F3_TECHNICAL_CLOSURE_REPORT.md`; UAT/business/academic approval tetap pending |
| F4 — POS and Payment | RANCANGAN, belum disetujui/dimulai | `F4_EXECUTION_PLAN.md`; OD-EXT-1 pembayaran dan skema v4.2 masih perlu keputusan |
| F5 — Owner Management | IMPLEMENTASI TEKNIS SELESAI / TECHNIS CLOSURE | Approval/reject-recount discrepancy, adjustment, retur/refund, manajemen akun, dan UI Owner; full backend 209/209, F1 integration 59/59, Vitest 150/150, Playwright 137/137, typecheck/lint/build PASS; UAT final dan persetujuan bisnis/akademik pending |
| F6 — History, Reports and Reconciliation | Diterapkan pada feature/f6 (belum UAT final) | Riwayat/detail/shift, laporan F6, rekonsiliasi QRIS manual, bukti QRIS, backup/restore terisolasi; uji backend dan E2E berjalan |
| F7 — Integration, Responsive and Security Hardening | Belum dimulai; menunggu F8 gate | |
| F8 — Foto Produk dan Ekspor PDF | Rencana; implementation menunggu persetujuan eksplisit | Target teknis 19 Des 2026 12.00 WIB; urutan F6 → F8 → F7 |

Ringkasan ini hanya status teknis/buatan; UAT final, persetujuan mitra, dan persetujuan akademik belum. F3 technical closure bukan UAT final. F4 tidak dimulai; rinciannya ada di `F4_EXECUTION_PLAN.md` dan menunggu persetujuan.

P0 completion does not depend on P1 completion.

================================================================================
15. PROTOTYPE LIMITATION REGISTER (TASK 08)
================================================================================

| # | Limitation | Classification | Action |
|---|-----------|---------------|--------|
| 1 | Mockup data and package composition inconsistencies | Must fix during implementation | Use real backend data |
| 2 | Placeholder navigation | Must fix during implementation | Wire to actual routes |
| 3 | Missing validation handlers | Must fix during implementation | Add Zod schemas |
| 4 | Cash payment button active with insufficient amount | Must fix during implementation | Validate received >= total |
| 5 | Combination payment validation incomplete | Must fix during implementation | Validate qr > 0 && qr < total, cash covers sisa |
| 6 | Quantity not limited by available stock | Must fix during implementation | Backend stock check + field-specific quantity constraints |
| 7 | Static transaction and shift detail records | Must fix during implementation | Fetch from /api/state with body {key} |
| 8 | Network errors treated as definitive failure | Must fix during implementation | Distinguish generic error vs definitive rejection |
| 9 | Success states without backend confirmation | Must fix during implementation | Wait for server response |
| 10 | Unsupported partial return or package composition controls | Requires business confirmation | Scope decision needed |
| 11 | Backup restore confirmation not enforced | Must fix during implementation | Add confirmation dialog |
| 12 | Account password wording inconsistent with hashing | Must fix during implementation | Clarify password handling |
| 13 | Mobile layouts displaying incomplete record lists | Requires technical confirmation | Test at 390px/320px |
| 14 | Monthly report charts using daily data | Requires business confirmation | Verify report data source |
| 15 | Missing/incomplete PDF print styling | Optional P1 | P1 feature (F8) |
| 16 | External CDN and temporary asset dependencies | Must fix during implementation | Bundle fonts, use local logo |
| 17 | Prototype logout without session revocation | Must fix during implementation | Call /api/logout, revoke server session |
| 18 | Responsive behavior not verified in real browser | Requires technical confirmation | Playwright at 4 viewports |

Do not copy unsafe demonstration JavaScript into production.

================================================================================
16. TESTING AND VISUAL FIDELITY PLAN (TASK 10)
================================================================================

16.1 Test levels

| Level | Coverage | Tools | Status |
|-------|----------|-------|--------|
| Unit | Currency utility, payment calc, state transition, validation, package composition | Vitest | Planned |
| Backend integration | Auth, RBAC, CSRF, session, idempotency, concurrency, stock, correction, backup | Python unittest (existing) | Existing |
| Frontend integration | Login restore, cart, payment switching, rupiah format, route protection, API error, pending recovery | Vitest + RTL | Planned |
| E2E | Login, buka shift, penjualan, pembayaran, struk, tutup shift, dashboard owner, katalog, koreksi, laporan | Playwright | Planned |
| Visual | Mobile/tablet/desktop, all states | Playwright + screenshot | Planned |
| API contract | Existing + web adapter, cookie auth, CSRF, session | Python + manual | Planned |

16.2 Viewports for visual testing

- 1440px desktop
- 768px tablet
- 390px mobile
- 320px minimum mobile

16.3 Screenshot comparison targets

Login, Owner dashboard, Cashier dashboard, POS catalog, Payment methods, Pending recovery, Open shift, Close shift, Owner catalog, Discrepancy approval, Reports.

16.4 Visual fidelity checks

- Layout fidelity against Stitch HTML
- Typography (Plus Jakarta Sans, Source Code Pro)
- Color tokens (#C0000A primary, #F8F9FA surface, etc.)
- Spacing (4px/8px scale)
- Component geometry (8px/12px/16px radius, 44px touch targets)
- Navigation
- Horizontal overflow (zero on mobile)
- Sticky action accessibility
- Mobile record completeness
- Keyboard and touch interactions

Do not claim visual fidelity PASS based only on code inspection. Record actual evidence during implementation.

16.5 Regression coverage

BUG-01 through BUG-10 and UI-01 preserved from PRD Appendix A. All web implementation status: NOT IMPLEMENTED.

================================================================================
17. SECURITY REQUIREMENTS
================================================================================

| ID | Requirement | Implementation |
|----|-------------|---------------|
| SEC-001 | HttpOnly cookie auth | Set-Cookie with HttpOnly, SameSite=Lax, Secure, Path=/ |
| SEC-002 | Session expiry 12h, refresh restore, logout revoke | /api/session, /api/logout |
| SEC-003 | Server-side RBAC on every owner-only endpoint | Backend checks role, 403 for kasir |
| SEC-004 | CSRF on state-changing POST | X-CSRF-Token header via /api/csrf-token |
| SEC-005 | Rate limiting on login | Mandatory release security requirement; middleware on login endpoint |
| SEC-006 | Input validation on all endpoints | Backend validation, Zod frontend |
| SEC-007 | XSS protection | Mandatory release security requirement; output sanitization, CSP |
| SEC-008 | Upload file validation | Max 5MB, 2048x2048, JPEG/PNG/WebP |
| SEC-009 | HTTPS for production | Reverse proxy |
| SEC-010 | No credentials in pending journal | IndexedDB stores only transaction payload, no tokens |

Network failure does not equal invalid authentication. No session tokens in localStorage/sessionStorage/IndexedDB.

================================================================================
18. RISKS AND DEPENDENCIES
================================================================================

| Risk | Impact | Probability | Mitigation | Status |
|------|--------|-------------|------------|--------|
| BUG-10 operational policy | High | High | Wait for mitra approval, architecture supports recording without locking | PENDING MITRA APPROVAL |
| Business/academic PRD approval | High | High | Wait for dosen + mitra | PENDING ACADEMIC APPROVAL |
| ThreadingHTTPServer production limits | Medium | Medium | Evaluate WAL mode, busy timeout, alternative framework | Pending technical evaluation |
| Backend bind 127.0.0.1 | High | High | Reverse proxy loopback | Mitigated |
| SQLite concurrency | Medium | Medium | WAL mode, busy timeout | Pending evaluation |

Dependencies:
- Backend Python existing (service.py) available and adaptable
- SQLite database available with schema v3/v4
- Android repository available as functional reference
- PROJECT_SCOPE.md and MIGRATION_AUDIT.md v1.1 available

Assumptions:
- Single branch (PLAJU) for v1
- Two shifts (Pagi, Sore), one kasir per shift
- Owner and Kasir only (no Admin role v1)
- Server connection required for transactions (no offline)
- Backend accessible via browser (same-origin only)
- Photos stored on file system server

================================================================================
19. PENDING DECISIONS
================================================================================

| Decision | Status | Keterangan |
|----------|--------|------------|
| Kebijakan operasional BUG-10 (batasan penjualan) | PENDING MITRA APPROVAL | Butuh konfirmasi mitra UMKM |
| Persetujuan bisnis dan akademik PRD v1.2.1 | PENDING ACADEMIC APPROVAL | Butuh dosen pembimbing dan mitra UMKM |
| HTTP framework alternative for production | Pending technical evaluation | Belum diputuskan |
| Rate limiting library | Pending technical evaluation | Belum diputuskan |
| IndexedDB vs localStorage for pending journal | Decided | IndexedDB selected for pending journal |

================================================================================
20. STAGE 7 READINESS GATE
================================================================================

| Criterion | Status | Evidence |
|-----------|--------|----------|
| Documentation complete (PRD, Architecture, DB, API, OpenAPI, Test Strategy, Stitch Brief, Closure Report) | COMPLETE | 12 docs verified |
| Stage 4.2 residual fixes verified | PASS | All 6 fixes validated |
| OPENAPI.yaml validation | PASS | YAML parse, duplicate keys, semantic, refs, operation IDs |
| Security AND condition | PASS | 19 AND blocks, 0 OR blocks |
| BUG-10 arithmetic | PASS | 82 - 5 = 77 |
| Definitive rejection metadata | PASS | Key, fingerprint, owner, status, error code, timestamp |
| API consistency | PASS | API_CONTRACT.md ↔ OPENA3.yaml consistent |
| FR traceability | PASS | 28/28 FR IDs covered |
| Design inventory | COMPLETE | 42/42 entries, design system, logo |
| Design-to-implementation mapping | COMPLETE | All 42 screens mapped with consolidation rules |
| Frontend architecture | PROPOSED | React + TypeScript + Vite, folder structure, deps |
| Backend adaptation plan | PROPOSED | REUSE WITH ADAPTATION, 4 proposed endpoints |
| Implementation phases | PROPOSED | F0–F8 sequence with gates |
| Prototype limitation register | COMPLETE | 18 limitations classified |
| Testing plan | PROPOSED | Unit, integration, E2E, visual at 4 viewports |
| Security requirements | DEFINED | 10 security requirements |
| Risks and dependencies | IDENTIFIED | 8 risks, dependencies listed |
| Pending decisions | IDENTIFIED | 6 decisions pending |

Overall Stage 7 readiness: READY WITH CONDITIONS

Conditions:
1. Business and academic approval of PRD v1.2.1 still pending.
2. BUG-10 operational policy still PENDING MITRA APPROVAL.
3. No implementation has started (Stage 7 not authorized).
4. No npm install, no React initialization, no backend changes, no database mutations performed in Stage 6.

STOP after completing Stage 6. Wait for user authorization before beginning Stage 7 or implementing F0.

================================================================================
21. ADDENDUM — FINAL PRE-UAT REPORT VISUALIZATION (19 Desember 2026)
================================================================================
Scope addendum disetujui pengguna setelah remediasi FIX-01..FIX-05:
- Laporan Owner menampilkan grafik tren penjualan (bruto vs net), perbandingan
  bruto vs net, komposisi pembayaran tunai aktual vs QRIS, top produk terlaris,
  dan jumlah transaksi; data berasal dari `charts` aditif backend F6.
- PDF ReportLab memuat KPI cards, logo/brand, lima grafik, tabel rincian produk,
  tabel koreksi/refund dengan header berulang, wrapping, filter aktif, dan nomor
  halaman; kontrol akses Owner-only dipertahankan.
- Seed demo dan verifier diperbarui untuk audit inventory penutupan seluruh stock
  holder independent (7.300 baris duty_inventory_count) serta kompatibilitas
  view summary pada database v7 existing.
Implementasi dan regression mengikuti gate F7; UAT pengguna nyata tetap pending.