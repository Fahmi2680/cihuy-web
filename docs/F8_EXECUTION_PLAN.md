# Rencana Eksekusi F8 — Foto Produk dan Ekspor PDF

Tanggal: 18 Desember 2026
Target F8 teknis selesai: **19 Desember 2026 pukul 12.00 WIB**
Deadline Capstone: **21 Desember 2026 pukul 12.00 WIB**
Urutan: **F6 → F8 → F7 → UAT final → deployment**
Status: **RENCANA. Hanya dokumen ini dan sinkronisasi keputusan yang diselesaikan. Implementasi F8 menunggu persetujuan eksplisit. F7 tidak dimulai sebelum F8 teknically closed.**

Hentikan setelah rencana F8 ini selesai dan tunggu persetujuan implementasi.

Catatan historis keputusan: F8 sebelumnya dijadwalkan di luar target Capstone. Pada 18 Desember 2026 keputusan diubah: F8 resmi dimasukkan ke target, dengan urutan F6 → F8 → F7 → UAT final → deployment. PRD v1.5, IMPLEMENTATION_PLAN.md, dan F7_EXECUTION_PLAN.md diperbarui; catatan keputusan lama tetap dipertahankan sebagai historis.

## 1. Requirement traceability

| Kebutuhan | Rujukan | Prioritas | Target |
|---|---|---|---|
| Owner upload/ganti/hapus foto produk; Owner dan Kasir melihat di katalog/POS; Kasir tidak mengubah; placeholder; validasi MIME/magic/size/path; referensi DB dan file konsisten; foto tersedia setelah restart; backup/restore mencakup foto; otorisasi foto katalog terpisah dari bukti QRIS | FR-PHOTO-001, S09 | Could Have (P1), target F8 | 19 Des 2026 12.00 WIB |
| Owner unduh laporan harian/bulanan PDF; filter aktif F6; pakai data/calculation F6 tanpa formula ulang; identitas Dimsum Cihuy, PLAJU, periode, tanggal cetak, bruto, tunai, QRIS, refund, net, jumlah transaksi, rincian produk; A4, multipage, tidak terpotong; rupiah/WIB; laporan kosong; Kasir tidak punya akses ekspor; tanpa layanan PDF eksternal berbayar | FR-REPORT-002, S10 | Could Have (P1), target F8 | 19 Des 2026 12.00 WIB |
| Regression F0–F6 tetap lulus; Linux/persistent volume; kredensial/DB/artefak tidak di-commit; PNG evidence 49→48 ditinjau read-only | NFR/regression, REPOSITORY | Gate | 21 Des 2026 12.00 WIB |

Catatan: F8 tetap P1/Could Have secara prioritas, tetapi sekarang masuk target Capstone dan menunggu approval implementation. F8 tidak boleh menaikkan versi database tanpa alasan teknis; `catalog.photo_ref` sudah ada di schema v7.

## 2. Audit implementasi yang sudah tersedia

| Area | Kondisi saat ini | Implikasi F8 |
|---|---|---|
| Schema v7 | `catalog.photo_ref TEXT` ada (ditambah v4 dan divalidasi `_validate_v6`); nullable; tidak ada foto produk pada v7 beyond kolom ini. `sale.qr_photo_ref` dan `qr_payment_evidence` untuk bukti QRIS sudah ada. | F8-01 tidak perlu migrasi aditif atau naikkan versi DB. Gunakan `catalog.photo_ref` dan path file aman. Pertahankan semua data F0–F6. |
| Backend katalog | `/api/catalog` list mengembalikan `photo_ref` untuk Owner/Kasir. `add/update` tidak menerima `photo_ref`; foto belum tersimpan/direferensikan. | Perlu endpoint foto produk terpisah atau perpanjangan `+photo_ref` pada update; endpoint terpisah lebih aman dan menjaga kompatibilitas. |
| Backend foto | `/api/catalog-photo-upload`, `/api/catalog-photo-delete`, `/api/catalog-photo-download` terdaftar di `_UNAUTHORIZED_OPERATIONS` dan mengembalikan 501; belum ada implementasi. Tidak ada path `product_photos/` di `f6.py`; F6 hanya memakai `photos/` QRIS. | Implementasikan endpoint baru; jangan menebak endpoint lama. F6 `photos/` tetap untuk QRIS. |
| Backend PDF | Tidak ada endpoint PDF, generator PDF, atau test PDF. `/api/report` hanya JSON (`legacy`/`f6`) dan menolak parameter tidak dikenal. | Tambahkan endpoint PDF terpisah agar bentuk JSON F6 tidak berubah; panggil `f6.financial_report` yang sudah terverifikasi. |
| Frontend | Katalog/POS memakai `ProductCard`/data katalog tanpa render foto produk; tidak ada UI upload/ganti/hapus foto; tidak ada tombol ekspor PDF. Bukti QRIS di detail transaksi sudah punya upload/link. | Perlu komponen gambar/placeholder, manager foto, dan aksi PDF. Kasir melihat foto tetapi tidak melihat aksi ubah/hapus/ekspor. |
| Backup/restore | F6 backup menyalin `.local/photos` dan memverifikasi `qr_payment_evidence`; manifest memuat `photos_copied`/`photos_verified`. Belum ada `product_photos/`. | Perlu menyalin/verifikasi `product_photos/`, menambah field manifest, dan memastikan restore target terisolasi tetap aman. |
| Uji | F6 API/migration/test hanya QRIS evidence/backup; tidak ada test foto produk/PDF. | Tambah test API, migration tidak perlu schema change, backup/restore, restart, E2E desktop/mobile. |
| Dokumen/API | API_CONTRACT/OPENAPI menyebut endpoint catalog photo, tetapi server masih 501; PDF belum terdokumentasi. | Dokumentasi harus diperbarui bersama implementasi; jangan mengklaim endpoint hidup sebelum test lulus. |

### 2.1 Audit evidence PNG read-only

- Expected baseline: 49 PNG evidence modified.
- Observed read-only: 48 PNG modified di working tree.
- Staged PNG: 0. Deleted PNG: 0. Restored/replaced PNG: tidak ada tindakan pada proses perencanaan ini.
- `docs/evidence` memiliki 172 PNG tersimpan; repo total 294 file PNG.
- Perbedaan 49→48 tidak dijelaskan oleh perubahan perencanaan ini dan tidak diubah. File PNG tidak di-stage, di-restore, dihapus, atau dimodifikasi.

## 3. Arsitektur dan rencana database

- **F8-01 foto produk:** pakai `catalog.photo_ref TEXT` yang ada; tidak ada migrasi schema/versi. Penyimpanan file di `.local/product_photos/<uuid>.<ext>`; referensi path regex aman; placeholder NULL/empty.
- **Pemisahan otorisasi:** foto produk memakai endpoint/direktori/allowlist sendiri; bukti QRIS tetap `photos/` dan `qr_payment_evidence`. Kasir boleh download foto produk; hanya Owner upload/ganti/hapus.
- **Transaksi file-DB:** untuk ganti, tulis file baru, update `catalog.photo_ref` dalam transaksi SQLite, commit, hapus file lama setelah commit; jika hapus lama gagal, catat orphan untuk cleanup dan jangan korbankan transaksi. Untuk hapus, set `catalog.photo_ref=NULL`, commit, hapus file; jika file gagal, tetap NULL dan cleanup latar. Jangan pernah menimpa `qr_photo_ref`/QRIS.
- **Backup:** F8 memperluas backup F6 menyalin `product_photos/` dan `photos/`; manifest memuat `product_photos_copied`, `product_photos_verified`, `photos_copied`, `photos_verified`, counts, SHA, schema version. Verify memastikan setiap `catalog.photo_ref` dan `qr_payment_evidence.photo_ref` punya file cocok. Restore tetap ke target terisolasi/belum ada, bukan operasional.
- **Restart:** foto produk dan QRIS tersimpan di persistent volume/direktori; PDF dihasilkan on-demand dan temp tidak diklaim permanen. Uji restart service/DB dan restore.
- **PDF:** generator server-side lokal/izin-ated; tidak memanggil layanan PDF berbayar. Gunakan hasil `f6.financial_report(db, ctx, filters)` yang sama dengan JSON. Jika library dipilih, dependency wajib divalidasi untuk Linux dan diuji; bila tidak tersedia, gunakan implementasi PDF lokal sederhana yang memenuhi kriteria A4/multipage. Tidak ada formula laporan baru.

## 4. Rencana API

### 4.1 Foto produk

- `POST /api/catalog-photo-upload` (multipart: `catalog_id`, `photo`); Owner-only. Maks 5 MB; JPEG/PNG/WebP (sesuai PRD; validasi magic bytes, bukan hanya ekstensi); dimensi maks 2048x2048 bila dapat diukur; path aman; nama original dibersihkan. Response: `ok`, `catalog_id`, `photo_ref`, `original_name`, `content_type`, `size_bytes`, `sha256`, `download_url`, `replaced_photo_ref` (bila mengganti).
- `POST /api/catalog-photo-delete` JSON (`catalog_id` atau `photo_ref`); Owner-only. Hapus referensi dan file; idempotent/404 bila tidak ada foto. Response `ok`, `catalog_id`, `photo_ref` null.
- `GET /api/catalog-photo/{photo_ref}`; Owner dan Kasir; auth/session; regex path; hanya file di direktori foto produk; 404 bila tidak ada; header `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`.
- Kasir upload/delete: 403. Catalog internal id 5: ditolak untuk upload/ganti/hapus foto produk. Path traversal/symlink/out-of-directory: 404/400, tidak ada file eksternal.
- `/api/catalog` list tetap mengembalikan `photo_ref`; UI menampilkan placeholder bila null/404. Tidak ada perubahan bentuk JSON yang rusak.

### 4.2 PDF laporan

- `POST /api/report/export-pdf` JSON (`date`, `period`, `shift_id`, `branch_id`); Owner-only; filter sama dengan `/api/report` F6. Mengembalikan `application/pdf`, `Content-Disposition: attachment`, `Cache-Control: no-store`.
- Kasir: 403. Parameter invalid/branch bukan PLAJU: 400/403. Laporan kosong: 200 PDF berisi halaman "Data kosong" plus metadata, bukan error 500.
- PDF memakai `f6.financial_report` dan data yang sama dengan JSON; identitas Dimsum Cihuy, cabang PLAJU, periode, tanggal cetak WIB, bruto, tunai, QRIS, refund, net, jumlah transaksi, item/rincian, dan atribusi/refund bila relevan. Format rupiah, WIB, A4, margin, header/footer, nomor halaman, multipage, tidak terpotong. PDF dibuat on-demand; tidak menulis ke DB.
- Endpoint JSON `/api/report` tidak berubah bentuk; `format` existing tetap `legacy`/`f6`.

## 5. Rencana frontend

- Katalog owner: thumbnail/foto produk; state loading/error/empty; tombol Upload/Ganti/Hapus hanya Owner; konfirmasi hapus; placeholder saat null/404.
- POS: katalog Kasir/Owner memuat gambar produk dengan `ProductImage`/placeholder; Kasir tidak melihat kontrol ubah/hapus; fallback jaringan/file hilang tetap usable.
- Manager foto: `/owner/catalog/:id/photo` atau modal di katalog; upload progress, validation, daftar foto, ganti/hapus; desktop/mobile.
- Laporan Owner: tombol "Unduh PDF" dengan filter aktif; state loading/error/empty; Kasir tidak melihat tombol; PDF kosong/multipage diuji.
- API client/types: metode upload/delete/download dan PDF; handling error/403/404; tidak mengubah alur F6 yang ada.
- Aksesibilitas/responsive: alt text, ukuran target, drawer/mobile, tidak ada overflow PDF.

## 6. File kandidat

Backend:
- `backend/f8.py` (baru): validasi foto, upload/ganti/hapus, download, PDF generation; mungkin reuse helper validation dari `f6.py` tanpa mengubah perilaku F6.
- `backend/server.py`: dispatch endpoint foto/PDF, RBAC, CSRF, error mapping.
- `backend/f6.py`: kemungkinan perluas backup/restore untuk `product_photos/` dan manifest; jangan ubah QRIS logic.
- `backend/schema.py`: diharapkan tidak ada perubahan; jika ada, wajib alasan teknis dan migrasi idempotent.
- `backend/test_f8_api.py` (baru): upload/ganti/hapus, placeholder, invalid/magic/size/path traversal, RBAC, DB/file consistency, backup/restore, restart.
- `backend/test_f6_api.py`/`test_f6_migration.py`: regression existing; jangan dimatikan/dilemahkan.

Frontend:
- `frontend/src/features/f8/CatalogPhotoManager.tsx` (baru)
- `frontend/src/features/f8/ProductImage.tsx` (baru)
- `frontend/src/features/owner/CatalogPage.tsx` (integrasi foto/manager)
- `frontend/src/features/cashier/PosPage.tsx` (gambar produk/placeholder)
- `frontend/src/features/f6/OwnerReportsPage.tsx` (tombol PDF)
- `frontend/src/api/client.ts`, `frontend/src/types/index.ts`
- Test/unit/E2E baru/revisi (`CatalogPage.test.tsx`, `PosPage.test.tsx`, Playwright F8).

Dokumentasi:
- `docs/API_CONTRACT.md`, `docs/OPENAPI.yaml`, `docs/DATABASE_DESIGN.md`, `docs/IMPLEMENTATION_PLAN.md`, `docs/PRD.md`, `docs/F7_EXECUTION_PLAN.md`, `docs/F8_TECHNICAL_CLOSURE_REPORT.md` setelah implementasi.
- Jangan commit evidence PNG, DB, credential, backup, log, build artifact.

## 7. Acceptance criteria

Foto produk:
1. Owner upload gambar valid; `catalog.photo_ref` terisi; file tersimpan di `product_photos/`; download owner/kasir berhasil.
2. Ganti foto: referensi baru, file lama tidak lagi referensi; tidak ada orphan yang merusak backup; Kasir tidak bisa upload/ganti/hapus (403); produk internal id 5 ditolak.
3. Hapus foto: `catalog.photo_ref=NULL`; file dihapus/cleanup; placeholder muncul; download lama 404; DB/file konsisten.
4. Invalid file (ekstensi salah, magic bytes salah, >5 MB, path traversal/symlink) ditolak tanpa mengubah foto/DB.
5. Foto tersedia setelah restart service/DB; backup/restore termasuk foto; restore target terisolasi; manifest counts/SHA cocok.
6. Katalog/POS menampilkan foto/placeholder di desktop/mobile; kasir hanya melihat.

PDF:
1. Owner mengunduh PDF harian/bulanan dengan filter aktif; angka identik dengan `/api/report` F6; tidak ada formula ulang.
2. PDF memuat identitas, cabang, periode, tanggal cetak WIB, bruto/tunai/QRIS/refund/net, jumlah transaksi, rincian produk, rupiah/WIB; A4/multipage/tidak terpotong.
3. Laporan kosong menghasilkan PDF valid "Data kosong"; multipage dan page numbering benar.
4. Kasir 403; parameter invalid/branch salah ditolak; endpoint JSON F6 tidak berubah.
5. PDF on-demand setelah restart; tidak menyimpan state permanen yang tidak perlu.

Regression:
- Backend 223/223 baseline tetap (atau lebih banyak dengan test F8), F1 59/59, Vitest 150/150, Playwright 138/138 (atau lebih banyak), lint/build/typecheck/diff PASS; OpenAPI/API contract sinkron.
- Tidak ada test dilewati/dilemahkan; full suite setelah perubahan.

## 8. Test matrix

| Area | Test | Expected |
|---|---|---|
| Foto upload | valid JPEG/PNG/WebP, magic bytes, ukuran, nama/path | 200; DB/file konsisten |
| Foto ganti/hapus | ganti, hapus, placeholder, download lama | 200; ref/file benar; 404 setelah hapus |
| Validasi | ekstensi/salah magic/>5 MB/traversal/symlink | 400/404/413/415; DB/file tidak berubah |
| RBAC | kasir upload/delete/ganti; owner download; kasir download; id 5 | 403/allowed sesuai desain |
| Backup/restore | foto produk + QRIS, manifest, verify, restore terisolasi | counts/SHA cocok; restore smoke |
| Restart | upload/ganti/hapus lalu restart | foto/placeholder/ref tetap |
| PDF | filter, angka, kosong, multipage, A4, WIB/rupiah, kasir 403, JSON unchanged | PDF valid/angka sama; 403 |
| UI | katalog/POS, placeholder, manager, mobile/desktop | lahir/empty/error/success; tanpa overflow |
| Regression | F6 API/migration, F1, Vitest, Playwright, lint/build | baseline lulus |

## 9. Risiko dan mitigasi

| Risiko | Mitigasi |
|---|---|
| Target 19 Des 12.00 sangat ketat | Prioritaskan F8-01, lalu PDF; regression; eskalasi/scope decision lebih awal |
| Library PDF/license/ketersediaan Linux | Validasi sebelum coding; pilih lokal/license-ated; fallback implementasi sederhana; jangan layanan berbayar |
| File orphan/reference rusak saat ganti/hapus | Transaksi DB + commit + hapus file; cleanup; test/backup/restore |
| Backup F6 perlu diubah dan mengancam QRIS | Perluas secara terpisah, uji QRIS dan produk, full regression |
| Kasir dapat mengubah/mengekspor PDF | Server-side RBAC/owner-only; test negatif; UI disembunyikan tapi bukan satu-satunya pertahanan |
| Schema `catalog.photo_ref` tidak memadai | Audit dulu; migrasi aditif hanya bila teknis, tanpa naikkan versi tanpa alasan; jangan mengubah data F0–F6 |
| Evidence 49→48 | Read-only audit; tidak stage/delete/restore; catat di laporan |
| Test flaky/race | Perbaiki test deterministik; full suite setelah perubahan |

## 10. Estimasi

| Subfase | Estimasi |
|---|---|
| F8-01 foto produk (backend + frontend + test + backup) | 1.0–1.5 hari kerja |
| F8-02 PDF (endpoint + generator + UI + test) | 0.5–1.0 hari kerja |
| Integrasi/regression/E2E/desktop-mobile | 0.5 hari kerja |
| Total | 2.0–3.0 hari kerja; target 19 Des 12.00 WIB sangat ketat dan memerlukan approval cepat, environment siap, dan tanpa bugfix besar |

Jika target 19 Des 12.00 berisiko, keputusan scope/go-no-go harus diambil sebelum deadline; jangan menunda F7 tanpa persetujuan.

## 11. Regression gate dan batas

- Baseline F6: backend 223/223, F1 59/59, Vitest 150/150, Playwright 138/138, typecheck/lint/build/diff PASS. Setelah perubahan kode, jalankan full regression; jangan melemahkan/melewati test.
- Jangan ubah database operasional; semua test fixture/DB isolasi.
- PNG evidence: 49→48 audit read-only; tidak stage/restore/hapus; 48 modified tetap tidak di-stage.
- F8 tidak boleh mengklaim UAT final/persetujuan bisnis/akademik/mitra. F8 technical closure ≠ UAT final.
- F7 baru setelah F8 gate; F8 implementation menunggu persetujuan eksplisit.
- F8 tetap P1/Could Have prioritas, tetapi target Capstone.

## 12. Deliverable dan keputusan

Setelah persetujuan implementasi, keluarkan kode F8, test, dokumentasi, dan `docs/F8_TECHNICAL_CLOSURE_REPORT.md`; jalankan gate dan commit/push normal bila disetujui. Sampai saat ini hanya rencana dan sinkronisasi keputusan selesai; tidak ada implementasi F8, tidak ada commit/push, dan F7 belum dimulai.