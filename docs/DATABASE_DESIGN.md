# DATABASE_DESIGN.md — Versi 1.0 Draft

# STAGE 4 — DATABASE DESIGN
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | DATABASE_DESIGN — Dimsum Mentai Cihuy Web POS & Inventory |
| Versi | 1.1 Draft |
| Status | Draft untuk review |
| Tanggal | 11 Des 2026 |
| Repository target | C:\capstone\cihuy-web |
| File output | C:\capstone\cihuy-web\docs\DATABASE_DESIGN.md |
| Referensi wajib | PROJECT_SCOPE.md (v1.0 Draft), MIGRATION_AUDIT.md (v1.1), PRD.md (v1.2), SYSTEM_ARCHITECTURE.md |
| Pemilik dokumen | Tim pengembang capstone |

Histori revisi:
| Versi | Tanggal | Perubahan | Penulis | Status |
|-------|---------|-----------|---------|--------|
| 1.0 Draft | 11 Des 2026 | Dokumen desain database awal STAGE 4 berdasarkan MIGRATION_AUDIT.md v1.1 dan SYSTEM_ARCHITECTURE.md | Hermes Agent | Draft untuk review |

Keterangan status:
| Label | Arti |
|-------|------|
| Existing | Tabel/kolom yang sudah ada di database Android existing |
| PROPOSED | Kolom/tabel yang diusulkan, belum diterapkan |
| Pending approval | Perubahan schema yang menunggu persetujuan |

Catatan: Tidak ada migration dijalankan pada tahap ini. Database existing (.local/plaju-central.sqlite) tidak diubah.

================================================================================
2. EXISTING SCHEMA INVENTORY
================================================================================

Database SQLite existing (user_version=3, upgrade ke v4 oleh service.py init via migration_v4.py). Satu file untuk satu cabang (PLAJU).

Runtime-created tables (tidak ada di file SQL assets .sql, dibuat oleh service.py init()):
| Tabel | Kunci utama | Keterangan | Status |
|-------|-------------|------------|--------|
| rejected_uuid | key (PK) | Tombstone UUID dengan metadata definitive rejection: idempotency key, fingerprint, owner, status, error code, timestamp (PROPOSED) | Runtime |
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
| sale | id (PK) | duty_id → duty, seller → cashier, branch_id → branch | Transaksi, metode, tunai/qr, qr_photo_ref, status | Existing |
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

--- Akhir dokumen DATABASE_DESIGN.md versi 1.0 Draft ---