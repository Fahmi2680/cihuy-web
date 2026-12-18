# F6 Execution Plan — History, Reports, QRIS Reconciliation and Backup

Tanggal: 18 Desember 2026
Branch target: `feature/f6` dari checkpoint F5 `b124e3c2fe67610553e385b44380ea168caafe7d`.
Status: implementasi F6-01–F6-05 telah dijalankan; final gate dan teknis closure
berjalan pada 18 Desember 2026. UAT final dan persetujuan bisnis/akademik tetap pending.
Prasyarat: F1–F5, termasuk F5 discrepancy/approval, koreksi/retur/refund, dan manajemen akun.
Data acuan: `docs/PRD.md` §11.21–11.25, `docs/IMPLEMENTATION_PLAN.md` §14.7, `docs/API_CONTRACT.md`, `docs/DATABASE_DESIGN.md`, dan endpoint F5 yang sudah ada.

## 1. Ruang lingkup dan keputusan yang belum dibuat

F6 hanya mempersiapkan:

1. Riwayat transaksi dan detail transaksi; riwayat shift.
2. Laporan keuangan harian/bulanan: bruto, koreksi, refund, penjualan bersih, jumlah transaksi, dan rincian pembayaran.
3. Rekonsiliasi QRIS manual: total POS vs merchant, selisih, dan bukti pembayaran yang terhubung ke transaksi.
4. Backup dan recovery SQLite.
5. Dokumentasi, uji, dan laporan penutupan F6.

Batas yang tidak boleh diambil sendiri:

- Tidak menambah keputusan bisnis baru (mis. batas retur, toleransi selisih QRIS, otomatisasi refund QRIS, atau target RPO/RTO) tanpa persetujuan.
- Tidak mengklaim UAT manual, UAT perangkat nyata, atau persetujuan bisnis/akademik.
- Tidak menghapus/mengubah data historis; perubahan schema hanya aditif dan melalui migration.
- QRIS tetap manual; tidak ada klaim pengembalian dana otomatis oleh merchant.
- PDF laporan dan foto produk adalah P1/F8, bukan prasyarat F6.
- Tidak memulai implementasi sebelum persetujuan lanjutan; plan ini tidak menulis kode F6.

## 2. Temuan implementasi aktual yang memengaruhi F6

- `/api/report` sudah ada dan read-only owner-only (`backend/server.py::_handle_report`), tetapi keluaran `sales_report()` hanya berisi `count`, `total`, `tunai`, `qr`, `items`, dan `recent_transactions` (10 transaksi). Itu belum memuat koreksi/refund F5 dan tidak cukup untuk laporan bersih.
- Riwayat di `/api/state` saat ini berasal dari `summary` (ringkasan shift tertutup, maksimum 30 baris), bukan riwayat transaksi level item. F6 memerlukan akses `sale`, `sale_item`, `duty`, dan `correction`/`correction_item`.
- Tabel `qr_reconciliation` ada di `backend/schema_assets/mvp.sql`, tetapi belum ada handler endpoint `/api/qr-reconciliation` dan belum ada UI. Kolom `sale_id`, bukti, status review, dan idempotency perlu desain sebelum diimplementasikan.
- F5 menyediakan `correction`, `correction_item`, `stock_movement`, dan keputusan `stock_discrepancy`; laporan F6 harus memakai movement/correction yang sudah disetujui, bukan katalog terkini atau perhitungan ulang kasar.
- Tidak ada implementasi backup/recovery handler/UI saat ini. Prosedur SQLite harus didefinisikan dan diuji pada database sementara, tanpa menyentuh database operasional.

## 3. Prioritas dan cakupan

### F6-1 — Riwayat transaksi dan detail (P0)

- Kasir hanya melihat transaksi miliknya; owner melihat semua transaksi/shift.
- Filter tanggal, periode, shift, pengguna, metode pembayaran, dan status transaksi; pagination stabil.
- Detail transaksi memuat header, item, referensi asli, metode pembayaran, total, dan histori koreksi/retur/refund yang terkait.
- Read-only; tidak ada tombol delete/edit transaksi asli.
- Konsisten dengan database; kasir tidak dapat melihat transaksi/shift milik kasir lain.

Bukti/implementasi terkait: `sale`, `sale_item`, `duty`, `summary`, `correction`, `correction_item`, `stock_movement`; endpoint `/api/state` dan `/api/report` yang sudah ada. Perlu endpoint riwayat baru atau perluasan endpoint yang disetujui, dengan schema/OPENAPI diperbarui.

### F6-2 — Laporan harian/bulanan (P0)

- Periode harian dan bulanan; filter shift dan cabang; semua angka WIB konsisten dengan aturan periode yang sudah ada.
- Komponen: omset bruto tunai/QRIS, total koreksi/refund, penjualan bersih, jumlah transaksi, rincian item, dan pergerakan stok yang relevan.
- Koreksi/refund hanya yang sudah final/approved; discrepancy pending tidak otomatis menjadi penyesuaian.
- Laporan harus deterministik dan konsisten dengan database; preview dan ekspor (jika nanti) memakai sumber data yang sama.
- Angka tidak boleh memakai harga katalog terkini untuk item historis; gunakan snapshot historis/transaksi.

Bukti: `backend/dashboard.py::sales_report` dan `backend/schema.py` F5. Perlu ekstensi/versi endpoint laporan setelah kontrak disetujui; jangan menduplikasi logika hitung di frontend.

### F6-3 — Rekonsiliasi QRIS manual dan bukti pembayaran (P0)

- Owner memasukkan total merchant QRIS per periode; sistem menghitung total QRIS POS dari transaksi final dan selisih.
- Simpan catatan periode, total POS, total merchant, selisih, dan audit.
- Bukti pembayaran QRIS terhubung ke `sale_id` yang benar; upload/peninjauan status belum terverifikasi.
- Selisih besar ditandai untuk peninjauan; kegagalan upload tidak boleh membuat transaksi penjualan dicatat dua kali.
- Tidak ada klaim pengembalian dana otomatis; penanganan selisih sesuai keputusan bisnis yang disetujui.
- Perlu desain tabel bukti/attachment (path/hash/owner/waktu/status) dan aturan retrievability/privacy; jangan mengarang endpoint tanpa kontrak.

Bukti: `backend/schema_assets/mvp.sql::qr_reconciliation`; belum ada handler/UI.

### F6-4 — Backup dan recovery (P0)

- Prosedur backup SQLite sebelum perubahan/migration dan secara berkala; verifikasi berkas, `PRAGMA integrity_check`, dan jumlah baris/kunci.
- Recovery ke titik backup terakhir; uji restore ke database sementara dan smoke test aplikasi; jangan restore langsung ke database operasional tanpa verifikasi dan koordinasi.
- Target kehilangan data/waktu pemulihan realistis; tidak menjanjikan nol kehilangan tanpa mekanisme pendukung.
- Backup/recovery tidak mengubah data operasional saat diuji; hasil uji dipisahkan dari DB produksi.
- Perlu kebutuhan retensi/encrypt/akses backup; keputusan operasional disetujui.

### F6-5 — Dokumentasi, uji, dan penutupan

- Sinkronkan PRD, DATABASE_DESIGN, API_CONTRACT, OPENAPI, IMPLEMENTATION_PLAN, dan laporan penutupan F6.
- Tambahkan test untuk filter/authorization, pagination, jumlah transaksi, koreksi/refund, QRIS, dan backup/restore.
- Jalankan full backend, F1 integration, Vitest, Playwright, typecheck/lint/build, dan Android build sesuai baseline yang berlaku.
- Jangan menyembunyikan flake dengan rerun; perbaiki asert waktu/isolation dan dokumentasikan hasil.

## 4. Urutan kerja yang disarankan

1. Approval F6 dan konfirmasi skala/retensi selisih QRIS serta target backup (keputusan bisnis, bukan teknisi).
2. Discovery read-only: peta `sale`/`sale_item`/`duty`/`summary`/`correction`/`qr_reconciliation`; verifikasi endpoint yang sudah ada dan gap.
3. Desain data/API yang disetujui: endpoint riwayat, laporan, rekonsiliasi, bukti QRIS, backup/recovery; migration aditif bila perlu.
4. Implementasi backend + Uji backend terisolasi; lalu UI owner/kasir.
5. Integrasi, regression, dokumentasi, dan laporan closure.
6. UAT final hanya setelah gate teknis dan persetujuan.

## 5. Kriteria penerimaan dan uji

- Riwayat: kasir tidak melihat transaksi/shift lain; owner melihat semua; filter/pagination konsisten; detail memuat item dan histori koreksi/refund.
- Laporan: bruto − koreksi − refund = bersih; jumlah transaksi benar; periode/shift/cabang tepat; angka sama dengan database.
- QRIS: total POS dan merchant terkunci per periode; selisih terhitung; bukti terikat sale_id; upload gagal tidak menyebabkan double sale; audit lengkap.
- Backup/recovery: backup diverifikasi; restore ke DB sementara berhasil; smoke test; integrasi/FK/integrity_check lulus.
- Regression: backend 209/209 (basis F5), F1 59/59, Vitest 150/150, Playwright 137/137 (basis F5); F6 menambah test API dan 1 E2E, sehingga full Playwright diharapkan 138; typecheck/lint/build dan Android build juga dijalankan.
- Tidak ada test kritikal yang di-skip/di-weaken; flake hanya diperbaiki dengan isolasi/aserti waktu, bukan rerun tersembunyi.
- Dokumen sinkron; status UAT/business/academic tetap pending dan tidak diklaim.

## 6. Risiko residual

- Ambiguitas semantik laporan (apakah koreksi/refund final masuk bersih; discrepancy pending diperlakukan apa).
- Kebutuhan bukti QRIS: privasi, retensi, file besar, dan akses owner-only.
- Restore/recovery lingkungan nyata dan kepatuhan retensi; uji DB sementara bukan jaminan lingkungan produksi.
- Prestasi pada data besar; perlu indeks/pagination dan batas respons.
- Risiko double-count/berlapis pada laporan dan rekonsiliasi; gunakan satu sumber dan transaksi korektif.
- Migration aditif harus diverifikasi pada F4/F5, FK, `integrity_check`, dan histori.

## 7. Gate dan langkah berikutnya

F6 tidak dimulai sebelum persetujuan lanjutan. Setelah approval, kerjakan discovery/read-only dan kirim rencana implementasi untuk persetujuan; jangan langsung menulis fitur. Gate F6 hanya setelah semua cakupan berjalan, regression penuh lulus, dokumentasi sinkron, dan tidak ada blocker Critical/High. Commit/push F6 bersyarat dan terpisah dari F5; jangan force-push/amend/rebase/merge.


## 8. Status implementasi F6 (per 18 Des 2026)

F6-01 sampai F6-05 telah diimplementasikan pada `feature/f6` dan diuji dengan
fixture terisolasi. Riwayat/detail/shift memakai snapshot historis dan scope
server-side; laporan memakai `format=f6` dengan bentuk legacy untuk dashboard;
rekonsiliasi QRIS manual dan audit event; bukti QRIS upload/download dengan
validasi file dan kewenangan; backup/restore terisolasi. Schema mencapai
`user_version=7` dengan `f6_schema_marker(revision=1)`. Detail implementasi,
hasil pengujian aktual, defect register, risiko residual, dan kandidat commit
ada di `docs/F6_COMPLETION_REPORT.md`. Status UAT final, persetujuan bisnis,
dan persetujuan akademik tetap pending; tidak ada klaim penggantiannya.
