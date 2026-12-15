# API_CONTRACT.md — Versi 1.1 Draft

# STAGE 4 — API CONTRACT
Dimsum Mentai Cihuy — Responsive Web POS & Inventory Management System

================================================================================
1. DOCUMENT CONTROL
================================================================================

| Atribut | Nilai |
|---------|-------|
| Nama dokumen | API_CONTRACT — Dimsum Mentai Cihuy Web POS & Inventory |
| Versi | 1.1 Draft |
| Status | Draft untuk review |
| Tanggal | 11 Des 2026 |
| Repository target | C:\capstone\cihuy-web |
| File output | C:\capstone\cihuy-web\docs\API_CONTRACT.md |
| Referensi wajib | PROJECT_SCOPE.md (v1.0 Draft), MIGRATION_AUDIT.md (v1.1), PRD.md (v1.2.1), SYSTEM_ARCHITECTURE.md, DATABASE_DESIGN.md |
| Sumber audit | central/service.py (read-only), migration_v4.py (read-only), app/src/main/assets/*.sql (read-only) |
| Pemilik dokumen | Tim pengembang capstone |

Keterangan status endpoint:
| Label | Arti |
|-------|------|
| Existing | Endpoint yang sudah ada di backend Android (central/service.py), diverifikasi terhadap source aktual |
| Adapted | Endpoint existing yang disesuaikan untuk web (response format, auth scheme) |
| Proposed new | Endpoint baru yang diusulkan untuk web, belum tersedia |

Catatan: Tidak ada klaim bahwa endpoint "Proposed new" telah tersedia. Semua endpoint "Existing" diverifikasi secara read-only terhadap central/service.py.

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
| EP-005 | delivery | /api/delivery | POST | Ya | Semua | Terima kiriman stok (action=receive/status; shift, qty, ref hasil alokasi, operation_id wajib untuk receive) | Existing + F3-R2 status read-only + F3-ENH-01 alokasi wajib | service.py:264-279 |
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

Total: 20 endpoint logis (sudah diverifikasi terhadap source aktual).

================================================================================
4. PROPOSED WEB API (BELUM TERSEDIA)
================================================================================

| Endpoint ID | Operasi | Path | Method | Auth | Role | Deskripsi | Status |
|-------------|---------|------|--------|------|------|-----------|--------|
| EP-NEW-001 | Session validation | /api/session | GET | Ya | Semua | Validasi sesi saat browser refresh | Proposed new |
| EP-NEW-002 | CSRF token | /api/csrf-token | GET | Ya | Semua | Ambil token CSRF untuk proteksi cookie | Proposed new |
| EP-NEW-003 | List stock discrepancies | /api/stock-discrepancy | POST | Ya | Owner only | Daftar temuan selisih stok (BUG-10) | Proposed new |
| EP-NEW-004 | Detail, approve, reject stock discrepancy | /api/stock-discrepancy/:id | POST | Ya | Owner only | Detail/approve/reject temuan selisih stok via action enum | Proposed new |

Total existing: 20. Total proposed new: 4. Grand total: 24 endpoint logis.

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

Request: `{"action": "add", "reference_type": "sale|stock_movement", "reference_id": "string", "reason": "string", "act_koreksi": "batal|penyesuaian|retur", "qty_kembali": int, "operation_id": "string (UUID, opsional)", "direction": "masuk|keluar", "refund_confirmed": true}`

Response: `{ok: true}` atau `{ok: true, correction: [...]}`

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

Request (multipart/form-data): sale_key: string (UUID), photo: file (JPEG, max 5 MB)
Response: `{ok: true, photo_ref: "photo/<sale_key>.jpg"}`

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

================================================================================
8. IDEMPOTENCY
================================================================================

- Satu transaksi memiliki idempotency key (key) yang stabil, harus valid UUID.
- Key sama dan fingerprint identik: kembalikan hasil sebelumnya dari replay, tanpa mutasi baru.
- Key sama dengan fingerprint berbeda: 409 conflict, tidak diproses.
- Definitive rejection: ditandai di rejected_uuid dengan metadata lengkap (idempotency key, fingerprint, owner, status, error code, timestamp), tidak dapat dicoba lagi. rejected_key saja tidak cukup sebagai bukti definitive rejection.
- Generic error: bukan definitive rejection, masuk recovery flow.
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
| FR-HISTORY-001 | EP-003 | /api/state | Riwayat transaksi |
| FR-REPORT-001 | EP-012 | /api/report | Laporan keuangan |
| FR-REPORT-002 | — | — | Ekspor PDF (P1, belum ada endpoint) |
| FR-ACCOUNT-001 | EP-013 | /api/cashier | Manajemen akun |

================================================================================
12. MIGRATION CLASSIFICATION
================================================================================

| Endpoint ID | Klasifikasi | Alasan |
|-------------|-------------|--------|
| EP-001 s.d. EP-020 | REUSE WITH ADAPTATION | Endpoint existing dapat dipakai ulang via fetch(), tetapi autentikasi berubah dari Bearer token ke HttpOnly Cookie dan format response disesuaikan |
| EP-NEW-001 | REBUILD | Endpoint baru untuk session validation web |
| EP-NEW-002 | REBUILD | Endpoint baru untuk CSRF token |

--- Akhir dokumen API_CONTRACT.md versi 1.1 Draft ---
