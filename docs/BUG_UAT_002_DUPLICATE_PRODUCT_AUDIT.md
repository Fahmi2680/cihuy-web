# BUG-UAT-002 — Audit Duplikasi Produk

Tanggal audit: 2026-12-20
Mode: READ-ONLY — tidak ada perubahan kode, database, data produk, stok, atau transaksi.
Database utama audit: `.local/testing/cihuy-testing-2026.sqlite` (schema v7)
Pembanding snapshot: `.local/testing/backups/restore-uat-20261220.sqlite`

## Ringkasan Eksekutif

Ditemukan dua produk aktif dengan nama identik **Dimsum Mentai**:

- **ID #0** — produk seed kanonik, `type=paket`, `stock_mode=shared_pool`, memiliki komposisi `0 -> 5 x 8`, dan memiliki **1.003 transaksi**.
- **ID #15** — produk tambahan di luar seed, `type=eceran`, `stock_mode=shared_pool`, **tanpa komposisi**, **0 transaksi**, **0 mutasi stok**, dan **tidak dapat dijual**.

Duplikasi terjadi karena backend dan frontend sama-sama tidak memvalidasi nama produk yang sudah ada. Backend juga mengizinkan produk `type=eceran` dengan `stock_mode=shared_pool` langsung aktif tanpa komposisi. Akibatnya ID #15 muncul di katalog POS dengan nama yang sama, tetapi gagal saat checkout.

Rekomendasi paling aman: **nonaktifkan ID #15**, pertahankan ID #0 sebagai produk kanonik, jangan hapus atau gabungkan ID, lalu tambahkan validasi duplikasi nama dan validasi kombinasi tipe/mode stok.

---

## 1. Root Cause

### 1.1 Tidak ada validasi nama unik pada katalog

Backend `_handle_catalog()` pada `backend/server.py:1993-2038` hanya memeriksa:

- nama wajib string dan tidak kosong;
- nama tidak sama persis dengan `"Stok Gabungan Dimsum"`.

Tidak ada query yang memeriksa apakah nama sudah dipakai produk lain. Produk langsung di-insert pada `backend/server.py:2034-2037`.

Validasi yang sama juga tidak ada pada action `update` (`backend/server.py:2039-2098`), sehingga produk yang sudah ada pun bisa di-rename menjadi nama duplikat.

Sebagai pembanding, endpoint kategori di `backend/server.py:2154-2167` sudah memiliki pemeriksaan `lower(name)=lower(?)`. Validasi serupa tidak diterapkan pada katalog.

### 1.2 Tidak ada unique constraint di database

Tabel `catalog` dibuat dari `backend/schema_assets/ledger.sql:1` dengan kolom `name TEXT NOT NULL`, tanpa `UNIQUE`. `PRAGMA index_list(catalog)` pada database audit tidak menunjukkan index unik untuk `name`.

Dengan demikian database sendiri tidak mencegah dua baris dengan nama sama.

### 1.3 Produk `eceran` + `shared_pool` tanpa komposisi dapat langsung aktif

Pada `backend/server.py:2015-2023`:

```python
initial_active = 0 if cat_type == "paket" else 1
...
elif initial_active == 1 and stock_mode is None:
    pending = (400, {"ok": False, "error": "stock_mode wajib untuk produk aktif"})
```

Aturan tersebut hanya mewajibkan `stock_mode` tidak null. Tidak ada aturan bahwa:

- `shared_pool` harus bertipe `paket`; atau
- produk `shared_pool` aktif harus memiliki komposisi kanonik `5 x 8`.

Akibatnya kombinasi `type=eceran` + `stock_mode=shared_pool` diterima dan langsung aktif (`is_active=1`) meskipun tidak memiliki `package_composition`.

### 1.4 Frontend tidak mencegah duplikasi maupun kombinasi tidak valid

`frontend/src/features/owner/CatalogPage.tsx:208-248` (`handleAdd`) hanya memeriksa:

- nama, harga, dan unit tidak kosong;
- kategori dipilih;
- `stock_mode` dipilih untuk tipe `eceran`.

Tidak ada pemeriksaan nama terhadap daftar produk yang sudah dimuat. Form juga menyediakan pilihan `Eceran` dan `Shared Pool` secara bebas (`CatalogPage.tsx:375-390`), sehingga pengguna dapat membuat produk seperti ID #15.

`handleUpdate` (`CatalogPage.tsx:260-297`) juga tidak memeriksa duplikasi nama.

### 1.5 ID #15 bukan produk seed

`scripts/seed_testing_2026.py:42-59` hanya mendefinisikan produk ID 0–14. ID #15 tidak ada dalam daftar seed. Database aktif berisi 16 produk (ID 0–15), sehingga ID #15 konsisten dengan produk yang ditambahkan melalui endpoint/form katalog setelah seed.

Tabel `catalog` tidak memiliki kolom `created_at` atau audit pembuat, sehingga waktu dan aktor pembuatan ID #15 tidak dapat dibuktikan dari database. Yang dapat dibuktikan: ID #15 bukan bagian seed dan namanya sama dengan ID #0.

### 1.6 Produk duplikat muncul di POS tetapi tidak bisa dijual

`backend/server.py:1975-1984` menampilkan katalog kasir dengan filter:

```sql
where c.is_active=1 and c.price>0
and (c.type<>'paket' or exists (
    select 1 from package_composition pc2
    where pc2.package_id=c.id and pc2.component_id=5 and pc2.quantity=8
))
```

Karena ID #15 bertipe `eceran`, filter `c.type<>'paket'` meloloskannya meskipun tidak punya komposisi. Frontend POS merender seluruh katalog aktif non-internal (`frontend/src/features/cashier/PosPage.tsx:111`, `:514-520`) dan `stockModeLabel()` menampilkan `shared_pool` sebagai `"Paket"` (`PosPage.tsx:38-43`).

Saat checkout, `backend/inventory.py:253-260` menolak ID #15:

```text
paket tanpa komposisi
```

dan `backend/inventory.py:81-86` mengembalikan ketersediaan 0 karena `package_composition` kosong.

---

## 2. Perbandingan Kedua Produk

Sumber: query read-only `catalog` pada `.local/testing/cihuy-testing-2026.sqlite`.

| Field | ID #0 | ID #15 | Status |
|---|---|---|---|
| `name` | Dimsum Mentai | Dimsum Mentai | Sama |
| `price` | 22000 | 22000 | Sama |
| `branch_id` | PLAJU | PLAJU | Sama |
| `type` | `paket` | `eceran` | **Berbeda** |
| `unit` | pcs | pcs | Sama |
| `is_active` | 1 | 1 | Sama-sama aktif |
| `photo_ref` | `product_photos/testing-prod-00.png` | `product_photos/75d3b421b5ce472bb695e293c45b038e.png` | **Berbeda** |
| `category_id` | 1 (Dimsum) | 1 (Dimsum) | Sama |
| `stock_mode` | `shared_pool` | `shared_pool` | Sama |
| `is_internal` | 0 | 0 | Sama |
| `package_composition` | `component_id=5, quantity=8` | Tidak ada | **Berbeda** |
| `safe_available` | 8 | 0 | **Berbeda** |
| `can_sell` (inventory) | true | false | **Berbeda** |

Catatan foto:

- File `product_photos/testing-prod-00.png` untuk ID #0 tersedia.
- File `product_photos/75d3b421b5ce472bb695e293c45b038e.png` untuk ID #15 tersedia di database aktif (ukuran 1.124.971 byte, mtime 2026-12-20 14:11:05).
- Pada snapshot `restore-uat-20261220.sqlite`, ID #15 ada dengan `photo_ref=NULL`; perbedaan ini menunjukkan foto ID #15 ditambahkan setelah backup snapshot dibuat. Duplikasi nama tetap ada di kedua database.

### Apakah keduanya produk yang sama?

Secara tampilan dan harga, keduanya sama: nama, harga Rp22.000, unit `pcs`, kategori Dimsum, cabang PLAJU, dan mode `shared_pool`.

Secara fungsi, **tidak sepenuhnya sama**:

- ID #0 adalah paket kanonik dengan komposisi 1 paket = 8 unit stok gabungan (catalog ID 5). ID #0 dapat dijual dan memiliki riwayat transaksi.
- ID #15 adalah `eceran` dengan `shared_pool` tetapi tanpa komposisi. ID #15 tidak dapat memenuhi aturan `shared_pool` dan selalu gagal saat checkout.

Dengan demikian ID #15 adalah **duplikat tidak lengkap/tidak valid**, bukan produk alternatif yang berfungsi.

---

## 3. Riwayat Transaksi

### 3.1 Ringkasan `sale_item`

| Metrik | ID #0 | ID #15 |
|---|---:|---:|
| Baris `sale_item` | 1.003 | 0 |
| Jumlah transaksi unik | 1.003 | 0 |
| Total quantity | 1.488 | 0 |
| Total subtotal | Rp31.250.000 | Rp0 |
| Transaksi status `aktif` | 1.002 transaksi / 1.487 qty | 0 |
| Transaksi status `batal` | 1 transaksi / 1 qty | 0 |
| Rentang tanggal | 2026-01-01 s.d. 2026-12-31 | — |

### 3.2 Snapshot nama dan harga historis ID #0

| `historical_name` | `historical_price` | Baris | Quantity | Subtotal |
|---|---:|---:|---:|---:|
| Dimsum Mentai | 20000 | 507 | 743 | Rp14.860.000 |
| Dimsum Mentai | 22000 | 496 | 745 | Rp16.390.000 |

Nama historis selalu `Dimsum Mentai`; tidak ada snapshot nama lain. Perubahan harga 20.000 -> 22.000 tercatat pada transaksi historis dan tidak boleh diubah.

ID #0 tercatat di seluruh 12 bulan 2026 (Januari–Desember), dengan jumlah transaksi bulanan antara 61 dan 96 transaksi.

### 3.3 Transaksi batal dan koreksi ID #0

Terdapat satu transaksi batal yang melibatkan ID #0:

- Sale ID: `b4b71916-02f4-4bc4-96be-7029f10939d3`
- Status sale: `batal`
- Item sale: ID #0 qty 1, ID #1 qty 1, ID #2 qty 1
- Correction: `#51`, `act_koreksi=batal`, `reason=Pembatalan transaksi UAT RET-04`, actor `owner`
- Refund total: Rp80.500
- Refund item ID #0: Rp22.000 (`correction_item` id 56)
- Pemulihan stok komponen: `stock_movement` id 8158, catalog 5, `type=masuk`, quantity 24 (`3 paket x 8`), reason `Koreksi stok (correction #51)`

### 3.4 Transaksi ID #15

- `sale_item` untuk `catalog_id=15`: **0 baris**
- Tidak ada transaksi yang memuat ID #0 dan ID #15 bersama: **0**
- Tidak ada referensi ID #15 pada `replay.result`: **0**
- ID #15 belum pernah digunakan dalam transaksi apa pun.

---

## 4. Riwayat Inventori

### 4.1 Mutasi stok langsung

| Tabel / referensi | ID #0 | ID #15 |
|---|---:|---:|
| `stock_movement.catalog_id` | 0 | 0 |
| `delivery_item.catalog_id` | 0 | 0 |
| `stock_discrepancy.catalog_id` | 0 | 0 |
| `duty_inventory_count.catalog_id` | 0 | 0 |
| `package_composition.package_id` | 1 (`0 -> 5 x 8`) | 0 |
| `package_composition.component_id` | 0 | 0 |
| `correction_item.catalog_id` | 1 (correction #51) | 0 |

Keduanya tidak memiliki saldo stok terpisah. Keduanya `stock_mode=shared_pool`, sehingga tidak memiliki baris `stock_movement` atas nama catalog 0 atau 15.

### 4.2 Stok gabungan yang dipakai ID #0

Stok fisik bersama ada pada catalog ID 5 (`Stok Gabungan Dimsum`):

- Saldo buku catalog 5: **1.083 unit**
- Ada discrepancy aktif `#33` berstatus `pending`:
  - `anchor_physical = 100`
  - `anchor_book_stock = 1.115`
  - `projected_physical = 100 + (1.083 - 1.115) = 68`
  - `safe_available = min(1.083, 68) = 68`
- Ketersediaan jual ID #0 = `floor(68 / 8) = 8` paket
- Ketersediaan jual ID #15 = `0` karena tidak memiliki `package_composition`

### 4.3 Pemakaian stok tidak langsung oleh penjualan ID #0

Penjualan `shared_pool` mencatat mutasi keluar pada komponen catalog 5:

- Jumlah transaksi yang memuat ID #0: **1.003 transaksi**
- Baris `stock_movement` catalog 5, `type=keluar`, `reason=Penjualan paket`, untuk sale yang memuat ID #0: **1.734 baris**
- Total quantity mutasi tersebut: **20.696 unit** — angka ini mencakup seluruh paket `shared_pool` dalam transaksi yang sama, bukan hanya porsi ID #0.
- Porsi teoretis ID #0 saja: `1.488 quantity x 8 = 11.904 unit`
- Total quantity seluruh baris `shared_pool` yang terjual: 7.303 paket; total mutasi keluar catalog 5 = `7.303 x 8 = 58.424 unit` (cocok dengan data).

Catatan: data seed mencatat beberapa baris mutasi per transaksi untuk paket berbeda dalam satu sale; karena itu jumlah baris (1.734) lebih besar dari jumlah transaksi (1.003).

### 4.4 Koreksi, retur, delivery, discrepancy

- Koreksi/retur ID #0: 1 `correction_item` pada correction #51; sale batal; refund ID #0 Rp22.000; pemulihan komponen 24 unit melalui stock movement 8158.
- Koreksi/retur ID #15: 0.
- Delivery ID #0: 0; delivery ID #15: 0.
- Stock discrepancy ID #0: 0; ID #15: 0.
- `duty_inventory_count` ID #0: 0; ID #15: 0.
- ID #15 tidak memiliki referensi langsung maupun tidak langsung ke ledger stok, koreksi, delivery, discrepancy, atau komposisi paket.

---

## 5. Dampak Duplikasi

### 5.1 Apakah stok keduanya terpisah?

Tidak. Keduanya `shared_pool`. Namun hanya ID #0 yang memiliki jalur konsumsi sah ke catalog 5 melalui komposisi `0 -> 5 x 8`. ID #15 tidak memiliki komposisi, sehingga tidak memiliki jalur stok sama sekali.

### 5.2 Risiko di POS dan laporan

- Katalog kasir menampilkan dua kartu dengan nama dan harga sama (`Dimsum Mentai`, Rp22.000/pcs).
- Kartu POS tidak menampilkan ID produk; kasir tidak dapat membedakan ID #0 dan ID #15 dari nama/harga.
- ID #15 lolos filter katalog kasir karena `type=eceran`, padahal `shared_pool` tanpa komposisi.
- Jika kasir memilih ID #15 dan checkout, backend menolak dengan `422 INVALID_PRODUCT` / `paket tanpa komposisi`; transaksi tidak tersimpan.
- Jika suatu saat komposisi ditambahkan ke ID #15, penjualan akan terpecah ke dua catalog ID dengan nama sama dan laporan/riwayat menjadi ambigu.

### 5.3 Apakah aman menonaktifkan salah satunya?

**ID #15 — aman dinonaktifkan.**

- 0 `sale_item`
- 0 `stock_movement`
- 0 `correction_item`
- 0 `delivery_item`
- 0 `stock_discrepancy`
- 0 `duty_inventory_count`
- 0 `package_composition`

Menonaktifkan ID #15 (`is_active=0`) tidak mengubah transaksi, stok, atau histori. Produk tetap tersimpan sebagai baris katalog dan dapat diaktifkan kembali bila diperlukan.

**ID #0 — jangan dinonaktifkan atau dihapus.**

- 1.003 transaksi historis
- 1 koreksi/retur
- komposisi kanonik dan pemakaian stok gabungan
- menjadi produk utama yang dijual

Menonaktifkan ID #0 akan menghilangkan produk sah dari POS dan berisiko mengganggu operasional.

### 5.4 Apakah perlu pemetaan atau penggabungan data?

Tidak untuk ID #15 dalam kondisi sekarang, karena ID #15 tidak memiliki transaksi maupun mutasi. Tidak ada data historis yang perlu dipindahkan ke ID #0.

Jangan menghapus baris atau menggabungkan ID tanpa persetujuan eksplisit. Jika di masa depan ID #15 sempat memiliki transaksi, penggabungan ID akan memerlukan migrasi data dan audit terpisah.

### 5.5 Risiko penghapusan

- Menghapus ID #15 saat ini tidak akan memutus foreign key karena belum ada referensi, tetapi tetap tidak disarankan: menghilangkan jejak katalog, foto, dan potensi audit.
- Menghapus ID #0 fatal karena direferensikan oleh `sale_item`, `correction_item`, `package_composition`, dan histori laporan.
- Menonaktifkan ID #15 adalah tindakan paling aman dan reversibel.

---

## 6. Rekomendasi Tindakan Paling Aman

1. **Nonaktifkan ID #15** melalui menu Owner Katalog atau endpoint `POST /api/catalog` action `update` dengan `id=15`, `is_active=0`, tanpa mengubah nama, harga, kategori, atau `stock_mode`. Pertahankan baris dan file fotonya.
2. **Pertahankan ID #0 sebagai satu-satunya produk Dimsum Mentai yang aktif**; jangan ubah komposisi, harga historis, atau riwayatnya.
3. **Jangan menghapus ID #15 dan jangan menggabungkan ID** pada tahap ini.
4. Setelah ID #15 nonaktif, verifikasi:
   - katalog kasir/POS hanya menampilkan satu `Dimsum Mentai` aktif;
   - ID #15 tetap ada di daftar Owner dengan status nonaktif;
   - jumlah `sale_item`, `stock_movement`, `correction`, dan bukti transaksi tidak berubah.
5. **Jangan melakukan migrasi atau perubahan schema** sebelum validasi baru disetujui dan diuji.

---

## 7. Usulan Validasi Duplikasi untuk Produk Baru

### 7.1 Backend — wajib menjadi otoritas

Pada `POST /api/catalog` action `add` dan `update`:

1. Normalisasi nama: `trim`, case-insensitive (`lower(trim(name))`), dan pertimbangkan menyeragamkan spasi berlebih.
2. Tolak jika nama sudah dipakai produk lain:
   - `add`: `SELECT 1 FROM catalog WHERE lower(trim(name)) = lower(trim(?))`
   - `update`: tambahkan `AND id <> ?`
3. Kembalikan error definitif yang jelas, misalnya HTTP `409` dengan code `DUPLICATE_PRODUCT_NAME` dan pesan `Nama produk sudah digunakan`.
4. Pertahankan larangan nama internal `"Stok Gabungan Dimsum"`.
5. Terapkan aturan yang sama saat update nama, bukan hanya saat add.

Validasi kategori di `backend/server.py:2154-2167` dapat dijadikan pola implementasi.

### 7.2 Validasi kombinasi tipe dan `stock_mode`

Sesuai model saat ini, `shared_pool` adalah paket yang mengonsumsi komposisi:

- Tolak atau jadikan draft `type=eceran` + `stock_mode=shared_pool`; jangan langsung aktif.
- Untuk `type=paket` + `stock_mode=shared_pool`, wajibkan komposisi kanonik `component_id=5, quantity=8` sebelum aktivasi.
- Produk `shared_pool` tanpa komposisi tidak boleh muncul sebagai produk jual aktif di katalog kasir/POS.
- Pertimbangkan menyaring katalog kasir berdasarkan `shared_pool_available > 0`, atau menampilkan status tidak tersedia, bukan hanya memfilter `type<>'paket'`.

### 7.3 Frontend

- Sebelum mengirim `addCatalog`, bandingkan nama yang sudah di-trim dan lowercase dengan `products` yang sudah dimuat; tampilkan error inline dan jangan panggil API bila duplikat.
- Terapkan pemeriksaan yang sama pada form edit (`handleUpdate`), dengan mengecualikan ID yang sedang diedit.
- Batasi pilihan `stock_mode` berdasarkan `type`, atau tampilkan peringatan bahwa `shared_pool` membutuhkan komposisi paket.
- Tampilkan ID produk atau penanda unik di kartu POS bila nama produk dapat sama, untuk mengurangi ambiguitas operasional.
- Backend tetap harus menjadi penentu akhir; validasi frontend hanya mencegah kesalahan pengguna.

### 7.4 Database (opsional, setelah cleanup)

Setelah duplikat yang ada ditangani dan disetujui:

- Pertimbangkan unique index pada nama ter-normalisasi, misalnya ekspresi `lower(trim(name))`.
- Jangan menambahkan constraint sebelum duplikat lama dibersihkan/dinonaktifkan; migrasi harus menangani data lama secara eksplisit.
- Untuk tahap BUG-UAT-002 ini: **tidak ada migrasi**.

### 7.5 Test yang perlu ditambahkan nanti

Backend:

- add nama sama persis -> 409 `DUPLICATE_PRODUCT_NAME`;
- add nama beda kapitalisasi/spasi -> 409;
- add nama unik -> 200;
- update nama menjadi nama produk lain -> 409;
- update produk sendiri dengan nama sama -> tetap 200;
- `eceran` + `shared_pool` tanpa komposisi ditolak atau dibuat draft nonaktif;
- `paket` + `shared_pool` tanpa komposisi tidak tampil di katalog kasir dan tidak bisa dijual.

Frontend:

- unit test `CatalogPage` menolak duplikat sebelum `addCatalog` dipanggil;
- unit test edit menolak rename duplikat;
- E2E POS memastikan hanya satu `Dimsum Mentai` aktif yang tampil dan dapat dijual.

---

## 8. File Kode yang Perlu Diperbaiki

| File | Lokasi | Perbaikan yang disarankan |
|---|---|---|
| `backend/server.py` | `_handle_catalog` add `1993-2038` | Validasi nama unik case-insensitive; validasi kombinasi `type`/`stock_mode`; jangan aktifkan `shared_pool` tanpa komposisi |
| `backend/server.py` | `_handle_catalog` update `2039-2098` | Validasi rename duplikat dengan `id<>?`; jaga invariant `shared_pool` |
| `backend/server.py` | katalog list kasir `1975-1984` | Jangan tampilkan `shared_pool` tanpa komposisi valid |
| `frontend/src/features/owner/CatalogPage.tsx` | `handleAdd` `208-248`, `handleUpdate` `260-297`, form `365-402` | Cek duplikat sebelum submit; batasi kombinasi tipe/mode stok |
| `frontend/src/features/cashier/PosPage.tsx` | `stockModeLabel` `38-43`, render katalog `514-520` | Tampilkan penanda/ID atau status tidak tersedia; jangan tampilkan produk `shared_pool` tanpa komposisi |
| `backend/inventory.py` | `shared_pool_available` `63-106`, `expand_sale_requirements` `223-286` | Pertahankan fail-closed; selaraskan pesan/validasi dengan aturan baru |
| `backend/test_catalog_inventory.py` | test katalog | Tambahkan regression test duplikasi dan kombinasi `stock_mode` |
| `frontend/src/features/owner/CatalogPage.test.tsx` | test unit katalog | Tambahkan test duplikat dan edit duplikat |
| `backend/schema_assets/ledger.sql` / migrasi | `catalog.name` | Opsional setelah cleanup: unique index nama ter-normalisasi; **belum dilakukan** |

---

## 9. Bukti Query Read-Only

Semua query dilakukan dengan `mode=ro&immutable=1`; tidak ada write ke database.

- `catalog` ID 0 dan 15: hanya grup nama duplikat `Dimsum Mentai` dengan IDs `0,15`.
- `sale_item` ID 0: 1.003 baris, 1.003 sale, 1.488 qty, subtotal Rp31.250.000.
- `sale_item` ID 15: 0 baris.
- `stock_movement.catalog_id` ID 0/15: 0/0.
- `correction_item.catalog_id` ID 0/15: 1/0.
- `delivery_item.catalog_id` ID 0/15: 0/0.
- `stock_discrepancy.catalog_id` ID 0/15: 0/0.
- `duty_inventory_count.catalog_id` ID 0/15: 0/0.
- `package_composition`: ID 0 -> `component_id=5, quantity=8`; ID 15 tidak ada.
- `inventory.expand_sale_requirements`:
  - ID 0 -> requirement `{5: 8}`, invalid `[]`
  - ID 15 -> invalid `[(15, "paket tanpa komposisi")]`
- `inventory.safe_available`: ID 0 = 8; ID 15 = 0.

## 10. Status

Audit selesai. **Belum ada implementasi perbaikan**, sesuai instruksi. Tidak ada produk yang dihapus, tidak ada ID yang digabung, tidak ada transaksi/stok diubah, tidak ada migrasi, dan tidak ada commit/push/merge.
