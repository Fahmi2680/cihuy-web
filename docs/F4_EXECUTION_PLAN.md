# F4_EXECUTION_PLAN.md — Rencana Eksekusi F4 (POS)

Status: RANCANGAN, BELUM DISETUJUI. Tidak ada implementasi F4 dalam rencana ini. F4 baru dimulai setelah F3 terverifikasi push dan user menyetujui dokumen ini.

## 1. Batas dan tujuan

F4 adalah POS sederhana satu cabang untuk web: keranjang, validasi stok, pencatatan penjualan atomik, idempotency, recovery pending, pembayaran tunai/QRIS/kombinasi, receipt, dan akses Owner/Kasir.

F4 TIDAK mencakup: F5 approval/reject discrepancy dan adjustment stok, integrasi gateway QRIS dinamis/webhook, pembayaran kartu/tunai digital, cetak fisik, atau perubahan produk/delivery. Pembayaran QRIS tetap praktis manual konfirmasi sampai keputusan OD-EXT-1.

Batas waktu Capstone: 21 Desember 2026 pukul 12.00 WIB. Jika waktu mepet, prioritaskan POS/keranjang/stok/idempotency/pending/receipt/tunai; QRIS dan fitur tambahan tidak boleh dikorbankan demi uji yang tidak punya bukti.

## 2. Baseline aktual

- Backend web: Python stdlib HTTP + SQLite (`backend/server.py`, `backend/schema.py`). `/api/sale` saat ini mengembalikan 501 (`_UNAUTHORIZED_OPERATIONS`); kontrak target ada pada `docs/API_CONTRACT.md` §13.11.
- Schema v5 sudah memiliki `sale`, `sale_item`, `stock_movement`, kolom payment_method/cash_amount/qr_amount/confirmed/status, view `receipt`, trigger stock non-negatif dan sale item aktif. Versi 6 sudah dicadangkan untuk `rejected_uuid`/v4.2 dan belum diterapkan.
- F3 menyediakan `backend/inventory.py` (`independent_snapshot`, `shared_pool_available`, `inventory_rows`, `safe_available`/pending delta) dan recovery 409 delivery yang dapat dipakai/pelajari ulang; helper harus reusable untuk F4.
- Android (`PusatNew`, `PendingSales`, `PendingFingerprint`) adalah referensi mekanisme POS/payment/receipt/recovery di sisi klien. Android bukan server; web F4 tetap mengunci bisnis dan stok di backend.
- Baseline regression: backend 166/166, F1 59/59, Vitest 135/135, Playwright 121/121. F4 menambah test, bukan mengganti baseline.

## 3. Keputusan yang wajib disetujui sebelum implementasi

1. OD-EXT-1 pembayaran: tunai, QRIS, kombinasi. Usulan awal:
   - Tunai: `received >= total`, kembalian `received - total`; QRIS 0.
   - QRIS: `qr = total`, `cash = 0`, `received = total`, konfirmasi manual/Bukti QRIS diperiksa; tanpa gateway otomatis.
   - Kombinasi: `cash > 0`, `qr > 0`, `qr < total`, `received = cash + qr >= total`, kembalian `received - total`.
   - Server menghitung harga/total/stok; klien hanya input shift, key, items, dan nominal pembayaran. Field harga/total/stok dari klien diabaikan/ditolak.
2. Kontrak API: perbarui §13.11 setelah OD-EXT-1; field payment baseline hanya referensi sampai keputusan. Endpoint F4 harus mendefinisikan request sukses, error, replay, dan idempotency dengan jelas.
3. Skema: apakah F4 perlu v4.2 `rejected_uuid`/v6 untuk pending definitif. Jika tidak perlu, tetap user_version=5 dan hindari migrasi tak perlu. Jika perlu, buat migration eksplisit, uji v5 legacy, dan jangan mengubah data historis.
4. QRIS: apakah cukup QRIS manual konfirmasi untuk capstone, atau wajib gateway/webhook. Untuk capstone usulan: QRIS statis/manual; integrasi gateway luar cakupan.
5. Hak akses: kasir hanya shift aktif miliknya; owner seluruh shift/sistem. Tetapkan aksi yang dilarang kasir (buka/tutup? approval?).
6. Pending storage: IndexedDB/durable client store untuk recovery setelah reload; sessionStorage tidak cukup untuk reload/restart. Gunakan pending journal yang menyimpan request/payment/fingerprint asli.

## 4. Tahapan eksekusi

### F4-P0 — Kontrak dan desain gate
- Perbarui API_CONTRACT/OPENAPI untuk `/api/sale` per OD-EXT-1: request, response sukses, error 400/401/403/404/409/422/501, replay, idempotency, pending, dan status recovery.
- Tetapkan state yang dapat ditampilkan: `recorded`, `not_recorded`, `conflict`, `unverifiable`; kejadian `recorded` cocok diselesaikan; `not_recorded` hanya retry dengan key/tuple/payment asli; `conflict`/`unverifiable` tidak dianggap sukses dan eskalasi Owner.
- Buat fixture DB v5 dan skenario konkurensi; jangan memakai database operasional.

### F4-P1 — API penjualan dan validasi stok
- Implementasi `POST /api/sale` operator `sale` dengan `BEGIN IMMEDIATE`.
- Input minimal: `shift`, `key`, `items[{catalog_id,qty}]`, dan nominal/ metode pembayaran setelah OD-EXT-1.
- Validasi shift aktif dan kasir terkait; produk aktif, bukan internal, bukan untracked untuk stok; qty integer 1..1000; harga dari katalog saat checkout; snapshot harga/nama/subtotal per baris.
- Pakai `inventory.py` untuk independent/shared_pool/untracked dan `safe_available`; penjualan melebihi safe_available ditolak 422/409 tanpa partial.
- Simpan `sale` + `sale_item` + `stock_movement` dalam satu transaksi; untracked tidak menghasilkan movement; shared_pool mengurangi komponen sesuai komposisi; `received/cash/qr/change_due` konsisten dengan view `receipt`.
- Idempotency: key + fingerprint payload identik replay hasil lama tanpa mutation; key/fingerprint berbeda 409; tidak membuat key baru otomatis.
- Classification: 409/422 definitif; 401/403/429/5xx/lokal/jaringan uncertain; tidak menghapus pending otomatis.

### F4-P2 — Klien POS/keranjang
- Halaman/route POS untuk kasir; shift aktif dan scope kasir; katalog produk yang dapat dijual dengan mode stok dan available/safe.
- Keranjang in-place (tanpa reset scroll), qty 1..1000, subtotal/total dihitung server saat checkout; klien tidak menulis harga/stok.
- Konfirmasi shift, rangkuman barang, pembayaran, kembalian, tombol kembali; state loading/empty/error/pending/success.
- Pending panel: tampilkan request asli, status, recorded/not_recorded/conflict/unverifiable, pilihan/atestasi, tombol retry untuk not_recorded terverifikasi, eskalasi Owner untuk conflict/unverifiable; tanpa force delete/force retry.
- Receipt: tampilkan transaksi yang terekam setelah verifikasi lengkap (key, items, harga, subtotal, total, method, received, change_due), tanpa menampilkan pending sebagai sukses.

### F4-P3 — Recovery dan ledger
- Pending journal menyimpan request/payment asli dan status; persisten lintas reload; tanpa credential/token/sensitive data.
- Retry eksak dengan key asli; status checking via endpoint/status; recorded cocok selesai; not_recorded resubmit satu kali dengan tuple asli; mismatch/unverifiable menahan pending dan menampilkan eskalasi.
- No double receipt/double stock: idempotency + transaction + status check + fingerprint; test concurrent/duplicate retry/offline/reload.
- Jangan mengubah delivery recovery global; reuse/refactor classifier secara terkendali dan audit endpoint lain.

### F4-P4 — Receipt, histori, dan dashboard
- Receipt dari server response/view; histori penjualan via `/api/state`/report yang sudah ada (atau endpoint baru yang jelas); filter shift/operator; pembayaran tunai/QRIS/kombinasi.
- Dashboard/report harus konsisten dengan `sale`/`sale_item`/`stock_movement`; koreksi jika ada asimetri.
- Integrasi QRIS manual: indikator "Bukti QRIS diperiksa" tanpa gateway; simpan referensi/bukti hanya bila kontrak mengizinkan (tanpa PII sensitif).

### F4-P5 — Keamanan, RBAC, dan uji
- CSRF/Origin/session/RBAC tetap; kasir tidak boleh aksi owner/approval; auth tetap deny-by-default.
- Test backend: sale atomic success, rollback satu baris gagal, mixed shared/untracked, safe_available/pending, idempotency replay/mismatch, concurrent duplicate, auth/CSRF, payment validation, receipt consistency.
- Test frontend: cart/validation/payment/receipt/pending/recovery/error; E2E offline/retry/reload, recorded/not_recorded/conflict/unverifiable, no duplicate receipt.
- Regression: backend existing + F1, Vitest, Playwright, typecheck/lint/build/py_compile, migration test bila v6.
- Manual UAT pada fixture; bukan database operasional; catat hasil dan retest. UAT final bukan otomatis dari test.

## 5. Acceptance minimum

1. Keranjang dapat dibuat dan diubah tanpa scroll reset; qty positif/batas; total dari server.
2. Penjualan atomik: semua baris berhasil atau semua gagal; tidak ada sale/stock movement parsial.
3. Validasi stok memakai safe_available/shared_pool/untracked sesuai F3; pending discrepancy membatasi jualan.
4. Idempotency: retry key identik tidak menggandakan sale/movement; key+fingerprint berbeda 409.
5. Pending reload/offline: request asli dipertahankan; recorded diselesaikan; not_recorded resubmit satu kali; conflict/unverifiable tidak sukses dan menuju eskalasi.
6. Receipt hanya muncul setelah outcome diverifikasi; tidak ada double receipt.
7. Pembayaran tunai/QRIS/kombinasi sesuai OD-EXT-1; kembalian konsisten; QRIS konfirmasi manual jika itu keputusan.
8. Akses kasir/owner sesuai RBAC; CSRF/Origin/session tetap; tanpa credential/data sensitif di pending.
9. Regression existing tetap lulus; F4 tidak mematahkan F3.

## 6. Risiko dan batas

- OD-EXT-1 belum diputuskan: implementasi pembayaran berisiko salah; gate ini wajib.
- QRIS gateway/webhook dan bukti konfirmasi belum ada; QRIS manual/statis perlu persetujuan bisnis/akademik.
- Recovery lintas device/server tidak dapat dijamin dengan client-only journal; central status reconciliation tetap wajib.
- Schema v6/rejected_uuid belum diterapkan; jika F4 butuh itu, migration harus terpisah dan teruji.
- Waktu Capstone sangat mepet; potong fitur (PDF/foto/integrasi gateway), bukan test/keamanan/ledger.

## 7. Gate persetujuan

Jangan mulai F4 sampai user menyetujui dokumen ini, khususnya OD-EXT-1, skema v6/rejected_uuid, QRIS manual vs gateway, dan ruang lingkup pending storage. Setelah persetujuan, kerjakan P0-P5 dengan test tiap tahap dan laporkan output aktual; jangan mengklaim UAT final.