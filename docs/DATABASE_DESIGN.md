# DATABASE_DESIGN.md — Versi 1.4 Draft (F3-EXT + catatan F4 schema v6)

# STAGE 4 — DATABASE DESIGN
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | DATABASE_DESIGN — Dimsum Mentai Cihuy Web POS & Inventory |
| Versi | 1.4 Draft |
| Status | Draft teknis F3-EXT + catatan F4 schema v6 (backend/server.py, 17 Des 2026); migrasi v5→v6 tidak dijalankan pada database operasional |
| Tanggal | 11 Des 2026 |
| Repository target | C:\capstone\cihuy-web |
| File output | C:\capstone\cihuy-web\docs\DATABASE_DESIGN.md |
| Referensi wajib | PROJECT_SCOPE.md (v1.0 Draft), MIGRATION_AUDIT.md (v1.1), PRD.md (v1.2), SYSTEM_ARCHITECTURE.md |
| Pemilik dokumen | Tim pengembang capstone |

Histori revisi:
| Versi | Tanggal | Perubahan | Penulis | Status |
|-------|---------|-----------|---------|--------|
| 1.0 Draft | 11 Des 2026 | Dokumen desain database awal STAGE 4 berdasarkan MIGRATION_AUDIT.md v1.1 dan SYSTEM_ARCHITECTURE.md | Hermes Agent | Draft untuk review |
| 1.2 Draft | 15 Des 2026 | Addendum F3-EXT: kategori, stock_mode, delivery header/detail, audit stok per produk, inventory_balance, marker migrasi, dan ERD target multiproduk | Tim pengembang proyek | Implemented F3-EXT (backend/server.py) |
| 1.3 Draft | 16 Des 2026 | Rekonsiliasi R1 F3-EXT: stock_mode nullable fisik permanen + validasi startup produk aktif, is_internal NOT NULL DEFAULT 0, tanpa rebuild catalog, guard aktivasi katalog + pilihan stock_mode form Owner (create aktif tanpa mode valid ditolak HTTP 400), produk draft/nonaktif boleh NULL | Tim pengembang proyek | Implemented F3-EXT (backend/server.py) |
| 1.4 Draft | 17 Des 2026 | F4: catatan runtime schema v6 (`rejected_uuid`, `sale.idempotency_key`, `sale.fingerprint`), default init 5 bukan F4-ready, migrasi v5→v6 fail-closed, operasional v5/v6 tidak diubah | Tim pengembang proyek | Implemented/dicatat F4 (backend/server.py, backend/schema.py) |

Keterangan status:
| Label | Arti |
|-------|------|
| Existing | Tabel/kolom yang sudah ada di database Android existing |
| PROPOSED | Kolom/tabel yang diusulkan, belum diterapkan |
| Pending approval | Perubahan schema yang menunggu persetujuan |

Catatan: Tidak ada migration dijalankan pada tahap ini. Database existing (.local/plaju-central.sqlite) tidak diubah.
Catatan schema v6 F4:
- Runtime F4/F5 memakai `PRAGMA user_version=6`; kolom/tabel F4: `rejected_uuid`, `sale.idempotency_key`, `sale.fingerprint` (lihat `backend/schema.py`). F6 memakai `PRAGMA user_version=7` dengan marker `f6_schema_marker(revision=1)`; lihat §16.
- `initialize_database` default `user_version=5` bukan F4-ready; deployment F4/F5 harus memakai schema v6 atau menjalankan migrasi v5→v6, deployment F6 memakai v7 atau migrasi v6→v7. Default global tidak diubah karena alasan kompatibilitas.
- Migrasi v5→v6 fail-closed (`MigrationError`); tidak ada penulisan operasional dan tidak ada penyesuaian otomatis.
- F5 memakai v6; approval/reject discrepancy, stock adjustment, retur, dan fungsi Owner telah diimplementasikan pada branch `feature/f5` (`backend/f5.py`, migration v6). UAT final dan persetujuan bisnis/akademik tetap pending.


================================================================================
2. EXISTING SCHEMA INVENTORY
================================================================================

Database SQLite existing (user_version=3; F4 runtime memakai user_version=6 sesuai catatan di atas; default init 5 bukan F4-ready)

Runtime-created tables (tidak ada di file SQL assets .sql, dibuat oleh service.py init()):
| Tabel | Kunci utama | Keterangan | Status |
|-------|-------------|------------|--------|
| rejected_uuid | key (PK) | Tombstone UUID dengan metadata definitive rejection: idempotency key, fingerprint, owner, status, error code, timestamp | Runtime F4 |
| central_migration_v4 | revision (PK) | Marker migrasi v4, source_version | Runtime |
| central_migration_sale | sale_id (PK) | Pelacakan migrasi jualan historis | Runtime |

2.1 Tabel existing (dari file SQL assets + runtime ALTER TABLE)

| Tabel | Kunci utama | Relasi | Keterangan | Status |
|-------|-------------|--------|------------|--------|
| branch | branch_id (PK) | — | Cabang default PLAJU | Existing |
| cashier | user (PK) | — | Akun kasir/owner, role, is_active, salt, hash | Existing |
| catalog | id (PK) | branch_id → branch | Produk, harga, type (eceran/paket), unit, is_active, photo_ref | Existing |
| package_composition | (package_id, component_id) PK | package_id → catalog, component_id → catalog | Resep paket (8 unit stok gabungan) | Existing |
| duty | id (PK) | user → cashier, branch_id → branch | Shift (Pagi/Sore), buka/tutup, saldo kas | Existing |
| sale | id (PK) | duty_id → duty, seller → cashier, branch_id → branch | Transaksi, metode, tunai/qr, qr_photo_ref, status, idempotency_key, fingerprint | Existing + F4 |
| sale.idempotency_key | id (sale) | Idempotency key F4; nullable untuk transaksi lama | Runtime F4 |
| sale.fingerprint | id (sale) | Fingerprint server F4; nullable untuk transaksi lama | Runtime F4 |
| sale_item | (sale_id, catalog_id) PK | sale_id → sale, catalog_id → catalog | Item detail, historical_price, subtotal | Existing |
| stock_movement | id (PK) | branch_id → branch, catalog_id → catalog, actor → cashier | Pergerakan stok (awal/masuk/keluar/penyesuaian), reference_id | Existing |
| delivery | (duty_id, ref) PK | duty_id → duty, receiver → cashier | Kiriman stok | Existing |
| correction | id (PK) | — | Koreksi transaksi/stok, reference_type/reference_id, operation_id | Existing |
| qr_reconciliation | id (PK) | branch_id → branch | Pencocokan QRIS per periode | Existing |
| replay | id (PK) REFERENCES sale(id) | — | Sidik jari + hasil transaksi untuk idempotensi | Existing |
| session | digest (PK) | user → cashier | Session token, expires | Existing |
| site | branch_id (PK) | — | Metadata situs | Existing |

Total: 14 tabel existing + 3 tabel runtime + 1 tabel proposed (stock_discrepancy) = 18 tabel (3 tabel runtime dibuat oleh service.py init(), tidak ada di file SQL assets; stock_discrepancy adalah PROPOSED untuk BUG-10).

Runtime ALTER TABLE columns (service.py init() / migration_v4.py):
| Tabel | Kolom | Tipe | Keterangan |
|-------|-------|------|------------|
| replay | rejected | INTEGER DEFAULT 0 | Tandai UUID yang ditolak secara definitif (AUD-F02) |
| correction | operation_id | TEXT | Idempotency key koreksi (AUD-F06) |
| catalog | photo_ref | TEXT | Referensi path foto produk |
| sale_item | historical_name | TEXT | Snapshot nama produk historis pada waktu transaksi |

2.2 View existing

| View | Keterangan | Status |
|------|------------|--------|
| receipt | Struk transaksi dengan item dan nama historis | Existing |
| stock | Sisa stok gabungan dimsum | Existing |
| summary | Rekap shift (cash_sales, qr_sales, expected, phys_diff, cash_diff) | Existing |

Total: 3 view.

2.3 Trigger existing

| Trigger | Keterangan | Status |
|---------|------------|--------|
| one_open | Satu shift aktif per waktu per cabang | Existing |
| check_stock_non_negative | Stok tidak boleh negatif | Existing |
| check_sale_item_active | Produk harus aktif | Existing |
| revoke_inactive_cashier | Hapus session saat kasir nonaktif | Existing |

Total: 4 trigger.

2.4 Integritas data existing

- Semua operasi dibungkus BEGIN IMMEDIATE (transaksi SQLite).
- PRAGMA foreign_keys=on pada setiap koneksi.
- PRAGMA user_version=3 (upgrade ke v4 oleh service.py init, runtime).
- Stok tidak boleh negatif; satu shift aktif per waktu per cabang.
- Physical FK vs logical reference: Beberapa kolom yang terlihat seperti FK (contoh: sale_item.catalog_id, delivery.duty_id) memiliki constraint REFERENCES pada skema SQL assets, tetapi beberapa referensi (contoh: stock_movement.reference_id, correction.reference_id) adalah logical reference tanpa enforcemen FK di tingkat database. Integritas referensi untuk logical reference dipastikan oleh aplikasi (service.py), bukan oleh constraint database.

================================================================================
3. EXISTING ERD
================================================================================

```mermaid
erDiagram
    branch ||--o{ duty : "cabang memiliki shift"
    branch ||--o{ sale : "cabang memiliki transaksi"
    branch ||--o{ stock_movement : "cabang memiliki pergerakan stok"
    branch ||--o{ catalog : "cabang memiliki produk"
    branch ||--o{ qr_reconciliation : "cabang memiliki rekonsiliasi"
    branch ||--o{ site : "cabang memiliki metadata"

    cashier ||--o{ duty : "kasir memiliki shift"
    cashier ||--o{ sale : "kasir menjual transaksi"
    cashier ||--o{ stock_movement : "kasir menggerakkan stok"
    cashier ||--o{ delivery : "kasir menerima kiriman"
    cashier ||--o{ session : "kasir memiliki session"

    catalog ||--o{ sale_item : "produk ada dalam item transaksi"
    catalog ||--o{ package_composition : "produk sebagai paket"
    catalog ||--o{ package_composition : "produk sebagai komponen"
    catalog ||--o{ stock_movement : "produk memiliki pergerakan stok"

    duty ||--o{ sale : "shift memiliki transaksi"
    duty ||--o{ delivery : "shift memiliki kiriman"

    sale ||--o{ sale_item : "transaksi memiliki item"
    sale ||--o{ replay : "transaksi memiliki sidik jari idempotensi"

    sale_item }o--|| catalog : "item merujuk produk"

    package_composition }o--|| catalog : "paket merujuk produk induk"
    package_composition }o--|| catalog : "komponen merujuk produk"

    delivery }o--|| duty : "kiriman milik shift"
    delivery }o--|| cashier : "kiriman diterima kasir"

    correction }o--|| cashier : "koreksi oleh kasir/owner"

    qr_reconciliation }o--|| branch : "rekonsiliasi milik cabang"

    session }o--|| cashier : "session milik kasir"

    stock_movement }o--|| sale : "pergerakan merujuk transaksi (opsional)"
    stock_movement }o--|| correction : "pergerakan merujuk koreksi (opsional)"
```

Relasi sale_item dan package_composition menggunakan komposit kunci (sale_id, catalog_id) dan (package_id, component_id).

================================================================================
4. TARGET PROPOSED ERD
================================================================================

ERD target adalah perpanjangan dari ERD existing dengan penambahan kolom untuk mendukung BUG-10 dan keamanan session (CSRF). Semua perubahan berstatus PROPOSED.

```mermaid
erDiagram
    branch ||--o{ duty : "cabang memiliki shift"
    branch ||--o{ sale : "cabang memiliki transaksi"
    branch ||--o{ stock_movement : "cabang memiliki pergerakan stok"
    branch ||--o{ catalog : "cabang memiliki produk"
    branch ||--o{ qr_reconciliation : "cabang memiliki rekonsiliasi"
    branch ||--o{ site : "cabang memiliki metadata"

    cashier ||--o{ duty : "kasir memiliki shift"
    cashier ||--o{ sale : "kasir menjual transaksi"
    cashier ||--o{ stock_movement : "kasir menggerakkan stok"
    cashier ||--o{ delivery : "kasir menerima kiriman"
    cashier ||--o{ session : "kasir memiliki session"
    cashier ||--o{ correction : "kasir/owner membuat koreksi"

    catalog ||--o{ sale_item : "produk ada dalam item transaksi"
    catalog ||--o{ package_composition : "produk sebagai paket"
    catalog ||--o{ package_composition : "produk sebagai komponen"
    catalog ||--o{ stock_movement : "produk memiliki pergerakan stok"

    duty ||--o{ sale : "shift memiliki transaksi"
    duty ||--o{ delivery : "shift memiliki kiriman"

    sale ||--o{ sale_item : "transaksi memiliki item"
    sale ||--o{ replay : "transaksi memiliki sidik jari idempotensi"

    sale_item }o--|| catalog : "item merujuk produk"

    package_composition }o--|| catalog : "paket merujuk produk induk"
    package_composition }o--|| catalog : "komponen merujuk produk"

    delivery }o--|| duty : "kiriman milik shift"
    delivery }o--|| cashier : "kiriman diterima kasir"

    correction }o--|| cashier : "koreksi oleh kasir/owner"

    qr_reconciliation }o--|| branch : "rekonsiliasi milik cabang"

    session }o--|| cashier : "session milik kasir"

    stock_movement }o--|| sale : "pergerakan merujuk transaksi (opsional)"
    stock_movement }o--|| correction : "pergerakan merujuk koreksi (opsional)"
```

Perbedaan dengan ERD existing: penambahan kolom adjustment_reason (stock_movement), phys_diff/cash_diff (duty), approval_status (correction), csrf_token (session) — semua PROPOSED.

================================================================================
5. DATA DICTIONARY
================================================================================

5.1 branch

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| branch_id | TEXT | Tidak | Kunci utama cabang, nilai 'PLAJU' | Existing |

5.2 cashier

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| user | TEXT | Tidak | Username, kunci utama | Existing |
| role | TEXT | Tidak | 'owner' atau 'kasir' | Existing |
| is_active | INTEGER | Tidak | 1=aktif, 0=nonaktif | Existing |
| salt | BLOB | Tidak | Salt untuk password hashing | Existing |
| hash | BLOB | Tidak | PBKDF2-HMAC-SHA256 hash | Existing |

5.3 catalog

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| id | INTEGER | Tidak | Kunci utama produk | Existing |
| name | TEXT | Tidak | Nama produk | Existing |
| price | INTEGER | Tidak | Harga dalam rupiah (integer) | Existing |
| type | TEXT | Tidak | 'eceran' atau 'paket' | Existing |
| unit | TEXT | Ya | Satuan produk | Existing |
| branch_id | TEXT | Tidak | FK ke branch | Existing |
| is_active | INTEGER | Tidak | 1=aktif, 0=nonaktif | Existing |
| photo_ref | TEXT | Ya | Referensi path foto produk | Existing |

5.4 package_composition

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| package_id | INTEGER | Tidak | FK ke catalog (paket) | Existing |
| component_id | INTEGER | Tidak | FK ke catalog (komponen) | Existing |
| quantity | INTEGER | Tidak | Jumlah komponen per paket | Existing |

5.5 duty

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| id | INTEGER | Tidak | Kunci utama shift | Existing |
| user | TEXT | Tidak | FK ke cashier | Existing |
| slot | TEXT | Tidak | 'Pagi' atau 'Sore' | Existing |
| opened | INTEGER | Tidak | Timestamp buka shift | Existing |
| sys_open | INTEGER | Ya | Stok sistem pembuka | Existing |
| phys_open | INTEGER | Ya | Stok fisik pembuka (audit) | Existing |
| float_cash | INTEGER | Tidak | Kas pembuka | Existing |
| closed | INTEGER | Ya | Timestamp tutup shift | Existing |
| sys_close | INTEGER | Ya | Stok sistem penutup | Existing |
| phys_close | INTEGER | Ya | Stok fisik penutup (audit) | Existing |
| phys_diff | INTEGER | Ya | Selisih stok (PROPOSED) | PROPOSED |
| cash_diff | INTEGER | Ya | Selisih kas (PROPOSED) | PROPOSED |
| cash_diff_reason | TEXT | Ya | Alasan selisih kas saat tutup shift; hanya terisi bila cash_diff != 0 | Existing (F3-R2) |

5.6 sale

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| id | INTEGER | Tidak | Kunci utama transaksi | Existing |
| duty_id | INTEGER | Tidak | FK ke duty | Existing |
| seller | TEXT | Tidak | FK ke cashier | Existing |
| payment_method | TEXT | Tidak | 'Tunai', 'QRIS', 'Kombinasi' | Existing |
| cash_amount | INTEGER | Tidak | Nominal tunai | Existing |
| qr_amount | INTEGER | Tidak | Nominal QRIS | Existing |
| status | TEXT | Tidak | 'sukses', 'batal', 'pending' | Existing |
| qr_photo_ref | TEXT | Ya | Referensi foto bukti QRIS | Existing |
| branch_id | TEXT | Tidak | FK ke branch | Existing |

5.7 sale_item

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| sale_id | INTEGER | Tidak | FK ke sale (komposit PK) | Existing |
| catalog_id | INTEGER | Tidak | FK ke catalog (komposit PK) | Existing |
| quantity | INTEGER | Tidak | Jumlah item | Existing |
| historical_price | INTEGER | Tidak | Harga saat transaksi (snapshot) | Existing |
| subtotal | INTEGER | Tidak | quantity × historical_price | Existing |

5.8 stock_movement

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| id | INTEGER | Tidak | Kunci utama pergerakan | Existing |
| catalog_id | INTEGER | Tidak | FK ke catalog | Existing |
| type | TEXT | Tidak | 'awal', 'masuk', 'keluar', 'penyesuaian' | Existing |
| quantity | INTEGER | Tidak | Jumlah pergerakan | Existing |
| actor | TEXT | Tidak | FK ke cashier | Existing |
| reference_id | TEXT | Ya | Referensi ke sale atau correction | Existing |
| branch_id | TEXT | Tidak | FK ke branch | Existing |
| adjustment_reason | TEXT | Ya | Alasan penyesuaian stok (BUG-10) | PROPOSED |

5.9 delivery

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| duty_id | INTEGER | Tidak | FK ke duty (komposit PK) | Existing |
| ref | TEXT | Tidak | Referensi kiriman (komposit PK); kiriman baru memakai nomor KRM hasil alokasi F3-ENH-01 | Existing + F3-ENH-01 |
| receiver | TEXT | Tidak | FK ke cashier | Existing |
| qty | INTEGER | Tidak | Jumlah stok masuk | Existing |
| source | TEXT | Ya | Sumber kiriman | Existing |

5.9a delivery_reference_counter / delivery_reference_allocation (F3-ENH-01)

| Tabel/Kolom | Tipe | Keterangan |
|-------|------|------------|
| delivery_reference_counter (branch_id, business_date, next_seq) | PK komposit | Seq terakhir terbit per branch/tanggal bisnis; dinaikkan atomik via UPSERT di BEGIN IMMEDIATE (bukan SELECT MAX+1 tanpa proteksi) |
| delivery_reference_allocation.operation_id | TEXT PK | Identitas operasi stabil dari klien; unik global |
| delivery_reference_allocation.reference | TEXT UNIQUE | Nomor KRM-DDMMYYYY-NN; unik global |
| delivery_reference_allocation (branch_id, business_date, seq) | UNIQUE | Urutan per branch/hari tidak pernah ganda |
| delivery_reference_allocation.operator / shift_id | TEXT / INTEGER FK | Terikat operator terautentikasi dan shift aktif asli saat alokasi |
| delivery_reference_allocation.consumed_at | TEXT nullable | Diisi hanya dalam transaksi yang sama dengan insert delivery+stock_movement |
| delivery_reference_marker | revision=1 | Marker revisi F3-ENH-01 di dalam user_version=5 |

5.10 correction

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| id | INTEGER | Tidak | Kunci utama koreksi | Existing |
| reference_type | TEXT | Tidak | Tipe referensi (sale/stock_movement) | Existing |
| reference_id | TEXT | Tidak | ID referensi | Existing |
| reason | TEXT | Tidak | Alasan koreksi | Existing |
| actor | TEXT | Tidak | FK ke cashier | Existing |
| operation_id | TEXT | Tidak | Idempotency key koreksi | Existing |
| approval_status | TEXT | Ya | 'disetujui', 'ditolak', 'pending' (BUG-10) | PROPOSED |

5.11 qr_reconciliation

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| id | INTEGER | Tidak | Kunci utama rekonsiliasi | Existing |
| branch_id | TEXT | Tidak | FK ke branch | Existing |
| period | TEXT | Tidak | Periode (YYYY-MM) | Existing |
| pos_qr_total | INTEGER | Tidak | Total QRIS dari POS | Existing |
| merchant_qr_total | INTEGER | Tidak | Total QRIS dari merchant | Existing |
| difference | INTEGER | Tidak | Selisih (pos - merchant) | Existing |

5.12 replay

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| id | INTEGER | Tidak | Kunci utama replay | Existing |
| sale_id | INTEGER | Tidak | FK ke sale | Existing |
| fingerprint | TEXT | Tidak | Sidik jari transaksi | Existing |
| result | TEXT | Tidak | Hasil transaksi (JSON) | Existing |
| rejected | INTEGER | Ya | Tandai definitive rejection (default 0) | Runtime (ALTER TABLE) |

5.13 rejected_uuid (runtime-created)

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| key | TEXT | Tidak | UUID tombstone transaksi yang ditolak definitif, PK | Runtime |
| idempotency_key | TEXT | Ya | Idempotency key asli dari transaksi (PROPOSED) | PROPOSED |
| fingerprint | TEXT | Ya | Server-computed fingerprint payload asli (PROPOSED) | PROPOSED |
| owner | TEXT | Ya | Authorized transaction owner (PROPOSED) | PROPOSED |
| rejection_status | TEXT | Ya | Status penolakan definitif (PROPOSED) | PROPOSED |
| error_code | TEXT | Ya | Kode error spesifik untuk definitive rejection (PROPOSED) | PROPOSED |
| rejected_at | INTEGER | Ya | Timestamp penolakan (PROPOSED) | PROPOSED |

5.14 session

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| digest | TEXT | Tidak | Token session hash, kunci utama | Existing |
| user | TEXT | Tidak | FK ke cashier | Existing |
| expires | INTEGER | Tidak | Waktu kedaluwarsa session | Existing |
| csrf_token | TEXT | Ya | Token CSRF proteksi (PROPOSED) | PROPOSED |

5.15 central_migration_v4 (runtime-created)

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| revision | INTEGER | Tidak | Revisi migrasi, PK | Runtime |
| source_version | INTEGER | Tidak | Versi skema sumber | Runtime |

5.16 central_migration_sale (runtime-created)

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| sale_id | TEXT | Tidak | FK ke sale, PK | Runtime |
| price_source | TEXT | Tidak | Sumber harga historis | Runtime |
| ... | ... | ... | Kolom pelacakan migrasi jualan historis | Runtime |

5.17 site

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| branch_id | TEXT | Tidak | FK ke branch, kunci utama | Existing |

5.18 stock_discrepancy (PROPOSED — untuk BUG-10)

| Kolom | Tipe | Nullable | Keterangan | Status |
|-------|------|----------|------------|--------|
| id | INTEGER | Tidak | Primary key | PROPOSED |
| duty_id | INTEGER | Tidak | FK ke duty (shift asal) | PROPOSED |
| sys_stock_at_audit | INTEGER | Tidak | Snapshot stok sistem saat audit | PROPOSED |
| phys_stock_at_audit | INTEGER | Tidak | Snapshot stok fisik saat audit | PROPOSED |
| diff | INTEGER | Tidak | Selisih bertanda (phys - sys) | PROPOSED |
| reason | TEXT | Tidak | Alasan selisih (input kasir) | PROPOSED |
| reporter | TEXT | Tidak | FK ke cashier (pelapor) | PROPOSED |
| reported_at | TEXT | Tidak | Waktu pelaporan | PROPOSED |
| check_status | TEXT | Tidak | 'pending' / 'approved' / 'rejected' | PROPOSED |
| checker | TEXT | Ya | FK ke cashier (pemeriksa owner) | PROPOSED |
| checked_at | TEXT | Ya | Waktu pemeriksaan | PROPOSED |
| decision_reason | TEXT | Ya | Catatan keputusan owner | PROPOSED |
| correction_ref_id | TEXT | Ya | Referensi ke correction/stock_movement | PROPOSED |
| idempotency_key | TEXT | Tidak | Unique operation reference, mencegah duplicate approval | PROPOSED |

================================================================================
6. CONSTRAINT
================================================================================

6.1 Primary key constraint

Semua tabel memiliki primary key yang didefinisikan. Tabel dengan komposit primary key: package_composition (package_id, component_id), sale_item (sale_id, catalog_id), delivery (duty_id, ref).

6.2 Foreign key constraint

- PRAGMA foreign_keys=on diaktifkan.
- Setiap FK merujuk ke primary key tabel induk.
- ON DELETE RESTRICT untuk mencegah penghapusan data yang masih direferensi.

6.3 Check constraint

- cashier.role IN ('owner', 'kasir')
- cashier.is_active IN (0, 1)
- catalog.type IN ('eceran', 'paket')
- catalog.is_active IN (0, 1)
- duty.slot IN ('Pagi', 'Sore')
- sale.payment_method IN ('Tunai', 'QRIS', 'Kombinasi')
- sale.status IN ('sukses', 'batal', 'pending')
- stock_movement.type IN ('awal', 'masuk', 'keluar', 'penyesuaian')
- stock_movement.quantity: untuk type 'keluar', hasil tidak boleh membuat stok negatif

6.4 Unique constraint (ditambah)

- session.digest unique
- replay.sale_id + fingerprint unique (idempotensi)
- correction.operation_id unique (idempotensi koreksi)
- stock_discrepancy.idempotency_key unique (mencegah duplicate approval)
- stock_discrepancy.duty_id + idempotency_key unique (per shift, per operasi)

6.5 Transaction boundary (PROPOSED)

- Approval dan mutasi koreksi harus dalam satu transaksi SQLite (BEGIN IMMEDIATE)
- Jika approval gagal, tidak ada mutasi stok yang dibuat
- Jika mutasi stok gagal, approval tidak ditandai

================================================================================
7. TRIGGER

Semua tabel memiliki primary key yang didefinisikan. Tabel dengan komposit primary key: package_composition (package_id, component_id), sale_item (sale_id, catalog_id), delivery (duty_id, ref).

6.2 Foreign key constraint

- PRAGMA foreign_keys=on diaktifkan.
- Setiap FK merujuk ke primary key tabel induk.
- ON DELETE RESTRICT untuk mencegah penghapusan data yang masih direferensi.

6.3 Check constraint

- cashier.role IN ('owner', 'kasir')
- cashier.is_active IN (0, 1)
- catalog.type IN ('eceran', 'paket')
- catalog.is_active IN (0, 1)
- duty.slot IN ('Pagi', 'Sore')
- sale.payment_method IN ('Tunai', 'QRIS', 'Kombinasi')
- sale.status IN ('sukses', 'batal', 'pending')
- stock_movement.type IN ('awal', 'masuk', 'keluar', 'penyesuaian')
- stock_movement.quantity: untuk type 'keluar', hasil tidak boleh membuat stok negatif

6.4 Unique constraint

- session.digest unique
- replay.sale_id + fingerprint unique (idempotensi)
- correction.operation_id unique (idempotensi koreksi)

================================================================================
7. TRIGGER
================================================================================

| Trigger | Keterangan | Status |
|---------|------------|--------|
| one_open | Mencegah lebih dari satu shift aktif per cabang dalam satu waktu | Existing |
| check_stock_non_negative | Mencegah stok negatif setelah pengurangan | Existing |
| check_sale_item_active | Mencegah transaksi produk yang nonaktif | Existing |
| revoke_inactive_cashier | Hapus session saat kasir ditandai nonaktif | Existing |

Tidak ada trigger baru yang diusukan pada tahap ini (semua PROPOSED diheld untuk implementasi).

================================================================================
8. INDEX
================================================================================

| Tabel | Kolom | Keterangan | Status |
|-------|-------|------------|--------|
| sale | duty_id | Query transaksi per shift | Existing |
| sale_item | sale_id | Query item per transaksi | Existing |
| stock_movement | catalog_id | Query mutasi stok per produk | Existing |
| stock_movement | branch_id | Query mutasi stok per cabang | Existing |
| session | user | Query session per pengguna | Existing |
| session | expires | Query session kedaluwarsa | Existing |
| qr_reconciliation | period | Query rekonsiliasi per periode | Existing |
| duty | user, slot | Query shift per kasir dan slot | Existing |

Tidak ada index baru yang diusulkan pada tahap ini.

================================================================================
9. TRANSACTION BOUNDARIES
================================================================================

| Operasi | Tabel yang terlibat | Keterangan |
|---------|-------------------|------------|
| Login | session | Buat session dalam satu transaksi |
| Buka shift | duty | Buat shift dalam satu transaksi |
| Penjualan (sale) | sale, sale_item, stock_movement | Atomik: transaksi + item + pengurangan stok |
| Tutup shift (close) | duty | Update status shift dalam satu transaksi |
| Delivery | delivery, stock_movement | Atomik: kiriman + penambahan stok |
| Koreksi (correction) | correction, stock_movement | Atomik: koreksi + penyesuaian stok |
| Rekonsiliasi QRIS | qr_reconciliation | Simpan hasil rekonsiliasi |
| Upload foto | catalog / sale | Update referensi foto |

Semua operasi dibungkus BEGIN IMMEDIATE (transaksi SQLite). Stok tidak diperbarui jika transaksi gagal.

================================================================================
10. SCHEMA CHANGES (PROPOSED)
================================================================================

Perubahan schema yang diusulkan untuk mendukung BUG-10 dan keamanan session:

| Tabel | Kolom baru | Tipe | Nullable | Keterangan | Status |
|-------|------------|------|----------|------------|--------|
| stock_movement | adjustment_reason | TEXT | Ya | Alasan penyesuaian stok | PROPOSED |
| duty | phys_diff | INTEGER | Ya | Selisih stok saat tutup shift | PROPOSED |
| duty | cash_diff | INTEGER | Ya | Selisih kas saat tutup shift | PROPOSED |
| correction | approval_status | TEXT | Ya | Status persetujuan owner | PROPOSED |
| session | csrf_token | TEXT | Ya | Token CSRF proteksi | PROPOSED |

Perubahan schema berstatus PROPOSED sampai implementasi disetujui. Tidak ada migration dijalankan pada tahap ini.

================================================================================
11. MIGRATION AND ROLLBACK PLAN
================================================================================

11.1 Migration strategy

- Tidak ada migrasi data untuk web (SQLite tetap sebagai backend storage).
- Jika perubahan schema disetujui, migration dapat dilakukan melalui migration_v4.py atau skrip migrasi baru.
- Migration harus dijalankan pada database QA/testing terlebih dahulu, bukan database operasional Android.

11.2 Rollback strategy

- Backup database sebelum migration.
- Jika migration gagal, restore dari backup.
- Tidak ada rollback otomatis; harus diuji secara manual.

11.3 Compatibility risks

- Skema SQLite user_version=3, upgrade ke v4 di service.py init. Perubahan schema harus dipastikan tidak merusak data existing.
- Beberapa logika masih dihardcode 'PLAJU' (satu cabang). Untuk multi-cabang diperlukan perbaikan (diluar scope v1).

================================================================================
12. BACKUP AND RECOVERY
================================================================================

12.1 Backup

- Backup SQLite file (.local/plaju-central.sqlite) dan file storage folder (.local/product_photos/, .local/qris_photos/) secara terpisah.
- Backup sebelum operasi write massal atau migration.
- Backup dijadwalkan berkala (harian/mingguan).

12.2 Recovery

- Recovery dapat memulihkan ke titik backup terakhir.
- Recovery tidak boleh menyebabkan kehilangan data transaksi yang sudah terkonfirmasi.
- Target kehilangan data dan waktu pemulihan realistis (tidak janjikan nol kehilangan data tanpa mekanisme pendukung).

12.3 Backup security

- Backup dan restore memiliki batas otorisasi yang ketat.
- Hanya owner yang dapat mengakses fungsi backup/recovery.
- Tidak otomatis menjadi endpoint publik.

================================================================================
13. REVISI TERIMPLEMENTASI F3-R2 (DI DALAM user_version=5)
================================================================================

Revisi ini adalah aditif dan transaksional (`BEGIN IMMEDIATE`); nilai historis tidak diubah dan tidak ada reset database.

| Objek | Perubahan |
|---|---|
| `duty.cash_diff_reason` | Kolom `TEXT` nullable; alasan operator bila `cash_diff != 0`, selain itu `NULL`; blank ditolak validasi |
| `summary.cash_diff_reason` | View `summary` dibuat ulang agar kolom di atas terproyeksi ke audit `/api/state` dengan scope owner/pemilik duty |
| `duty_f3_r02_marker` | Tabel marker satu baris `revision=1` untuk revisi F3 di dalam `user_version=5` |
| `one_open`, `delivery_guard` | Trigger dinormalkan ke bentuk kanonis selama penerapan revisi dan divalidasi ternormalisasi pada setiap validasi v5 |

Versi teknis tetap `user_version=5`. `user_version=6` dicadangkan untuk F4 (`rejected_uuid`/v4.2) dan tidak dipakai pada F3-R2.

Startup backend selalu menjalankan upgrade/validasi database yang terpilih sebelum bind. Database v5 lama tanpa marker direvisi secara aditif; database v5 dengan marker tetapi trigger hilang/dummy atau invariant selisih rusak ditolak `MigrationError` (fail-closed). Kegagalan di tengah upgrade rollback utuh. Approval selisih stok dan penyesuaian stok tetap F5; alasan kas-only tidak membuat record `stock_discrepancy`.

================================================================================
14. REVISI TERIMPLEMENTASI F3-ENH-01 NOMOR KIRIMAN OTOMATIS (DI DALAM user_version=5)
================================================================================

Revisi aditif dan transaksional (`BEGIN IMMEDIATE`), tanpa reset atau perubahan record historis. `user_version` tetap 5; `user_version=6` tetap dicadangkan untuk F4.

| Objek | Perubahan |
|---|---|
| `delivery_reference_counter` | Counter seq per (branch_id, business_date); alokasi menaikkan via UPSERT atomik `RETURNING`, bukan `SELECT MAX(seq)+1` tanpa proteksi |
| `delivery_reference_allocation` | Satu baris per `operation_id`; `reference` UNIQUE dan `(branch_id,business_date,seq)` UNIQUE; terikat `operator` + `shift_id`; `consumed_at` hanya terisi bersama insert delivery |
| `delivery_reference_marker` | Tabel marker satu baris `revision=1` untuk revisi F3-ENH-01 di dalam `user_version=5` |

Aturan: tanggal bisnis Asia/Jakarta dari jam server; branch PLAJU; mulai 01 setiap hari bisnis baru; pergantian shift/restart server tidak me-reset urutan; seq > 99 berlanjut 100, 101, ... Referensi manual historis dan `@open` (stok masuk saat buka shift) tidak diubah dan tidak diikutkan penomoran KRM. Alokasi yang belum dikonsumsi boleh diperbarui ke tanggal bisnis baru; alokasi terkonsumsi tidak pernah berubah. Validasi startup v5 kini juga memeriksa marker ENH01, kolom persis kedua tabel baru, tidak ada referensi/seq ganda, counter tidak tertinggal dari alokasi, dan setiap alokasi terkonsumsi memiliki record delivery yang cocok; pelanggaran ditolak fail-closed. Upgrade dari database v5 pra-ENH01, v4 bermarker, dan inisialisasi baru semuanya menerapkan revisi yang sama secara idempoten.

--- Akhir baseline DATABASE_DESIGN.md v1.1; Addendum F3-EXT v1.0 ditambahkan setelah baseline ---

================================================================================
15. TARGET SCHEMA F3-EXT — INVENTORI MULTIPRODUK DAN DELIVERY MULTI-ITEM
================================================================================

Status: IMPLEMENTED F3-EXT pada backend/server.py (revisi 17 Des 2026). Bagian ini memperbarui target proposed ERD pada §4 dan data dictionary delivery pada §5.9. Existing schema inventory dan catatan F3-ENH-01 tetap menjadi catatan struktur sebelum F3-EXT.

15.1 Prinsip kompatibilitas

1. stock_movement tetap menjadi ledger utama perubahan stok; saldo tidak disimpan sebagai angka yang diedit langsung.
2. View stock yang sekarang mengembalikan satu nilai remaining untuk catalog ID 5 dipertahankan sementara sebagai compatibility view untuk fitur lama.
3. F3-EXT menambahkan inventory_balance untuk saldo semua stock holder independent. Ketersediaan produk shared_pool dihitung dari saldo komponen dan package_composition.
4. delivery_reference_counter dan delivery_reference_allocation F3-ENH-01 tetap digunakan. F3-EXT tidak mengganti format atau mekanisme alokasi KRM.
5. delivery lama yang berisi satu qty tidak dihapus. Tabel lama diarsipkan sebagai delivery_legacy, sedangkan delivery baru menjadi header penerimaan.
6. user_version tetap 5 selama F3. Revisi F3-EXT memakai marker aditif tersendiri. user_version=6 tetap dicadangkan untuk F4 sesuai baseline saat ini.

15.2 Target data dictionary

**15.2.1 product_category — tabel baru**

| Kolom | Tipe | Null | Keterangan |
|---|---|---|---|
| id | INTEGER PK | Tidak | ID kategori |
| name | TEXT | Tidak | Nama kategori, unik setelah normalisasi |
| is_active | INTEGER | Tidak | 1 aktif, 0 nonaktif |
| created_at | TEXT | Tidak | Waktu dibuat |

Kategori hanya mengelompokkan produk. Kategori tidak menentukan stock_mode. category_id pada catalog boleh null untuk data historis yang belum diklasifikasikan; produk baru wajib memilih kategori aktif.

**15.2.2 catalog — kolom tambahan**

| Kolom | Tipe target | Null | Keterangan |
|---|---|---|---|
| category_id | INTEGER FK | Ya untuk legacy | FK ke product_category |
| stock_mode | TEXT | Ya (nullable fisik) | independent/shared_pool/untracked; produk aktif wajib terisi nilai valid — ditegakkan validator startup EXT (R1); produk nonaktif boleh NULL |
| is_internal | INTEGER | Tidak | 1 untuk item stok internal yang tidak dijual; default 0 |

Aturan stock_mode:
- independent: catalog memiliki saldo sendiri dari stock_movement.
- shared_pool: produk jual mengambil stok dari komponen package_composition; tidak memiliki saldo mandiri.
- untracked: tidak memiliki saldo dan tidak membuat mutasi ketika dijual.
- is_internal=1: item stock holder internal; tidak ditampilkan sebagai produk POS, tetapi dapat dipilih sebagai detail penerimaan stok.
- Atribut type eceran/paket dipertahankan dan tidak menggantikan stock_mode.

Klasifikasi existing yang diharapkan:
- catalog ID 5 (Stok Gabungan Dimsum): stock_mode=independent, is_internal=1.
- Produk dimsum yang mempunyai komposisi kanonik ke ID 5 sebanyak 8: stock_mode=shared_pool, is_internal=0.
- Produk existing lain wajib diklasifikasikan dari konfigurasi dan histori aktual; jangan otomatis menetapkan untracked bila statusnya tidak diketahui. Migrasi harus berhenti jika ada produk aktif yang belum terklasifikasi.
- Keputusan final pengguna (15 Des 2026): aturan default produk jual non-dimsum (mie ayam chili oil, kopi, chili oil cocolan, air mineral, produk kemasan/prepared lainnya) adalah `untracked` — termasuk Air Mineral, yang pada contoh lama sempat digambarkan independent. `independent` untuk produk jual hanya bila Owner menetapkannya secara eksplisit untuk produk yang dikelola stoknya sendiri.
- Strategi kolom SQLite (kontrak R1, disetujui 16 Des 2026): `stock_mode` ditambahkan nullable secara fisik dan TETAP nullable — tidak ada rebuild tabel catalog dalam activation slice. Kolom diisi klasifikasi eksplisit, lalu validator startup EXT menolak null/di luar enum untuk produk aktif (produk nonaktif boleh NULL). `is_internal` berbeda: INTEGER NOT NULL DEFAULT 0 (default kanonis 0; klasifikasi menetapkan 1 hanya untuk ID 5). ADD COLUMN NOT NULL tanpa DEFAULT non-null tidak valid di SQLite dan dilarang. Handler katalog menegakkan invariant aktivasi (create/aktivasi aktif tanpa stock_mode valid ditolak HTTP 400; draft/nonaktif boleh NULL) dan form katalog Owner menyediakan pemilihan stock_mode ketiga enum tanpa default yang diasumsikan — backend tetap otoritas validasi.

**15.2.3 package_composition — aturan relasi**

Struktur kunci (package_id, component_id) dan quantity tetap dipertahankan. Untuk F3-EXT:
- package_id harus merupakan produk jual stock_mode=shared_pool.
- component_id harus merupakan stock holder stock_mode=independent.
- quantity harus integer positif.
- Komposisi tidak boleh mengarah ke produk untracked, komposisi diri sendiri, atau paket lain.
- Produk shared_pool harus memiliki minimal satu komponen valid sebelum dapat diaktifkan.
- Konfigurasi existing dimsum tetap menggunakan komponen ID 5 dengan quantity 8.
- Validasi canonical existing dipertahankan: handler katalog/komposisi saat ini menolak komponen selain ID 5 dan quantity selain 8 untuk paket dimsum (SHARED_STOCK_ID/QTY di backend/server.py). Generalisasi multi-komponen pada F3-EXT hanya melalui perubahan handler yang dinyatakan eksplisit; tanpa perubahan itu aturan canonical tetap berlaku dan rumus available untuk satu komponen tetap benar.

**15.2.4 delivery_legacy — arsip tabel lama**

Tabel ini merupakan hasil rename dari tabel delivery lama yang memiliki kolom qty tunggal. Semua row lama dipertahankan read-only untuk audit/migrasi. Tabel ini tidak digunakan untuk penerimaan baru dan tidak dihitung sebagai ledger stok; saldo tetap berasal dari stock_movement.

**15.2.5 delivery — header penerimaan baru**

Primary key tetap (duty_id, ref) untuk mempertahankan identitas shift dan nomor referensi.

| Kolom | Tipe | Null | Keterangan |
|---|---|---|---|
| duty_id | INTEGER FK | Tidak | FK ke duty |
| ref | TEXT | Tidak | Nomor KRM; PK komposit bersama duty_id |
| receiver | TEXT FK | Tidak | Operator penerima |
| source | TEXT | Ya | Sumber kiriman |
| received_at | TEXT | Tidak | Waktu penerimaan |
| operation_id | TEXT FK/UNIQUE | Ya untuk legacy | FK ke delivery_reference_allocation.operation_id; null hanya untuk data historis atau @open legacy |
| payload_fingerprint | TEXT | Ya untuk legacy | Fingerprint kanonis payload penerimaan; wajib untuk KRM baru |
| note | TEXT | Ya | Catatan penerimaan |

Satu allocation hanya boleh menghasilkan maksimal satu delivery. KRM baru wajib memiliki operation_id dan payload_fingerprint. Header legacy hasil backfill boleh memiliki operation_id null.

**15.2.6 delivery_item — detail penerimaan baru**

Primary key: (duty_id, ref, catalog_id). Foreign key komposit (duty_id, ref) menuju delivery.

| Kolom | Tipe | Null | Keterangan |
|---|---|---|---|
| duty_id | INTEGER | Tidak | Bagian FK komposit ke delivery |
| ref | TEXT | Tidak | Bagian FK komposit ke delivery |
| catalog_id | INTEGER FK | Tidak | Item stock holder independent yang diterima |
| quantity | INTEGER | Tidak | Jumlah positif dalam satuan katalog |
| historical_name | TEXT | Tidak | Snapshot nama saat diterima |
| unit_snapshot | TEXT | Tidak | Snapshot satuan saat diterima |
| stock_movement_id | INTEGER FK/UNIQUE | Ya untuk histori | Mutasi masuk yang dihasilkan; wajib pada penerimaan baru |

Satu produk hanya boleh muncul sekali pada satu KRM. Duplikasi catalog_id pada payload ditolak backend; UI menggabungkan baris produk yang sama sebelum submit. Untuk row historis, stock_movement_id boleh null jika hubungan satu-ke-satu tidak dapat dibuktikan secara unik. Untuk row baru, aplikasi wajib membuat dan menghubungkan tepat satu stock_movement bertipe masuk.

**15.2.7 duty_inventory_count — audit stok per item**

| Kolom | Tipe | Null | Keterangan |
|---|---|---|---|
| id | INTEGER PK | Tidak | ID audit |
| duty_id | INTEGER FK | Tidak | Shift yang diaudit |
| catalog_id | INTEGER FK | Tidak | Stock holder independent |
| stage | TEXT | Tidak | open atau close |
| system_quantity | INTEGER | Tidak | Snapshot saldo sistem |
| physical_quantity | INTEGER | Tidak | Hasil hitung fisik |
| difference | INTEGER | Tidak | physical_quantity - system_quantity |
| reason | TEXT | Ya | Alasan selisih |
| counted_by | TEXT FK | Tidak | Operator penghitung |
| counted_at | TEXT | Tidak | Waktu hitung |

Unique: (duty_id, catalog_id, stage). Audit hanya mencakup stock holder independent, termasuk item internal ID 5. Produk shared_pool dihitung melalui komponen dan tidak diaudit sebagai saldo mandiri; untracked dikecualikan.

**15.2.8 stock_discrepancy — perluasan untuk audit multi-item**

Pertahankan seluruh kolom existing. Tambahkan:
- catalog_id INTEGER REFERENCES catalog(id), diisi ID 5 untuk seluruh row historis.
- inventory_count_id INTEGER REFERENCES duty_inventory_count(id), nullable untuk row historis yang belum dapat dipetakan.
- anchor_physical INTEGER, anchor_book_stock INTEGER: jangkar kasus aktif (observasi fisik terakhir dan book_stock saat itu); diperbarui hanya oleh pemeriksaan baru, bukan oleh penjualan/penerimaan.
- case_version INTEGER NOT NULL DEFAULT 1: versi anchor untuk stale protection approval F5 (§15.8); naik setiap anchor atau status kasus berubah.
- resolved_by TEXT, resolved_at TEXT, resolution_reason TEXT: identitas/waktu/alasan keputusan Owner (approve/reject/recount) untuk audit trail; nullable selama kasus aktif.

Satu kasus aktif per katalog dijamin database (model A final D1): `CREATE UNIQUE INDEX one_active_discrepancy_per_catalog ON stock_discrepancy(catalog_id) WHERE check_status IN ('pending','recount_required')`. Transisi status untuk kasus EXT: `pending` <-> `recount_required`, lalu tertutup sebagai `approved` atau `reconciled_without_adjustment`; nilai legacy `rejected` tetap terbaca untuk row historis tetapi tidak dipakai untuk kasus EXT baru. Validator v5/F3-EXT wajib menerima status lifecycle ini untuk row bermarker EXT (daftar status lama pending/approved/rejected tetap diterima untuk row historis).

Setiap temuan selisih baru harus mengidentifikasi catalog_id dan catatan audit sumber. Beberapa produk yang berselisih pada satu penutupan shift menghasilkan satu temuan per produk. Approval owner tetap menggunakan mekanisme existing dan tidak boleh membuat mutasi stok ganda. Untuk row EXT, `sys_stock_at_audit` disimpan sebagai basis banding auditnya (`projected_physical` saat pemeriksaan, §15.3a) sehingga invariant existing `diff = phys_stock_at_audit - sys_stock_at_audit` tetap berlaku persis; `book_stock` saat itu tidak disimpan pada row discrepancy (dapat diturunkan dari ledger + `pending_delta` sebelum/sesudah sesuai kebutuhan inspeksi F5).

Karena validator v5 saat ini memeriksa himpunan kolom stock_discrepancy secara exact, implementasi F3-EXT wajib memperbarui _validate_v5 secara eksplisit berdasarkan marker revisi. Jangan menambahkan kolom lalu membiarkan validator lama menolak database pada startup.

15.3 View dan perhitungan inventori

**stock (legacy compatibility view)**
- Tetap menghasilkan satu row remaining untuk catalog ID 5 selama masa transisi.
- Dipakai hanya oleh kode/halaman yang belum dimigrasikan.
- Tidak menjadi sumber saldo umum setelah seluruh alur menggunakan inventory_balance.

**inventory_balance (view baru)**
- Satu row per catalog dengan stock_mode=independent.
- system_quantity = SUM(stock_movement) dengan aturan tanda yang sama persis seperti ledger/view existing: tipe `awal`/`masuk` menambah, tipe selainnya (`keluar`, `penyesuaian`) mengurangi sebesar quantity yang tercatat (CASE yang sama dengan view `stock` existing — jangan menafsirkan ulang tanda `penyesuaian` secara berbeda).
- Item tanpa mutasi memiliki saldo 0.
- View ini mencakup item internal dan produk Independent yang dapat dijual.

15.3a Stok aman saat discrepancy pending (keputusan final pengguna)

Dihitung server per stock holder independent dari ledger dan `stock_discrepancy`:

```
book_stock          = inventory_balance.system_quantity
anchor_physical     = observasi fisik terakhir pada kasus aktif katalog ini
anchor_book_stock   = book_stock saat anchor dibuat
projected_physical  = anchor_physical + (book_stock - anchor_book_stock)
pending_delta       = projected_physical - book_stock
                      (= anchor_physical - anchor_book_stock)
safe_available      = max(0, min(book_stock, projected_physical))
```
Tanpa kasus aktif: projected_physical = book_stock dan pending_delta = 0.

- Penjualan independent divalidasi terhadap `safe_available`; shared_pool memakai `safe_available` komponen (kebutuhan diagregasi per transaksi). `available_quantity` pada EP-NEW-007 untuk holder independent yang dapat dijual adalah `safe_available`, bersama field informasional `book_stock`, `pending_delta`, `projected_physical`.
- Penerimaan KRM/penjualan mengubah `book_stock` via ledger dan tidak mengubah anchor maupun `pending_delta` (projected bergerak sebesar mutasi yang sama). `pending_delta` berubah hanya pada pemeriksaan (anchor diperbarui) atau penyelesaian kasus (§15.8).
- Pemeriksaan fisik berikutnya (buka atau tutup) membandingkan fisik terhadap `projected_physical` dan memperbarui anchor kasus aktif yang sama; `duty_inventory_count.system_quantity` menyimpan projected_physical pada saat audit itu; `difference = physical_quantity - system_quantity` untuk observasi tersebut. Tidak ada kasus kedua dibuat selama kasus aktif. Fisik == book_stock menutup kasus sebagai `reconciled_without_adjustment`; fisik == projected mempertahankan kasus pending dengan anchor baru; berbeda dari keduanya memperbarui anchor. Dengan demikian discrepancy lama tidak pernah terhitung dua kali. Backfill historis memakai snapshot `duty.sys_open/phys_open/sys_close/phys_close` existing sebagai observasi awal kasusnya.
- Invariant stok tidak negatif berlaku pada `book_stock` hasil ledger untuk insert baru; `safe_available` tidak pernah negatif karena di-clamp max(0, ...).

**available quantity**
- Independent yang dapat dijual: `safe_available` (§15.3a) — sama dengan system_quantity bila tidak ada discrepancy pending.
- Shared Pool: minimum dari floor(safe_available komponen / quantity komposisi) untuk seluruh komponen.
- Paket shared_pool hanya tersedia/terjual bila seluruh komponen wajib ada, aktif, dan berstock_mode independent. Bila ada komponen nonaktif/tidak ditemukan/tidak valid, available=0 dan can_sell=false; saldo ledger komponen tetap dipertahankan dan produk nonaktif tetap ditampilkan untuk audit. Reaktivasi seluruh komponen memulihkan available sesuai formula.
- Untracked: null/tidak ditampilkan.
- Item internal: tidak dapat dijual walaupun memiliki system_quantity.

Perhitungan shared_pool dilakukan dari inventory_balance + package_composition pada backend agar validasi POS dan tampilan inventori menggunakan rumus yang sama.

15.4 Target ERD F3-EXT

```mermaid
erDiagram
    branch ||--o{ duty : has
    branch ||--o{ catalog : owns
    branch ||--o{ sale : records
    branch ||--o{ stock_movement : records

    product_category ||--o{ catalog : groups

    cashier ||--o{ duty : operates
    cashier ||--o{ sale : sells
    cashier ||--o{ delivery : receives
    cashier ||--o{ stock_movement : performs

    duty ||--o{ sale : contains
    duty ||--o{ delivery : receives
    duty ||--o{ duty_inventory_count : audits

    delivery_reference_allocation ||--o| delivery : allocates
    delivery ||--|{ delivery_item : contains
    catalog ||--o{ delivery_item : received_product
    stock_movement o|..o| delivery_item : linked_movement

    catalog ||--o{ stock_movement : has_balance
    catalog ||--o{ sale_item : sold_as
    sale ||--|{ sale_item : contains

    catalog ||--o{ package_composition : package
    catalog ||--o{ package_composition : component

    catalog ||--o{ duty_inventory_count : counted
    duty_inventory_count o|..o| stock_discrepancy : may_create
    catalog ||--o{ stock_discrepancy : identifies
```

Catatan ERD:
- Mode inventori adalah atribut `catalog.stock_mode` (independent/shared_pool/untracked), bukan entitas/tabel terpisah. Relasi product->inventory mode dengan demikian adalah atribut produk itu sendiri, dan `package_composition` menghubungkan produk shared_pool ke stock holder independent-nya.
- Relasi penjualan tergambar melalui `sale ||--|{ sale_item` dan `catalog ||--o{ sale_item`: satu transaksi keranjang dapat mencampur baris shared_pool dan untracked; dampak stok ditentukan `stock_mode` tiap katalog, bukan tabel baru.
- Relasi stock_movement ke delivery_item bersifat opsional (o|..o|): hanya detail penerimaan baru yang wajib memiliki movement; movement lain (awal/keluar/penyesuaian) tidak memiliki delivery_item. Serupa, satu `duty_inventory_count` hanya menghasilkan `stock_discrepancy` bila selisihnya bukan nol.
- delivery_legacy adalah arsip tabel lama, bukan bagian alur tulis baru.
- Relasi stock_movement ke delivery_item boleh null hanya untuk data historis yang tidak dapat dipetakan secara pasti; detail penerimaan baru wajib memiliki movement.
- delivery_reference_allocation tetap menyimpan urutan nomor KRM dan consumed_at.
- package_composition menghubungkan produk jual shared_pool dengan komponen stock holder independent.

15.5 Invariant database dan transaksi

1. Satu KRM mempunyai minimal satu detail.
2. Setiap detail KRM menunjuk catalog yang stock_mode=independent.
3. Satu delivery_item baru menghasilkan tepat satu stock_movement masuk.
4. Satu stock_movement penerimaan baru ditautkan ke maksimal satu delivery_item.
5. Header, detail, stock_movement, dan consumed_at alokasi disimpan dalam satu BEGIN IMMEDIATE.
6. Kegagalan satu detail me-rollback seluruh penerimaan.
7. operation_id unik; payload_fingerprint dihitung server dari payload kanonis, bukan dipercaya dari klien.
8. Stok tidak boleh negatif untuk setiap stock holder independent.
9. Sale shared_pool menghasilkan mutasi keluar pada seluruh komponen sesuai quantity komposisi.
10. Sale untracked tidak menghasilkan stock_movement.
11. Stok tidak disesuaikan otomatis oleh proses audit fisik.
12. Stock_discrepancy baru harus menunjuk catalog_id dan audit item yang sesuai.
13. Maksimal satu kasus discrepancy aktif (`pending`/`recount_required`) per catalog_id, ditegakkan unique partial index (§15.2.8); pemeriksaan selama kasus aktif hanya memperbarui anchor kasus yang sama.

15.6 Rencana migrasi aditif

Migrasi dilakukan dalam satu transaksi yang dapat rollback; backup database wajib tersedia sebelum cutover.

1. Preflight: inventarisasi semua catalog, package_composition, delivery, stock_movement, duty, dan stock_discrepancy. Pastikan seluruh produk aktif dapat diklasifikasikan.
2. Tambahkan product_category dan kolom catalog.category_id, stock_mode (nullable fisik — kontrak R1), is_internal (INTEGER NOT NULL DEFAULT 0). Klasifikasikan ID 5 sebagai internal independent; produk dimsum dengan komposisi kanonik ID 5 x 8 sebagai shared_pool; produk jual non-dimsum lain sebagai untracked (keputusan final §15.2.2). Produk lain yang dimaksudkan tracked harus mendapat penetapan Owner eksplisit. Validasi startup menolak stock_mode null/di luar enum untuk produk aktif. Kontrak R1: stock_mode tetap nullable fisik tanpa rebuild catalog dalam activation slice; validator startup EXT menolak NULL/di luar enum untuk produk aktif (nonaktif boleh NULL); handler katalog menolak create/aktivasi aktif tanpa mode valid (HTTP 400) dan form Owner menyediakan pemilihan stock_mode ketiga enum — ADD COLUMN NOT NULL tanpa DEFAULT dilarang.
3. Rename tabel delivery lama menjadi delivery_legacy; pertahankan semua row dan constraint historis. CATATAN URUTAN TRIGGER (terbukti pada simulasi SQLite): trigger `delivery_guard` ikut berpindah ke `delivery_legacy` pada rename, dan namanya tidak dapat dipakai dua kali. Karena itu langkah 4-5 wajib dikerjakan sebelum guard baru dipasang (lihat langkah 9).
4. Buat tabel delivery header baru dan delivery_item TANPA trigger delivery_guard terlebih dahulu.
5. Backfill setiap row delivery_legacy menjadi satu header dan satu detail catalog ID 5 dengan quantity = qty lama. Jangan membuat stock_movement baru karena ledger lama sudah ada. Untuk row era ENH-01 yang allocation-nya consumed dan cocok (ref+receiver+duty), isi `operation_id` header dari allocation tersebut; fingerprint tetap null untuk legacy. Header `@open` hasil backfill ber-operation_id null + detail ID 5 — dan setelah cutover, proses `@open` pada buka shift menghasilkan bentuk header+detail yang sama. Memasang `delivery_guard` sebelum backfill selesai dilarang: insert histori untuk duty yang sudah tutup akan ABORT.
6. Hubungkan stock_movement_id historis hanya bila relasi dapat dibuktikan unik; selain itu biarkan null dan pertahankan arsip.
7. Buat duty_inventory_count. Backfill audit ID 5 dari sys_open/phys_open dan sys_close/phys_close yang tersedia pada duty lama.
8. Tambahkan catalog_id dan inventory_count_id ke stock_discrepancy. Backfill catalog_id=5; tautkan audit jika cocok.
9. Buat inventory_balance, perbarui trigger stok non-negatif menjadi berbasis catalog stock holder (bukan nama katalog), pasang `delivery_guard` baru pada delivery header SETELAH backfill selesai (guard lama telah ikut ter-rename ke delivery_legacy pada langkah 3 dan harus dibuang/diganti secara sadar), endpoint, dan validator _validate_v5 (required tables kini mencakup delivery_legacy, product_category, delivery_item, duty_inventory_count, f3_ext_marker; query consumed-allocation-vs-delivery membaca header baru).
10. Buat marker f3_ext_marker revision=1. user_version tetap 5.
11. Jalankan foreign_key_check, integrity_check, validasi marker, verifikasi jumlah header/detail, serta rekonsiliasi saldo per catalog_id.
12. Cutover hanya jika seluruh pemeriksaan lulus. Kegagalan harus rollback utuh dan backend fail-closed.

Migrasi tidak boleh:
- Menghapus delivery_legacy atau referensi @open.
- Mengubah nomor KRM historis.
- Menambah stock_movement untuk row historis yang sudah tercatat.
- Mengubah saldo hanya karena perubahan bentuk tabel.
- Mengklasifikasikan produk yang tidak diketahui secara diam-diam sebagai untracked.

15.7 Regression gate

- Saldo catalog ID 5 sebelum dan sesudah migrasi identik.
- Jumlah delivery lama sama dengan jumlah header hasil backfill.
- Jumlah detail hasil backfill sama dengan jumlah delivery_legacy.
- Tidak ada detail baru tanpa movement.
- Tidak ada movement historis yang digandakan.
- Penjualan paket dimsum tetap mengurangi 8 pcs per paket.
- Fitur transaksi, QRIS, shift, laporan, koreksi, foto produk, dan nomor KRM F3-ENH-01 tetap lulus regression.
- Database v5 pra-F3-EXT dapat di-upgrade; database v5 dengan marker tidak valid harus ditolak fail-closed.

--- Akhir Addendum F3-EXT DATABASE DESIGN ---

15.8 Dependensi F5 (keputusan final pengguna)

Baseline dan `backend/schema.py` telah menetapkan approval selisih stok dan penyesuaian stok tetap F5. F3-EXT tidak memindahkannya secara diam-diam:

- F3-EXT menyediakan: `duty_inventory_count` per holder pada buka/tutup, `stock_discrepancy` per item berstatus pending, perhitungan `pending_delta`/`projected_physical`/`safe_available` (§15.3a), dan visibilitas pending bagi Owner.
- F5 menyediakan: keputusan verifikasi Owner yang menerapkan koreksi (stock_movement `penyesuaian` yang tercatat sebagai histori), penyelesaian `pending_delta` pada saat koreksi diterapkan, dan inspeksi lanjutan. Tidak ada mutasi penyesuaian otomatis di F3-EXT.
- Konsekuensi ledger penyelesaian F5 (model A final D1-D3, per holder): `pending_delta` adalah delta turunan dari satu kasus aktif (§15.3a). APPROVE (hanya dari `pending`, mengikat `case_version` yang dilihat Owner; versi usang -> 409 stale tanpa movement): tepat satu movement `penyesuaian` yang efek ledgernya = `pending_delta` efektif terbaru, bersama status `approved` (+ resolved_by/at/reason, case_version naik) dalam satu transaksi; `book_stock` menjadi sama dengan `projected_physical` sebelum approval dan `pending_delta` menjadi 0. Dua Owner bersamaan: yang pertama menang, berikutnya 409. REJECT: tidak ada movement; status -> `recount_required` (resolved_by/at/reason tercatat sebagai keputusan penolakan), kasus TIDAK ditutup, anchor/`pending_delta`/`safe_available` tidak meningkat. Recount sesudah reject: fisik == book_stock -> tutup `reconciled_without_adjustment` tanpa movement; fisik == projected_physical -> kembali `pending` dengan anchor baru untuk diajukan ulang; berbeda dari keduanya -> anchor diperbarui, kembali `pending`; histori audit lama immutable dalam semua jalur. Contoh: book 100, fisik 90 -> kasus pending -10 (anchor 90/100), projected 90, safe 90. Jual 10 -> book 90, anchor tetap, projected 80, safe 80 (fisik aktual 80). Audit fisik 85 -> anchor baru 85/90, pending_delta -5, projected 85. Approve -> movement -5, book 85, kasus approved, projected tetap 85.
- Selama koreksi belum diterapkan F5, `safe_available` terus membatasi penjualan secara konservatif (§15.3a); penjualan tidak berhenti hanya karena discrepancy pending.

================================================================================
16. REVISI TERIMPLEMENTASI F6 — RIWAYAT, LAPORAN, QRIS, BUKTI, BACKUP
================================================================================

Status: IMPLEMENTED F6 pada backend/f6.py, backend/schema.py dan
backend/server.py (cabang feature/f6). Versi teknis database menjadi
`PRAGMA user_version=7` dengan marker `f6_schema_marker(revision=1)`.
Migrasi tetap aditif, transaksional dan fail-closed; data historis tidak
dihapus dan database operasional tidak disentuh oleh test.

16.1 Versi dan marker

- `user_version=7` adalah versi teknis F6. `user_version=6` tetap dipakai
  sebagai versi F4/F5; upgrade 6→7 menerapkan `_apply_f6_extension` lalu
  `_validate_f6`, dan menulis versi 7 terakhir.
- `f6_schema_marker` satu baris `revision=1` menandakan revisi F6 diterapkan.
  Marker ditulis terakhir setelah validasi; kegagalan validasi me-rollback
  seluruh transaksi sehingga marker tidak pernah terlihat pada state parsial.
- Upgrade v5→v6→v7 dan startup ulang v7 idempotent; `user_version=7` tidak
  menambah baris data dan tidak mengganti rekonsiliasi lama.

16.2 Tabel/baris baru F6

| Objek | Definisi | Keterangan |
|-------|----------|------------|
| `qr_reconciliation` (baru/legacy) | id PK, branch_id default PLAJU, period YYYY-MM, pos_qr_total >= 0, merchant_qr_total >= 0, difference = pos - merchant, note nullable, created_by/updated_by TEXT, created_at/updated_at TEXT, UNIQUE(branch_id,period) | Rekonsiliasi manual POS vs merchant; satu baris per cabang/periode. Tabel legacy dari MVP dibuat ulang dengan kolom audit bila belum ada; bila sudah ada, kolom audit ditambahkan dan baris lama di-backfill `sistem` + `created_at`. |
| `qr_reconciliation_event` | id PK, reconciliation_id FK cascade, action ('add'/'update'), actor, event_at, pos_qr_total, merchant_qr_total, difference, note | Audit trail setiap simpan; event tidak dapat diubah/dihapus oleh endpoint F6. |
| `qr_payment_evidence` | sale_id PK FK sale cascade, photo_ref UNIQUE, original_name, content_type, size_bytes > 0, sha256 64 char, uploaded_by, uploaded_at, review_status ('menunggu'/'disetujui'/'ditolak'), reviewed_by/reviewed_at nullable | Bukti QRIS/kombinasi terhubung ke `sale_id` yang sudah tercatat. Foto disimpan di luar database dengan path aman; metadata sha256 dan ukuran menjadi integritas referensi. |
| `f6_schema_marker` | revision integer PK check=1 | Marker revisi F6. |

16.3 Kolom yang ditambahkan pada tabel legacy

- `qr_reconciliation.created_by`, `updated_by`, `updated_at` ditambahkan secara
  fizik (`ALTER TABLE ADD COLUMN`) hanya bila belum ada; tidak ada rebuild tabel.
- `sale.qr_photo_ref` sudah ada dari F4; F6 mengisi relasinya ke
  `qr_payment_evidence.sale_id` saat upload dan tidak mengubah kolom transaksi lain.
- Tidak ada perubahan pada `sale`, `sale_item`, `correction`, `correction_item`,
  `stock_movement` atau `duty` oleh migrasi F6; laporan hanya membaca snapshot
  historis dan ledger tersebut.

16.4 Aturan integritas dan fail-closed

- `difference` harus sama dengan `pos_qr_total - merchant_qr_total`; period
  harus format `YYYY-MM`; `qr_payment_evidence` harus memiliki sha256 64
  karakter, ukuran > 0 dan content type `image/*`.
- `qr_reconciliation_event` wajib terikat ke rekonsiliasi; validasi startup
  memeriksa marker, kolom, invariant selisih, periode, metadata bukti,
  `foreign_key_check` dan `integrity_check`.
- Kegagalan migrasi/validasi menolak startup (HTTP 503/409 sesuai endpoint)
  dan tidak menulis state parsial. Upgrade dari v5 pra-F6, v6, dan fresh v7
  mengikuti jalur yang sama dan idempoten.
- Backup memakai SQLite backup API (bukan penyalinan file aktif), lalu
  `PRAGMA integrity_check`, `PRAGMA foreign_key_check`, manifest SHA-256 dan
  smoke test pada database target terpisah. Restore ke database operasional
  ditolak 403; target harus path terpisah/maintenance.

16.5 Tempat file dan akses

- Database: `.local/plaju-central.sqlite` (development) atau path eksplisit
  `CIHUY_DB_PATH`; test memakai fixture di `.local/test/` dan tidak menyentuh
  database operasional.
- Bukti QRIS: folder bukti terpisah dari database; path referensi `photo/...`
  di-resolve server dengan validasi nama/path dan autorisasi sesi, bukan URL publik.
- Backup: file SQLite + manifest JSON di folder backup terpisah; manifest
  memuat counts, versi skema, hasil integrity/foreign key, SHA-256 dan jumlah
  foto yang disalin.
