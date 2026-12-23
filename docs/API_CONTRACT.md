# API_CONTRACT.md — Versi 1.2 Draft (F3-EXT)

# STAGE 4 — API CONTRACT
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | API_CONTRACT — Dimsum Mentai Cihuy Web POS & Inventory |
| Versi | 1.2 Draft |
| Status | Draft untuk review |
| Tanggal | 11 Des 2026 |
| Repository target | <repo> |
| File output | <repo>/docs\API_CONTRACT.md |
| Referensi wajib | PROJECT_SCOPE.md (v1.0 Draft), MIGRATION_AUDIT.md (v1.1), PRD.md (v1.3 Draft), SYSTEM_ARCHITECTURE.md, DATABASE_DESIGN.md (v1.2 Draft) |
| Sumber audit | backend/server.py (implementasi web), central/service.py (Android read-only reference), migration_v4.py (read-only), app/src/main/assets/*.sql (read-only) |
| Pemilik dokumen | Tim pengembang capstone |

Keterangan status endpoint:
| Label | Arti |
|-------|------|
Existing | Endpoint yang sudah ada di backend Android (central/service.py), diverifikasi terhadap source aktual |
Adapted | Endpoint existing yang disesuaikan untuk web (response format, auth scheme) |
Proposed new | Endpoint baru yang diusulkan untuk web, belum tersedia |
Implemented F3-EXT | Endpoint baru yang sudah diimplementasikan pada backend/server.py (web); central/service.py hanyalah referensi Android |

Catatan: Tidak ada klaim bahwa endpoint "Proposed new" telah tersedia. Semua endpoint "Existing" diverifikasi secara read-only terhadap central/service.py. Implementasi web berada pada backend/server.py; central/service.py adalah referensi Android dan tidak dijalankan sebagai backend web.

================================================================================
2. RESPONSE FORMAT (DARI SERVICE.PY AKTUAL)
================================================================================

Semua respons JSON menggunakan format root-level `ok` (bukan nested `data`):

Sukses:
```json
{
  "ok": true,
  ... field data di root level ...
}
```

Gagal:
```json
{
  "ok": false,
  "error": "Pesan error dalam bahasa Indonesia",
  "rejected_key": "uuid (opsional, hanya untuk idempotensi conflict / definitive rejection)",
  "idempotency_key": "uuid (PROPOSED, opsional)",
  "fingerprint": "string (PROPOSED, opsional)",
  "owner": "string (PROPOSED, opsional)",
  "rejection_status": "definitive_rejected|conflict (PROPOSED, opsional)",
  "error_code": "string (PROPOSED, opsional)",
  "code": "csrf_failed|session_changed|forbidden|invalid_origin (F3-R2, opsional)",
  "retryable": "boolean (F3-R2, opsional)",
  "rejected_at": "timestamp (PROPOSED, opsional)"
}
```

Status HTTP: 200 sukses, 400 validasi, 401 auth, 403 dengan klasifikasi eksplisit pada field `code` (`csrf_failed`, `session_changed`, `forbidden`, `invalid_origin`), 404 tidak ditemukan, 409 konflik (idempotensi, stok, shift, snapshot pratinjau basi), 503 DB tidak tersedia. Hanya `csrf_failed` yang `retryable=true` pada kontrak F3-R2.

Semua respons menyertakan header `Cache-Control: no-store`.

================================================================================
3. EXISTING ENDPOINT INVENTORY (VERIFIED TERHADAP central/service.py)
================================================================================

Sumber: central/service.py, fungsi dispatch(d, op, b, token) di baris 144. Total 20 endpoint logis (15 JSON + 5 foto/multipart/get).

3.1 JSON endpoint (15 operasi)

| Endpoint ID | Operasi | Path | Method | Auth | Role | Deskripsi | Status | Source ref |
|-------------|---------|------|--------|------|------|-----------|--------|------------|
| EP-001 | login | /api/login | POST | Tidak | Semua | Autentikasi, buat session via HttpOnly Cookie | Existing | service.py:146-160 |
| EP-002 | logout | /api/logout | POST | Ya | Semua | Hapus session | Existing | service.py:167-169 |
| EP-003 | state | /api/state | POST | Ya | Semua | Dashboard, query transaksi by key, pending recovery | Existing | service.py:219-254 |
| EP-004 | open | /api/open | POST | Ya | Semua | Buka shift (slot, incoming, physical, float_cash) | Existing | service.py:255-263 |
| EP-005 | delivery | /api/delivery | POST | Ya | Semua | Terima kiriman stok (action=receive/status; shift, qty, ref hasil alokasi, operation_id wajib untuk receive) + list/detail read-only F-01 | Existing + F3-R2 status read-only + F3-ENH-01 alokasi wajib + F-01 list/detail | backend/server.py `_handle_delivery` (web); service.py:264-279 (Android reference) |
| EP-005A | delivery-reference | /api/delivery-reference | POST | Ya | Semua (shift aktif milik sendiri) | Alokasikan nomor kiriman otomatis KRM-DDMMYYYY-NN per branch/tanggal bisnis Asia/Jakarta; idempoten per operation_id (F3-ENH-01) | F3-ENH-01 | backend/server.py _handle_delivery_reference |
| EP-006 | sale | /api/sale | POST | Ya | Semua | Catat penjualan (shift, key, confirmed, method, received, items) | Existing | service.py:282-412 |
| EP-007 | close | /api/close | POST | Ya | Semua | Tutup shift (shift, physical, expenses, deposit, reason kondisional, preview_expected, preview_stock) | Existing + F3 snapshot wajib | service.py:413-429 |
| EP-008 | preview-close | /api/preview-close | POST | Ya | Semua | Pratinjau tutup shift tanpa mengubah data (shift, expenses opsional) | Existing + F3 expenses | service.py:430-443 |
| EP-009 | catalog | /api/catalog | POST | Ya | Semua (add/update owner-only) | Lihat/tambah/update katalog; paket baru adalah draft nonaktif | Existing + F3-R2 activation guard | service.py:444-470 |
| EP-010 | package-composition | /api/package-composition | POST | Ya | Semua (add owner-only) | Lihat/tambah komposisi kanonik paket (komponen 5 x 8), termasuk pada draft | Existing + F3-R2 | service.py:471-481 |
| EP-011 | correction | /api/correction | POST | Ya | Semua (owner-only untuk beberapa aksi) | Lihat/tambah koreksi transaksi/stok | Existing | service.py:482-600 |
| EP-012 | report | /api/report | POST | Ya | Semua (owner-only semua data) | Laporan penjualan | Existing | service.py:601-663 |
| EP-013 | cashier | /api/cashier | POST | Ya | Owner only | Manajemen akun kasir | Existing | service.py:166-218 |
| EP-014 | qr-reconciliation | /api/qr-reconciliation | POST | Ya | Owner only | Rekonsiliasi QRIS | Existing | service.py:664-682 |
| EP-015 | stock-movement | /api/stock-movement | POST | Ya | Semua | Riwayat mutasi stok | Existing | service.py:683-706 |

3.2 Foto/multipart/get endpoint (5 operasi)

| Endpoint ID | Operasi | Path | Method | Auth | Role | Deskripsi | Status | Source ref |
|-------------|---------|------|--------|------|------|-----------|--------|------------|
| EP-016 | photo-upload | /api/photo-upload | POST (multipart) | Ya | Pemilik transaksi | Upload foto bukti QRIS (sale_key + photo) | Existing | service.py:777-815 |
| EP-017 | catalog-photo-upload | /api/catalog-photo-upload | POST (multipart) | Ya | Owner only | Upload foto produk (catalog_id + photo) | Existing | service.py:847-880 |
| EP-018 | catalog-photo-delete | /api/catalog-photo-delete | POST (JSON) | Ya | Owner only | Hapus foto produk (catalog_id) | Existing | service.py:898-917 |
| EP-019 | catalog-photo-download | /api/catalog-photo/<file> | GET | Ya | Kasir/owner | Unduh foto produk | Existing | service.py:988-1021 |
| EP-020 | photo-download | /api/photo/<file> | GET | Ya | Owner/pemilik | Unduh foto bukti QRIS | Existing | service.py:1010-1076 |
| EP-021 | report-export-pdf | /api/report-export-pdf | POST (JSON) | Ya | Owner only | Ekspor laporan keuangan F6 ke PDF | Existing | backend/f8.py |

Total: 21 endpoint logis (sudah diverifikasi terhadap source aktual).

================================================================================
4. PROPOSED WEB API (BELUM TERSEDIA)
================================================================================

| Endpoint ID | Operasi | Path | Method | Auth | Role | Deskripsi | Status |
|-------------|---------|------|--------|------|------|-----------|--------|
| EP-NEW-001 | Session validation | /api/session | GET | Ya | Semua | Validasi sesi saat browser refresh | Proposed new |
| EP-NEW-002 | CSRF token | /api/csrf-token | GET | Ya | Semua | Ambil token CSRF untuk proteksi cookie | Proposed new |
| EP-NEW-003 | List stock discrepancies | /api/stock-discrepancy | POST | Ya | Owner only | Daftar temuan selisih stok (BUG-10) | Proposed new |
| EP-NEW-004 | Detail stock discrepancy | /api/stock-discrepancy/:id | POST | Ya | Owner only | Detail temuan selisih stok | Proposed new |
| EP-NEW-005 | Approve stock discrepancy | /api/stock-discrepancy/:id | POST | Ya | Owner only | Persetujuan temuan selisih stok | Proposed new |
| EP-NEW-006 | Reject stock discrepancy | /api/stock-discrepancy/:id | POST | Ya | Owner only | Penolakan temuan selisih stok | Proposed new |
| EP-NEW-007 | Inventory list | /api/inventory | POST | Ya | Owner/Kasir | Saldo stock holder dan available quantity sesuai stock_mode | Implemented F3-EXT (F-02) |
| EP-NEW-008 | Product category | /api/product-category | POST | Ya | List: semua; add/update: Owner | Pengelolaan master kategori produk | Implemented F3-EXT (F-02) |
| EP-NEW-009 | Delivery history list/detail | /api/delivery | POST | Ya | Owner semua; kasir miliknya | Riwayat KRM read-only, termasuk legacy satu produk (F-01) | Implemented F3-EXT (F-01) |

Total existing: 20. Total proposed new: 6 (EP-NEW-001 s.d. 006). Total implemented F3-EXT: 3 (007-009). Grand total: 29 operasi logis. EP-005A adalah sub-operasi alokasi KRM F3-ENH-01.

================================================================================
5. REQUEST AND RESPONSE SCHEMA (PER ENDPOINT)
================================================================================

5.1 EP-001 Login

Request:
```json
{
  "user": "string",
  "password": "string"
}
```

Response (sukses, service.py:157-160):
```json
{
  "ok": true
}
```

Catatan: Tidak ada session token dalam body JSON response. Token dikirimkan melalui HttpOnly Cookie (Set-Cookie header) oleh backend. Frontend tidak boleh membaca token dari JavaScript. Backend existing masih menggunakan Bearer token dalam Authorization header (Android); adaptasi web menggunakan cookie.

Response (gagal):
```json
{
  "ok": false,
  "error": "Nama akun atau kata sandi salah"
}
```

Validasi: user harus string, password harus string, len(password) <= 128.

5.2 EP-002 Logout

Request: `{}` (dengan HttpOnly Cookie)

Response: `{}`

Auth: session cookie harus valid. Logout dapat dilakukan bahkan untuk akun nonaktif (untuk mencabut session).

Source: service.py:167-169

5.3 EP-003 State

Request (dashboard):
```json
{}
```

Request (query transaksi by key):
```json
{
  "key": "string (UUID)"
}
```

Response (dashboard, service.py:254):
```json
{
  "ok": true,
  "supports_delivery": true,
  "branch": "PLAJU",
  "stock": 75,
  "role": "owner|kasir",
  "active": {"id": int, "slot": "Pagi|Sore", "user": "string"} | null,
  "busy": boolean,
  "shift_state": "none|own|other",
  "discrepancy_count": "int|null (owner saja)",
  "history": [
    {"id": int, "slot": "Pagi|Sore", "cash_sales": int, "qr_sales": int, "phys_diff": int, "cash_diff": int, "cash_diff_reason": "string|null"}
  ]
}
```

Response (by key):
```json
{
  "ok": true,
  "sale": {
    "id": string,
    "total": int,
    "status": "string",
    "seller": "string",
    "qr_photo_ref": "string|null",
    "items": [
      {"catalog_id": int, "quantity": int, "historical_price": int, "subtotal": int, "historical_name": "string|null"}
    ],
    "fingerprint": "string",
    "receipt": {...}
  }
}
```

Auth: Yes. Kasir hanya melihat riwayat own shifts; owner melihat semua. `cash_diff_reason` mengikuti scope riwayat yang sama. Resource ownership: key query hanya mengembalikan sale jika seller == u atau role == owner, otherwise `{sale: null}`.

Source: service.py:219-254

5.4 EP-004 Open (buka shift)

Request (service.py:256-259):
```json
{
  "slot": "Pagi|Sore",
  "incoming": 0,
  "physical": int,
  "float_cash": int
}
```

Response (service.py:263):
```json
{
  "ok": true,
  "stock": int
}
```

Validasi: slot harus 'Pagi' atau 'Sore'. one_open trigger mencegah lebih dari satu shift aktif per cabang. sys_open diambil dari `stock() + incoming`.

Catatan: Field bernama `incoming` (bukan sys_open), `physical` (bukan phys_open), `float_cash`. Tidak ada field duty_id dalam request.

Source: service.py:255-263

5.5 EP-005 Delivery (terima kiriman stok)

Request (service.py:265-268):
```json
{
  "shift": int,
  "qty": int,
  "ref": "string"
}
```

Response:
```json
{
  "ok": true,
  "stock": int
}
```

Request status (read-only, F3-R2):
```json
{
  "action": "status",
  "shift": int,
  "qty": int,
  "ref": "string"
}
```

Response status: `{ok: true, action: "status", shift, ref, qty, state: "recorded|not_recorded|conflict"}`. Status `recorded` hanya untuk tuple `(shift, ref, qty)` milik operator terautentikasi, termasuk bila shift sudah tutup; `conflict` berarti ref dipakai operator/qty lain. Status tidak memutasi stok.

Validasi: ref unik per (duty_id, ref). Penerimaan memakai transaksi `BEGIN IMMEDIATE` bersama kunci proses untuk snapshot/cek duty/insert; shift harus aktif dan milik kasir. `shift` wajib integer aman JavaScript (`-(2^53-1)..2^53-1`, tanpa bool/fraksi); negatif/raksasa -> 400.

Catatan: Field bernama `shift` (bukan duty_id).

Source: service.py:264-279

5.6 EP-006 Sale (penjualan)

Request (service.py:283-307):
```json
{
  "shift": int,
  "key": "string (UUID)",
  "confirmed": true,
  "method": "Tunai|QRIS|Kombinasi",
  "received": int,
  "items": [
    {"menu": int, "qty": int}
  ],
  "cash_amount": int,
  "qr_amount": int,
  "idempotency_key": "string",
  "fingerprint": "string",
  "expected_total": int
}
```

Response (sukses, service.py:407-409):
```json
{
  "ok": true,
  "stock": int,
  "change_due": int,
  "key": "string",
  "total": int,
  "items": [
    {"menu": int, "qty": int, "price": int, "subtotal": int}
  ],
  "qr_photo_ref": "string"
}
```

Idempotency behavior:
- Key sama + fingerprint identik: kembalikan hasil sebelumnya dari replay, tanpa mutasi baru
- Key sama + fingerprint berbeda: 409 conflict, tidak diproses
- Generic error (400/503): bukan definitive rejection, masuk recovery flow
- Definitive rejection (409 dengan rejected_key): ditandai di rejected_uuid, tidak dapat dicoba lagi

Source: service.py:282-412

5.7 EP-007 Close (tutup shift)

Request (service.py:415-425):
```json
{
  "shift": int,
  "physical": int,
  "expenses": int,
  "deposit": int,
  "reason": "string (wajib bila phys_diff atau cash_diff != 0)",
  "idempotency_key": "string (wajib bila ada selisih stok)",
  "preview_expected": int,
  "preview_stock": int
}
```

Response (service.py:429):
```json
{
  "ok": true,
  "expected": int,
  "cash_diff": int,
  "phys_diff": int
}
```

Validasi F3-R2: `preview_expected` dan `preview_stock` wajib pada alur F3 dan divalidasi ulang terhadap snapshot transaksi `BEGIN IMMEDIATE` (float + tunai aktif - expenses; stok sistem); mismatch -> 409 dan shift tetap aktif. `expected` boleh negatif bila expenses melebihi float + penjualan tunai; `expenses` sendiri tetap >= 0 karena tidak ada aturan bisnis yang membatasinya terhadap kas. Bila `cash_diff != 0`, `reason` yang sama disimpan pada `duty.cash_diff_reason` (tanpa membuat stock discrepancy palsu); bila hanya stok yang selisih, alasan juga dicatat sebagai audit `stock_discrepancy` pending. Commit harus selesai sebelum respons sukses dikirim.

Source: service.py:413-429

5.8 EP-008 Preview-close

Request:
```json
{
  "shift": int,
  "expenses": "int (opsional, >= 0)"
}
```

Response:
```json
{
  "ok": true,
  "shift": int,
  "expected": int,
  "cash_sales": int,
  "qr_sales": int,
  "float_cash": int,
  "expenses": int,
  "stock": int
}
```

Source: service.py:430-443

5.9 EP-009 Catalog

Request (action=list): `{"action": "list"}`
Request (action=add, owner only): `{"action": "add", "name": "string", "price": int, "type": "eceran|paket", "unit": "string", "branch_id": "string"}`
Request (action=update, owner only): `{"action": "update", "id": int, "name": "string", "price": int, "is_active": int}`

Response (add): `{ok: true, id: int}`
Response (list): `{ok: true, catalog: [...] }`

Validasi F3-R2: produk `paket` baru dibuat nonaktif (draft) meskipun body meminta aktif. Aktivasi paket hanya boleh lewat update bila komposisi kanoniknya persis ada (komponen internal 5 x 8); selain itu 400. Daftar kasir hanya memuat produk jual aktif dan paket aktif lengkap; paket aktif legacy tanpa komposisi kanonik disembunyikan dari kasir tanpa mengubah data historis. Stok internal id 5 tidak dapat diubah pembeliannya.

Source: service.py:444-470

5.10 EP-010 Package-composition

Request (action=add, owner only): `{"action": "add", "package_id": int, "component_id": int, "quantity": int}`
Response (add): `{ok: true}`
Response (list): `{ok: true, package_composition: [...] }`

Validasi F3-R2: paket harus ada, bertipe paket, aktif atau draft, dan bercabang PLAJU; komponen hanya stok internal id 5 dengan `quantity=8`; paket-ke-paket, referensi diri, dan kuantitas lain -> 400, duplikat -> 409. Menambah komposisi tidak otomatis mengaktifkan paket.

Source: service.py:471-481

5.11 EP-011 Correction

Request: `{"action": "add", "reference_type": "sale|stock_movement", "reference_id": "string", "reason": "string", "act_koreksi": "batal|penyesuaian|retur", "items": [{"catalog_id": int, "qty": int, "refund_method": "Tunai|Penyesuaian stok", "refund_amount": int?}], "qty_kembali": int, "operation_id": "string (UUID, opsional)", "direction": "masuk|keluar", "refund_method": "Tunai|Penyesuaian stok", "refund_confirmed": true}`

Catatan koreksi sale:
- `retur` wajib memuat `items`; backend memvalidasi `catalog_id` berasal dari `sale_item` transaksi dan `qty <= sisa` yang belum dikembalikan.
- `batal` boleh mengosongkan `items`; backend mengambil seluruh sisa kuantitas dari transaksi asli, menghitung refund dari harga historis, menandai sale `batal`, dan menolak pembatalan kedua dengan `ALREADY_CANCELLED` (409). Jika `items` dikirim, seluruh sisa produk wajib tercakup.
- Untuk sale dengan beberapa baris `shared_pool`, pembatalan penuh memakai bukti `stock_movement` historis agregat per komponen (bukan `package_composition` saat ini) dan mengurangi komponen yang sudah direstorasi koreksi sebelumnya. Jika bukti tidak lengkap atau sisa/refund tidak dapat diatribusikan dengan aman, backend tetap fail-closed; retur parsial multi-`shared_pool` yang ambigu tetap ditolak.
- `operation_id` yang sama dengan payload identik mengembalikan `duplicate=true` tanpa mutasi baru; payload berbeda dengan `operation_id` sama ditolak 409.
- `correction.refund_method` pada header hanya mengagregasi metode refund pembayaran (`Tunai`, `QRIS`, atau `Campuran` bila keduanya); baris `Penyesuaian stok` tidak ikut menentukan metode refund header. `refund_amount` tetap jumlah nominal refund pembayaran dan tidak terpengaruh item penyesuaian stok.

Response: `{ok: true}` atau `{ok: true, duplicate: bool, correction: [...]}`

Source: service.py:482-600

5.12 EP-012 Report

Request: `{"period": "string (YYYY-MM)", "date": "string (YYYY-MM-DD)", "shift_id": int, "branch_id": "string"}`
Response: `{ok: true, "report": {"branch": "string", "period": "string", "tunai": int, "qr": int, "total": int, "items": {...}, "count": int}}`

Source: service.py:601-663

5.13 EP-013 Cashier

Request (action=list): `{"action": "list"}`
Request (action=add): `{"action": "add", "user": "string", "password": "string", "role": "kasir|owner"}`
Request (action=update): `{"action": "update", "user": "string", "is_active": int}`

Source: service.py:166-218

5.14 EP-014 QR-reconciliation

Request (action=add): `{"action": "add", "period": "string (YYYY-MM)", "branch_id": "string", "merchant_qr_total": int, "note": "string"}`
Response (add): `{ok: true, pos_qr_total: int, difference: int}`
Response (list): `{ok: true, qr_reconciliation: [...]}`

Source: service.py:664-682

5.15 EP-015 Stock-movement

Request: `{"limit": int, "offset": int}`
Response: `{ok: true, stock_movement: [...]}`

Source: service.py:683-706

5.16 EP-016 Photo-upload (bukti QRIS)

Request (multipart/form-data): sale_key: string (sale ID), photo: file (JPEG/PNG/PDF, max 5 MB; validasi magic bytes, bukan hanya ekstensi)
Response: `{ok: true, sale_id, photo_ref, original_name, content_type, size_bytes, sha256, uploaded_by, uploaded_at, review_status, download_url}`

Source: service.py:777-815

5.17 EP-017 Catalog-photo-upload

Request (multipart/form-data): catalog_id: string, photo: file (JPEG/PNG/WebP, max 5 MB)
Response: `{ok: true, photo_ref: "photo/<catalog_id>.jpg", format: "jpeg|png|webp"}`

Source: service.py:847-880

5.18 EP-018 Catalog-photo-delete

Request: `{"catalog_id": "string"}`
Response: `{ok: true}`

Source: service.py:898-917

5.19 EP-019 Catalog-photo-download

Request: GET /api/catalog-photo/<file>
Response: image binary

Source: service.py:988-1021

5.20 EP-020 Photo-download (bukti QRIS)

Request: GET /api/photo/<file>
Response: image binary

Source: service.py:1010-1076

5.21 EP-NEW-003 List stock discrepancies

Request:
```json
{
  "action": "list",
  "branch_id": "string",
  "check_status": "pending|approved|rejected"
}
```

Response:
```json
{
  "ok": true,
  "discrepancies": [
    {
      "id": "integer",
      "duty_id": "integer",
      "sys_stock_at_audit": "integer",
      "phys_stock_at_audit": "integer",
      "diff": "integer",
      "reason": "string",
      "reporter": "string",
      "reported_at": "string",
      "check_status": "string",
      "idempotency_key": "string"
    }
  ]
}
```

Validasi: Hanya owner. check_status opsional untuk filter.

5.22 EP-NEW-004 Detail stock discrepancy

Request:
```json
{
  "action": "detail",
  "discrepancy_id": "integer"
}
```

Response:
```json
{
  "ok": true,
  "discrepancy": {
    "id": "integer",
    "duty_id": "integer",
    "sys_stock_at_audit": "integer",
    "phys_stock_at_audit": "integer",
    "diff": "integer",
    "reason": "string",
    "reporter": "string",
    "reported_at": "string",
    "check_status": "string",
    "checker": "string|null",
    "checked_at": "string|null",
    "decision_reason": "string|null",
    "correction_ref_id": "string|null",
    "idempotency_key": "string"
  }
}
```

Validasi: Hanya owner. discrepancy_id harus valid.

5.23 EP-NEW-005 Approve discrepancy

Request:
```json
{
  "action": "approve",
  "discrepancy_id": "integer",
  "decision_reason": "string",
  "idempotency_key": "string (uuid)"
}
```

Response:
```json
{
  "ok": true,
  "check_status": "approved",
  "correction_id": "integer|null",
  "stock_after": "integer|null"
}
```

Validasi: Hanya owner. check_status tidak boleh 'approved' atau 'rejected'. Idempotency key harus unik. Approval dan mutasi stok dalam satu transaksi database.

5.24 EP-NEW-006 Reject discrepancy

Request:
```json
{
  "action": "reject",
  "discrepancy_id": "integer",
  "decision_reason": "string",
  "idempotency_key": "string (uuid)"
}
```

Response:
```json
{
  "ok": true,
  "check_status": "rejected",
  "correction_id": null,
  "stock_after": null
}
```

Validasi: Hanya owner. check_status tidak boleh 'approved' atau 'rejected'. Idempotency key harus unik.

================================================================================
6. AUTHENTICATION AND AUTHORIZATION
===============================================================================

6.1 Authentication (existing)

- Mekanisme: Bearer token (secrets.token_urlsafe(32), bukan sha256 hex digest) untuk Android existing
- Session disimpan di tabel session dengan digest = sha256(token)
- Session expired setelah 12 jam
- Login browser: tidak ada token dalam JSON response; session token hanya melalui Set-Cookie (HttpOnly, SameSite=Lax, Secure, Path=/)
- Logout: mencabut session di server dan menghapus cookie di browser

6.2 Authorization (existing)

- owner_only = {'correction', 'qr-reconciliation', 'report', 'cashier'}
- Kasir yang mengakses endpoint owner-only menerima Problem(403)

6.3 CSRF (F3-R2)

- Proteksi CSRF diperlukan saat menggunakan HttpOnly Cookie (target web).
- Token diambil via `GET /api/csrf-token`; sesi aktif juga menerima `session_guard` opaque yang stabil per sesi (bukan cookie/digest/token sesi). Klien mengirim `X-Session-Guard` untuk mengikat refresh/retry ke sesi yang sama.
- Penolakan CSRF pra-mutasi memakai `403 {code:"csrf_failed", retryable:true}`. Klien hanya boleh refresh + retry tepat satu kali bila code tersebut terkonfirmasi server dan guard/generation sesi tidak berubah.
- `403 {code:"forbidden"}` adalah RBAC, `{code:"invalid_origin"}` adalah origin, dan `{code:"session_changed"}` berarti guard tidak cocok dengan sesi aktif; ketiganya `retryable:false` dan tidak boleh di-retry. Kegagalan jaringan dan respons sukses malformed juga bukan izin retry.

================================================================================
7. ERROR TAXONOMY
================================================================================

| Error code | Kategori | Deskripsi | HTTP status | Retryable |
|------------|----------|-----------|-------------|-----------|
| VALIDATION_ERROR | Validation | Input tidak valid | 400 | Tidak |
| AUTH_ERROR | Authentication | Kredensial salah | 401 | Tidak |
| AUTHZ_ERROR | Authorization | Tidak memiliki hak akses | 403 | Tidak |
| CSRF_FAILED | CSRF | Token CSRF tidak valid/tidak ada, penolakan terkonfirmasi pra-mutasi | 403 | Ya, satu kali setelah refresh pada sesi yang sama |
| SESSION_CHANGED | Session binding | `X-Session-Guard` tidak cocok dengan sesi aktif | 403 | Tidak |
| INVALID_ORIGIN | Origin | Origin tidak diizinkan | 403 | Tidak |
| IDEMPOTENCY_CONFLICT | Business rule | Key sama, fingerprint berbeda | 409 | Tidak |
| DEFINITIVE_REJECTION | Business rule | Transaksi ditolak definitif dengan metadata lengkap (idempotency key, fingerprint, owner, status, error code, timestamp) | 409 | Tidak |
| INSUFFICIENT_STOCK | Business rule | Stok tidak mencukupi | 409 | Tidak |
| INVALID_SHIFT | Business rule | Shift tidak aktif / tidak ditemukan | 409 | Tidak |
| SERVER_ERROR | Server | Kesalahan server internal | 503 | Ya (terbatas) |
| DB_UNAVAILABLE | Database | Gangguan SQLite sementara (busy/locked) pada session validation/sale; 503 JSON tanpa traceback/path; pending dipertahankan; retry memakai key asli | 503 | Ya, setelah lock dilepas |

================================================================================
8. IDEMPOTENCY
================================================================================

- Satu transaksi memiliki idempotency key (key) yang stabil, harus valid UUID.
- Key sama dan fingerprint identik: kembalikan hasil sebelumnya dari replay, tanpa mutasi baru.
- Key sama dengan fingerprint berbeda: 409 conflict, tidak diproses.
- Definitive rejection: ditandai di rejected_uuid dengan metadata lengkap (idempotency key, fingerprint, owner, status, error code, timestamp), tidak dapat dicoba lagi. rejected_key saja tidak cukup sebagai bukti definitive rejection.
- Generic error dan `DB_UNAVAILABLE` (503) bukan definitive rejection; jangan menulis tombstone dan masuk recovery flow. Retry setelah lock dilepas memakai key dan payload asli.
- rejected_uuid adalah tombstone terpisah dari replay karena replay punya FK ke sale(id).

================================================================================
9. DATA MUTATION
================================================================================

| Endpoint | Tabel yang terpengaruh | Jenis mutasi |
|----------|----------------------|--------------|
| /api/login | session | Insert |
| /api/logout | session | Delete |
| /api/open | duty, delivery, stock_movement | Insert |
| /api/sale | sale, sale_item, stock_movement, replay | Insert |
| /api/close | duty | Update |
| /api/delivery | delivery, stock_movement, delivery_reference_allocation (consumed_at) | Insert (+consume alokasi) |
| /api/delivery-reference | delivery_reference_counter, delivery_reference_allocation | Insert/Update (alokasi saja, tanpa stok) |
| /api/correction | correction, stock_movement, sale | Insert/Update |
| /api/catalog | catalog | Insert/Update |
| /api/photo-upload | sale | Update (qr_photo_ref) |

Semua mutasi dibungkus dalam transaksi SQLite (BEGIN IMMEDIATE).

### EP-005/EP-005A F3-ENH-01 — nomor kiriman otomatis

Perubahan kontrak yang disengaja: jalur referensi manual bebas pada penerimaan kiriman ditutup. `action=receive` wajib membawa `operation_id` stabil dan `ref` hasil `POST /api/delivery-reference`; server menolak referensi yang tidak terdaftar untuk operasi/operator/shift tersebut (409). `action=status` tetap read-only untuk tuple asli (shift, ref, qty) dan dapat memeriksa referensi historis yang memang tercatat.

- `POST /api/delivery-reference` (cookie + CSRF terikat sesi + Origin): body `{operation_id, shift?}`. Mengembalikan `{ok, ref, business_date, seq, operation_id, reused?, refreshed?, consumed?}`. Format `KRM-DDMMYYYY-NN`, tanggal bisnis Asia/Jakarta dari jam server, urutan per branch (PLAJU) per hari, 01 di awal hari, lanjut 100 setelah 99. Operation_id yang sama mengembalikan referensi yang sama; alokasi belum dikonsumsi yang melewati pergantian tanggal diperbarui (`refreshed: true`), alokasi terkonsumsi tidak pernah berubah. Alokasi tidak mengubah stok dan bukan kiriman selesai; gap akibat alokasi ditinggalkan dapat diterima.
- Referensi historis manual dan referensi internal `@open` pada pembukaan shift tidak diubah dan tidak masuk penomoran KRM.
- Recovery F3 tetap sessionStorage per tab: tuple pending asli (owner, shift, ref, qty, operation_id) tidak diganti saat tengah malam dan pengiriman ulang eksplisit memakai tuple persis yang sama. Persistensi nomor di server tidak membuat recovery menjadi durable lintas browser.

================================================================================
10. EXISTING SOURCE REFERENCE
================================================================================

Semua endpoint existing dirujuk ke central/service.py:
- dispatch(d, op, b, token) di baris 144
- Login: service.py:146-160
- Open shift: service.py:255-263 (slot, incoming, physical, float_cash)
- Delivery: service.py:264-279 (shift, qty, ref)
- Sale: service.py:282-412 (shift, key, confirmed, method, received, items)
- Close: service.py:413-429 (shift, physical, expenses, deposit)
- Preview close: service.py:430-443
- Catalog: service.py:444-470
- Correction: service.py:482-600
- Report: service.py:601-663
- QRIS reconciliation: service.py:664-682
- Stock movement: service.py:683-706
- Photo upload: service.py:777-815 (multipart, sale_key + photo)
- Catalog photo upload: service.py:847-880 (multipart, catalog_id + photo)
- _reject (definitive rejection): service.py:139-143
- rejected_uuid table: service.py:67 (runtime-created)

================================================================================
11. REQUIREMENT TRACEABILITY
================================================================================

| Requirement ID | Endpoint ID | Endpoint | Keterangan |
|----------------|-------------|----------|------------|
| FR-AUTH-001 | EP-001 | /api/login | Login pengguna |
| FR-AUTH-002 | EP-NEW-001 | /api/session | Session validation (proposed) |
| FR-SHIFT-001 | EP-004 | /api/open | Buka shift |
| FR-SHIFT-002 | EP-007 | /api/close | Tutup shift + audit setoran |
| FR-PAY-001 | EP-006 | /api/sale | Pembayaran tunai |
| FR-PAY-002 | EP-006 | /api/sale | Pembayaran QRIS |
| FR-PAY-003 | EP-006 | /api/sale | Pembayaran kombinasi |
| FR-PEND-001 | EP-006, EP-003 | /api/sale, /api/state | Pending transaction + idempotency |
| FR-INV-001 | EP-005 | /api/delivery | Penerimaan kiriman stok |
| FR-CATALOG-001 | EP-009 | /api/catalog | Manajemen katalog |
| FR-CORRECTION-001 | EP-011 | /api/correction | Koreksi transaksi |
| FR-RECON-001 | EP-014 | /api/qr-reconciliation | Rekonsiliasi QRIS |
| FR-HISTORY-001 | EP-003, EP-016/EP-020 | /api/history, /api/transaction-detail, /api/shift-history | Riwayat transaksi, detail snapshot dan riwayat shift |
| FR-REPORT-001 | EP-012 | /api/report (format=f6) | Laporan keuangan F6; format legacy untuk dashboard |
| FR-REPORT-002 | EP-021 | /api/report-export-pdf | Ekspor PDF laporan keuangan F6 (owner-only) |
| FR-ACCOUNT-001 | EP-013 | /api/cashier | Manajemen akun |

================================================================================
12. MIGRATION CLASSIFICATION
================================================================================

| Endpoint ID | Klasifikasi | Alasan |
|-------------|-------------|--------|
| EP-001 s.d. EP-020 | REUSE WITH ADAPTATION | Endpoint existing dapat dipakai ulang via fetch(), tetapi autentikasi berubah dari Bearer token ke HttpOnly Cookie dan format response disesuaikan |
| EP-NEW-001 | REBUILD | Endpoint baru untuk session validation web |
| EP-NEW-002 | REBUILD | Endpoint baru untuk CSRF token |

--- Akhir baseline API_CONTRACT.md versi 1.1; Addendum F3-EXT v1.0 ditambahkan setelah baseline ---


================================================================================
13. ADDENDUM API F3-EXT — KATALOG, INVENTORI, DAN PENERIMAAN MULTI-ITEM
================================================================================

Status: PROPOSED — NOT IMPLEMENTED. Addendum ini memperbarui kontrak web untuk F3-EXT. Ia tidak mengubah API Android lama secara retroaktif. Untuk web, kontrak baru di bawah menggantikan request delivery satu qty pada §5.5.

13.1 Koreksi daftar proposed endpoint

Bagian §4 sebelumnya merangkum EP-NEW-001 s.d. EP-NEW-004, sementara detail approve/reject sudah ditulis sebagai EP-NEW-005 dan EP-NEW-006 pada §5.23–5.24. Dengan demikian, baseline proposed endpoint sebelum F3-EXT berjumlah 6, bukan 4.

F3-EXT menambahkan:
| Endpoint ID | Operasi | Path | Method | Auth | Role | Deskripsi | Status |
|---|---|---|---|---|---|---|---|
| EP-NEW-007 | Inventory list | /api/inventory | POST | Ya | Owner/Kasir | Saldo stock holder dan available quantity produk berdasarkan stock_mode | Implemented F3-EXT (F-02) |
| EP-NEW-008 | Product category | /api/product-category | POST | Ya | List: semua; add/update: Owner | Daftar dan pengelolaan master kategori produk | Implemented F3-EXT (F-02) |
| EP-NEW-009 | Delivery history list/detail | /api/delivery | POST | Ya | Owner semua; kasir miliknya | Riwayat KRM read-only, termasuk legacy satu produk | Implemented F3-EXT (F-01) |

Jumlah kontrak: 20 endpoint existing + 6 proposed endpoint (EP-NEW-001 s.d. 006) + 3 endpoint implemented F3-EXT (007-009) = 29 operasi logis. EP-005A tetap sub-operasi alokasi KRM F3-ENH-01 dan tidak dihitung sebagai endpoint proposed baru.

13.2 EP-005 — Delivery multi-item (kontrak web F3-EXT)

POST /api/delivery — action=receive

Request:
```json
{
  "action": "receive",
  "shift": 17,
  "ref": "KRM-15122026-01",
  "operation_id": "UUID-operasi-yang-sama-dengan-alokasi",
  "source": "Kiriman owner",
  "note": "Catatan opsional",
  "items": [
    {"catalog_id": 5, "quantity": 100},
    {"catalog_id": 6, "quantity": 24},
    {"catalog_id": 8, "quantity": 10}
  ]
}
```

Ketentuan:
- ref harus berasal dari POST /api/delivery-reference dan cocok dengan operation_id, operator, dan shift aktif.
- items wajib array non-kosong. Setiap elemen berisi catalog_id dan quantity integer positif.
- catalog_id harus unik dalam satu payload. UI menggabungkan baris produk yang sama; backend menolak duplikat.
- Produk yang diterima harus stock_mode=independent dan berada pada cabang yang sama. Item internal boleh diterima. Produk shared_pool dan untracked ditolak.
- Satuan mengikuti catalog.unit; server menyimpan unit_snapshot dan historical_name.
- Backend membuat satu delivery header, seluruh delivery_item, satu stock_movement masuk per detail, lalu mengisi consumed_at pada alokasi.
- Seluruh langkah di atas satu transaksi BEGIN IMMEDIATE. Tidak boleh ada header/detail/movement parsial.
- payload_fingerprint dihitung server dari payload kanonis (shift, ref, source/note, dan daftar item terurut berdasarkan catalog_id). Klien tidak menentukan fingerprint otoritatif.

Response sukses:
```json
{
  "ok": true,
  "ref": "KRM-15122026-01",
  "duplicate": false,
  "stock": 100,
  "items": [
    {"catalog_id": 5, "quantity": 100, "system_quantity": 100},
    {"catalog_id": 6, "quantity": 24, "system_quantity": 24},
    {"catalog_id": 8, "quantity": 10, "system_quantity": 10}
  ]
}
```

Field stock dipertahankan sebagai compatibility alias saldo stok gabungan dimsum ID 5. Frontend F3-EXT menggunakan items/system_quantity atau EP-NEW-007 sebagai sumber inventori multiproduk.

Idempotency:
- operation_id + fingerprint sama: kembalikan hasil penerimaan sebelumnya dengan duplicate=true; jangan membuat mutasi baru.
- operation_id sama + fingerprint berbeda: HTTP 409.
- Alokasi sudah consumed tetapi header/detail tidak ditemukan: integrity conflict; jangan mencoba membuat mutasi baru.
- Kegagalan validasi atau database tidak boleh mengonsumsi allocation.
- Retry harus memakai operation_id, ref, dan payload asli yang sama.

POST /api/delivery — action=status

Request baru:
```json
{
  "action": "status",
  "shift": 17,
  "ref": "KRM-15122026-01",
  "operation_id": "UUID-operasi-yang-sama-dengan-alokasi"
}
```

Response untuk `recorded` (menyelesaikan outcome uncertain — klien memverifikasi items+fingerprint persis sama dengan yang dikirim):
```json
{
  "ok": true,
  "action": "status",
  "state": "recorded",
  "ref": "KRM-15122026-01",
  "fingerprint": "<fingerprint server>",
  "items": [
    {"catalog_id": 5, "quantity": 100},
    {"catalog_id": 6, "quantity": 24}
  ]
}
```
Untuk `not_recorded`, `items` kosong dan `fingerprint` null (HTTP 200). Status `action=status` memiliki tepat empat outcome:

| state | HTTP | Respons | Perilaku klien |
|---|---|---|---|
| `recorded` | 200 | `fingerprint` tersimpan (boleh null untuk header historis), `items` dari detail | Verifikasi items (+fingerprint bila non-null) terhadap payload pending; cocok → pending dibersihkan, tanpa submit baru |
| `not_recorded` | 200 | `fingerprint` null, `items` [] | Boleh mengirim ulang payload pending asli yang identik (operation_id, items, source, note sama persis) |
| `unverifiable` | 200 | `fingerprint` null, `items` [] | Pending tetap terkunci; tidak ada pengiriman ulang otomatis; resolusi manual wajib |
| `conflict` | 409 | `{"ok":false, "action":"status", "state":"conflict", "ref":<ref>}` tanpa fingerprint/items rekaman | Pending tetap terkunci; tidak boleh mengirim payload baru; resolusi manual wajib |

Bila header ada tetapi operator/shift/operation_id tidak cocok dengan permintaan yang terbukti dari data tersimpan, state adalah `conflict` (HTTP 409) — klien tidak boleh mengirim ulang dengan payload baru. `unverifiable` dipakai bila header ditemukan tetapi korelasinya dengan operation_id permintaan tidak dapat dibuktikan (header historis ber-operation_id NULL dengan kaitan alokasi yang tidak konsisten atau tidak ada); NULL tidak pernah diperlakukan sebagai wildcard.

Sebelum menyatakan `recorded` untuk header ber-operation_id non-null, server wajib memverifikasi alokasi terkait konsisten: baris `delivery_reference_allocation` dengan operation_id yang sama ada, `reference` == ref, `operator` == receiver header == operator sesi, `shift_id` == duty header, dan `consumed_at` terisi. Verifikasi alokasi yang gagal karena kaitan inkonsisten dibalas `unverifiable` (fail-closed), kecuali bila alokasi membuktikan operasi lain yang mengonsumsi ref — maka `conflict`. Fingerprint historis tetap null dan tidak pernah dikarang server maupun klien; untuk header historis ber-fingerprint null, recorded ditentukan oleh identitas yang terverifikasi server ditambah kesamaan items yang diverifikasi klien. State status yang tidak dikenal klien wajib diperlakukan sebagai `unverifiable` (pending tetap terkunci, resolusi manual).

Backend tidak menghitung fingerprint pada jalur status: respons `recorded` menyertakan fingerprint tersimpan apa adanya (historis boleh null) dan items tersimpan, dan frontend membandingkan keduanya terhadap payload pending persis yang tersimpan. Jika cocok, pending dibersihkan, operasi ditandai berhasil, dan tidak ada stock_movement baru. Jika tidak cocok, pending dipertahankan, UI memasuki keadaan conflict sisi-klien, tidak ada resubmit, pending tidak dibersihkan otomatis, dan resolusi manual diperlukan.

Status hanya read-only. Request status lama yang membawa qty tetap dapat digunakan untuk membaca delivery historis satu-produk selama masa kompatibilitas; request qty lama tidak boleh dipakai untuk membuat penerimaan baru setelah cutover F3-EXT. Untuk delivery historis, response recorded menyertakan satu item ID 5 dengan quantity lama.

POST /api/delivery — action=list/detail (F3-EXT)

- list: daftar header dan ringkasan jumlah detail, dengan scope owner seluruh cabang dan kasir hanya shift miliknya.
- detail: satu header beserta seluruh delivery_item, snapshot nama/satuan, dan waktu penerimaan.
- Aksi list/detail read-only dan tidak mengubah saldo.

13.3 EP-005A — Delivery reference

Kontrak alokasi F3-ENH-01 tetap berlaku tanpa perubahan format:
- operation_id dibuat stabil di klien sebelum alokasi.
- POST /api/delivery-reference mengembalikan ref KRM-DDMMYYYY-NN.
- Satu allocation hanya dapat dikonsumsi satu kali oleh satu delivery header.
- @open dan referensi historis tidak ikut urutan KRM.
- Nomor yang sudah dikonsumsi tidak berubah.

13.4 EP-009 — Catalog extension

Request action=add menambahkan field:
```json
{
  "action": "add",
  "name": "Air Mineral",
  "price": 5000,
  "type": "eceran",
  "unit": "botol",
  "branch_id": "PLAJU",
  "category_id": 2,
  "stock_mode": "untracked"
}
```
(Contoh mengikuti keputusan final pengguna: Air Mineral adalah produk `untracked` — dijual tanpa stok/komposisi dan tidak masuk KRM. `independent` untuk produk jual hanya bila Owner menetapkannya secara eksplisit.)

Response/list harus menyertakan category_id, category_name, stock_mode, dan is_internal selain field katalog existing.

Picker penerimaan KRM (`action=delivery-items` pada endpoint ini): request `{"action": "delivery-items"}`; dapat dibaca owner dan kasir dengan autentikasi/sesi, CSRF, dan proteksi Origin yang sama dengan action list endpoint katalog existing. Eligibility ditetapkan server-side: `branch_id = 'PLAJU'` AND `is_active = 1` AND `stock_mode = 'independent'`; produk `is_internal = 1` (termasuk catalog ID 5) tetap muncul bila memenuhi filter tersebut. Response `{"ok": true, "catalog": [{"id": ..., "name": ..., "unit": ..., "stock_mode": "independent", "is_internal": 0|1}]}` terurut berdasarkan ID. Produk `shared_pool`, `untracked`, nonaktif, dan cabang lain tidak pernah dikembalikan. Action ini tidak mengubah action `list` katalog POS existing. Picker frontend bukan otoritas validasi: backend memvalidasi ulang setiap `catalog_id` pada penerimaan KRM (§13.2).

Aturan:
- category_id wajib dan harus aktif untuk produk baru.
- stock_mode wajib salah satu independent/shared_pool/untracked.
- is_internal ditetapkan oleh sistem dan tidak dapat diaktifkan melalui form katalog umum.
- Produk shared_pool wajib memiliki package_composition valid sebelum diaktifkan.
- Produk internal tidak dapat dijual.
- Perubahan stock_mode untuk produk yang telah memiliki sale_item atau stock_movement ditolak melalui update biasa.
- Kategori tidak menentukan metode stok.

13.5 EP-NEW-007 — Inventory list

POST /api/inventory

Request:
```json
{"action": "list"}
```

Response:
```json
{
  "ok": true,
  "inventory": [
    {
          "catalog_id": 5,
          "name": "Stok Gabungan Dimsum",
          "unit": "buah",
          "stock_mode": "independent",
          "is_internal": true,
          "system_quantity": 100,
          "book_stock": 100,
          "pending_delta": 0,
          "projected_physical": 100,
          "safe_available": 100,
          "available_quantity": null,
          "can_receive": true,
          "can_sell": false
        },
        {
          "catalog_id": 4,
          "name": "Nasi",
          "unit": "porsi",
          "stock_mode": "independent",
          "is_internal": false,
          "system_quantity": 80,
          "book_stock": 80,
          "pending_delta": 0,
          "projected_physical": 80,
          "safe_available": 80,
          "available_quantity": 80,
          "can_receive": true,
          "can_sell": true
        },
    {
      "catalog_id": 6,
      "name": "Air Mineral",
      "unit": "botol",
      "stock_mode": "untracked",
      "is_internal": false,
      "system_quantity": null,
      "available_quantity": null,
      "can_receive": false,
      "can_sell": true
    },
    {
      "catalog_id": 1,
      "name": "Dimsum Mentai",
      "unit": "paket",
      "stock_mode": "shared_pool",
      "is_internal": false,
      "system_quantity": null,
      "available_quantity": 12,
      "can_receive": false,
      "can_sell": true
    },
    {
      "catalog_id": 9,
      "name": "Kopi",
      "unit": "cup",
      "stock_mode": "untracked",
      "is_internal": false,
      "system_quantity": null,
      "available_quantity": null,
      "can_receive": false,
      "can_sell": true
    }
  ]
}
```

system_quantity adalah saldo ledger untuk stock holder independent. available_quantity untuk shared_pool dihitung dari komposisi. Nilai null berarti tidak ada saldo mandiri yang relevan, bukan stok 0. Endpoint ini read-only.

Untuk shared_pool, bila ada komponen wajib yang nonaktif/tidak ditemukan/tidak valid, available_quantity=0 dan can_sell=false; saldo ledger komponen tetap dipertahankan. Ini keputusan teknis F3-EXT 17 Des 2026, bukan persetujuan bisnis/akademik.

13.5a Stok aman saat discrepancy pending (keputusan final pengguna)

Per holder independent server menghitung dari ledger dan satu kasus discrepancy aktif (model A final D1): `book_stock` (saldo ledger), `anchor_physical`/`anchor_book_stock` (observasi fisik terakhir kasus), `projected_physical = anchor_physical + (book_stock - anchor_book_stock)`, `pending_delta = projected_physical - book_stock`, dan `safe_available = max(0, min(book_stock, projected_physical))` (DATABASE_DESIGN §15.3a). Tanpa kasus aktif projected = book_stock dan pending_delta = 0. Field response inventory juga menyertakan `case_status` dan `case_version` kasus aktif bila ada. Seluruh nilai ini dihitung server; klien tidak mengirimkannya dan tidak ada field request yang menimpanya. Field ini tampil pada EP-NEW-007 dan dipakai validasi penjualan. Penjualan tidak berhenti hanya karena discrepancy pending; yang dibatasi adalah jumlah yang melampaui `safe_available`. Penerapan koreksi oleh Owner adalah F5 (§13.12) — F3-EXT tidak membuat mutasi penyesuaian otomatis.

13.6 EP-NEW-008 — Product category

POST /api/product-category

- action=list: semua pengguna terautentikasi dapat melihat kategori aktif yang diperlukan untuk katalog/POS.
- Kebutuhan endpoint: PRD FR-EXT-INV-001 mewajibkan master kategori yang dapat dipilih/diubah Owner dan produk baru wajib kategori aktif; tanpa operasi master terpisah kebutuhan itu tidak dapat dipenuhi hanya dari daftar katalog. Endpoint ini karena itu dipertahankan sebagai proposed endpoint tunggal untuk master kategori (bukan duplikasi katalog), dengan mutasi add/update Owner-only.
- action=add: owner only, request {action, name}.
- action=update: owner only, request {action, id, name, is_active}.
- Nama kategori wajib non-kosong dan unik setelah trim/normalisasi.
- Kategori yang masih digunakan produk tidak dihapus; kategori dapat dinonaktifkan. Produk lama tetap menyimpan category_id historis.

13.7 EP-004 / EP-007 / EP-008 — Audit stok multiproduk

EP-004 POST /api/open:
- Kontrak F3-EXT menambahkan inventory_counts: [{catalog_id, physical_quantity}] untuk seluruh stock holder independent yang wajib diaudit. Pemeriksaan fisik saat BUKA shift wajib (keputusan final pengguna) — bukan hanya tutup shift.
- Server mengambil system_quantity dari ledger setelah proses incoming legacy ID 5 (jika field incoming lama masih digunakan), lalu menyimpan stage=open pada duty_inventory_count. Basis banding adalah `projected_physical` (§13.5a) agar discrepancy pending lama tidak terhitung dua kali.
- Bila selisih bukan nol, server membuat satu `stock_discrepancy` pending per holder (stok aplikasi, stok fisik, selisih, operator, shift, waktu, alasan bila ada, status verifikasi) dan melaporkannya kepada Owner; buka shift tetap berhasil dan discrepancy tidak mengubah saldo (`pending_delta` berikutnya memasukkannya).
- physical dan incoming scalar lama hanya dipertahankan sebagai compatibility alias catalog ID 5 selama transisi.
- Produk shared_pool dan untracked tidak dikirim dalam inventory_counts.

EP-008 POST /api/preview-close:
- Response menambahkan inventory: [{catalog_id, system_quantity, book_stock, pending_delta, projected_physical, safe_available, unit}].
- Snapshot harus memuat seluruh stock holder independent yang masuk audit shift; `system_quantity` pada snapshot pemeriksaan adalah `projected_physical` (basis banding berikutnya, §13.5a).

EP-007 POST /api/close:
- Request menambahkan inventory_counts: [{catalog_id, physical_quantity}] dan preview_inventory: [{catalog_id, system_quantity}].
- Server menghitung ulang saldo dan membandingkan snapshot seluruh item di dalam BEGIN IMMEDIATE. Pembandingan memakai `projected_physical` masing-masing holder (termasuk kasus aktif lintas shift).
- Jika satu saldo berubah sejak preview, respons 409 dan shift tetap aktif.
- Simpan stage=close untuk setiap item. Transisi kasus per holder mengikuti D3: fisik == projected -> kasus tetap pending dengan anchor diperbarui; fisik == book_stock -> kasus ditutup `reconciled_without_adjustment` tanpa movement; fisik berbeda dari keduanya -> anchor diperbarui, kasus tetap aktif; tidak ada kasus kedua yang dibuat selama kasus aktif. Bila hasil pemeriksaan pertama kali menemukan selisih, buat satu kasus `stock_discrepancy` pending untuk catalog_id itu.
- reason wajib bila ada selisih kas atau minimal satu selisih stok.
- Tidak ada penyesuaian saldo otomatis. Approval owner mengikuti alur discrepancy existing.
- physical dan preview_stock lama hanya menjadi compatibility alias untuk catalog ID 5 selama transisi.

13.8 EP-006 — Sale stock-mode rules

Request penjualan tetap menggunakan items yang sudah ada. Perilaku stok ditentukan oleh catalog.stock_mode:
- independent: validasi terhadap `safe_available` holder itu sendiri (§13.5a), lalu kurangi catalog_id produk itu sendiri.
- shared_pool: kebutuhan per komponen DIAGREGASI dari seluruh baris keranjang (beberapa produk shared_pool dapat berbagi komponen yang sama), divalidasi terhadap `safe_available` agregat tiap komponen, lalu kurangi semua component_id pada package_composition dengan quantity × jumlah terjual. Kegagalan satu komponen membatalkan seluruh transaksi.
- untracked: tidak melakukan validasi saldo dan tidak membuat stock_movement.
- is_internal=1: produk ditolak sebagai item penjualan.
- Keranjang campuran shared_pool + untracked dalam satu transaksi sah; dampak stok mengikuti mode tiap baris.
- Semua validasi dan mutasi terjadi dalam transaksi yang sama dengan sale. Kegagalan tidak boleh menyisakan mutasi parsial. Penjualan tetap diizinkan saat discrepancy pending selama kebutuhan tidak melebihi `safe_available`.

Status: terimplementasi di backend web F4. Endpoint ini bukan 501. Harga, subtotal, total, kebutuhan stok, pembayaran, dan kembalian dihitung server; harga dari klien tidak dipercaya. `expected_total` wajib dan harus sama dengan total server saat transaksi diproses; bila berbeda, server menolak 409 `PRICE_CHANGED` tanpa sale/movement.

13.9 Data mutation dan otorisasi

| Operasi | Tabel | Mutasi |
|---|---|---|
| Catalog add/update | catalog | Insert/update |
| Category add/update | product_category | Insert/update |
| Inventory list | inventory_balance / catalog / package_composition | Read only |
| Delivery receive | delivery, delivery_item, stock_movement, delivery_reference_allocation | Insert + consume allocation |
| Delivery list/detail/status | delivery, delivery_item, delivery_legacy | Read only |
| Open shift | duty, duty_inventory_count, stock_movement, delivery (khusus compatibility @open bila digunakan) | Insert |
| Preview close | duty, sale, inventory_balance | Read only |
| Close shift | duty, duty_inventory_count, stock_discrepancy | Insert/update |
| Sale | sale, sale_item, stock_movement, replay | Insert |

Seluruh operasi mutasi wajib menggunakan autentikasi cookie + CSRF + pemeriksaan role/ownership. Otorisasi dilakukan di backend, bukan hanya menyembunyikan kontrol frontend.

13.10 Traceability F3-EXT

| Requirement | Endpoint | Keterangan |
|---|---|---|
| FR-EXT-INV-001 | EP-009, EP-NEW-008 | Kategori produk |
| FR-EXT-INV-002 | EP-009 | stock_mode dan internal flag |
| FR-EXT-INV-003 | EP-NEW-007 | Saldo dan available quantity |
| FR-EXT-DEL-001 | EP-005, EP-005A | Penerimaan KRM multi-item |
| FR-EXT-INV-004 | EP-006 | Pengurangan stok sesuai mode |
| FR-EXT-SHIFT-001 | EP-004, EP-007, EP-008 | Audit inventori per produk |
| FR-EXT-HIST-001 | EP-005 action=list/detail | Riwayat KRM |
| FR-EXT-POS-001 | EP-006 (§13.11) | POS sederhana: keranjang campuran, subtotal/total, histori via state/report |
| FR-EXT-DISC-001 | EP-004/EP-007/EP-008, EP-NEW-007 (§13.5a) | safe_available, projected_physical, anti double-count |
| F5 (dependensi) | stock_discrepancy approve/adjustment (§13.12) | Approval+penyesuaian tetap F5; F3-EXT hanya pending+visibilitas+batasan aman |

--- Akhir Addendum F3-EXT API Contract ---

13.11 POS — POST /api/sale dan status recovery (F4, OD-EXT-1 final)

Status: terimplementasi di backend web F4. Endpoint ini bukan 501. Harga, subtotal, total, kebutuhan stok, pembayaran, dan kembalian dihitung server; harga dari klien tidak dipercaya.

Request:
```json
{
  "key": "<uuid v4 stabil dari klien; sama untuk seluruh retry transaksi yang sama>",
  "shift": 17,
  "items": [
    {"catalog_id": 1, "qty": 2},
    {"catalog_id": 9, "qty": 1}
  ],
  "payment_method": "Tunai | QRIS | Kombinasi",
  "cash_amount": 25000,
  "qr_amount": 0,
  "received": 25000,
  "confirmed": true,
  "expected_total": 20000,
  "qr_photo_ref": null
}
```
`expected_total` wajib; itu total yang disetujui pengguna setelah refresh katalog. Server menghitung total ulang dari katalog dan membandingkan; jika berbeda, transaksi ditolak 409 `PRICE_CHANGED` tanpa sale/stock movement/replay. Harga final tetap dihitung backend.

`key` wajib UUID; `shift` wajib shift aktif milik owner/kasir yang berkewenangan; `items` tidak kosong, `qty` integer 1..1000, dan dukungan `catalog_id` digabung server. `confirmed` wajib true. Untuk QRIS penuh: `cash_amount=0`, `qr_amount=total`, `received=total`; tidak ada input nominal manual di klien. Untuk kombinasi: `cash_amount>0`, `qr_amount>0`, `qr_amount<total`, `received=cash_amount+qr_amount>=total`. Untuk tunai: `qr_amount=0`, `cash_amount=received>=total`. Semua nominal integer rupiah; kembalian = `received-total` (0 bila tidak ada kelebihan).

Response sukses HTTP 200:
```json
{
  "ok": true,
  "duplicate": false,
  "sale": {
    "id": "<key>",
    "shift_id": 17,
    "seller": "kasir",
    "created": "2026-12-17T10:00:00+07:00",
    "payment_method": "Tunai",
    "cash_amount": 25000,
    "qr_amount": 0,
    "received": 25000,
    "change_due": 5000,
    "subtotal": 20000,
    "total": 20000,
    "status": "completed",
    "items": [
      {"catalog_id": 1, "name": "Dimsum Mentai", "unit": "paket", "stock_mode": "shared_pool", "quantity": 2, "unit_price": 10000, "subtotal": 20000}
    ]
  }
}
```
`duplicate=true` pada replay key identik; response memakai hasil asli tanpa mutasi baru. `sale.items` adalah snapshot server (nama/unit/stock_mode/harga/quantity/subtotal), bukan harga klien. Struk digital tidak dicetak; frontend menampilkan respons ini.

Aturan stok (memakai `backend/inventory.py`):
- `independent`: validasi `safe_available` holder itu sendiri, lalu kurangi catalog_id produk.
- `shared_pool`: kebutuhan per komponen DIAGREGASI dari seluruh baris keranjang, divalidasi terhadap `safe_available` agregat komponen, lalu kurangi semua component_id sesuai komposisi. Satu komponen kurang membatalkan seluruh transaksi.
- `untracked`: tanpa validasi kapasitas dan tanpa `stock_movement`.
- Produk nonaktif, tidak ditemukan, atau `is_internal=1` ditolak; komponen wajib nonaktif/tidak valid membuat paket tidak tersedia.
- Discrepancy pending tetap boleh dijual selama kebutuhan tidak melebihi `safe_available`; `pending_delta`/`projected_physical` tidak ditimpa klien.
- Seluruh `sale`, `sale_item`, dan `stock_movement` disimpan dalam satu `BEGIN IMMEDIATE`; kegagalan satu baris membatalkan transaksi (atomic rollback).

Idempotency dan recovery:
- Key sama + fingerprint identik: replay hasil lama, `duplicate=true`, tanpa sale/movement baru.
- Key sama + fingerprint berbeda: 409 `IDEMPOTENCY_CONFLICT`, tidak diproses; klien tidak membuat key baru.
- Fingerprint mencakup versi, cabang, shift, seller, item teragregasi, metode, cash/qr/received, confirmed, dan `qr_photo_ref` bila ada; key tidak termasuk fingerprint.
- `POST /api/sale` dengan `{"action":"status","key":...,"fingerprint":...}` mengembalikan:
  - `{"ok":true,"state":"recorded","duplicate":false,"sale":{...}}` bila transaksi tersimpan;
  - `{"ok":true,"state":"conflict","stored_fingerprint":"..."}` bila key ada tapi fingerprint berbeda;
  - `{"ok":true,"state":"not_recorded"}` bila key tidak ada;
  - `{"ok":true,"state":"definitive_rejection","rejection":{...}}` bila ada tombstone definitif.
- `rejection` memuat `idempotency_key`, `fingerprint`, `owner`, `rejection_status`, `error_code`, `rejected_at`. HTTP 409/422 bukan otomatis definitif; hanya tombstone metadata lengkap yang cocok key/fingerprint/owner/operasi menjadi definitif. Error generik, jaringan, timeout, dan konflik tanpa bukti tetap pending di klien.
- Klien menyimpan request asli + fingerprint di IndexedDB per operator/shift, tanpa password/session token/CSRF. `recorded` cocok diselesaikan; `not_recorded` boleh kirim ulang dengan key asli; `conflict`/`unverifiable` ditahan dan dieskalasi; tidak ada force retry/force delete. IndexedDB tidak menjamin recovery lintas perangkat; backend sumber status.

Error praktis: 400 validasi, 401/403 auth/RBAC/shift lain, 409 idempotency/stok/`PRICE_CHANGED`, 422 produk/qty/pembayaran/`expected_total` tidak valid, 503 `DB_UNAVAILABLE` transien/retryable (bukan definitif), dan 5xx/offline tidak definitif. `INSUFFICIENT_STOCK` memuat `detail.required` dan `detail.safe_available`; `INVALID_PRODUCT` untuk nonaktif/internal; `IDEMPOTENCY_CONFLICT` untuk fingerprint berbeda; `PRICE_CHANGED` untuk total server berbeda dari `expected_total` tanpa penulisan sale.

13.12 Dependensi F5 — verifikasi discrepancy dan koreksi stok

Mengikuti roadmap existing (DATABASE_DESIGN baseline: "Approval selisih stok dan penyesuaian stok tetap F5"; `backend/schema.py` mencatat hal yang sama):

- F3-EXT: pembuatan `stock_discrepancy` pending per item pada buka/tutup shift, daftar pending yang terlihat Owner, perhitungan §13.5a.
- F5: keputusan approve/reject Owner yang menerapkan koreksi — mutasi `penyesuaian` tercatat, penyelesaian `pending_delta`, dan penyesuaian basis banding berikutnya. Tidak ada penyesuaian otomatis di F3-EXT.
- Stale protection (kontrak F5 yang mengikat desainnya sejak EXT): approval wajib membawa `case_version` yang dilihat Owner pada halaman approval. Server menolak dengan 409 (tanpa movement) bila versi/anchor berubah sejak itu atau kasus tidak lagi berstatus `pending`; Owner wajib melihat ulang `pending_delta`/`projected_physical` terbaru sebelum mengajukan kembali. Approve sukses: tepat satu movement penyesuaian sebesar `pending_delta` efektif terbaru + status `approved` dalam satu transaksi; `book_stock` menjadi sama dengan `projected_physical` sebelum approval. Dua approval bersamaan: hanya yang pertama berhasil, berikutnya 409.
- Reject F5: tanpa movement; status -> `recount_required` dengan identitas Owner, waktu, dan alasan tercatat; `safe_available` tidak meningkat. Recount berikutnya: fisik == book_stock -> `reconciled_without_adjustment` (tertutup, tanpa movement); fisik == projected_physical -> kembali `pending` untuk diajukan ulang; berbeda dari keduanya -> anchor diperbarui dan kembali `pending`. Histori audit (`duty_inventory_count`) tidak pernah diubah oleh transisi mana pun.
- Implementasi F5 pada `feature/f5` memakai endpoint berikut, semua owner-only dan CSRF/Origin terlindungi:
  - `POST /api/stock-discrepancy` dengan `action=list|get|approve|reject|recount`; `approve`/`reject` memakai `case_id`, `case_version`, dan `reason`; `approve` juga dapat membawa `anchor_physical`/`anchor_book_stock`; `recount` memakai `physical_quantity` dan `note`. Respons memuat `discrepancy` beserta `book_stock`, `projected_physical`, `pending_delta`, `safe_available`, `case_version`, dan `stock_movement_id` bila approve.
  - `POST /api/correction` dengan `action=list|add`; `add` memakai `operation_id`, `reference_type` (`sale`/`stock_movement`), `reference_id`, `reason`, `act_koreksi` (`batal`/`retur`/`penyesuaian`), `items` untuk sale, serta `qty_kembali`/`direction` untuk `stock_movement`. Respons memuat `correction` beserta `items`; replay identik mengembalikan `duplicate=true` tanpa mutasi baru.
  - `POST /api/cashier` dengan `action=list|add|update`; `add` memakai `user`, `password`, `role`; `update` memakai `user`, `is_active`. Proteksi last owner dan active shift dipegang server.
- Selama koreksi belum diterapkan, discrepancy pending terus dibatasi melalui `safe_available`; penjualan dan penerimaan tetap berjalan normal dalam batas itu. Setelah implementasi F5, approve/reject/recount adalah jalur yang mengubah status/kasus; F3-EXT tetap tidak membuat penyesuaian otomatis.

================================================================================
14. ADDENDUM API F6 — RIWAYAT, LAPORAN, QRIS, BUKTI, BACKUP
================================================================================

Status: IMPLEMENTED F6 pada backend/f6.py dan backend/server.py.
Semua endpoint berikut memakai sesi HttpOnly + CSRF POST (kecuali unduh
foto yang memakai cookie dan path referensi), cabang PLAJU, dan pembatasan
server-side. Kasir hanya melihat transaksi/shift yang menjadi kewenangannya;
owner melihat seluruh cabang. Foto bukti tidak tersedia publik tanpa auth.

14.1 `POST /api/history` — riwayat transaksi dan detail
- Body: `{action: "list"|"detail", date?, period?, shift_id?, operator?,
  payment_method?, status?, limit?, offset?, sale_key?}`.
- `list` mengembalikan `{ok, items[], total, limit, offset, scope}`; item
  memuat snapshot harga historis, kombinasi tunai/QRIS, status, jumlah koreksi
  dan bukti. `detail` (atau `/api/transaction-detail` dengan `sale_key`)
  mengembalikan `{ok, sale, items[], stock_movements[], corrections[],
  evidence, totals}`.
- Batas periode Asia/Jakarta; `date` dan `period` tidak boleh dicampur.
- Kasir: `d.user = sesi.user` pada duty; akses detail transaksi milik
  orang lain 404 (bukan 403) agar tidak membocorkan keberadaan data.
- Endpoint read-only; tidak ada aksi delete/update transaksi asli.

14.2 `POST /api/shift-history` — riwayat shift
- Body: `{date?, period?, shift_id?, operator?, slot?, status: "open"|"closed"?,
  limit?, offset?}`.
- Mengembalikan shift yang terbuka/tutup, kasir, slot, omzet, refund, net,
  jumlah transaksi, dengan scope kasir pada duty miliknya.

14.3 `POST /api/report` — laporan keuangan
- Body legacy default: `{date?, period?, shift_id?, branch_id?}`; mengembalikan
  bentuk `sales_report` F2 (`count`, `total`, `tunai`, `qr`, `items` object,
  `recent_transactions`) untuk kompatibilitas dashboard.
- Body F6: tambahkan `format: "f6"`; mengembalikan
  `{ok, report: {gross_sales, tunai, qr, refund_total, net_sales, total,
  transaction_count, item_count, correction_count, stock_adjustment_units,
  pending_discrepancy_count, items[], stock[], refunds[],
  stock_adjustments[], charts, attribution_policy, generated_at}}`.
- `charts` (aditif) berisi data grafik dari perhitungan backend yang sama:
  `{timezone: "Asia/Jakarta", granularity: "hour"|"day", timeline[],
  payment_composition{tunai, qr, total}, gross_vs_net{gross, net},
  top_products[{catalog_id, name, quantity, subtotal}],
  top_products_basis: "gross_quantity_before_returns"}`. Filter `date`
  menghasilkan bucket per jam (24 bucket); filter `period` menghasilkan bucket
  per hari (jumlah hari bulan, diisi nol untuk hari tanpa transaksi). Jumlah
  `gross`, `tunai`, `qr`, `refund`, `net`, dan `transactions` pada timeline
  harus sama dengan ringkasan laporan. Refund diatribusikan pada
  `correction.time`; `top_products` adalah penjualan bruto sebelum retur.
- Semua perhitungan backend, memakai snapshot `sale_item.historical_price`/
  `historical_name`; refund Tunai dihitung sekali pada `correction_item`
  (`refund_method='Tunai'`, `refund_amount>0`), sedangkan koreksi tanpa
  refund dana (`Penyesuaian stok`) hanya memengaruhi stok, bukan omzet.
- Omzet/bruto memakai total historis `sale_item.subtotal` (bukan uang tunai
  diterima). `qr` = `sale.qr_amount`; `tunai` = total transaksi − `qr`.
  `sale.cash_amount` adalah uang tunai yang diserahkan (termasuk kembalian)
  dan tidak dijumlahkan langsung sebagai omzet.
- Atribusi usulan teknis: penjualan pada `sale.created`; refund/koreksi pada
  `correction.time` (tanggal kejadian) dengan `original_sale_id`/referensi
  sebagai keterkaitan. Kebijakan ini belum persetujuan bisnis dan dilaporkan
  eksplisit di `attribution_policy`.
- Pending discrepancy tidak dihitung sebagai adjustment approved; stok
  internal/untracked tidak menambah omzet.

14.4 `POST /api/qr-reconciliation` — rekonsiliasi QRIS manual
- Body `action: "add"`: `{period: YYYY-MM, merchant_qr_total: integer >= 0,
  note?, branch_id?}`. Server menghitung POS QRIS dari transaksi aktif
  (`payment_method` QRIS/Kombinasi) pada periode, menyimpan/memperbarui satu
  baris per cabang/periode, dan menulis `qr_reconciliation_event` dalam
  transaksi yang sama. `difference = pos_qr_total - merchant_qr_total`;
  review_status `sesuai` hanya bila selisih nol, selain itu
  `perlu_peninjauan` (tanpa threshold bisnis).
- Body `action: "list"`: `{period?, limit?, offset?}`; `action: "events"`:
  `{period?, reconciliation_id?, limit?, offset?}`.
- Owner-only. Kasir 403. Tidak ada penurunan nilai merchant karena refund
  tunai; tidak ada gateway/webhook/automasi refund.

14.5 `POST /api/photo-upload` — bukti pembayaran QRIS/kombinasi
- Multipart: `sale_key` (ID sale) + `photo` (JPEG/PNG/PDF, maks 5 MB; validasi
  magic bytes/conten type, bukan hanya ekstensi). Nama/path dijadikan referensi
  aman `photo/...`; file tidak di-serve publik.
- Hubungkan ke `sale_id` yang sudah ada; kasir hanya untuk transaksi miliknya.
  Gagal validasi/upload tidak menulis ulang sale (tidak ada duplicate sale).
  Upload kedua untuk sale yang sama 409; foto lama tidak dihapus otomatis.
- `POST /api/photo-download/{photo_ref}` (atau `GET` dengan cookie) memerlukan
  sesi dan kewenangan; respon `Cache-Control: no-store`, `X-Content-Type-Options:
  nosniff`. Owner/kasir yang berwenang dapat melihat; kasir lain 404.

14.6 `POST /api/backup` — backup, verifikasi, restore terisolasi (owner-only)
- `action: "create"`: backup SQLite via backup API, salin bukti QRIS (`photos/`)
  dan foto produk (`product_photos/`), hitung SHA-256 tiap file, `integrity_check`,
  `foreign_key_check`, jumlah record relevan, dan manifest JSON v2. Backup
  menggunakan medium snapshot yang konsisten; file media berasal dari snapshot
  yang sama dengan database.
- `action: "list"`: daftar manifest, termasuk `legacy_compatible`; path backup/media pada respons di-resolve absolut agar klien dapat memakai langsung, sementara file manifest tetap relatif.
- `action: "verify"`: `{backup_path}`; verifikasi ulang manifest/integritas:
  keberadaan database, SHA-256 database, `integrity_check`, `foreign_key_check`,
  schema version, manifest hash/huruf, jumlah record pada manifest, semua file
  QRIS/foto produk, SHA-256/ukuran file, dan konsistensi referensi DB terhadap
  file fisik. File extra, symlink/escape, manifest rusak, atau checksum mismatch
  menghasilkan 400/403 yang jelas; status partial tidak diperlakukan sebagai
  sukses.
- `action: "restore"`: `{backup_path, target_path, overwrite?}`; restore ke path
  target terpisah. Server memverifikasi backup, membuat staging media+DB,
  memverifikasi ulang staging, lalu menujukan media/database ke target. Jika
  gagal atau `overwrite=true`, rollback mengembalikan kondisi target sebelum
  restore. Target harus berada di dalam direktori backup terisolasi (`backup/`),
  tidak boleh ada (kecuali `overwrite=true`), dan tidak boleh database
  operasional/aktif atau hardlink ke sana; path luar 403, target sudah ada 409,
  operasional 403. Tidak ada UI restore yang menimpa produksi.
- Backup/restore hanya owner; kliensi tidak dapat memilih path database aktif.
- Backup file bukti QRIS dan foto produk disalin agar referensi tetap valid;
  manifest memuat `photos_files`/`product_photos_files` (path, size, SHA-256),
  `photos_copied`, `photos_verified`, counts, dan path foto. Backup gagal
  verifikasi foto jika bukti hilang/berubah atau ada file extra/symlink.
- Restore tidak menyentuh database aktif; pengguna tidak boleh lupa target dan
  harus memverifikasi hasil dengan `/api/backup/verify` atau endpoint verify
  internal sebelum memakai target. Legacy manifest v1 (tanpa field v2) tetap
  diverifikasi dengan yang tersedia dan ditandai `legacy_compatible`.

14.7 Perubahan schema/marker F6
- `PRAGMA user_version=7` dengan marker `f6_schema_marker(revision=1)`.
- Tabel: `qr_reconciliation` (audit columns/backfill), `qr_reconciliation_event`,
  `qr_payment_evidence`, `f6_schema_marker`.
- Upgrade v5→v6→v7 aditif/transaksional/fail-closed; idempotent; data historis
  dipertahankan; test memakai fixture `.local/test/`, bukan database operasional.

## Manajemen kata sandi akun web

POST JSON dengan cookie sesi aktif, Origin yang diizinkan dan `X-CSRF-Token` terikat sesi. Identitas pelaksana selalu dari sesi. Masukan bersifat rahasia dan tidak boleh direkam.

- `POST /api/password-change` — Owner/Kasir: `current_password`, `new_password`, `confirm_password`. Cabut semua sesi sendiri dan kembali ke login.
- `POST /api/password-reset` — hanya Owner: tiga kolom yang sama ditambah `target_user` (hanya Kasir). `current_password` milik Owner. Hanya sesi Kasir target dicabut; shift tetap berjalan.

Kata sandi baru harus 12–128 karakter, tidak kosong, berbeda dari sebelumnya dan sesuai konfirmasi. Respons 200 `{"ok":true}`; 400 data/verifikasi salah, 401 sesi tidak sah, 403 CSRF/otorisasi, 429 pembatasan verifikasi. Pemulihan Owner hanya via CLI administratif, lihat RAILWAY_DEPLOYMENT_GUIDE.md.

## Saldo awal inventori production

Hanya database production baru yang memiliki baris `production_origin_marker` untuk cabang PLAJU dan belum memiliki aktivitas operasional (shift, penjualan, kiriman, koreksi, selisih, rekonsiliasi QRIS, atau mutasi selain stok awal sistem nol). Database legacy tanpa marker origin tidak pernah memperoleh akses inisialisasi ulang.

- `POST /api/initial-inventory` action `status` (Owner) — status kelayakan, produk independent aktif, dan detail saldo awal tercatat.
- `POST /api/initial-inventory` action `record` (hanya Owner; session + CSRF + RBAC) — payload `operation_id` (8–64 karakter alfanumerik/titik/garis), `reason` opsional maksimal 200 karakter, `items:[{catalog_id,quantity}]` tidak kosong, maksimal 100 item, quantity bilangan bulat 0–1000000. Produk harus active independent PLAJU; duplikat/shared_pool/untracked ditolak.
- Respons 200 `{ok:true, duplicate:false|true, initial_balance:{...}}`; 400 input/produk tidak valid; 401 sesi; 403 CSRF/role; 409 sudah tercatat atau aktivitas operasional sudah ada (`ALREADY_RECORDED`, `OPERATIONAL_ACTIVITY`, `NOT_PRODUCTION_ORIGIN`).
- Pencatatan berjalan dalam satu `BEGIN IMMEDIATE`, hanya menulis `stock_movement` bertipe `awal` dengan `reference_id=operation_id`, aktor, waktu, dan alasan, lalu menandai `initial_inventory_balance(branch_id,operation_id,payload_fingerprint,initialized_at,initialized_by,reason,item_count,total_quantity)`. Tidak membuat delivery, sale, atau stock_discrepancy. Double submit dengan operation_id dan payload sama mengembalikan 200 `duplicate:true`; operation_id sama dengan payload berbeda atau operasi berbeda mengembalikan 409.
- `/api/inventory` action `list` untuk Owner menyertakan `initial_balance` status. Response list untuk Kasir tidak berubah.
- Schema tetap `PRAGMA user_version=7`; dua tabel baru (`production_origin_marker`, `initial_inventory_balance`) ditambahkan aditif dan idempoten. Restart/backup/restore mempertahankan marker dan saldo.
- UI Owner: tombol “Catat Saldo Awal” hanya tersedia sebelum aktivitas operasional; modal menampilkan nama/satuan produk, validasi bilangan bulat 0–1000000, alasan opsional (default “Saldo awal inventori”), ringkasan/konfirmasi, dan setelah sukses menampilkan status serta mutasi `awal`. Database non-origin menampilkan alasan tombol tidak tersedia.
- Alias route `POST /api/initial-inventory-balance` diperlakukan sama dengan `/api/initial-inventory` dan terdaftar Owner-only di RBAC.
- Untuk database production v7 yang dibuat sebelum penanda origin, gunakan migrasi eksplisit `python -m backend.migrate_production_origin --confirm` hanya setelah verifikasi bukti; lihat RAILWAY_DEPLOYMENT_GUIDE.md. Tidak ada marker otomatis atau migrasi data destruktif.
