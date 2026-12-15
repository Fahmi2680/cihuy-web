# Laporan F3-ENH-01 — Nomor Kiriman Otomatis dan Koreksi Startup Final

Baseline: `147ddf1a8c2137709f54c08d5f7203ae23a2ebef` (feature/f3). Seluruh perilaku F3-FINAL sebelumnya (UAT-05..07, DEV-01) dipertahankan; tidak ada restart F3 dan F4 tidak dimulai.

## 1. Desain alokasi nomor kiriman

Format: `KRM-DDMMYYYY-NN`, contoh `KRM-15122026-01`. Tanggal bisnis memakai jam server Asia/Jakarta (`_jakarta_today()` di `backend/server.py`; fallback UTC+7 tanpa DST bila tzdata tidak ada). Urutan per branch (tetap PLAJU) per tanggal bisnis: mulai 01, pergantian shift/restart tidak me-reset, 99 berlanjut ke 100, 101, dan seterusnya (`%02d`).

Endpoint baru `POST /api/delivery-reference` (sesi + CSRF terikat sesi + Origin) menerima `{operation_id, shift?}` dan mengembalikan `{ok, ref, business_date, seq, operation_id, reused?, refreshed?, consumed?}`. Alokasi:

- Terikat operator terautentikasi dan shift aktif asli miliknya (dari DB, bukan klaim klien); `shift` opsional bila diisi harus cocok.
- Atomik dalam `BEGIN IMMEDIATE` + lock mutasi shift: counter `delivery_reference_counter` dinaikkan dengan UPSERT `RETURNING` — bukan `SELECT MAX(seq)+1` tanpa proteksi. Constraint `reference UNIQUE`, `(branch_id, business_date, seq) UNIQUE`, dan `operation_id PRIMARY KEY` menjadi pengaman terakhir; kandidat yang sudah dipakai record delivery historis dilewati.
- Approval ulang `operation_id` yang sama mengembalikan referensi yang sama (`reused`). Alokasi tidak mengubah stok, tidak membuat delivery, dan tidak mengonsumsi nomor pada render/reload (frontend menyimpan operation_id stabil per owner+shift di sessionStorage sebelum meminta alokasi, dan satu flight in-progress digabungkan).
- Gap akibat alokasi ditinggalkan/diperbarui dapat diterima; nomor yang sudah diberikan ke operasi lain tidak pernah dipakai ulang untuk operasi berbeda.
- `POST /api/delivery` action=receive kini wajib `operation_id` dan `ref` yang terdaftar untuk operasi+operator+shift tersebut; validasi dan penandaan `consumed_at` terjadi dalam transaksi yang sama dengan insert delivery + stock_movement. Replay tuple persis tetap idempoten tanpa stok ganda. Jalur referensi manual bebas ditutup; `action=status` tetap read-only untuk tuple asli termasuk referensi historis tercatat.
- Referensi historis manual dan internal `@open` (stok masuk saat buka shift) tidak diubah dan tidak masuk penomoran KRM.

## 2. Pergantian tanggal (midnight)

- Draf belum diserahkan: panggilan alokasi berikutnya (reload/fokus tab) memperbarui alokasi yang belum dikonsumsi ke tanggal bisnis baru (`refreshed: true`, nomor lama menjadi gap yang ditinggalkan) dan UI menjelaskan pembaruan itu. Referensi lama tidak dapat dipakai lagi.
- Mutasi sudah diserahkan/pending uncertain: frontend tidak meminta alokasi baru untuk tuple pending; referensi, shift, qty, dan operation_id asli dipertahankan lintas tengah malam persis seperti sebelumnya. Alokasi terkonsumsi yang diminta ulang mengembalikan referensi asli (`consumed: true`) dan tidak pernah diganti.

## 3. Frontend dan recovery

`DeliveryPage` memperoleh referensi setelah shift aktif milik operator terkonfirmasi, menampilkannya read-only dengan helper text "Nomor kiriman dibuat otomatis oleh sistem.", loading saat memperoleh, dan error + blokir submit bila alokasi/storage gagal. Quantity tetap editable dengan perilaku IntegerInput F3-UAT-06. Referensi berikutnya hanya diperoleh setelah kiriman sebelumnya selesai pasti (sukses, recorded, atau kirim ulang eksplisit berhasil); kegagalan definitif mempertahankan operasi yang sama. Penyimpanan pending tetap fail-closed, tanpa retry otomatis mutasi uncertain, dan pengiriman ulang tidak pernah masuk shift baru.

Keterbatasan yang dinyatakan eksplisit: pemulihan F3 tetap scope sessionStorage per tab/browser. Persistensi nomor di server tidak membuat recovery durable lintas browser, dan tidak ada jurnal pending F4 yang diimplementasikan.

## 4. Migrasi database

Revisi aditif di dalam `user_version=5` dengan marker baru `delivery_reference_marker` revision 1 (melengkapi marker F3-R02). `user_version=6` tetap dicadangkan untuk F4. Diterapkan Belanda: fresh init, upgrade v4 bermarker, dan upgrade v5 pra-ENH01 semuanya menerapkan tabel yang sama secara idempoten/transaksional; kegagalan validasi pada startup ditolak fail-closed (marker hilang/asing, kolom tidak cocok, referensi/seq ganda, counter tertinggal, atau alokasi terkonsumsi tanpa record delivery).

## 5. Koreksi startup DEV-01 (residual review)

- Database manual lama `.local/test/f3-uat-*.sqlite` dapat dilanjutkan eksplisit dengan `-Database` (divalidasi batas direktori kanonik dengan pemisah direktori, bukan prefix longgar), atau diimpor dengan `-ImportDatabase` melalui SQLite online backup read-only ke file baru di `.local/uat/` dengan `integrity_check`; asli tidak diubah/dipindah/direset. Pemilihan otomatis hanya melihat `.local/uat`; database regresi otomatis di `.local/test` tidak pernah dipilih diam-diam.
- Urutan diperbaiki: cek konfigurasi/dependensi/port → backend → kesiapan backend → frontend → kesiapan frontend + proxy API → URL aplikasi. Allowed origins dan target proxy diturunkan dari port terpilih (termasuk kustom). Bug polling localhost IPv6 ditemukan dan diperbaiki saat pengujian (poll memakai 127.0.0.1).
- `-Stop` kini memverifikasi identitas proses (PID + nama + waktu mulai UTC) sebelum `taskkill /T` pada pohon prosesnya; entri lama tanpa identitas atau PID yang tidak cocok dilewati tanpa dihentikan, lalu port terverifikasi bebas. File PID ditulis segera setelah backend/frontend diluncurkan. Ctrl+C pada orkestrator hanya menghentikan pemantauan dan mempertahankan file PID; penghentian sebenarnya memakai `-Stop` atau menutup kedua terminal. Tanpa BOM pada config/PID (ditulis UTF8Encoding(false) untuk PowerShell 5.1).

Bukti perilaku startup yang dijalankan: parse ketiga skrip OK; konflik port mencetak pemilik; CheckMode lulus/gagal sesuai jalur disetujui (termasuk penolakan nama regresi dan prefix `.local/uat-evil`); impor manual berhasil dengan hash asli tidak berubah; peluncuran terisolasi 8893/5279 berurutan backend→frontend→proxy lulus; login dengan origin turunan 5279 lulus; `-Stop` membebaskan kedua port; PID basi (waktu mulai dipalsukan) dilewati dan proses dummy tetap hidup. Server pengguna yang berjalan tidak disentuh (pengujian memakai port terisolasi dan proses milik skrip ini saja).

## 6. Hasil regresi aktual

- Backend unittest penuh: **108/108 OK** (termasuk 8 tes baru `test_delivery_reference.py`: alokasi pertama 01, inkremen, lintas shift, tengah malam draf vs terkonsumsi, 99→100, konkuren 12 unik, penolakan manual/asing, wajib shift aktif, `@open` utuh).
- F1 integration: **59/59 ALL TESTS PASSED**.
- Migration tests: masuk dalam backend penuh di atas (OK).
- Vitest: **118/118** (termasuk 5 tes unit helper `deliveryReference.test.ts`).
- TypeScript: PASS. ESLint: PASS (0 problem). Production build: PASS.
- Playwright terarah delivery/recovery/manual/evidence: 38 passed sebelum run penuh.
- Playwright penuh retries=0: **113/113** (run penuh 5,3 menit, DB sintetis terisolasi; spec ENH01 dijalankan ulang setelah penambahan capture screenshot ke `docs/evidence/f3-enh01/`, 2/2 passed).

Semua tes otomatis memakai DB sintetis terisolasi dan proses server milik tes pada port uji, bukan DB pengembangan/manual UAT, database Android, atau server pengguna yang berjalan. Screenshot historis dipertahankan (modifikasi dari run regresi dikembalikan); bukti baru berada di `docs/evidence/f3-enh01/`.

## 7. Instruksi retest manual singkat

1. `.\start-uat.ps1 -InitDatabase` pertama kali, atau lanjutkan database manual lama dengan `-Database .local/test/f3-uat-<nama>.sqlite`, atau impor dengan `-ImportDatabase`. Buka URL yang ditampilkan skrip; login.
2. Terima Kiriman: pastikan nomor KRM tampil read-only dengan helper text otomatis; kirim qty, pastikan sukses; kiriman berikutnya bernomor urut berikutnya pada hari yang sama dan tetap berurutan setelah ganti shift.
3. Pastikan referensi manual tidak dapat dimasukkan di UI dan stok hanya bertambah sekali per kiriman.
4. `.\\start-uat.ps1 -Stop` untuk mematikan kedua server yang dilacak.

Status keseluruhan: F3 tetap pending final user acceptance. NT-01 tetap manual NOT TESTED. F4 dan F3-EXT tidak dimulai.
