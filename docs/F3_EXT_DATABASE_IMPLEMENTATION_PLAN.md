# F3-EXT — DATABASE & MIGRATION IMPLEMENTATION PLAN

Status: DRAFT plan; implementasi F3-EXT telah diterapkan pada backend/server.py (F-01/F-02, 17 Des 2026). Dokumen ini tetap hasil audit read-only EXT-01 (15 Des 2026) dan rencana implementasi; §16 merekonsiliasikan status aktual. Dokumen ini sendiri tidak mengubah kode, migrasi, atau database. Desain perilaku mengikuti keputusan final: DATABASE_DESIGN §15, PRD §26 (termasuk §26.11 D1-D3), API_CONTRACT §13.

Revisi plan 15 Des 2026 (EXT-01 review) — temuan yang diselesaikan di dokumen ini:
1. Transaksi approval F5 diperjelas termasuk anchor rebasing (§3.1).
2. Strategi deduplikasi pending historis diperjelas dengan snapshot nilai asli,
   relasi superseded_by, dan MigrationError untuk data ambigu (§6).
3. Struktur KRM header/detail didefinisikan eksplisit (§3).
4. Peta seluruh jalur mutasi stock_movement ditambahkan (§2.1).
5. Semantik stock_mode/is_internal/holder ditegaskan (§3).
6. inventory_balance diputuskan query/view-first; materialisasi ditunda (§3).
7. Matriks pengujian ditambah skenario review (§8 baris 16-37).
8. HIGH-01: pre-migration validation status legacy sebelum perubahan schema
   apa pun; marker EXT distempel terakhir; validator EXT sesudahnya dalam
   transaksi yang sama (§3.2, §5, §7, test #37).
9. MEDIUM-02: kardinalitas ERD delivery_item<->stock_movement diperbaiki (§4).
10. Invariant pasangan delivery_item<->stock_movement dengan kolom aktual
    (§3.3, §5, §6, test baris 38-51).
11. Final targeted review: linkage historis sebagai tautan unik-atau-NULL
    dengan keterbatasan pembuktian duty dinyatakan eksplisit (§3.3 B, §5,
    §6, test baris 44-49); typo _validate_v5 diperbaiki. (Formulasi
    "bijection global" pada revisi awal digantikan putaran 3/4 oleh
    algoritma mutual-uniqueness lokal §3.3 B — tidak ada eliminasi global.)
12. Review HIGH-01/MEDIUM-01/MEDIUM-02: preflight di titik tunggal sebelum
    dispatch ketiga jalur upgrade() (§3.2, §5 langkah 0), reverse linkage
    startup dua arah (§3.3 C), verifikasi seluruh pending sebelum pemilihan
    kasus aktif (§6); test baris 52-65.
13. Targeted revision: FK superseded_by_id (§3, §5), kompatibilitas
    consumer delivery.qty & snapshot duty (§3.4), invariant header minimal
    satu detail (§3), nilai awal case_version & validitas anchor per status
    (§6), lifecycle marker tabel-kosong (§5 langkah 3), konvensi tanda
    penyesuaian (§3.1); test baris 66-72.
14. Review revision HIGH-01..06: lifecycle superseded_by_id pointer langsung
    tanpa syarat aktif (§3, §6), algoritma fingerprint backfill deterministik
    (§3.4), test #40 & #69 ditulis sesuai kemampuan skema aktual (§8),
    audit buka multi-holder vs backfill id 5 (§6), ERD FK lengkap (§4);
    test baris 73-78.
15. Putaran 3 (konsistensi DATABASE_DESIGN §15.2.5/§15.2.6): header memakai
    operation_id FK/UNIQUE + payload_fingerprint, detail stock_movement_id
    nullable historis + historical_name/unit_snapshot (§3), fingerprint
    canonical JSON (§3.4), tautan historis unik-atau-NULL (§3.3 B/C, §5, §6),
    ERD lengkap (§4), kontrak reject & pisahan scope F5 (§3.1), dependensi
    audit buka @open (§6); test baris 79-84, #36/#40 ditulis ulang.
16. Putaran 4 (final consistency review): ERD kartu 0..1 dua arah (§4);
    @open ditegaskan selalu operation_id/payload_fingerprint NULL untuk
    seluruh era dengan perilaku _handle_open aktual tidak diubah (§2.1, §3,
    §3.3 C, §3.4); backfill payload_fingerprint SELALU NULL mengikuti
    DATABASE_DESIGN §15.6 langkah 5 — canonical JSON §3.4 berlaku hanya
    untuk KRM baru, dan operation_id legacy mengikuti pembuktian
    allocation (§3.4, §6); algoritma backfill mutual-uniqueness lokal tanpa
    eliminasi global (§3.3 B); lifecycle marker empat kondisi (§3.2, §5);
    historical_name/unit_snapshot backfill = fallback katalog-saat-migrasi,
    bukan rekonstruksi historis (§3, §6); reverse linkage startup dibatasi
    pada KRM era baru ber-operation_id+ber-fingerprint (§3.3 C). Test #31, #32, #45, #49,
    #54-59, #73-75, #79, #80, #83 ditulis ulang konsisten.
17. Targeted correction urutan marker: validasi hasil migrasi (§5 langkah 8,
    tanpa syarat marker) -> stamping revision 1 (langkah 9) -> validator EXT
    penuh termasuk marker (langkah 10), semua dalam satu BEGIN IMMEDIATE;
    test #54/#59 ditegaskan memakai identifikasi era baru operation_id DAN
    payload_fingerprint non-NULL dengan kontrol legacy ber-fingerprint NULL.
18. Rekonsiliasi R1 (16 Des 2026, keputusan final pengguna): stock_mode
    nullable fisik permanen untuk F3-EXT + validasi startup produk aktif,
    is_internal INTEGER NOT NULL DEFAULT 0, tanpa rebuild catalog,
    invariant aktivasi katalog — create/aktivasi aktif tanpa stock_mode
    valid ditolak HTTP 400, draft/nonaktif boleh NULL — pilihan
    stock_mode pada form katalog Owner sebagai requirement activation
    slice (§5A; §2, §3, §5, §6); test #85-#92 (§8).

Verifikasi Git awal audit: HEAD = origin/feature/f3 =
0ceb43f0aed821ab2fa22b077efc8bd4c09dae8f ("docs: finalize F3-EXT POS and
inventory discrepancy design"), working tree bersih.

## 1. Existing schema audit

Sumber kebenaran struktural ada di kode, bukan di folder migrations/ (folder
tersebut tidak ada). Skema dibangun dari aset SQL berurutan plus DDL inline di
backend/schema.py:

| Lapisan | Isi | Referensi |
|---|---|---|
| backend/schema_assets/ledger.sql | catalog(id,name,price) + seed katalog kanonis id 0-4; sale v2 (menu tunggal); view stock/receipt versi awal | ledger.sql:1-15 |
| backend/schema_assets/shift.sql | cashier, duty (sys_open/phys_open/sys_close/phys_close); trigger one_open; sale_duty; index by_duty; view summary | shift.sql:1-23 |
| backend/schema_assets/mvp.sql | branch (seed PLAJU); kolom catalog branch_id/type/unit/is_active; package_composition; seed katalog id 5 "Stok Gabungan Dimsum"; komposisi 5x8 paket->id5; kolom cashier role/is_active; kolom duty.branch_id; kolom sale branch_id/payment_*/status; sale_item; stock_movement; correction; qr_reconciliation; view stock (saldo ledger id 5); trigger check_sale_item_active, check_stock_non_negative | mvp.sql:6-174 |
| backend/schema_assets/delivery.sql | delivery(duty_id, receiver, ref, qty, source, received_at) PK(duty_id,ref) — satu baris = satu penerimaan satu produk (saldo gabungan); trigger delivery_guard (shift aktif milik receiver) | delivery.sql:1-7 |
| backend/schema.py CENTRAL | session, replay (idempotensi sale lama), site=PLAJU | schema.py:90-95 |
| backend/schema.py v4 | catalog.photo_ref; central_migration_v4 revision 1 | schema.py:197,244-245 |
| backend/schema.py v4.1 | stock_discrepancy(id, duty_id, sys_stock_at_audit, phys_stock_at_audit, diff, reason, reporter, reported_at, check_status default 'pending', checker, checked_at, decision_reason, correction_ref_id, idempotency_key UNIQUE) | schema.py:434-451 |
| backend/schema.py F3/R02 (di dalam v5) | duty.cash_diff_reason + duty_f3_r02_marker revision 1; normalisasi trigger one_open/delivery_guard; view summary dibuat ulang | schema.py:254-281 |
| backend/schema.py F3-ENH01 (di dalam v5) | delivery_reference_counter(branch_id,business_date,next_seq), delivery_reference_allocation(operation_id PK, reference UNIQUE, consumed_at), delivery_reference_marker revision 1 | schema.py:284-318 |

Versi dan marker:
- PRAGMA user_version = 5 pada semua basis data yang terinisiasi/terupgrade
  saat ini (schema.py:208,251). user_version=6 secara eksplisit dicadangkan
  untuk F4 (rejected_uuid/v4.2) dan tidak boleh dipakai F3-EXT
  (schema.py:19-20,188,263,291; DATABASE_DESIGN §15 baris 643).
- Pola revisi di dalam v5 sudah mapan dua kali: marker revision 1 +
  fungsi _apply_* aditif idempoten + _validate_v5, dipanggil di tiga jalur
  upgrade() (basis v5 lama schema.py:174-188, basis v4 schema.py:191-209,
  dan jalur fresh/legacy schema.py:210-251). EXT mengikuti pola yang sama
  dengan marker f3_ext_marker revision 1 (DATABASE_DESIGN §15.6 langkah 10).
- _validate_v5 menegakkan exact-set kolom stock_discrepancy
  (schema.py:337-344), invariant diff = phys - sys_stock_at_audit
  (schema.py:416-419), dan check_status IN ('pending','approved','rejected')
  (schema.py:421-424). Penambahan kolom/status EXT wajib memperbarui
  validator ini secara kondisional terhadap marker EXT; tanpa itu startup
  database EXT akan ditolak validator lama.

Data kanonis existing yang harus dipertahankan persis:
- Katalog id 0-4 paket dimsum (ledger.sql:3), id 5 internal (mvp.sql:37).
- package_composition 5 paket x 8 pcs -> id 5 (mvp.sql:41).
- stock_movement pembuka id 5 sebesar 75 ('awal', mvp.sql:94); validator
  jalur legacy memverifikasi nilai ini (schema.py:211-215).
- Seluruh histori sale/sale_item, stock_movement, delivery, duty,
  stock_discrepancy, dan alokasi delivery_reference_*.

Endpoint yang membaca/mengubah stok saat ini (backend/server.py):
_handle_open:595 (@open internal + audit buka), _handle_delivery_reference:715
(alokasi KRM), _handle_delivery:813 (penerimaan -> movement 'masuk' id 5),
_handle_preview_close:966, _handle_close:1032 (audit tutup -> INSERT
stock_discrepancy:1119-1144), _handle_catalog:1169, _handle_package_composition:1286
(kanonis terkunci), _handle_stock_movement:1360, _handle_stock_discrepancy:1395
(daftar, read-only untuk Owner), _handle_state:502 + dashboard.py:96 (view
stock satu angka). Operasi sale/correction/qr-reconciliation masih
_UNAUTHORIZED_OPERATIONS -> 501 (server.py:1453-1478).

## 2. Gap analysis

| Kebutuhan EXT | Kondisi existing | Gap |
|---|---|---|
| stock_mode per katalog | Tidak ada kolom stock_mode/category/is_internal di catalog | Tambah stock_mode nullable fisik (R1 — tanpa rebuild catalog) lalu klasifikasi eksplisit (§6); is_internal INTEGER NOT NULL DEFAULT 0; validator startup EXT menolak produk aktif ber-stock_mode NULL/ilegal (nonaktif boleh NULL); guard handler katalog menolak create/aktivasi aktif tanpa mode valid (HTTP 400; test #89/#90) |
| Kategori terkelola Owner | Tidak ada tabel product_category | Tabel baru + endpoint EP-NEW-008 (§13.6) |
| Duty_inventory_count per item | Audit hanya snapshot agregat di duty (sys_open/phys_open/sys_close/phys_close) | Tabel baru; backfill dari snapshot duty existing |
| Discrepancy multi-item model A | stock_discrepancy v4.1 tidak punya catalog_id, anchor_*, case_version, resolved_*; status hanya pending/approved/rejected; satu kasus implisit untuk id 5 | Perluas kolom (§3), unique partial index satu kasus aktif per catalog_id, status recount_required/reconciled_without_adjustment untuk kasus EXT |
| POS sale API | sale/sale_item ada sejak v2/v3 tetapi handler sale = 501; jalur sale() migrasi hanya untuk histori | Handler POST /api/sale baru (§5 POS), snapshot harga server, idempotensi key+fingerprint (tabel replay existing sebagai acuan pola) |
| KRM multi-item | delivery satu baris satu qty untuk id 5; PK(duty_id,ref) | delivery header baru + delivery_item; arsip delivery_legacy; backfill header+detail |
| Inventory per holder (book/projected/safe) | View stock hanya saldo id 5; dashboard satu angka | Hitungan server per holder di endpoint inventory; view existing tidak diubah maknanya |
| Trigger stok negatif | check_stock_non_negative hanya untuk katalog bernama "Stok Gabungan Dimsum" (mvp.sql:153-170) | EXT: validasi safe_available di aplikasi dalam transaksi penjualan; trigger existing dipertahankan untuk id 5/backfill |

## 2.1 Peta seluruh jalur mutasi stock_movement

Audit server.py membuktikan tidak ada endpoint pembuat movement manual:
_handle_stock_movement:1360 (EP-015) read-only. Seluruh jalur tulis movement
saat ini dan target EXT wajib melewati validasi yang sama:

| Jalur | Movement | Transaksi | Validasi wajib |
|---|---|---|---|
| Seed awal (install) | 'awal' id 5 | Inisialisasi skema | Nilai kanonis 75 terverifikasi validator legacy |
| Buka shift @open (_handle_open:595) | 'masuk' id 5 + header/detail ref '@open' (pasca-EXT) | Satu transaksi dengan INSERT duty | Audit fisik buka vs projected (model A); @open BUKAN KRM ENH-01: operation_id selalu NULL, payload_fingerprint selalu NULL, tidak mengonsumsi alokasi ENH-01, idempotensi via PK (duty_id, '@open'); konstruksi aktual _handle_open:648-657 (header + movement dalam transaksi, lastrowid ditangkap) dipertahankan persis — pasca-EXT handler menangkap id movement hasil insert yang sama dan menyimpannya ke detail dalam transaksi yang sama (nilainya konstruksi transaksi, bukan inferensi). Detail @open pasca-EXT wajib tertaut oleh konstruksi ini; hubungan duty movement @open baru dibuktikan transitif via header/duty yang dibuat pada transaksi yang sama |
| Terima KRM (_handle_delivery:813 -> EXT multi-item) | 'masuk' per detail | Satu transaksi untuk seluruh detail | Guard shift aktif; seluruh detail wajib stock_mode='independent' (shared_pool dan untracked ditolak); kepemilikan alokasi ENH-01 terverifikasi; satu movement per detail terikat via stock_movement_id UNIQUE |
| POS sale (EXT, handler baru; kini 501) | 'keluar' per holder terdampak (agregat komponen untuk shared_pool) | Satu BEGIN IMMEDIATE termasuk cek safe_available | Agregasi kebutuhan komponen <= safe_available tiap holder; paket tidak pernah mengurangi stok katalog paket itu sendiri; untracked tanpa movement |
| Approval Owner F5 (penyesuaian) | 'penyesuaian' sebesar pending_delta efektif | Satu transaksi dengan rebase anchor + status (§3.1) | case_version cocok; hanya dari status pending |
| Tutup shift (_handle_close:1032) | Tidak membuat movement; hanya audit + pencatatan discrepancy | Satu transaksi | Fisik dibandingkan projected per holder; transisi kasus D3 |
| stock-movement EP-015 (_handle_stock_movement:1360) | Read-only | — | Tidak ada jalur manual; jalur manual baru bila kelak dibutuhkan wajib memakai validasi yang sama (tidak dibuat dalam EXT) |

Aturan lintas jalur: setiap movement 'keluar' (POS) divalidasi terhadap
safe_available holder dalam transaksi yang sama dengan insert-nya; tidak ada
jalur yang menulis movement tanpa actor, reference_id (bila berasal dari
dokumen), dan reason. Pengujian baris 25 (§8) membuktikan tidak ada jalur
yang melewati validasi ini. Trigger check_stock_non_negative existing
(mvp.sql:153-170) dipertahankan sebagai lapis kedua untuk id 5; validasi
safe_available per holder hidup di aplikasi karena bergantung pada anchor
kasus yang tidak diketahui trigger.

## 3. Target schema

Persis DATABASE_DESIGN §15.2.1-15.2.8 (final D1-D3):
- catalog: + stock_mode (nullable fisik — kontrak R1; produk aktif wajib valid ditegakkan validator startup EXT, produk nonaktif boleh NULL), + is_internal INTEGER NOT NULL DEFAULT 0, + kolom kategori sesuai §15.2.1. Tidak ada rebuild tabel catalog dalam activation slice. Nilai stock_mode: shared_pool | independent | untracked.
  Semantik final (ditegaskan pada revisi ini): shared_pool adalah produk jual
  yang tidak memiliki saldo sendiri — penjualannya mengonsumsi komponen
  bersama melalui package_composition; independent adalah produk/holder
  dengan saldo ledger sendiri; untracked tidak pernah menghasilkan
  stock_movement. is_internal adalah atribut terpisah dari stock_mode:
  produk internal (id 5, independent) tidak dapat dijual melalui POS dan
  tidak tampil sebagai produk jual. Audit fisik hanya mencakup stock holder
  yang benar-benar dikelola stoknya (independent, termasuk internal);
  produk shared_pool tidak diaudit sebagai saldo mandiri — komponennya
  diaudit melalui holdernya.
- product_category baru (§15.2.2) dan catalog.category_id.
- KRM multi-item — struktur eksplisit final:
  - delivery (header baru, persis DATABASE_DESIGN §15.2.5): duty_id,
    ref, receiver, source, received_at, operation_id, payload_fingerprint,
    note. PK(duty_id, ref) dipertahankan. operation_id TEXT REFERENCES
    delivery_reference_allocation(operation_id) UNIQUE — nullable untuk
    data historis legacy dan untuk @open (SELALU NULL pada seluruh @open,
    semua era, termasuk pasca-EXT); KRM baru wajib operation_id yang
    valid dan satu allocation menghasilkan maksimal satu delivery
    (UNIQUE). payload_fingerprint TEXT — selalu NULL pada seluruh header
    hasil backfill (KRM historis maupun @open; DATABASE_DESIGN §15.6
    langkah 5: "fingerprint tetap null untuk legacy") dan selalu NULL
    pada @open semua era; wajib terisi hanya pada KRM baru dan selalu
    dihitung backend (§3.4), tidak pernah dipercaya dari client. Relasi
    header ke alokasi dinyatakan melalui FK operation_id, bukan hanya
    melalui ref.
  - delivery_item (detail, persis DATABASE_DESIGN §15.2.6): duty_id, ref,
    catalog_id, quantity, historical_name, unit_snapshot, stock_movement_id.
    PK(duty_id, ref, catalog_id); FK komposit (duty_id, ref) ke header dan
    FK catalog_id ke catalog(id); CHECK quantity > 0; historical_name dan
    unit_snapshot TEXT NOT NULL (snapshot nama/satuan katalog saat
    penerimaan untuk record baru. Pada backfill nilai tersebut BUKAN
    rekonstruksi nama/satuan pada waktu transaksi historis — sumber
    historis tidak menyimpannya (delivery lama hanya menyimpan qty).
    Nilai backfill adalah fallback eksplisit dari katalog saat migrasi
    untuk memenuhi NOT NULL: historical_name = catalog.name saat
    migrasi dan unit_snapshot = catalog.unit saat migrasi (kolom unit
    existing mvp.sql:17-24, nilai default 'pcs'). Katalog id 5 yang
    menjadi satu-satunya target backfill selalu ada pada basis data
    valid, sehingga fallback selalu dapat diperoleh; bila baris katalog
    sumber tidak ada — invariant yang seharusnya tidak terjadi pada
    basis valid — migrasi gagal dengan MigrationError sebelum tulis
    (bukan mengarang nilai). Plan ini tidak mengklaim nama/satuan saat
    transaksi historis diketahui.). stock_movement_id INTEGER
    REFERENCES stock_movement(id) UNIQUE — wajib terisi pada penerimaan
    baru; boleh NULL pada detail historis bila hubungan satu-ke-satu tidak
    dapat dibuktikan secara unik (§3.3 B). UNIQUE menjamin satu movement
    tidak dipakai dua detail pada seluruh dataset. Urutan insert KRM baru
    dalam satu transaksi: header -> movement 'masuk' -> detail dengan
    stock_movement_id hasil insert tersebut.
    Satu KRM boleh berisi beberapa produk berbeda; setiap detail
    menghasilkan tepat satu movement dengan reference_id = ref yang sama
    (kolom reference_id tidak unik — mvp.sql:88 — sehingga banyak movement
    per KRM sah, tetapi tidak ada movement yang dibagi antar-detail).
    Movement historis tidak diubah oleh relasi ini; backfill hanya mengisi
    stock_movement_id pada detail hasil migrasi (§5 langkah 4d) tanpa membuat
    movement baru. Katalog yang boleh diterima dalam detail: hanya
    stock_mode='independent' (termasuk holder internal id 5). shared_pool
    ditolak (yang diterima adalah komponen/holder-nya, bukan produk
    paketnya) dan untracked ditolak. Produk shared_pool tetap dijual
    melalui POS dengan konsumsi komponen; produk untracked tetap dapat
    dijual melalui POS tanpa movement.
  - Duplikasi catalog_id dalam satu KRM: DITOLAK backend (satu produk satu
    baris per KRM, sesuai §15.2.6; UI menggabungkan baris produk yang sama
    sebelum submit). Penolakan terjadi sebelum insert apa pun dan tidak
    mengonsumsi alokasi; fingerprint hanya dihitung atas payload yang
    lulus validasi ini.
  - Konsumsi alokasi: delivery_reference_allocation.consumed_at diisi hanya
    dalam transaksi yang sama setelah seluruh detail dan movement berhasil.
    Kegagalan satu detail me-rollback seluruhnya (tidak ada header, detail,
    movement parsial, dan alokasi belum terkonsumsi). Khusus @open: TIDAK
    ada konsumsi alokasi pada era mana pun; payload_fingerprint TIDAK
    dihitung untuk @open (mekanisme fingerprint tidak dipaksakan ke @open).
  - Invariant header: setiap header delivery wajib memiliki minimal satu
    delivery_item. Penegakan: (a) backend menolak payload tanpa detail
    sebelum insert apa pun dan memvalidasi ulang jumlah detail dalam
    transaksi yang sama sebelum consumed_at/commit (KRM kosong tidak dapat
    terbit); trigger DB tidak dipakai untuk ini karena header legal
    mendahului detailnya di dalam satu transaksi; (b) startup validation
    menolak header tanpa detail (test baris 68-69).
  - Idempotensi: retry dengan operation_id sama dan payload sama
    (fingerprint atas detail terurut + shift/ref/source/note cocok)
    mengembalikan hasil penerimaan lama tanpa movement baru; payload
    berbeda dengan operation_id sama ditolak 409. Idempotensi @open
    terpisah: PK (duty_id, '@open') konstruksi _handle_open (test existing
    test_open_internal_reference_preserved_and_not_counted membuktikan
    @open tidak mengonsumsi sequence KRM).
  - delivery lama diarsipkan sebagai delivery_legacy read-only; baris
    '@open' historis ikut terarsip dan jalur @open memakai header/detail
    yang sama (satu detail id 5) tanpa mengonsumsi alokasi ENH-01,
    operation_id selalu NULL, payload_fingerprint selalu NULL — untuk
    seluruh @open termasuk yang dibuat setelah F3-EXT. Perilaku aktual
    _handle_open (server.py:648-657) tidak diubah selain bentuk
    tabel tujuan; plan ini tidak mengarang perubahan perilaku di luar itu.
- inventory_balance: TIDAK dibuat sebagai tabel materialisasi pada EXT.
  Ledger stock_movement adalah satu-satunya sumber kebenaran; book_stock
  per holder dihitung dengan query/view atas ledger (memperumum pola view
  stock existing). Materialisasi hanya boleh ditambahkan kelak bila ada
  bukti kebutuhan performa terukur dan strategi sinkronisasi tertulis;
  keputusan itu di luar scope EXT saat ini.
- duty_inventory_count (§15.2.7): UNIQUE(duty_id, catalog_id, stage) —
  histori audit immutable.
- stock_discrepancy (§15.2.8): + catalog_id, inventory_count_id,
  anchor_physical, anchor_book_stock, case_version (naik pada setiap
  perubahan anchor/status), resolved_by/resolved_at/resolution_reason,
  superseded_by_id (relasi jejak deduplikasi migrasi, §6);
  superseded_by_id INTEGER REFERENCES stock_discrepancy(id) — FK eksplisit
  ke kasus hasil penggabungan AWAL pada saat migrasi (pointer langsung,
  bukan canonical lineage yang ditulis ulang). Semantik lifecycle final:
  relasi tetap valid selamanya setelah target dibuat, walaupun kasus
  tujuan kemudian berubah status menjadi approved/rejected/
  reconciled_without_adjustment oleh F5/audit berikutnya — FK hanya
  menuntut target ADA, satu katalog yang sama dengan row sumber, bukan
  self-reference, dan bebas siklus (rantai superseded_by_id tidak pernah
  kembali ke row asal). NULL untuk row yang bukan hasil supersede migrasi;
  wajib terisi persis pada row berstatus 'superseded' hasil migrasi.
  Ditambahkan sebagai kolom nullable pada langkah DDL §5 langkah 2
  (bersama catalog_id/anchor_*/case_version/resolved_*); FK menunjuk tabel
  yang sama sehingga tidak ada rebuild. Startup validator TIDAK pernah
  mensyaratkan status target superseded_by_id aktif.
  unique partial index one_active_discrepancy_per_catalog pada
  (catalog_id) WHERE check_status IN ('pending','recount_required') —
  scope cabang mengikuti skema satu cabang PLAJU saat ini (lihat
  DATABASE_DESIGN §15.2.8).
- f3_ext_marker(revision=1) mengikuti pola duty_f3_r02_marker /
  delivery_reference_marker (schema.py:63-88): tabel absen ATAU tabel
  ada-tapi-kosong berarti EXT belum diterapkan; tepat satu baris
  revision=1 berarti EXT telah diterapkan; revision lain (0, >1, teks)
  atau jumlah baris bukan 0/1 -> MigrationError (fail closed). Marker
  hanya dicatat sebagai langkah terakhir sesudah seluruh migrasi
  berhasil dalam transaksi yang sama (§5 langkah 9); keberadaan tabel
  saja tidak pernah dianggap bukti selesai.
- user_version tetap 5. v6 tetap milik F4.

## 3.1 Transaksi approval F5 — anchor rebasing (kontrak yang mengikat EXT)

Pisahan scope (HIGH-06): approval dan reject Owner adalah dependensi F5
(PRD §26.9, DATABASE_DESIGN §15.8) dan TIDAK diimplementasikan pada F3-EXT.
Yang wajib disiapkan F3-EXT hanya invariant pendukungnya: kolom anchor_*,
case_version, resolved_*, superseded_by_id, status lifecycle pada validator,
dan hitungan projected/pending/safe yang benar. Kontrak perilaku di bawah
adalah tanggung jawab F5; test regresinya dijalankan saat F5 benar-benar
diimplementasikan (test matrix menandai skenario F5 secara eksplisit,
bukan klaim lulus EXT).

Approval dieksekusi di F5, tetapi kontrak transaksinya ditetapkan di sini
agar skema EXT (anchor_*, case_version) cukup. Satu transaksi BEGIN IMMEDIATE:

1. Validasi kasus berstatus pending dan case_version yang dibawa Owner sama
   dengan versi tersimpan; tidak cocok -> 409, tanpa perubahan apa pun.
2. Buat tepat satu stock_movement 'penyesuaian'. Konvensi tanda dikunci:
   quantity tersimpan = -pending_delta, sehingga efek ledgernya +pending_delta
   di bawah CASE view stock existing (awal/masuk menambah quantity, tipe
   lain mengurangi quantity — mvp.sql:124-135) untuk kedua tanda delta;
   query book_stock per holder EXT memakai CASE yang sama persis agar view
   lama dan hitungan holder selalu sepakat. (Belum ada writer penyesuaian
   existing yang dapat ditiru — type ini baru muncul sebagai label/CHECK.)
3. Hitung book_stock sesudah movement.
4. Rebase jangkar: anchor_physical = anchor_book_stock =
   projected_physical sebelum approval.
5. Pastikan pending_delta = 0 dan projected_physical tidak berubah oleh
   peristiwa approval (keduanya mengikuti dari langkah 2-4).
6. Ubah status menjadi approved; isi resolved_by/resolved_at/
   resolution_reason; naikkan case_version.
7. Commit atomik: kegagalan pada langkah mana pun me-rollback movement,
   rebase, dan status sekaligus — tidak ada movement yatim atau anchor
   setengah berubah.

Contoh numerik penyerta (kasus review): anchor_physical=90,
anchor_book_stock=100, book_stock sebelum approval=90 (sudah terjual 10
sesudah audit) -> projected_physical=80, pending_delta=-10. Approve:
movement penyesuaian -10 -> book_stock=80; rebase anchor menjadi 80/80 ->
pending_delta=0, projected_physical tetap 80. Baris observasi
duty_inventory_count yang menciptakan kasus tidak pernah diubah.

Kontrak REJECT Owner (F5, PRD §26.9 + DATABASE_DESIGN §15.8): hanya dari
status pending dan terikat case_version (stale -> 409); status berubah
menjadi recount_required; TIDAK ada stock_movement; resolved_by,
resolved_at, dan resolution_reason wajib tercatat; kasus TIDAK ditutup;
safe_available tidak meningkat karena penolakan (anchor tidak berubah);
recount wajib sebelum kasus dapat ditutup atau diajukan kembali (§3.2);
histori audit sebelumnya immutable. Dua Owner bersamaan: hanya transisi
pertama yang berlaku, berikutnya 409.

## 3.2 Transaksi audit ulang D3 dan validasi status discrepancy

Audit buka/tutup yang berikutnya (termasuk recount sesudah reject) berjalan
dalam transaksi yang sama dengan pencatatan duty_inventory_count; baris
observasi historis tidak pernah diubah. Untuk holder dengan kasus aktif,
perbandingan memakai projected_physical dan perubahan kasusnya atomik:

| Kondisi fisik | anchor_physical / anchor_book_stock | pending_delta sesudah | projected sesudah | case_version | check_status sesudah |
|---|---|---|---|---|---|
| 1. fisik == projected_physical (≠ book_stock) | Diperbarui ke observasi terbaru: (fisik, book_stock saat audit) | Tidak berubah nilai (projected - book sama) | = fisik | +1 | Tetap pending; dari recount_required kembali pending |
| 2. fisik == book_stock | Di-rebase ke (book_stock, book_stock) dan kasus ditutup | 0 | = book_stock | +1 | reconciled_without_adjustment (resolved_by = operator pemeriksa, alasan tercatat; tanpa movement) |
| 3. fisik berbeda dari keduanya | Diperbarui ke observasi terbaru: (fisik, book_stock saat audit) | = fisik - book_stock (efektif terbaru) | = fisik | +1 | Tetap pending; dari recount_required kembali pending |

Bila tidak ada kasus aktif dan fisik != book_stock (projected = book),
audit menciptakan kasus pending baru dengan jangkar (fisik, book_stock)
dan case_version=1 — perilaku penciptaan existing yang digeneralisasi per
holder. Jalur open dan close memakai tabel transisi yang sama; tidak ada
movement yang dibuat oleh audit mana pun.

Validasi status discrepancy — hasil audit DDL aktual (bagian B review):
DDL stock_discrepancy (schema.py:434-451) TIDAK memiliki SQL CHECK pada
check_status; kolomnya hanya TEXT NOT NULL DEFAULT 'pending' (idempotency_key
UNIQUE adalah satu-satunya constraint unik inline). Pembatasan status
('pending','approved','rejected') hidup HANYA di validator Python
_validate_v5 (schema.py:421-424). Konsekuensinya:
- Rebuild tabel TIDAK diperlukan untuk mendukung status EXT
  (recount_required, reconciled_without_adjustment, superseded): tidak ada
  CHECK yang menolaknya, seluruh ID/FK/index existing (termasuk UNIQUE
  idempotency_key) dipertahankan tanpa menyentuh tabel.
- Urutan validasi dua fase (HIGH-01, final):
  1. PRE-MIGRATION VALIDATION bila marker EXT belum ada — penempatan per
     jalur (HIGH-01): upgrade() aktual membungkus ketiga jalur dalam satu
     transaksi `with d:` + BEGIN IMMEDIATE (schema.py:171-172; MigrationError
     = "no part of the upgrade has been committed", schema.py:136), tetapi
     preflight tetap ditempatkan sebagai operasi pertama sesudah pembacaan
     user_version dan marker, SEBELUM pencabangan jalur dan sebelum
     _apply_f3_r02/_apply_f3_enh01/_apply_v41/alter apa pun di jalur mana pun
     (v5: schema.py:174-188; v4: schema.py:191-209; fresh/legacy:
     schema.py:210-251). Isi preflight: bila tabel stock_discrepancy ada,
     setiap check_status harus dalam {pending, approved, rejected}; status
     EXT lain tanpa marker -> MigrationError dan migrasi berhenti TANPA
     menyentuh schema, data, atau marker — termasuk tanpa perubahan parsial
     dari _apply_* jalur sebelumnya, karena tidak satu pun yang sempat
     dijalankan. Bila tabel belum ada (jalur fresh/legacy sebelum
     _apply_v41 membuat tabel kosong, dan jalur v4 yang belum pernah
     menerapkan v4.1), preflight lulus vakum secara eksplisit: tabel kosong
     hasil pembuatan nanti tidak dapat memuat status ilegal, dan tidak ada
     baris yang dapat diverifikasi/dinilai pada titik ini. Satu penempatan
     sebelum dispatch jalur menjamin ketiga jalur mengikuti aturan yang
     sama. Ini mencegah status ilegal "tercuci" menjadi sah hanya karena
     marker kemudian dipasang.
  2. Migrasi diterapkan (§5). Lifecycle marker (mengikuti pola pembaca
     marker existing schema.py:63-88): tabel f3_ext_marker ABSEN atau
     ADA-TAPI-KOSONG = EXT belum diterapkan; tepat satu baris revision=1
     = EXT telah diterapkan; revision tak dikenal atau jumlah baris
     bukan 0/1 = MigrationError (fail closed) pada preflight maupun
     startup. Stempel revision 1 dicatat hanya sebagai langkah terakhir
     sesudah seluruh operasi migrasi berhasil, kemudian validator EXT
     dijalankan di dalam transaksi yang sama. Kegagalan validator
     me-rollback seluruhnya termasuk stempel marker — tidak ada status
     seolah-olah migrasi berhasil pada kegagalan.
  3. Basis data yang sudah memiliki marker EXT revision 1 memakai validator
     EXT (status lifecycle EXT diterima); basis data tanpa marker revision 1
     (termasuk tabel marker kosong) selalu memakai validator legacy pada
     startup maupun pada preflight migrasi.
- Disiplin transisi status tetap di aplikasi (hanya jalur pada §2.1/§3.1/
  §3.2 yang menulis check_status), konsisten dengan pola existing di mana
  check_status tidak pernah dilindungi CHECK SQL.

## 3.3 Invariant pasangan delivery_item <-> stock_movement

FK + UNIQUE pada stock_movement_id (§3) hanya menjamin kelengkapan dan
keunikan tautan; invariant berikut menjamin pasangan yang tertaut benar-benar
saling milik. Kolom yang dipakai adalah kolom aktual yang terverifikasi:
stock_movement(id, branch_id, catalog_id, type, quantity, time, actor,
reference_id, reason) — mvp.sql:80-90 — dan delivery/delivery_item
(duty_id, receiver, ref, catalog_id, quantity). Penting: stock_movement
TIDAK memiliki kolom duty_id; korespondensi shift dibuktikan transitif
melalui header (lihat baris duty di bawah), bukan kolom yang dikarang.

Untuk setiap delivery_item dengan stock_movement_id = m, wajib:
- m.catalog_id == delivery_item.catalog_id
- m.quantity == delivery_item.quantity (dan > 0)
- m.reference_id == header.ref == delivery_item.ref (nomor KRM)
- m.type == 'masuk'
- m.branch_id == cabang header (PLAJU)
- Duty sama (transitif, tanpa kolom pada movement): delivery_item.duty_id
  == header.duty_id dijamin FK komposit (duty_id, ref); movement.actor ==
  header.receiver; dan movement adalah movement yang dibuat untuk baris
  header tersebut (penerimaan baru: dibuat dalam transaksi yang sama dan
  id-nya ditangkap dari insert; backfill historis: kandidat dicocokkan
  terhadap baris delivery spesifik itu sendiri dan hanya tertaut bila
  mutual-unique menurut §3.3 B). Atribut yang diverifikasi validator
  HANYA yang tersedia: branch_id, catalog_id, type, quantity,
  reference_id, reason, actor. Validator tidak mempunyai kolom duty_id
  pada movement dan tidak mengklaim membuktikan duty selain lewat
  transitif header di atas.

Penerapan:
A. Penerimaan KRM baru: backend memvalidasi seluruh pasangan
   detail-movement di atas dalam transaksi yang sama sebelum commit.
   Satu ketidaksesuaian me-rollback seluruh KRM; tidak boleh ada movement
   yatim (movement 'masuk' dokumen tanpa detail) atau detail yang menunjuk
   movement milik produk/shift lain.
B. Backfill histori — algoritma mutual-uniqueness (bukan eliminasi global,
   bukan bijection wajib; FINDING 05):
   1. Bentuk himpunan kandidat C(d, m) dari atribut yang benar-benar
      tersedia dan dapat dibuktikan untuk detail historis d (berasal dari
      baris delivery_legacy): branch_id='PLAJU', catalog_id=5,
      type='masuk', quantity=qty legacy, actor=receiver legacy,
      reference_id=ref legacy, reason dalam kelas yang cocok (baris
      ref='@open' hanya dengan reason "Stok masuk saat buka shift"; baris
      ref lain hanya dengan ketiga reason KRM pada DELIVERY_REASONS,
      schema.py:97-102). Kolom time dan urutan id TIDAK dipakai sebagai
      kandidat maupun bukti (time adalah CURRENT_TIMESTAMP per-statement,
      delivery.sql:1 dan mvp.sql:86; FIFO pada deliveries() existing
      schema.py:454-475 tidak dipakai untuk menebak).
   2. Hubungkan pasangan (d, m) HANYA bila mutual-unique: d mempunyai
      tepat satu kandidat movement DAN m adalah kandidat bagi tepat satu
      detail. Penilaian dilakukan atas himpunan kandidat penuh yang
      dibentuk pada langkah 1 — TIDAK ada eliminasi berurutan, tidak ada
      pemakaian ulang movement setelah pasangan lain terpilih, dan tidak
      ada tautan yang "tersisa unik" sesudah pesaingnya dihapus.
   3. Konsekuensi konservatif: satu movement yang menjadi kandidat
      beberapa detail membuat SEMUA detail yang bersaing itu NULL;
      satu detail dengan beberapa kandidat movement dibiarkan NULL
      (tidak memilih salah satu). Tidak ada movement baru yang dibuat
      dan tidak ada movement historis yang diubah — stock_movement_id
      hanya diisi pada detail hasil backfill, dan hanya untuk pasangan
      mutual-unique.
   4. MigrationError hanya untuk pelanggaran invariant wajib (FK rusak,
      tautan ganda, header tanpa detail hasil backfill), BUKAN untuk
      relasi historis yang memang diizinkan NULL menurut §15.2.6.
      Keterbatasan yang dinyatakan eksplisit: stock_movement tidak
      menyimpan duty_id, sehingga untuk baris historis hubungan duty
      HANYA terbukti bila pasangan mutual-unique; referensi dapat
      berulang antar-duty karena PK delivery adalah (duty_id, ref) —
      '@open' berulang di setiap duty dengan incoming > 0 dan ref manual
      pra-ENH01 tidak dijamin unik global. Dua @open oleh receiver sama
      dengan quantity sama menghasilkan tuple identik: movement pembuka
      masing-masing menjadi kandidat bagi kedua detail, sehingga keduanya
      dibiarkan NULL tertaut (bukan MigrationError, bukan tebakan) dan
      operator dapat menelusurinya lewat delivery_legacy.
   Penerimaan baru pasca-EXT selalu tertaut wajib oleh konstruksi
   transaksi (§3.3 A), bukan oleh inferensi historis.
C. Startup validation (validator EXT) — scope dibatasi pada yang dapat
   diidentifikasi andal (FINDING 08):
   Arah maju: setiap delivery_item DENGAN stock_movement_id terisi wajib
   memenuhi seluruh invariant di atas (§3.3 intro); tidak ada movement
   yang dipakai dua detail (UNIQUE). Detail historis ber-stock_movement_id
   NULL sahih dan tidak dituntut movement (§15.2.6).
   Kewajiban tautan era baru — HANYA untuk KRM baru yang teridentifikasi
   andal lewat operation_id non-NULL DAN payload_fingerprint non-NULL
   pada header (kedua nilai hanya ditulis jalur KRM baru pasca-EXT;
   header hasil backfill yang cocok allocation ber-operation_id tetapi
   payload_fingerprint selalu NULL sehingga tetap diperlakukan legacy):
   detail pada header tsb wajib ber-stock_movement_id NOT NULL, dan
   movement yang reference_id-nya sama dengan ref header tsb wajib
   tertaut dari detail header tersebut (reverse linkage era baru).
   Validator TIDAK mengklaim mampu mendeteksi @open baru yang kehilangan
   linkage: operation_id=NULL tidak cukup untuk membedakan @open baru
   dari historis/@open legacy, dan stock_movement tidak memiliki duty_id.
   Invariant linkage @open baru ditegakkan oleh konstruksi transaksi
   _handle_open (§2.1: id movement hasil INSERT disimpan ke detail dalam
   transaksi yang sama), bukan oleh startup validator. Keterbatasan ini
   dinyatakan eksplisit, bukan ditutupi asumsi.
   Arah balik historis: movement delivery-associated historis yang tidak
   tertaut (termasuk @open bersejarah) DIBOLEHKAN sebagai histori yang
   tidak terbukti mutual-unique — validator tidak menuntut detail untuknya
   dan tidak menciptakan tautan apa pun. Movement di luar kelas delivery
   (type 'awal'/'keluar'/'penyesuaian', atau 'masuk' ber-reason lain)
   bukan movement delivery. Reason @open hanya boleh berpasangan dengan
   detail ref='@open'; reason KRM hanya dengan ref selain '@open'.
   Pelanggaran invariant wajib -> MigrationError tanpa mengubah histori
   secara diam-diam. Validator tidak mengarang kolom duty_id pada movement.

## 3.4 Kompatibilitas consumer delivery.qty dan kolom snapshot duty

Audit consumer aktual tabel delivery lama (backend): _handle_open
menginsert (duty_id, receiver, ref="@open", qty=incoming) (server.py:650);
_handle_delivery menerima qty tunggal, membaca receiver+qty untuk action
status (server.py:851) dan untuk perbandingan idempotensi/race
(server.py:880, 948), serta menginsert header+qty (server.py:918);
dispatcher tidak bergantung bentuk baris. schema.py deliveries() membaca
receiver/ref/qty pada migrasi v2->v3 (schema.py:463-472) dan validator
memeriksa keberadaan baris delivery untuk alokasi terkonsumsi
(schema.py:404-407). Frontend: DeliveryPage membawa qty tunggal dalam
pending tuple-nya dan layar Owner/Cashier menampilkan movement per
reference_id. Tidak ada view atau laporan backend yang membaca delivery.qty
di luar handler tersebut; dashboard hanya memakai flag supports_delivery.

Strategi kompatibilitas ketika qty berpindah ke delivery_item:
- Header baru TIDAK memiliki kolom qty. Seluruh bacaan lama diganti
  SUM(delivery_item.quantity) per (duty_id, ref): untuk header hasil
  backfill satu-detail nilainya persis qty lama, sehingga status lama,
  perbandingan idempotensi, dan tampilan movement tidak berubah makna.
- Perbandingan "qty sama" pada status/idempotensi digantikan kesamaan
  fingerprint detail kanonis (§3); field qty pada request/response status
  lama hanya dipertahankan sebagai agregat SUM(detail) untuk kompatibilitas
  klien existing selama masa transisi EXT, bukan sebagai sumber kebenaran.
- @open diperlakukan sama: header '@open' dengan satu detail id 5;
  SUM(detail) = incoming lama.
- Validator keberadaan delivery untuk alokasi terkonsumsi tetap menunjuk
  header (join detail tidak diperlukan), kini ditambah invariant §3
  bahwa header tersebut memiliki minimal satu detail.

Fingerprint KRM (HIGH-02 + HIGH-04): kolom targetnya persis
payload_fingerprint pada header (§3, DATABASE_DESIGN §15.2.5). Struktur lama
delivery yang terverifikasi: (duty_id, receiver, ref, qty, source NOT NULL
DEFAULT 'Kiriman owner', received_at) — tidak ada kolom note historis dan
operation_id hanya ada pada delivery_reference_allocation, terhubung lewat
reference=ref untuk KRM era ENH-01. Algoritma kanonis baru (menggantikan
penggabungan string ber-delimiter): payload_fingerprint =
hex(SHA-256(UTF-8(canonical_json))) dengan canonical_json adalah JSON
objek berikut, kunci terurut leksikografis, tanpa whitespace, integer
dinyatakan desimal polos, string dinormalisasi Unicode NFC, nilai kosong
dinyatakan null (bukan string kosong):
{"branch_id":…,"duty_id":…,"items":[{"catalog_id":…,"quantity":…},…],
"note":…,"receiver":…,"ref":…,"source":…,"v":"f3ext-krm-v1"}
Items diurutkan catalog_id menaik; duplikasi catalog_id ditolak backend
sebelum fingerprint dihitung (§3), sehingga tidak ada ambiguitas agregasi.
Fingerprint selalu dihitung backend; nilai dari client tidak pernah
dipercaya (payload client yang membawa fingerprint berbeda dari hitungan
server pada operation_id yang sama -> 409, bukan disimpan). Semantik
idempotensi KRM baru: operation_id sama + payload_fingerprint sama ->
hasil penerimaan sebelumnya tanpa movement kedua; operation_id sama +
fingerprint berbeda -> HTTP 409; kegagalan transaksi tidak mengonsumsi
allocation (consumed_at tetap NULL, §3). Backfill historis (FINDING 04 —
dua konsep dipisahkan, mengikuti DATABASE_DESIGN §15.6 langkah 5 yang
menetapkan "fingerprint tetap null untuk legacy" tanpa syarat):
payload_fingerprint header hasil backfill SELALU NULL — tidak dihitung
untuk KRM historis mana pun, termasuk yang allocation-nya cocok, dan
tidak bergantung pada keberhasilan pemetaan stock_movement_id. Alasan
kanonis: kolom note tidak ada pada skema lama sehingga payload historis
sungguh tidak dapat direkonstruksi pasti apa adanya, dan mengarang
nilai note=null historis akan menciptakan fingerprint yang tampak sah
padahal inputnya diasumsikan. Canonical JSON di atas dengan demikian
berlaku HANYA untuk KRM baru (pasca-EXT, operation_id non-NULL).
operation_id header hasil backfill adalah konsep terpisah: diisi HANYA
bila allocation terkonsumsi yang cocok pasti ditemukan (reference sama
dengan ref legacy DAN operator == receiver legacy DAN shift_id ==
duty_id legacy — validator existing schema.py:401-407 memakai tuple yang
sama untuk keberadaan baris delivery), selain itu NULL dan tidak
dikarang. Karena seluruh header backfill ber-payload_fingerprint NULL,
validator EXT tidak menuntut fingerprint pada header legacy (termasuk
yang ber-operation_id hasil pencocokan backfill); identifikasi "KRM era
baru" oleh validator memakai operation_id non-NULL DAN
payload_fingerprint non-NULL (§3.3 C), dan aturan "wajib fingerprint"
berlaku tepat pada header sesudah identifikasi itu. @open adalah kelas terpisah:
operation_id selalu NULL pada seluruh era, payload_fingerprint selalu
NULL pada seluruh era (bukan KRM; idempotensi @open bertumpu pada PK
(duty_id, '@open') konstruksi _handle_open, bukan fingerprint), tidak
pernah mengikat allocation ENH-01, dan tidak pernah mengonsumsi
allocation. Backfill dan retry tidak pernah membuat movement baru.

Kompatibilitas audit duty: kolom duty.sys_open/phys_open/sys_close/
phys_close dan view summary TIDAK berubah makna atau bentuk. Consumer
aktualnya adalah _handle_open/_handle_close (penulis snapshot agregat
id 5), laporan dashboard (phys_close - sys_close dan cash_diff dari summary,
dashboard.py:90), serta halaman laporan frontend. EXT menambahkan baris
duty_inventory_count per holder di samping penulisan snapshot lama; tidak
ada consumer laporan existing yang perlu diubah maknanya, dan backfill §6
hanya MEMBACA snapshot duty, tidak pernah menulisnya kembali.

## 4. ERD perubahan

Sesuai DATABASE_DESIGN §15.4 dengan koreksi kardinalitas berikut
(MEDIUM-02): relasi yang benar antara stock_movement dan delivery_item
adalah:

```mermaid
erDiagram
    branch ||--o{ duty : has
    branch ||--o{ catalog : owns
    cashier ||--o{ duty : operates
    cashier ||--o{ delivery : receives
    duty ||--o{ delivery : receives_in
    duty ||--o{ duty_inventory_count : audits
    delivery_reference_allocation o|..o| delivery : allocates
    delivery ||--|{ delivery_item : contains
    catalog ||--o{ delivery_item : received_in
    delivery_item o|--o| stock_movement : stock_movement_id
    catalog ||--o{ stock_movement : has_movement
    duty_inventory_count o|..o| stock_discrepancy : may_create
    catalog ||--o{ stock_discrepancy : identifies
    stock_discrepancy ||--o{ stock_discrepancy : superseded_by_id
```

Kardinalitas sesuai constraint sebenarnya (DATABASE_DESIGN §15.2.5/§15.2.6):
- allocation -> delivery: nol atau satu delivery per allocation (UNIQUE pada
  header.operation_id); delivery legacy boleh tanpa allocation
  (operation_id NULL), KRM baru wajib allocation. Diagram menunjukkan
  kemungkinan pada keseluruhan dataset termasuk histori, sedangkan
  kewajiban untuk record baru ditegakkan validasi aplikasi dan transaksi
  (§3), bukan notasi diagram.
- delivery -> delivery_item: satu header selalu minimal satu detail
  (ditegakkan backend + startup, §3).
- delivery_item <-> stock_movement: hubungan opsional satu-ke-satu
  pada keseluruhan dataset (delivery_item o|--o| stock_movement):
  satu delivery_item mempunyai nol atau satu stock_movement; satu
  stock_movement direferensikan oleh nol atau satu delivery_item.
  UNIQUE pada stock_movement_id mencegah satu movement dipakai dua
  detail; NULL historis diperbolehkan; detail penerimaan baru (termasuk
  @open pasca-EXT) wajib mempunyai movement (§3.3). Notasi tidak
  menggambarkan kewajiban untuk seluruh dataset karena kolomnya memang
  nullable untuk histori.
- stock_discrepancy -> stock_discrepancy via superseded_by_id: pointer
  langsung ke kasus hasil gabungan awal; berlaku juga setelah target
  tertutup (§3).
Catatan: baris ERD lama `stock_movement o|..o| delivery_item` di
DATABASE_DESIGN §15.4 tidak lagi dipakai sebagai dasar implementasi;
koreksi dokumen desain itu dilakukan dengan persetujuan terpisah.

Relasi lain sesuai DATABASE_DESIGN §15.4: product_category ||--o{ catalog :
groups; delivery ||--|{ delivery_item; catalog ||--o{ delivery_item;
duty ||--o{ duty_inventory_count; duty_inventory_count o|..o|
stock_discrepancy (hanya selisih bukan nol); catalog ||--o{ stock_discrepancy.
Relasi branch/cashier/duty/sale/sale_item/package_composition existing
tidak berubah kardinalitasnya.

## 5. Migration sequence

Semua langkah di dalam satu transaksi BEGIN IMMEDIATE pada upgrade()
(pola existing schema.py:165-251), dalam urutan wajib berikut
(DATABASE_DESIGN §15.6 — urutan trigger terbukti kritis):

0. PRE-MIGRATION VALIDATION (HIGH-01, operasi pertama sesudah BEGIN
   IMMEDIATE dan pembacaan user_version/marker, sebelum pencabangan jalur):
   Pembacaan marker mengikuti lifecycle empat kondisi (§3.2/§3): tabel
   f3_ext_marker absen ATAU ada-tapi-kosong = EXT belum diterapkan;
   tepat satu baris revision=1 = EXT telah diterapkan; revision tak
   dikenal atau jumlah baris bukan 0/1 = MigrationError (fail closed).
   Bila EXT belum diterapkan dan tabel stock_discrepancy sudah ada,
   jalankan pemeriksaan status legacy — setiap check_status harus dalam
   {pending, approved, rejected}; status EXT apa pun tanpa marker
   revision 1 -> MigrationError; migrasi berhenti tanpa mengubah schema,
   data, atau marker, dan tanpa menjalankan _apply_f3_r02/_apply_f3_enh01/
   _apply_v41 maupun konversi jalur terkait mana pun (jalur v5
   schema.py:174-188, v4 schema.py:191-209, fresh/legacy schema.py:210-251
   — ketiganya tunduk pada preflight yang sama di titik penempatan tunggal
   ini). Bila tabel belum ada (fresh sebelum _apply_v41; v4 sebelum v4.1
   pernah diterapkan), preflight lulus vakum secara eksplisit. Bila marker
   revision 1 sudah ada, langkah ini dilewati (validator EXT).
1. Baca marker f3_ext_marker mengikuti lifecycle empat kondisi (§3):
   tabel absen atau kosong = belum diterapkan (lanjut migrasi); tepat
   satu baris revision=1 = sudah diterapkan, lewati langsung ke validator
   EXT (idempoten); revision tak dikenal atau jumlah baris bukan 0/1 ->
   MigrationError (fail closed).
2. Tambah kolom baru pada catalog dan stock_discrepancy
   (stock_mode nullable fisik (R1), category_id nullable legacy,
   is_internal INTEGER NOT NULL DEFAULT 0; catalog_id,
   inventory_count_id, anchor_physical, anchor_book_stock, case_version,
   resolved_*, superseded_by_id INTEGER REFERENCES stock_discrepancy(id)).
   Tidak ada ADD COLUMN NOT NULL tanpa default pada tabel berisi, dan
   tidak ada rebuild tabel catalog dalam activation slice (R1).
3. Buat tabel baru tanpa trigger penjaga yang membaca data lama:
   product_category, duty_inventory_count, dan struktur delivery baru
   dengan nama sementara: delivery_new (header) dan delivery_item dengan
   FK header menunjuk delivery_new, FK catalog, dan stock_movement_id
   UNIQUE REFERENCES stock_movement(id) nullable untuk histori (§3;
   wajib terisi hanya pada jalur insert penerimaan baru oleh aplikasi).
   f3_ext_marker dibuat di sini dalam keadaan KOSONG; baris revision 1
   hanya diinsert pada stamping terakhir (§5 langkah 9) — keberadaan tabel
   kosong tidak berarti EXT terpasang. Lifecycle marker: preflight langkah 0
   berjalan sebelum pembuatan tabel marker ini maupun perubahan schema lain;
   pembaca marker memperlakukan empat kondisi berikut secara berbeda
   (§3/§3.2): tabel-absen = belum EXT; tabel-kosong = belum EXT; satu baris
   revision=1 = EXT diterapkan; revision tak dikenal / jumlah baris bukan
   0/1 = MigrationError. FK dinyatakan terhadap delivery_new (bukan delivery)
   agar rename pada langkah 4e memindahkan FK secara benar; tidak ada
   tabel existing yang memiliki FK ke delivery (terverifikasi: alokasi
   ENH-01 hanya menunjuk cashier/duty), sehingga rename aman.
4. Urutan delivery (kompatibel SQLite, satu transaksi):
   a. delivery_new + delivery_item sudah dibuat pada langkah 3.
   b. Arsipkan delivery lama: ALTER TABLE delivery RENAME TO
      delivery_legacy (trigger delivery_guard ikut berpindah ke arsip).
   c. DROP TRIGGER delivery_guard pada arsip legacy.
   d. Backfill header ke delivery_new dan detail ke delivery_item dari
      delivery_legacy (§6), menghubungkan stock_movement_id melalui
      algoritma mutual-uniqueness §3.3 B: hanya pasangan mutual-unique
      yang dihubungkan, yang ambigu/tak berkandidat dibiarkan NULL —
      tanpa membuat stock_movement baru, tanpa FIFO, tanpa eliminasi
      global. historical_name/unit_snapshot detail backfill = fallback
      katalog id 5 saat migrasi (§3), bukan rekonstruksi historis.
      operation_id header diisi hanya bila allocation terkonsumsi cocok
      pasti (§3.4); payload_fingerprint header backfill SELALU NULL
      (§15.6 langkah 5) dan @open selalu NULL untuk keduanya (§3.4).
   e. ALTER TABLE delivery_new RENAME TO delivery (FK delivery_item
      mengikuti nama baru; legacy_alter_table tetap default OFF).
   f. Pasang trigger delivery_guard baru pada delivery (SQL kanonis
      header; konstanta _DELIVERY_GUARD_SQL diperbarui dan validator
      membandingkan bentuk baru hanya bila marker EXT ada).
   g. Validasi: foreign_key_check bersih, integrity_check 'ok', jumlah
      header = jumlah delivery_legacy, jumlah detail = jumlah baris
      legacy, setiap tautan stock_movement_id non-NULL memenuhi invariant
      §3.3 dan unik; detail historis ber-NULL sahih dan movement historis
      tak tertaut tetap ada apa adanya.
5. Backfill sisanya (§6): klasifikasi awal kolom, duty_inventory_count
   dari snapshot duty, kolom discrepancy (§6 termasuk deduplikasi).
6. Jalankan deduplikasi discrepancy historis (§6), lalu pasang unique
   partial index satu kasus aktif HANYA setelah deduplikasi berhasil
   untuk semua katalog (data ambigu -> MigrationError, gagal utuh dalam
   transaksi yang sama).
7. Klasifikasi stock_mode eksplisit (§6) dan is_internal (ID 5 = 1,
   lainnya 0) lalu validasi startup: produk aktif tanpa stock_mode
   valid (NULL/ilegal) -> MigrationError; produk nonaktif boleh
   stock_mode NULL. Kolom stock_mode tetap nullable fisik (R1) — tidak
   ada rebuild catalog.
8. Validasi hasil migrasi di dalam transaksi yang sama, TANPA
   mensyaratkan marker revision 1: foreign_key_check + integrity_check
   bersih (pola schema.py:236-239) dan seluruh invariant hasil migrasi
   (§3.3 C, klasifikasi stock_mode, index aktif). Pada titik ini marker
   SENGAJA belum distempel (tabel marker masih kosong) — keadaan itu sah
   di dalam transaksi migrasi dan bukan bukti EXT terpasang; validasi
   marker adalah milik langkah 10, setelah stamping.
9. Stempel f3_ext_marker revision 1 sebagai langkah terakhir yang mengubah
   schema SETELAH seluruh operasi migrasi berhasil, tetap di dalam
   transaksi BEGIN IMMEDIATE yang sama. user_version tetap 5.
10. Jalankan validator EXT penuh (bentuk _validate_v5 berkondisi marker)
    setelah stempel marker, masih di dalam transaksi yang sama: termasuk
    validasi marker revision 1 (tepat satu baris, §3) dan konsistensi
    marker<->schema. Kegagalan langkah 10 — dan kegagalan apa pun pada
    langkah 8-10 — me-rollback seluruh migrasi termasuk marker, sehingga
    tidak ada status seolah-olah migration berhasil.

Jalur penerapan: _apply_f3_ext(d) dipanggil dari ketiga jalur upgrade()
di samping _apply_f3_r02/_apply_f3_enh01 (schema.py:178-186,205-206,248-249),
agar basis data fresh (v0-3), v4, dan v5 lama semuanya berakhir pada skema
EXT yang sama.

### 5A. Activation slice — requirement satu kesatuan (R1)

Aktivasi EXT adalah SATU irisan yang wajib kompatibel utuh; tidak ada
bagian yang boleh diaktifkan sebagian secara persisten.

A. Database migration (langkah 0-10 di atas): DDL, delivery swap,
   historical backfill, discrepancy backfill, deduplikasi, klasifikasi
   stock_mode (nullable fisik, R1) dan is_internal (NOT NULL DEFAULT 0;
   ID 5 = 1), validator EXT penuh, stempel marker. Tidak ada rebuild
   tabel catalog.
B. Backend compatibility (dalam slice yang sama): consumer delivery lama
   via agregat detail (§3.4); _handle_open dan _handle_delivery menulis
   header+detail+movement tertaut; _handle_catalog action=add/update
   menegakkan invariant aktivasi — create aktif tanpa stock_mode
   valid (NULL/ilegal) ditolak HTTP 400, aktivasi produk NULL-mode
   ditolak HTTP 400, produk aktif tidak boleh tersimpan dengan
   stock_mode NULL/ilegal (test #89/#90/#92); action=delivery-items
   pada endpoint katalog yang sama menyediakan picker KRM dengan
   eligibility server-side (PLAJU, aktif, independent — termasuk
   ID 5 internal; test #93/#96; kontrak API_CONTRACT §13.4) tanpa
   mengubah action list katalog POS; perubahan stock_mode
   setelah produk memiliki histori mengikuti PRD §26. Backend adalah
   otoritas validasi; tidak ada default stock_mode yang diasumsikan.
C. Frontend compatibility (dalam slice yang sama): CatalogPage —
   form create dan edit produk menyediakan pemilihan stock_mode
   dengan ketiga enum kanonis berlabel jelas — Independent (saldo
   stok sendiri), Shared Pool (stok komponen bersama), Untracked
   (tidak menghasilkan stock_movement) — tanpa default yang
   diasumsikan; UI tidak mengirim aktivasi yang tidak valid dan
   backend memvalidasi independen (test #91); produk nonaktif
   ber-stock_mode NULL tetap dapat dikelola; sebelum aktivasi Owner
   wajib memilih stock_mode valid.
D. Testing: migration+rollback, historical backfill, backend catalog
   guard, frontend form, API compatibility, regression baseline,
   Playwright E2E (matriks §8).

## 6. Backfill strategy

- stock_mode: id 0-4 (dimsum paket kanonis) -> shared_pool; id 5 ->
  independent + ditandai internal (tidak tampil di POS); seluruh katalog
  lain -> untracked sebagai default. independent untuk produk jual hanya
  bila Owner menetapkan eksplisit (keputusan OD-EXT-2 masih terbuka; daftar
  produk kemasan tracked tambahan belum ada — sampai diputuskan, default
  untracked berlaku dan tidak boleh ditebak oleh migrasi).
- is_internal: ID 5 = 1; seluruh katalog lain = 0 (default NOT NULL 0
  dari langkah §5.2; penetapan 1 hanya oleh klasifikasi migrasi ini).
- delivery: header dari setiap baris delivery existing; satu baris
  delivery_item per baris lama dengan catalog_id=5 dan quantity=qty lama;
  reference_id movement historis tetap menunjuk nomor KRM yang sama.
  historical_name/unit_snapshot detail backfill diisi dari katalog id 5
  SAAT MIGRASI sebagai fallback NOT NULL (§3) — nilai ini bukan bukti
  nama/satuan pada waktu transaksi historis dan tidak boleh disebut
  rekonstruksi historis; bila katalog sumber tidak ada (basis tidak
  valid), migrasi berhenti dengan MigrationError sebelum tulis.
  Setiap detail dihubungkan ke movement historisnya melalui algoritma
  mutual-uniqueness §3.3 B: hanya pasangan mutual-unique yang
  dihubungkan; yang ambigu atau tanpa kandidat dibiarkan NULL tanpa
  MigrationError, tanpa FIFO, tanpa eliminasi global, tanpa movement
  baru, dan tanpa mengubah histori — detail dan movement tetap dapat
  ditelusuri melalui delivery_legacy dan stock_movement asli. Header
  hasil backfill: operation_id diisi hanya bila allocation terkonsumsi
  cocok pasti (§3.4), selain itu NULL; payload_fingerprint SELALU NULL
  untuk seluruh header backfill termasuk yang cocok allocation-nya
  (§15.6 langkah 5) — penentuan fingerprint tidak bergantung pada
  pemetaan stock_movement_id karena fingerprint backfill memang tidak
  pernah dihitung. Header @open historis: operation_id dan
  payload_fingerprint selalu NULL (§3.4).
- duty_inventory_count: buat baris open untuk id 5 dari snapshot duty
  (sys_open/phys_open) bila keduanya tersedia; buat baris close HANYA bila
  observasi penutupan memang tersedia (sys_close/phys_close keduanya
  NOT NULL) — shift yang masih aktif atau snapshot tutupnya NULL tidak
  boleh diberi observasi penutupan buatan. system_quantity hasil backfill
  memakai nilai snapshot lama apa adanya (basis banding audit saat itu,
  yang untuk id 5 setara projected pada masa kompatibilitas); difference =
  phys - sys. Snapshot duty tidak diubah.
- Audit multi-holder pada shift baru (HIGH-05): tiga hal yang berbeda
  tidak boleh dicampur — (1) penerimaan stok @open adalah movement 'masuk'
  saat buka shift (incoming, server.py:648-657), bukan hasil hitung fisik;
  (2) audit fisik pembukaan adalah pencatatan duty_inventory_count
  stage='open' per (duty_id, catalog_id) untuk setiap holder independent
  termasuk internal id 5, dibandingkan terhadap projected_physical holder
  itu (PRD mewajibkan pencatatan discrepancy per item pada pemeriksaan
  buka/tutup); (3) untuk shift baru fisik setiap holder independent
  wajib dicatat per duty dan per catalog_id pada saat buka — shared_pool
  dan untracked tidak dibuatkan observasi saldo mandiri. Backfill historis
  hanya menghasilkan baris id 5 dari snapshot duty lama; data audit
  historis holder lain TIDAK tersedia dan tidak boleh dibuat-buat.
  Ketergantungan terbuka: bentuk input fisik per holder pada layar buka
  shift (satu angka agregat id 5 saat ini) belum ditetapkan — kontrak
  backend menuntut hitung per holder independent, tetapi desain input/UI
  per holder adalah keputusan terpisah yang harus diputuskan sebelum
  EXT-02 mengimplementasikan alur buka shift; plan ini tidak mengarang UI
  atau perilaku backend di luar kontrak pencatatan per (duty, catalog_id).
- stock_discrepancy — deduplikasi pending historis (final, revisi ini):
  - Snapshot asli tidak disentuh: kolom nilai historis
    (sys_stock_at_audit, phys_stock_at_audit, diff, reason, reporter,
    reported_at, duty_id) pada setiap row dipertahankan persis; tidak ada
    row dihapus dan tidak ada nilai yang ditulis ulang.
  - Verifikasi SETIAP row pending sebelum deduplikasi apa pun (MEDIUM-02):
    untuk setiap row berstatus 'pending' pada katalog itu wajib terbukti —
    duty_id ada, dan (sys_stock_at_audit, phys_stock_at_audit) cocok dengan
    snapshot duty yang bersangkutan pada salah satu tahap
    (sys_open/phys_open atau sys_close/phys_close) dengan diff konsisten.
    Satu saja row pending yang tidak dapat diverifikasi -> MigrationError
    dan migrasi berhenti; kasus aktif TIDAK dipilih dari kandidat valid
    sambil mengabaikan kandidat pending yang tidak valid, dan tidak ada
    row yang ditandai superseded sebelum seluruh pending terverifikasi.
  - Pemilihan kasus aktif hanya bila SELURUH pending terverifikasi:
    kasus aktif adalah row dengan reported_at terbaru; reported_at terbaru
    yang seri pada dua row atau lebih -> MigrationError. Anchor kasus
    aktif = (phys_stock_at_audit kasus terpilih, book_stock pada saat
    observasi itu sesuai snapshot duty).
  - Row pending lain untuk katalog yang sama ditandai superseded oleh
    migrasi: status diubah menjadi 'superseded' dengan kolom baru
    superseded_by_id menunjuk kasus hasil gabungan awal (pointer langsung
    yang tidak pernah ditulis ulang; target boleh kemudian berstatus apa
    pun — sahih seumur relasi), resolved_by =
    'migrasi-f3-ext', resolved_at = waktu migrasi, resolution_reason =
    'Digabung ke kasus aktif #<id> oleh migrasi F3-EXT'. Nilai asli row
    tetap terbaca; perubahan status tercatat eksplisit, bukan diam-diam.
    Status 'superseded' diterima validator hanya untuk row bermarker EXT
    dan berada di luar predikat unique partial index.
  - Data ambigu menghentikan migrasi dengan MigrationError (rollback
    total): reported_at seri untuk dua kandidat terbaru; tidak ada
    kandidat yang dapat diverifikasi; diff tidak konsisten dengan
    phys - sys_stock_at_audit; atau duty_id yatim. Migrasi tidak menebak
    anchor dan tidak menutup kasus tanpa bukti.
  - inventory_count_id dipetakan bila observasi duty_inventory_count
    padanan (duty + tahap) dapat diidentifikasi pasti, selain itu NULL.
  - Nilai awal case_version & validitas anchor per status (final):
    kasus aktif hasil backfill menerima case_version = 1 + jumlah row
    superseded yang dilipat ke dalamnya (setiap observasi pending historis
    yang digabung adalah satu peristiwa perubahan anchor); kasus aktif
    tunggal tanpa lipatan = 1. Row historis tertutup (approved/rejected
    pra-EXT) menerima case_version = 1 (default kolom) dengan anchor_* NULL.
    Baris superseded migrasi: anchor_* NULL (nilai asli tetap di kolom
    historis sys/phys/diff), case_version = 1, superseded_by_id terisi.
    Validator EXT menegakkan per status: pending/recount_required dan
    approved/reconciled karya EXT wajib anchor_physical & anchor_book_stock
    NOT NULL dan case_version >= 1; reconciled wajib anchor terebase sama
    dengan book_stock penutup; superseded wajib superseded_by_id NOT NULL,
    menunjuk row yang ada dan berkatalog sama, bukan dirinya sendiri dan
    bebas siklus — TANPA syarat status aktif pada target (target yang sudah
    approved/rejected/reconciled tetap sahih); row pra-EXT berstatus approved/rejected
    dibolehkan anchor NULL. Pelanggaran -> MigrationError.
  - catalog_id=5 untuk seluruh row historis.
  - Unique partial index satu kasus aktif dibuat hanya setelah
    deduplikasi di atas berhasil untuk semua katalog; kegagalan di
    langkah ini = MigrationError, bukan index yang dipaksakan.
- inventory_balance: tidak dibuat (keputusan §3: query/view atas ledger).
  Bila kelak kebutuhan performa terbukti, materialisasi adalah proyek
  terpisah dengan strategi sinkronisasi sendiri — bukan bagian EXT.

## 7. Rollback strategy

- Pre-migration validation (HIGH-01, §5 langkah 0) berjalan sebelum
  perubahan apa pun: kegagalannya menghentikan migrasi dengan MigrationError
  dengan basis data yang belum tersentuh sama sekali (bukan sekadar
  rollback) — tidak ada schema, data, atau marker yang berubah.
- Seluruh migrasi transaksional: kegagalan di langkah mana pun me-rollback
  seluruh perubahan dalam BEGIN IMMEDIATE (pola existing upgrade()).
  Marker revision 1 hanya dicatat sesudah seluruh operasi berhasil
  (§5 langkah 9) sehingga basis data gagal-migrasi tidak terdeteksi
  sebagai EXT: tabel marker absen/kosong sesudah rollback berarti belum
  diterapkan dan migrasi dapat diulang setelah perbaikan; revision tak
  dikenal selalu fail closed (§3.2).
- Sebelum migrasi nyata pada basis data operasional/UAT: salin berkas
  database dengan SQLite backup API (read-only source, pola
  start-uat.ps1 -ImportDatabase) dan verifikasi integrity_check. Dokumen
  ini tidak menyentuh database mana pun.
- Downgrade setelah EXT sukses diterapkan tidak dirancang (forward-only,
  sama seperti revisi R02/ENH01): pemulihan dilakukan dari salinan backup
  pra-migrasi, bukan dengan skrip down-migration.
- delivery_legacy mempertahankan bentuk baris lama secara read-only
  sebagai bukti sumber selama masa transisi.

## 8. Test matrix

| # | Area | Skenario | Bukti lulus |
|---|---|---|---|
| 1 | Fresh database | Init baru v0 -> akhir v5+EXT markers | user_version=5, ketiga marker=1, FK/integrity bersih, seed kanonis utuh |
| 2 | Existing upgrade | Basis v5 pra-EXT (dengan data sintetis beragam) -> upgrade | Saldo, histori sale/delivery/movement identik sebelum/sesudah (hash per tabel) |
| 3 | Upgrade v4 | Basis v4 bermarker central_migration_v4 -> upgrade | Jalur schema.py:191-209 berakhir skema EXT yang sama |
| 4 | Historical preservation | delivery_legacy = baris delivery lama; stock_discrepancy lama tetap terbaca; duty snapshot tidak berubah | Count + checksum per tabel sama; tidak ada movement baru dari backfill |
| 5 | FK & index | foreign_key_check=0; unique partial index menolak kasus aktif kedua per katalog; delivery_item FK valid | Percobaan insert kasus kedua pending -> error index |
| 6 | Trigger & constraint | delivery_guard terpasang hanya pada delivery baru sesudah backfill; one_open/check_stock_non_negative/check_sale_item_active tetap | Nama+SQL trigger kanonis terverifikasi validator |
| 7 | Stock mode classification | 0-4 shared_pool, 5 independent/internal, produk lain untracked; null pada produk aktif ditolak startup | Query klasifikasi + startup validation test |
| 8 | Discrepancy anchor | Matriks PRD §26.11 diuji sebagai skenario terprogram (13 kasus) | book/anchor/pending/projected/safe/status cocok tiap tahap |
| 9 | POS mixed cart | Keranjang shared_pool + untracked + independent dalam satu sale | shared_pool mengurangi komponen via safe_available agregat; untracked tanpa movement; independent mengurangi saldonya sendiri |
| 10 | POS idempotency | key sama+fingerprint sama -> hasil lama; key sama payload beda -> 409; sell-over-safe ditolak tanpa movement parsial | replay table konsisten, tidak ada sale duplikat |
| 11 | Delivery multi-item | KRM dengan detail valid campur; satu detail gagal (qty/untracked/ref) -> rollback total | Tidak ada header/detail/movement parsial; alokasi tidak terkonsumsi |
| 12 | Migration failure rollback | Suntik kegagalan di tengah _apply_f3_ext (trigger gagal seperti pola test_catalog_inventory) | Basis data kembali persis seperti sebelum upgrade; marker EXT tidak ada |
| 13 | Startup validation | Basis EXT rusak (kolom hilang, status asing, counter mundur) ditolak _validate_v5 | MigrationError dengan pesan spesifik |
| 14 | Concurrency | Dua audit bersamaan; dua approval F5 bersamaan (uji terpisah di F5) | Terserialisasi BEGIN IMMEDIATE pola _SHIFT_MUTATION_LOCK; satu kasus aktif |
| 15 | Regression F1-F3 | Seluruh suite existing: backend unittest, F1 integration, Vitest, Playwright | Angka baseline ENH-01 (backend 108, F1 59, Vitest 118, Playwright 113) tetap lulus; tidak ada assertion lama yang dilemahkan |
| 16 | Approval dengan anchor rebasing | Contoh §3.1: anchor 90/100, book 90, projected 80, pending -10 -> approve | Movement penyesuaian -10 tepat satu; book=80; anchor terebase 80/80; pending_delta=0; projected tetap 80; status approved; case_version naik |
| 17 | Approval atomicity | Suntik kegagalan setelah movement approval (sebelum commit) | Rollback total: tidak ada movement, anchor & status & case_version persis semula |
| 18 | Migrasi beberapa pending historis | Basis sintetis dengan 2-3 pending id 5 terverifikasi berurutan | Satu kasus aktif (observasi terbaru terverifikasi); row lama status superseded + superseded_by_id + alasan migrasi; nilai asli diff/phys/sys utuh; index terpasang |
| 19 | Migrasi data ambigu rollback | Varian: reported_at seri; kandidat tak terverifikasi; diff inkonsisten; duty yatim | MigrationError; basis data persis sebelum migrasi (marker EXT tidak ada) |
| 20 | KRM dua produk satu referensi | Satu KRM berisi dua katalog tracked berbeda (mis. id 5 + holder independent lain) | Satu header, dua detail, dua movement 'masuk' dengan reference_id sama; kedua saldo bertambah sekali |
| 21 | KRM satu detail gagal | Detail kedua invalid (untracked/qty=0) dalam satu KRM | Rollback total: tanpa header/detail/movement parsial; alokasi belum consumed_at; retry dengan payload diperbaiki dapat berhasil |
| 22 | KRM retry & konflik | Retry payload identik; lalu operation_id sama payload berbeda | Identik: hasil lama, tanpa movement baru. Berbeda: 409 |
| 23 | Movement manual saat discrepancy pending | Tidak ada endpoint manual (EP-015 read-only); verifikasi jalur tulis hanya @open/KRM/POS/approval; movement dari jalur mana pun saat kasus pending hanya mengubah book, anchor tetap | pending_delta konstan; projected bergerak sebesar movement; tidak ada jalur bypass |
| 24 | Penjualan beberapa paket komponen sama | Keranjang beberapa baris paket berbeda yang semua memakai id 5 | Kebutuhan id 5 teragregasi lalu divalidasi sekali terhadap safe_available; movement keluar hanya pada id 5, tidak ada movement pada katalog paket |
| 25 | Tidak ada jalur melewati safe_available | Setiap jalur 'keluar' (POS satu baris dan keranjang besar) dites melebihi safe_available holder; EP-015 read-only diverifikasi tetap tidak menulis | Semua penjualan berlebih ditolak atomik; tidak ada movement parsial |
| 26 | Produk internal ditolak POS | Keranjang memuat id 5 / katalog is_internal=1 | Ditolak sebelum movement apa pun (400/409 sesuai kontrak) |
| 27 | Audit hanya stock holder | Audit buka/tutup: shared_pool & untracked tidak dibuatkan observasi saldo mandiri; holder independent (termasuk internal) diaudit | duty_inventory_count hanya untuk holder; discrepancy hanya per holder |
| 28 | Retry sale sesudah harga berubah | Sale sukses -> harga katalog diubah Owner -> retry dengan key+fingerprint sama | Hasil lama dikembalikan (total historis tidak berubah); sale baru memakai harga baru |
| 29 | Migrasi v5 lama kompatibel | Basis v5 pra-EXT tanpa marker EXT (termasuk varian pra-R02/pra-ENH01) naik langsung ke EXT | Ketiga jalur upgrade() berakhir skema sama; data utuh; tidak ada kunjungan ulang yang merusak |
| 30 | Untracked murni | Sale hanya produk untracked; KRM berisi untracked ditolak | Sale tanpa movement; KRM ditolak total tanpa konsumsi alokasi |
| 31 | FINDING 01: relasi detail-movement — dua era dibedakan | (a) Era baru: percobaan INSERT dua delivery_item dengan stock_movement_id sama; detail KRM baru tanpa movement (NULL) via jalur aplikasi normal. (b) Era historis hasil backfill: detail dengan stock_movement_id NULL yang tidak terbukti mutual-unique | (a) Keduanya ditolak (UNIQUE / kewajiban tautan era baru §3.3 C); stock_movement_id valid menunjuk movement 'masuk' yang tepat. (b) NULL historis DITERIMA: bukan MigrationError, startup validator tidak menolaknya (§15.2.6) |
| 32 | FINDING 01: backfill linkage tanpa movement baru | Migrasi basis dengan histori delivery+@open beragam, termasuk detail historis tanpa pasangan unik | Jumlah stock_movement sebelum = sesudah; hanya pasangan mutual-unique yang terisi (§3.3 B), detail lain ber-NULL sahih; saldo id 5 identik; startup menerima hasil backfill |
| 33 | KRM hanya independent | KRM berisi shared_pool ditolak; untracked ditolak; independent (termasuk id 5) diterima | Penolakan atomik tanpa konsumsi alokasi; penerimaan independent normal |
| 34 | Rename delivery_new & FK | Sesudah langkah 4e: periksa pragma foreign_key_list(delivery_item) | FK header menunjuk delivery (bukan delivery_new/delivery_legacy); foreign_key_check bersih |
| 35 | Audit ulang D3 tiga kondisi | Kasus aktif lalu audit fisik = projected; = book; berbeda keduanya (termasuk dari recount_required) | Anchor/pending/projected/case_version/status persis tabel §3.2; observasi lama tidak berubah; tanpa movement |
| 36 | Duplikasi catalog_id ditolak | Payload KRM dengan katalog sama dua baris (qty 10 + 15) | Backend menolak sebelum insert (409/400 sesuai kontrak); tidak ada header/detail/movement; alokasi tak terkonsumsi; UI menggabungkan baris sebelum submit |
| 37 | Status EXT tanpa marker ditolak pra-migrasi | Basis pra-EXT disisipi status recount_required/reconciled_without_adjustment/superseded lalu migrasi dijalankan | MigrationError SEBELUM perubahan schema apa pun: tidak ada tabel/kolom EXT baru, marker tidak terpasang, hash berkas DB identik. Basis dengan marker EXT memakai validator EXT dan diterima |
| 38 | Invariant: catalog_id movement berbeda | KRM/detail dikaitkan ke movement yang catalog_id-nya berbeda dari katalog detail | Validasi pasangan (§3.3 A) menolak; rollback total KRM |
| 39 | Invariant: quantity movement berbeda | Movement tertaut quantity-nya berbeda dari quantity detail | Ditolak; rollback total KRM |
| 40 | HIGH-07: konstruksi transaksi KRM baru | KRM multi-detail valid; lalu ulangi dengan detail kedua dipaksa gagal | (1) Header, detail, dan stock_movement terbentuk dalam satu transaksi; stock_movement_id detail = ID hasil INSERT movement dalam transaksi yang sama (client tidak dapat menentukan movement_id — percobaan menyuplai ID sendiri diabaikan/ditolak); header.duty_id == allocation.shift_id dan FK komposit detail->header berlaku. (2) Kegagalan mem-rollback seluruhnya dan allocation.consumed_at tetap NULL. Jaminan duty dibuktikan relasi header/alokasi/transaksi — stock_movement tidak diklaim memiliki duty_id |
| 41 | Invariant: reference_id berbeda | Movement tertaut reference_id-nya bukan nomor KRM header | Ditolak; rollback total KRM |
| 42 | Invariant: jenis movement bukan masuk | Movement tertaut bertype keluar/awal/penyesuaian | Ditolak; rollback total KRM |
| 43 | Backfill: pasangan tidak unik | Basis sintetis dengan dua delivery dan dua movement yang tuple-nya saling tumpang tindih ambigu (dan varian nol kandidat) | Detail terkait dibiarkan stock_movement_id NULL (bukan MigrationError, bukan tebakan FIFO); detail & movement asli tetap tersimpan; migrasi berhasil; tidak ada movement baru |
| 44 | Dua duty, receiver+qty sama, ref berbeda | Dua delivery beda duty oleh receiver sama, quantity sama, ref KRM berbeda + movement pasangannya masing-masing | Setiap pasangan mutual-unique tertaut benar per ref (reference_id membedakan kandidat); migrasi lulus |
| 45 | FINDING 05: dua delivery bersaing satu movement | Dua baris legacy kompatibel dengan satu movement kandidat saja (jumlah kandidat < jumlah delivery) | Movement tsb kandidat bagi KEDUA detail sehingga tidak mutual-unique: KEDUA detail dibiarkan NULL (tidak ada eliminasi global yang menautkan salah satu); migrasi berhasil tanpa movement baru |
| 46 | Referensi KRM berulang antar-duty | Ref manual yang sama dipakai dua duty oleh receiver sama dengan qty sama (tuple identik) | Kedua detail historis NULL tertaut (tidak ditebak); migrasi berhasil; duty tidak diklaim terhubung; telusur via delivery_legacy tetap mungkin |
| 47 | Dua @open receiver+qty sama | Dua duty berbeda, keduanya @open oleh receiver sama dengan incoming sama | Kedua detail @open historis NULL tertaut (duty tidak dapat dibuktikan dari data aktual — bukan MigrationError); movement asli tetap ada dan tertelusur via delivery_legacy |
| 48 | Kelas reason @open/KRM tercampur | Delivery @open yang satu-satunya kandidatnya ber-reason "Stok masuk kiriman" (dan sebaliknya KRM dengan movement ber-reason @open) | Pasangan lintas kelas tidak kompatibel -> detail ber-link NULL (bukan MigrationError); movement asli tetap tersimpan tak tertaut |
| 49 | FINDING 05: pasangan historis tidak lengkap | Varian: movement kandidat yatim tanpa delivery; delivery tanpa movement | Migrasi berhasil: delivery tanpa pasangan mutual-unique ber-link NULL, movement yatim historis tetap apa adanya; tidak ada movement baru; bukan MigrationError |
| 50 | Startup validation invariant | Basis EXT dengan satu pasangan detail-movement dirusak salah satu atribut tuple secara manual | Validator EXT menolak startup dengan MigrationError; histori tidak diubah |
| 51 | Kegagalan validasi tanpa perubahan parsial | KRM dengan satu detail invalid di tengah banyak detail valid; dan migrasi dengan preflight gagal | Nol header/detail/movement parsial; alokasi tak terkonsumsi; berkas DB identik dengan sebelum percobaan |
| 52 | HIGH-01: status ilegal menghentikan upgrade di ketiga jalur | Basis v5, v4 (tabel ada), dan skenario fresh dengan status EXT yang disisipkan pada tabel yang sudah ada — masing-masing dengan satu row recount_required | MigrationError pada ketiga jalur; tidak ada _apply_* jalur yang sempat berjalan (tidak ada tabel/kolom/marker baru, duty_f3_r02_marker/delivery_reference_marker tidak berubah) |
| 53 | HIGH-01: hash identik & tabel absen aman | (a) Jalur v5/v4 gagal preflight: hash berkas DB sebelum=sesudah. (b) Jalur fresh tanpa tabel stock_discrepancy: preflight lulus vakum dan upgrade penuh berhasil | (a) Byte-identik karena nol pernyataan tulis sebelum penolakan. (b) Tabel dibuat kosong oleh _apply_v41; upgrade selesai; ketiga jalur berakhir skema EXT yang sama |
| 54 | FINDING 08 (MEDIUM-01): movement KRM baru yatim | Header KRM era baru: operation_id non-NULL DAN payload_fingerprint non-NULL (§3.3 C); terdapat stock_movement kelas KRM (type='masuk', reason KRM) dengan reference_id == ref header yang TIDAK direferensikan delivery_item mana pun; kontrol: header backfill ber-operation_id tetapi payload_fingerprint NULL dengan movement tak tertaut serupa | Startup validator MENOLAK kondisi era baru (reverse linkage era baru §3.3 C); histori tidak diubah. Kontrol legacy DITERIMA: header backfill ber-fingerprint NULL diperlakukan legacy, movement historis tak tertaut ditoleransi (lihat #49). Validator TIDAK mengklaim mendeteksi @open baru tanpa linkage — invariant @open baru ditegakkan konstruksi _handle_open §2.1 |
| 55 | FINDING 08 (MEDIUM-01): pasangan @open tertaut rusak | Detail @open DENGAN stock_movement_id terisi menunjuk movement yang tuple-nya rusak (quantity diubah) | Startup menolak (arah maju §3.3 C: tautan yang ada wajib memenuhi invariant); tidak ada perbaikan diam-diam. Detail @open historis ber-NULL diterima (#83) |
| 56 | MEDIUM-01: reason @open tertukar reason KRM | Movement pasangan detail @open ber-reason "Stok masuk kiriman" (dan sebaliknya) | Startup menolak (kelas reason tidak cocok) |
| 57 | MEDIUM-01: detail KRM baru tanpa movement | Detail pada header era baru (operation_id DAN payload_fingerprint terisi, §3.3 C) dengan stock_movement_id NULL (disisipkan manual) | Startup menolak (kewajiban tautan era baru); detail historis ber-NULL pada header legacy (termasuk ber-operation_id hasil backfill ber-fingerprint NULL) tetap diterima |
| 58 | MEDIUM-01: pasangan tidak sesuai | Satu pasangan detail-movement dengan catalog_id/quantity/reference_id/type/branch menyimpang satu atribut | Startup menolak pasangan itu |
| 59 | MEDIUM-01: startup menolak tanpa mengubah histori | Basis dengan pelanggaran #54-#58 dibuka berulang — untuk #54/#57 pelanggaran dibuat pada header era baru (operation_id DAN payload_fingerprint non-NULL, §3.3 C); basis kontrol legacy dari #54 (operation_id terisi, fingerprint NULL) dibuka sebagai pembanding | Pada basis era baru selalu MigrationError; pada basis kontrol legacy startup DITERIMA; dump DB identik sebelum/sesudah setiap percobaan startup pada keduanya |
| 60 | MEDIUM-01: kontrol negatif non-delivery | Movement 'awal'/'keluar'/'penyesuaian' dan 'masuk' ber-reason lain tanpa detail | Validator tidak menuntut detail untuk movement tersebut; startup lulus |
| 61 | MEDIUM-02: pending valid + lebih baru tidak valid | Satu pending terverifikasi dan satu pending lebih baru yang duty/snapshot-nya tidak cocok | MigrationError; tidak ada kasus dipilih, tidak ada superseded |
| 62 | MEDIUM-02: pending valid + lebih lama tidak valid | Satu pending terverifikasi (terbaru) dan satu pending lebih lama tidak terverifikasi | MigrationError sama — kandidat valid tidak dipilih sambil mengabaikan yang tidak valid |
| 63 | MEDIUM-02: seluruh pending valid berurutan | Tiga pending terverifikasi dengan reported_at berurutan jelas | Dedupe berhasil: terbaru aktif, dua lebih lama superseded berjejak, nilai asli utuh |
| 64 | MEDIUM-02: reported_at terbaru seri | Dua pending terverifikasi dengan reported_at terbaru sama | MigrationError; migrasi berhenti |
| 65 | MEDIUM-02: kegagalan dedupe rollback penuh | Skenario #61/#62/#64 pada basis yang juga memuat data lain | Seluruh migrasi rollback: tidak ada objek EXT/marker, semua row pending berstatus persis semula (tidak ada yang diam-diam menjadi superseded), dump identik |
| 66 | FK superseded_by_id & lifecycle target | (a) superseded_by_id ke id tidak ada -> FK menolak. (b) Row superseded menunjuk kasus yang kemudian ditutup F5 menjadi approved, lalu aplikasi restart | (a) Ditolak. (b) Startup tetap lulus: target yang sudah tertutup sahih, tidak ada perbaikan histori, pointer tidak ditulis ulang |
| 67 | Kompatibilitas consumer delivery.qty | Pada DB termigrasi: action status & idempotensi receive untuk KRM satu-detail lama dan multi-detail baru | SUM(detail.quantity) sama dengan qty lama untuk yang satu-detail; perbandingan fingerprint detail untuk multi-detail; response status agregat qty benar |
| 68 | KRM kosong ditolak backend | Payload receive tanpa detail (items kosong) | Ditolak sebelum insert apa pun; tidak ada header; alokasi tidak terkonsumsi |
| 69 | HIGH-04: header tanpa detail pada tabel delivery OPERASIONAL | Sisipkan header tanpa detail langsung ke tabel delivery BARU (bukan delivery_legacy), lalu jalankan validasi startup; kontrol positif: KRM valid dengan ≥1 detail pada basis yang sama | Startup menolak dengan MigrationError tanpa perbaikan otomatis; kontrol positif lulus; delivery_legacy tidak pernah menjadi subjek pemeriksaan startup ini |
| 70 | case_version & anchor backfill | Migrasi dari basis dengan 2 pending valid (1 dilipat) + row approved historis | Kasus aktif case_version=2, anchor terisi dari observasi terbaru; row approved historis case_version=1 anchor NULL diterima; kasus aktif ber-anchor NULL / version 0 ditolak validator |
| 71 | Tanda penyesuaian kedua arah | Approval F5 sintetis: delta -10 (quantity tersimpan +10) dan delta +5 (quantity -5) pada holder yang sama bergantian | book_stock bergerak persis -10 lalu +5 di bawah view stock lama maupun query per holder EXT; projected tidak berubah oleh approval |
| 72 | FINDING 06: lifecycle marker & konsumen duty | (a) DB tanpa baris marker revision 1 (tabel absen ATAU kosong) berisi status EXT: preflight gagal sebagai belum-EXT dan tabel/baris marker tidak berubah sesudahnya; DB dengan revision tak dikenal (0/2/teks) atau >1 baris marker: fail closed MigrationError pada preflight maupun startup. (b) Laporan dashboard/summary pada DB termigrasi | (a) MigrationError tanpa stempel seolah-olah berhasil. (b) Nilai phys_diff/cash_diff dan snapshot duty identik dengan sebelum migrasi |
| 73 | FINDING 04: KRM historis satu detail tanpa alokasi | Migrasi basis dengan KRM legacy satu detail tanpa alokasi (ref manual pra-ENH01) | operation_id NULL dan payload_fingerprint NULL (backfill legacy selalu NULL — §15.6 langkah 5, §3.4); tidak ada movement baru; startup menerima header legacy tersebut. Canonical JSON §3.4 TIDAK diterapkan ke backfill |
| 74 | FINDING 04: KRM baru pasca-EXT dengan alokasi ENH-01 | KRM BARU pasca-EXT memakai alokasi ENH-01: receive dengan payload P; retry receive operation_id sama payload identik, lalu payload diubah | Identik: hasil lama tanpa movement baru (fingerprint canonical JSON §3.4 cocok). Berubah: 409. Alokasi tetap consumed_at yang sama |
| 75 | FINDING 03: @open terpisah — tanpa fingerprint | Header @open hasil backfill DAN @open baru pasca-EXT lewat _handle_open; periksa tidak ada alokasi terikat | operation_id selalu NULL dan payload_fingerprint selalu NULL pada KEDUA era; tidak ada delivery_reference_allocation terkonsumsi oleh @open (sequence KRM tidak berkurang — pola test existing test_open_internal_reference_preserved_and_not_counted); movement @open baru tertaut tepat satu detail oleh konstruksi transaksi _handle_open (§2.1), movement @open historis tertaut hanya bila mutual-unique (§3.3 B) |
| 76 | HIGH-01: lifecycle superseded_by_id | Kasus B (target supersede) disetujui F5 -> approved, dikemudiankan reconciled pada kasus lain; restart berulang; coba self-reference dan siklus dua simpul via UPDATE langsung | Startup selalu lulus untuk rantai sahih (target tertutup diterima); self/cycle ditolak validator |
| 77 | HIGH-05: audit buka multi-holder shift baru | Buka shift baru dengan dua holder independent (termasuk id 5) terdaftar: catat fisik per holder; shared_pool/untracked tidak dibuatkan baris | duty_inventory_count stage=open tepat satu per holder independent per duty; @open movement (bila incoming) tercatat terpisah sebagai penerimaan, bukan audit; tidak ada baris untuk shared_pool/untracked |
| 78 | HIGH-05: backfill tidak mengarang audit holder lain | Migrasi basis historis yang hanya memiliki snapshot id 5 | duty_inventory_count hasil backfill hanya untuk katalog 5; tidak ada observasi holder lain yang dibuat migrasi |
| 79 | FINDING 04: backfill allocation cocok — operation_id saja | KRM historis dengan allocation terkonsumsi yang reference+operator+shift cocok pasti (tuple validator schema.py:401-407) | Header hasil backfill: operation_id terisi dari allocation itu; payload_fingerprint TETAP NULL (backfill legacy selalu NULL §15.6 langkah 5 — berbeda dari #73 hanya pada operation_id, bukan fingerprint); detail tertaut movement hanya bila mutual-unique |
| 80 | FINDING 04: backfill allocation tidak cocok | KRM historis yang ref-nya tidak cocok dengan allocation terkonsumsi mana pun (ref manual pra-ENH01) | operation_id & payload_fingerprint tetap NULL (tidak dikarang); migrasi berhasil; startup menerima header legacy tersebut. Pasangan #79/#80/#73 konsisten: fingerprint backfill selalu NULL terlepas dari allocation |
| 81 | Histori tanpa movement terpetakan | Delivery historis tanpa movement kandidat satu pun | Detail historis ber-stock_movement_id NULL; migrasi berhasil; tidak ada movement baru; startup lulus |
| 82 | Shift aktif tanpa data penutupan | Duty yang masih terbuka (sys_close/phys_close NULL) pada basis migrasi | Baris open id 5 dibuat; TIDAK ada baris close buatan untuk duty tersebut |
| 83 | FINDING 03/05: @open historis header/detail | Backfill memuat baris @open dari beberapa duty | Header @open ber-operation_id & payload_fingerprint NULL (selalu, semua era §3.4); detail @open tertaut movement hanya bila mutual-unique, selain itu NULL; tidak ada allocation yang terkonsumsi karenanya |
| 84 | Audit buka/tutup multi-holder (acceptance EXT) | Shift baru dibuka dan ditutup dengan dua holder independent terdaftar | duty_inventory_count open+close per holder, system_quantity = projected holder saat audit, difference konsisten; tidak ada baris shared_pool/untracked; kasus discrepancy mengikuti §3.2 |
| 85 | Stock_mode ilegal pada produk aktif ditolak startup | Produk aktif dengan stock_mode di luar enum kanonis (R1) | Startup validator EXT MigrationError (fail-closed); tidak ada fallback validator legacy saat marker revision 1 ada |
| 86 | Produk aktif dengan setiap enum valid diterima | Tiga produk aktif masing-masing independent/shared_pool/untracked | Startup diterima; tidak ada penolakan validator |
| 87 | Produk nonaktif dengan stock_mode NULL diterima | Produk is_active=0 ber-stock_mode NULL | Startup diterima (scope validator hanya produk aktif, R1); produk tetap tidak tampil sebagai aktif |
| 88 | Klasifikasi stock_mode dan is_internal sesuai mapping | Basis terpopulasi dengan katalog seed 0–5 dan produk lain | Hasil migrasi: 0-4 shared_pool, 5 independent, lain untracked; is_internal ID 5 = 1 dan lainnya = 0; insert tanpa is_internal menghasilkan 0 (NOT NULL DEFAULT 0) |
| 89 | Create produk menegakkan stock_mode (HTTP 400 untuk aktif tanpa mode valid) | action=add: (a) aktif tanpa stock_mode; (b) aktif dengan enum ilegal; (c) draft/nonaktif tanpa stock_mode; (d) draft/nonaktif dengan enum valid; (e) aktif dengan enum valid | (a)(b) HTTP 400 dan tidak ada baris tercipta; (c) berhasil is_active=0 stock_mode NULL; (d) berhasil; (e) berhasil aktif. Backend otoritas validasi; alur existing create paket sebagai draft tidak berubah |
| 90 | Aktivasi produk NULL-mode ditolak backend | Owner mengaktifkan (action=update is_active 0->1) produk nonaktif ber-stock_mode NULL | Backend menolak (400) sampai stock_mode valid dipilih; produk tetap nonaktif |
| 91 | Form katalog Owner menyediakan pilihan stock_mode [acceptance frontend: Vitest + Playwright E2E] | Form create/edit produk di CatalogPage | Ketiga enum independent/shared_pool/untracked tampil dengan label jelas; nilai terpilih terkirim ke backend; produk nonaktif NULL tetap dapat dikelola dan aktivasi mensyaratkan pilihan valid |
| 92 | Update produk menegakkan stock_mode | action=update: (a) produk aktif diubah ke enum ilegal; (b) produk aktif diubah ke enum valid lain tanpa histori; (c) perubahan stock_mode pada produk yang telah memiliki sale_item/stock_movement | (a) HTTP 400; (b) berhasil; (c) ditolak mengikuti PRD §26 (perubahan sesudah histori dilarang via edit katalog biasa) |
| 93 | KRM catalog picker eligibility | Endpoint picker delivery-items dipanggil kasir dan owner pada basis dengan ID5 internal, produk independent jual, shared_pool, untracked, nonaktif, dan lintas cabang | Hanya produk aktif independent PLAJU termasuk ID 5 yang dikembalikan server-side; list katalog biasa (termasuk filter kasir price>0) tidak berubah — assertion existing hijau persis |
| 94 | Fingerprint normalization & collision semantics | Payload sama di-retry; items di-reorder; source omitted vs null vs string kosong; operation_id sama dengan items berbeda; duplikat catalog_id | Digest identik untuk payload ternormalisasi sama (backend ≡ TS pada golden vectors); duplikat ditolak sebelum fingerprint; operation sama + fingerprint beda → 409; tidak ada movement kedua |
| 95 | Historical status by header class | Status baru pada header era-baru, backfilled ter-link alokasi, backfilled tanpa alokasi, dan @open | Hanya kelas terkorelasi terbukti yang recorded; fingerprint historis tetap null dan tidak pernah dikarang; @open di luar alur fingerprint |
| 96 | Playwright picker→submit termasuk ID 5 | Dari form DeliveryPage multi-item: pilih produk termasuk ID 5 internal, submit, verifikasi movement; tolak independen oleh backend untuk catalog_id terlarang via API langsung | Satu header, movement per detail, alokasi consumed; penolakan backend tidak bergantung pemilih UI; assertion spec existing tidak dilemahkan |
| 97 | Status protocol client-side comparison | Uncertain outcome: status baru mengembalikan fingerprint+items tersimpan; pending payload dipersistenkan | Fingerprint cocok → recorded tanpa submit baru; mismatch → conflict tanpa resubmit payload berbeda; backend tidak menghitung fingerprint pada jalur status |
| 98 | Fingerprint reconstruction vectors | Golden vectors bersama backend/TypeScript: source omitted/null/kosong, items terurut ulang, note NFC composed vs decomposed, seluruh 8 input dipulihkan dari pending tersimpan (branch mirror PLAJU, receiver dari owner record, duty dari shift) | Digest byte-identik di kedua implementasi; tidak ada input yang diasumsikan dari server di luar payload tersimpan |
| 99 | Historical fingerprint NULL recovery | Header historis fingerprint NULL di-query status baru; pending format items dan pending legacy {qty} pra-upgrade | Recorded hanya via identitas terverifikasi + kesamaan items; respons fingerprint tetap null (tidak dikarang di kedua sisi); mismatch → conflict tanpa movement baru |
| 100 | Pending persistence & refresh recovery | Refresh halaman di tengah submit uncertain; pending tersimpan memuat operation_id+items+source+note persis | Recovery menghasilkan operation_id dan payload identik; submit ulang hanya pada not_recorded dengan payload asli; nol stock_movement ganda |
| 101 | Historical identity uniqueness & NULL operation | PK (duty_id,ref) pada delivery legacy/header baru; header operation_id NULL dengan sub-kasus: alokasi pending unconsumed, alokasi consumed operasi lain, alokasi consumed operasi pending tetapi header tak tertaut, tanpa baris alokasi, @open | Identitas unik terbukti oleh PK; sub-kasus terbukti-bukan-pencipta → conflict; korelasi tak terbukti → unverifiable dengan pending terkunci untuk resolusi manual; tidak ada resubmit otomatis dan tidak ada movement kedua |
| 102 | Four status outcomes & allocation gate | Status baru pada: header tidak ada; header operation cocok + alokasi konsisten penuh (ada, operation/reference/operator/shift cocok, consumed); header operation cocok tetapi alokasi inkonsisten; header operation beda; header NULL operation; respons frontend untuk recorded/not_recorded/unverifiable/conflict dan state tak dikenal | recorded/not_recorded/unverifiable = HTTP 200 dengan field persis API_CONTRACT §13.2 (unverifiable: fingerprint null, items []), conflict = HTTP 409; recorded mensyaratkan verifikasi alokasi penuh fail-closed; transisi frontend: recorded-match membersihkan pending, not_recorded boleh submit ulang payload asli, conflict/unverifiable/state-tak-dikenal mempertahankan pending terkunci untuk resolusi manual; nol stock_movement ganda pada semua jalur |

## 9. Risiko dan mitigasi

| Risiko | Dampak | Mitigasi |
|---|---|---|
| Guard terpasang sebelum backfill (trigger ikut RENAME) | Backfill histori ditolak guard shift | Urutan §5 langkah 4a-4g; dibuktikan simulasi audit sebelumnya |
| Perilaku FK saat RENAME delivery_new | FK delivery_item tertinggal menunjuk nama lama | FK dideklarasikan ke delivery_new; legacy_alter_table tetap OFF (default modern SQLite); verifikasi foreign_key_list pada test baris 34; tidak ada FK existing ke delivery |
| Validator exact-set lama menolak skema EXT | Database EXT tidak bisa dibuka | Validator kondisional per marker (§5 langkah 8-10); test #13 |
| FK+UNIQUE stock_movement_id tidak menjamin pasangan yang benar | Detail tertaut ke movement produk/ref/shift lain | Invariant §3.3 divalidasi pada KRM baru dan startup; backfill memakai algoritma mutual-uniqueness §3.3 B (tanpa eliminasi global); test baris 38-51 |
| Duty historis tidak terbukti untuk tuple identik (mis. dua @open sama receiver+qty) | Linkage movement salah duty bila ditebak FIFO | Keterbatasan dinyatakan eksplisit (§3.3 B): pasangan ambigu dibiarkan NULL tertaut tanpa MigrationError dan tanpa tebakan; duty movement EXT baru dijamin konstruksi transaksi, bukan inferensi |
| Status EXT pra-migrasi "tercuci" oleh stempel marker | Data ilegal menjadi sah sesudah migrasi | Preflight legacy sebagai operasi pertama sebelum dispatch jalur di ketiga jalur upgrade() (§3.2, §5 langkah 0); test baris 37, 52, 53 |
| Movement delivery yatim tidak terdeteksi validator satu arah | Movement dokumen tanpa detail lolos startup | Reverse linkage startup dibatasi pada KRM era baru ber-operation_id+ber-fingerprint (§3.3 C); @open baru tanpa linkage TIDAK dapat dideteksi validator (operation_id NULL ambigu) — invariant @open baru ditegakkan konstruksi _handle_open (§2.1); keterbatasan ini eksplisit; test baris 54-60 |
| Pending historis tidak terverifikasi diabaikan saat memilih kasus aktif | Kasus aktif salah dipilih, row invalid diam-diam superseded | Seluruh pending wajib terverifikasi sebelum pemilihan apa pun (§6); test baris 61-65 |
| Tanda movement penyesuaian terbalik terhadap CASE view stock | Approval menggerakkan book_stock ke arah lawan | Konvensi dikunci quantity = -pending_delta (§3.1) dipakai view lama dan query holder yang sama; test baris 71 |
| Target superseded_by_id yang kemudian tertutup membuat startup gagal | Histori sahih menolak dibuka | Pointer langsung seumur relasi; validator tanpa syarat aktif (§3, §6); test baris 66, 76 |
| Fingerprint historis ditebak dari metadata yang tidak ada | Idempotensi KRM lama berubah diam-diam | Fingerprint backfill selalu NULL (§3.4, §15.6 langkah 5); canonical JSON hanya untuk KRM baru; @open selalu NULL untuk keduanya; test baris 73-75, 79-80 |
| Lebih dari satu kasus pending historis id 5 | Unique partial index gagal dibuat | Dedupe migrasi §6 (tutup sebagai jejak, anchor terbaru); verifikasi data sintetis dulu |
| Klasifikasi independent yang belum diputuskan (OD-EXT-2) | Produk kemasan keliru tidak terlacak | Default untracked; daftar Owner eksplisit sebagai data, bukan tebakan kode |
| Konflik nomor versi dengan F4 | user_version 6 bertabrakan | EXT di dalam v5 bermarker; v6 tetap F4 (keputusan terdokumentasi) |
| Pembayaran POS belum diputuskan (OD-EXT-1) | Kolom payment tidak boleh diaktifkan diam-diam | Handler sale EXT tidak menerima field pembayaran sampai OD-EXT-1 diputuskan |
| Performa saldo dari ledger (view-first diputuskan) | Query inventory per holder dapat melambat seiring histori panjang | Terima untuk EXT (skala satu outlet); ukur saat implementasi. Materialisasi hanya proyek terpisah bila ada bukti terukur + strategi sinkronisasi tertulis |

## 10. Daftar file yang nantinya perlu diubah

Backend (implementasi EXT-02 dst., belum dikerjakan):
- backend/schema.py — _apply_f3_ext + marker + validator kondisional + tiga
  jalur upgrade(); kemungkinan konstanta trigger guard baru.
- backend/schema_assets/ — aset SQL baru untuk tabel EXT atau DDL inline
  mengikuti pola _apply_f3_enh01 (pilih satu, konsisten).
- backend/server.py — handler sale (menggantikan 501 untuk op sale),
  delivery multi-item, audit per item pada open/close, endpoint inventory,
  pengelolaan stock_mode/kategori pada catalog termasuk guard aktivasi
  produk (§5A B; test #89/#90), daftar discrepancy
  beranchor. Op correction/qr tetap 501.
- backend/dashboard.py — state dashboard per holder (safe_available) bila
  UI membutuhkannya; view stock existing tidak diubah maknanya.
- backend/database.py — diperkirakan tidak berubah (approved roots sudah
  mencakup .local/uat dan .local/test).

Frontend (tahap UI terpisah, setelah kontrak backend stabil):
- Halaman POS baru (keranjang campur tracked/untracked), DeliveryPage
  multi-item di atas alokasi ENH-01 yang ada, CatalogPage
  (stock_mode/kategori/is_internal; pilihan stock_mode pada form
  create/edit adalah requirement activation slice §5A C — test #91),
  InventoryPage per holder.

Pengujian baru:
- backend/test_f3_ext_migration.py, backend/test_f3_ext_sale.py,
  backend/test_f3_ext_delivery_multi.py (atau satu suite terpadu mengikuti
  pola test_delivery_reference.py), E2E POS/delivery multi-item.
- Seluruh suite existing wajib tetap hijau tanpa pelemahan assertion.

Dokumen: DATABASE_DESIGN §15 berubah status Proposed -> Implemented hanya
setelah implementasi; PRD/API_CONTRACT/OPENAPI diselaraskan pada tahap itu.

---
## 16. Rekonsiliasi implementasi F3-EXT (17 Des 2026, termasuk final blocker)

Implementasi minimum F-01 dan F-02, keputusan teknis F-03, dan perbaikan F-04 telah dilakukan pada `backend/server.py`/`backend/inventory.py` tanpa perubahan schema. Bukti dan pemetaan:

| Rencana | Status aktual | Bukti |
|---|---|---|
| §3 KRM header/detail, `delivery_legacy`, operation_id/fingerprint | Implemented | `delivery`, `delivery_item`, `delivery_legacy`; `_handle_delivery` list/detail/status; 7 test F-01/F-02 |
| §5A catalog `stock_mode`/`is_internal`/guard | Implemented existing F3 | `backend/test_catalog_inventory.py`, `test_f3_ext_migration.py` |
| §5 inventory read-only per stock_mode, safe_available | Implemented | `backend/inventory.py`, `_handle_inventory`, tests inventory |
| §5A endpoint inventory (EP-NEW-007) | Implemented | `POST /api/inventory` action=list, read-only |
| §5A delivery history list/detail (F-01) | Implemented | `POST /api/delivery` action=list/detail, scope owner/kasir, legacy fallback |
| §5A recovery/409 | Implemented | 409 rollback tanpa delete; status recorded; test regression 409/definitive rejection/recorded recovery |
| §5 shared_pool availability dengan komponen nonaktif (F-03) | Implemented | `backend/inventory.py::shared_pool_available`; 7 test active/multi-inactive/reactivation/not-found/zero/pending |
| §5A recovery 409 final blocker (F-04) | Implemented | `classifyDeliveryMutationOutcome`, PendingMutationPanel, 1 unit + 3 E2E; pending tetap, status asli, recorded complete, not_recorded resubmit tuple asli, mismatch/unverifiable + escalation |

Acceptance criteria F-01/F-02 (lulus pada test/UI di atas):
1. Owner melihat seluruh KRM cabang PLAJU; kasir hanya miliknya (list dan detail 404 untuk milik orang lain).
2. Legacy satu produk tampil dengan `legacy=true`, qty lama, dan tanpa detail baru.
3. Detail multi-item menampilkan semua `delivery_item` dan kuantitasnya.
4. Pagination list konsisten: `total`, `limit`, `offset`, dan halaman tidak melebihi total.
5. Inventory independent memakai saldo ledger; shared_pool memakai komposisi/availability; untracked tanpa saldo.
6. Discrepancy pending memakai `safe_available = max(0,min(book,projected))` dan `pending_delta`.
7. 409 mempertahankan header/operation/payload asli, tidak menambah movement, dan status tetap `recorded`; resubmit sama tetap duplicate.
8. Rejection definitif (produk bukan independent) menghasilkan 400 tanpa header/movement dan alokasi tidak terkonsumsi.
9. UI daftar/detail, pagination, dan tabel inventory read-only; kasir tidak melihat ref owner di halaman riwayat.
10. 409 delivery tidak menghapus pending; operation_id/tuple/fingerprint/payload asli dipertahankan; status asli dapat diperiksa; recorded cocok selesai; not_recorded mengulang tuple/operation_id asli sekali.
11. Mismatch/unverifiable tidak dianggap sukses/gagal definitif; pending tetap; tanpa force retry/hapus; eskalasi Owner menampilkan referensi dan aksi yang diperlukan.

UI: `frontend/src/features/history/DeliveryHistoryPage.tsx` (daftar/detail + pagination),
`frontend/src/features/owner/InventoryPage.tsx` (tabel saldo/availability, read-only),
menu/route `/inventory/history` untuk kasir dan owner. Typecheck, lint, build,
Vitest 135/135, Playwright 121/121, backend 166/166 (termasuk 6 test F-03/F-04 baru)
lulus; F1 integration runner aktual 59/59 PASS.

Seluruh nilai inventory dihitung server (`backend/inventory.py`) dan tidak ada
endpoint mutasi. Fungsi `independent_snapshot`, `shared_pool_available`, dan
`inventory_rows` reusable untuk F4 tanpa duplikat business logic.

Dokumen: DATABASE_DESIGN §15 berubah status Proposed -> Implemented;
PRD/API_CONTRACT/OPENAPI diselaraskan pada tahap itu.

---

Akhir rencana. STOP — menunggu review pengguna sebelum implementasi apa pun.
