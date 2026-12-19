# Rencana Eksekusi F7 — Integration, UAT, Deployment, dan Finalisasi

Tanggal: 18 Desember 2026
Deadline: **21 Desember 2026 pukul 12.00 WIB**
Status: RENCANA. Urutan keputusan: F6 → F8 → F7 → UAT final → deployment.
F7 tidak dimulai sebelum persetujuan lanjutan dan setelah F8 tuntas.

## 1. Tujuan dan lingkup

F7 mengintegrasikan F0–F8 end-to-end, menjalankan UAT Owner dan Kasir, menguji desktop/mobile, menutup security/RBAC final, menyiapkan deployment dengan persistent storage SQLite, menguji persistensi setelah restart, menguji backup/recovery, dan melengkapi ERD/UML/data dictionary/dokumentasi as-built serta checklist kesiapan demonstrasi Capstone.

Catatan keputusan scope: 18 Desember 2026, F8 (foto produk dan ekspor PDF) resmi dimasukkan kembali ke target Capstone dengan urutan F6 → F8 → F7 → UAT final → deployment. Keputusan sebelumnya yang menempatkan F8 di luar target tetap dicatat sebagai historis; F8 kini target dengan tenggat teknis 19 Desember 2026 pukul 12.00 WIB.

Lingkup:

- Integrasi dan regresi end-to-end F0–F8.
- UAT pengalaman pengguna Owner dan Kasir, desktop dan mobile, termasuk foto produk dan ekspor PDF.
- Security/RBAC final, termasuk akses foto produk terpisah dari bukti QRIS, PDF owner-only, CSRF, rate limit, dan audit.
- Deployment preparation: persistent SQLite, konfigurasi, path file foto produk, backup/restore, restart.
- Dokumentasi akhir: ERD, UML, data dictionary, as-built, dan checklist kesiapan.
- Uji persistensi data setelah restart dan backup/recovery, termasuk foto produk.

Di luar F7:

- Perubahan besar/konsep baru tanpa persetujuan.
- Uji produksi penuh dan disaster recovery nyata (bukan jaminan F7).
- APK Android dibangun ulang kecuali diminta; F6/F8 target web.

## 2. Prasyarat

1. F6 commit/push normal ke `origin/feature/f6` selesai dan SHA/ahead-behind diverifikasi.
2. F8 diimplementasikan dan ditutup teknis paling lambat 19 Desember 2026 12.00 WIB; F7 baru mulai setelah gate F8.
3. Lingkungan UAT terisolasi dengan fixture/basis data, bukan database operasional.
4. Akun Owner dan Kasir siap; data pemula: katalog dengan foto, stok, shift, transaksi, refund, discrepancy, bukti QRIS, PDF, dan backup.
5. Persistent storage SQLite dan path file produk siap (volume/struktur direktori tersegel), dengan izin yang sama ke proses aplikasi.
6. Backup/restore dasar teruji; prosedur dan jalur target tercatat; rencana termasuk `product_photos/` dan `photos/` QRIS.
7. Laporan hasil F6/F8 dan report evidence tersedia; 49 PNG evidence ditinjau read-only: 48 modified, 0 staged, 0 deleted; tidak ada PNG di-restore/diubah/di-stage.
8. Persetujuan Owner/Kasir untuk jadwal UAT dan persetujuan lanjutan F7.

## 3. Tujuan dan timeline

Target selesai: 21 Desember 2026 12.00 WIB.

| Waktu | Aktivitas | Keluaran |
|---|---|---|
| 18 Desember 2026 | Persetujuan F8, audit implementasi/schema, siapkan environment F7 dan baseline test | Rencana F8 terapkan; environment dan daftar test final |
| 19 Desember 2026 12.00 WIB | F8-01/F8-02 dan regression F8 ditutup; F8 teknically closed | Gate F8 lulus/FAIL dengan evidence |
| 19 Desember 2026 setelah F8 | Integrasi F0–F8, UAT awal Owner/Kasir, desktop/mobile, bugfix terbatas | Jalur integrasi dan bug list |
| 20 Desember 2026 | UIT akhir, security/RBAC (foto produk/PDF terpisah), restart/persistensi, backup/recovery, dokumentasi final | Laporan UAT dan residual |
| 21 Desember 2026 12.00 WIB | Finalisasi, demo readiness checklist, keputusan go/no-go | Dokumen final dan kesimpulan |

Timeline fleksibel untuk bugfix hanya jika tidak melampaui deadline; perubahan produksi wajib di-review dan tidak melemahkan test.

## 4. Integrasi end-to-end F0–F8

Uji alur penuh dengan data fixture, bukan screenshot statis:

1. Login/logout Owner dan Kasir; session/CSRF; rate limit.
2. Buka shift kasir, buka shift owner; pembukaan dan penutupan; selisih dan pending discrepancy.
3. Katalog, stok, delivery, penjualan tunai/QRIS/kombinasi, koreksi, refund, retur.
4. Foto produk: upload, ganti, hapus; placeholder saat tanpa foto; tampil di katalog dan POS; kasir hanya melihat, tidak mengubah.
5. Riwayat transaksi dan detail; filter/pagination; snapshot historis; akses milik sendiri/or lain.
6. Bukti QRIS upload (JPEG/PNG/PDF), magic bytes, akses owner/kasir, cross-user ditolak; otorisasi terpisah dari foto produk.
7. Laporan harian/bulanan: gross, tunai, QRIS, refund, net, jumlah, item, correction, stock adjustment, stok, pending discrepancy, atribusi.
8. Ekspor PDF harian/bulanan dengan filter aktif; angka sama dengan laporan JSON; kosong, multipage, A4, WIB, rupiah; kasir 403.
9. Rekonsiliasi QRIS: POS vs merchant, selisih, catatan/operator/waktu, event, review.
10. Backup create/verify/restore terisolasi; smoke/counts/integrity/FK; foto QRIS dan foto produk.
11. Restart aplikasi/service dan verifikasi data, foto produk, laporan, rekonsiliasi, dan backup count tetap; migrasi idempotent.
12. Demo end-to-end: transaksi → bukti QRIS → foto produk → laporan → PDF → rekonsiliasi → backup → restart.

Setiap fase memakai test yang ada dan test integrasi baru bila perlu. Tidak menambahkan test lemah atau melewati assert; hasil harus dieksekusi nyata.

## 5. UAT Owner dan Kasir; desktop dan mobile

### Peran

- Owner: laporan, rekonsiliasi, bukti QRIS semua transaksi, kelola/mengganti/menghapus foto produk, ekspor PDF, backup/restore owner, approval/peninjauan selisih.
- Kasir: buka/tutup shift, transaksi, delivery, upload bukti transaksi sendiri, riwayat miliknya, melihat foto katalog/POS, laporan terbatas; tidak mengubah foto atau mengekspor PDF.
- UAT harus mencakup alur nyata dengan data fixture dan skenario error (jaringan, disk penuh, file tidak valid, disk service berhenti, foto hilang/korupsi, PDF multipage/kosong).

### Matriks

| Perangkat | Ukuran/lingkungan | Fokus |
|---|---|---|
| Desktop | 1440×900, 1280×720, 1024×600 | Layout, tabel, form, modal, scroll, akses menu |
| Mobile | 390×844 dan 320×640 | Drawer, tombol, form, tabel, bukti, laporan, navigasi |
| Browser | Chrome/Edge latest, Firefox jika tersedia | Kompatibilitas dan CSRF |
| Android | Emulator UAT `CihuyQA` (jangan pakai Medium_Phone_API_36.1 sebagai main) | APK/Android bukan target web F6; hanya jika diminta |

UAT harus mencatat: actor, role, perangkat, URL/route, input, hasil, screenshot (jika relevan), status pass/fail, dan tindakan. Hasil UAT final dan persetujuan bisnis/akademik/mitra tetap tidak boleh diklaim sebelum ditandatangani.

## 6. Security dan RBAC final

- Verifikasi server-side semua endpoint F6/F8: owner/kasir, scope cabang, pemilik transaksi/bukti, pemilik foto produk, PDF owner-only, backup/restore owner-only.
- Kasir tidak mengubah foto produk, tidak mengakses bukti/riwayat transaksi pengguna lain, dan tidak mengekspor PDF; akses tidak sah 404/403 sesuai desain.
- CSRF, login rate limit, session invalidation, cookie/security header, dan error message tanpa bocorkan credential.
- Upload foto produk/QRIS: magic bytes, tipe/jumlah, path aman, tanpa web root/publik; PDF/gambar tidak dianggap otomatis aman. Foto produk dan bukti QRIS memakai direktori/prefix/RBAC terpisah.
- Backup/restore: owner-only, target terisolasi, tidak overwrite operasional, log operasi, no path arbitrary; termasuk `product_photos/` dan `photos/`.
- Audit: akses bukti, backup/restore, koreksi/refund, dan rekonsiliasi tercatat bila diizinkan.
- Dependency/config: tidak ada kredensial di repo; `.env`/credential tidak di-commit.
- Uji negatif: unauthorized, CSRF, path traversal, target ada/operasional, file salah tipe, upload berlebih, akses owner/kasir silang.

## 7. Deployment preparation dan persistent storage SQLite

- Persistent storage: volume/direktori tersegel untuk SQLite, `product_photos/`, dan `photos/` (QRIS); izin proses tepat; tidak ada DB/credential/backup/log/build artifact di repo.
- Konfigurasi environment untuk UAT/produksi: host/bind, path DB, path foto produk/QRIS, CSRF, allowed origin, log level.
- Migrasi schema v7 idempotent; F8-01 memakai `catalog.photo_ref` yang ada tanpa naikkan versi database tanpa alasan teknis; backup sebelum migration; verifikasi schema/marker/data; smoke setelah deploy.
- Reverse proxy/TLS bila lingkungan nyata; bind host sesuai kebutuhan (loopback untuk USB debug, LAN untuk pilot dengan otorisasi).
- Log dan monitoring: error 503/403/409, latensi, disk, integritas DB, ketersediaan foto/PDF; alert sederhana.
- Deployment checklist: build, test, backup, migrasi, smoke, restart, verifikasi data, rollback plan. Sertakan foto produk dan PDF.
- Rollback: restore terisolasi, verifikasi, jangan menimpa operasional tanpa maintenance/otorisasi.

## 8. Pengujian persistensi setelah restart

1. Buat transaksi/shifts/foto produk/PDF backup bukti; catat SHA/counts dan `catalog.photo_ref`.
2. Hentikan proses aplikasi dan service/DB sesuai skenario; jalankan ulang.
3. Verifikasi login, data, stok, shift state, foto produk (termasuk foto yang diganti/dihapus), bukti QRIS, laporan, ekspor PDF, rekonsiliasi, dan backup count.
4. Uji restart sebelum/mid migration dan setelah migration; migrasi idempotent; PDF dibuat ulang on-demand.
5. Uji kegagalan disk/permission dengan hasil yang jelas dan tidak merusak data atau foto.
6. Uji restore setelah restart ke target terisolasi; smoke, counts, foto produk/QRIS.
7. Simpan bukti output test, bukan klaim.

## 9. Backup dan recovery

- Backup create/verify/restore pada database terisolasi; foto QRIS dan foto produk ikut; integrity/FK, SHA, counts, `photos_copied`/`photos_verified`, dan `product_photos_copied`/`product_photos_verified`.
- Restore target terisolasi/belum ada, bukan operasional; path luar 403, target ada 409, operasional 403; `catalog.photo_ref` dan referensi QRIS tetap valid.
- Prosedur produksi: backup sebelum perubahan, maintenance window, owner authorization, restore ke target, smoke, verifikasi, lalu cutover bila disetujui.
- Uji recovery drill: data hilang/korupsi disk atau file, termasuk foto produk hilang/korupsi, restore, verifikasi; catat waktu dan batasan.
- Retensi/RPO/RTO: tetapkan keputusan bisnis/operasional; F7 tidak boleh mengklaim angka yang belum disetujui.
- Jaga PNG evidence dan test-results/artefak dari commit; jangan commit DB/credential/backup/log/build.

## 10. Finalisasi dokumentasi as-built

- ERD final: entitas, relasi, kunci, constraint, migrasi v6→v7, legacy/F6/F8; `catalog.photo_ref` ada di v7 dan tidak memlukan migrasi tambahan tanpa alasan teknis.
- UML: use case, activity, sequence, state shift/discrepancy/backup/restore/upload/ganti/hapus foto, dan alur PDF; cocok dengan implementasi.
- Data dictionary: field, tipe, nullable, default, constraint, atribusi refund/koreksi, foto QRIS, foto produk (`catalog.photo_ref`), manifest backup, dan endpoint PDF.
- API/OpenAPI: sinkron dengan endpoint, auth/CSRF, status, error, upload/restore, foto produk, dan PDF; update bila ada perubahan.
- Batasan: atribusi refund/koreksi, threshold QRIS, retensi/RPO/RTO, APK, restore produksi, malware PDF/PDF generator lokal, dan ketersediaan library PDF.
- Update PRD/implementation plan/completion report bila ada temuan; dokumentasi harus jujur tentang pending/risiko.

## 11. Checklist kesiapan demonstrasi Capstone

- [ ] F8 teknically closed pada 19 Des 2026 12.00 WIB: foto produk upload/ganti/hapus, placeholder, RBAC, backup/restore, PDF filter/angka/kosong/multipage, dan regression lulus.
- [ ] F6 commit/push normal, SHA/ahead-behind 0/0, tanpa DB/credential/backup/log/build artifact; PNG evidence 0 staged/0 deleted, 48 modified tetap tidak di-stage.
- [ ] Backend 223/223, F1 59/59, Vitest 150/150, Playwright 138/138 (atau hasil final F7/F8 lebih lengkap/lebih banyak).
- [ ] Lint/build/typecheck/diff check PASS; OpenAPI/API contract final valid.
- [ ] UAT Owner/Kasir desktop/mobile selesai, termasuk foto produk dan PDF; bug Critical/High nol atau tetap dengan mitigasi/approve.
- [ ] Security/RBAC negatif lulus: cross-user bukti/foto, kasir tidak dapat mengupload/menghapus foto, PDF kasir 403, restore path/operasional, upload salah tipe, CSRF/rate limit.
- [ ] Restart/persistensi data dan foto produk lulus; migrasi idempotent; backup/recovery drill termasuk foto produk lulus.
- [ ] ERD/UML/data dictionary/as-built/API docs final dan konsisten.
- [ ] Data UAT bersih/reset, akun dan langkah demo siap, evidence bukti tersimpan.
- [ ] Demo alur: login → shift → transaksi → bukti QRIS → foto produk → laporan → PDF → rekonsiliasi → backup → restart.
- [ ] Keputusan go/no-go dan tanda tangan/persetujuan Owner/Kasir/bisnis/akademik (bila diminta).

## 12. Exit criteria dan keputusan

F7 dianggap siap bila:

- F8 teknically closed pada 19 Desember 2026 12.00 WIB dengan regression F8 dan backup/produksi foto lulus.
- Baseline F6 tetap lulus atau hasil final lebih kuat; tidak ada test dilewati/dilemahkan.
- UAT Owner/Kasir desktop/mobile selesai dengan defensible defect register.
- Tidak ada blocker Critical/High; residual risk dan batasan tercatat.
- Persistensi/restart, backup/recovery, security/RBAC, dan dokumentasi final lulus verifikasi.
- Demo readiness checklist lengkap dan go/no-go jelas.

Jika ada blocker Critical/High atau tidak ada persetujuan lanjutan, F7 tidak dilanjutkan ke implementasi/demonstrasi; laporkan dan hentikan pada checkpoint.

## 13. Risiko dan mitigasi

| Risiko | Mitigasi |
|---|---|
| Waktu kurang untuk bugfix UAT | Jadwal milestone 19–20 Desember; bugfix terbatas; no scope creep; go/no-go di 21 Desember |
| Data UAT tercecer/tertulis ke DB operasional | Fixture terisolasi; guard path; tidak menyentuh DB operasional |
| Restart/persistensi gagal karena path/permission | Uji sebelum deadline; persistent storage tersegel; rollback terpisah |
| Restore produksi belum diuji | Uji drill terisolasi; klaim produksi tetap terbatas; prosedur/otorisasi |
| Dokumentasi tidak sinkron | Audit final API/OpenAPI/ERD/data dictionary; update bersamaan dengan kode |
| F8 masuk tanpa izin | F8 resmi target, tetapi implementation menunggu persetujuan eksplisit; F7 menunggu gate F8 |
| Target F8 19 Des 12.00 sangat ketat | Prioritaskan F8-01 lalu F8-02; regression F8; eskalasi lebih awal bila gate berisiko |
| PDF bergantung library/dependency lokal | Validasi ketersediaan/license/Linux sebelum coding; jangan pakai layanan berbayar; fallback dependency sederhana |
| Foto produk/ganti/hapus meninggalkan file orphan atau reference rusak | Transaksi DB + file; hapus lama setelah commit; backup/verify manifest; test orphan/restart |
| Test flaky/race | Perbaiki test deterministik, jangan hapus/melemahkan; full suite diulang setelah perubahan |

## 15. Checkpoint Final Repository Cleanup (setelah UAT)

Setelah UAT selesai dan persetujuan deployment, sebelum merge ke branch produksi, lakukan pembersihan repositori berikut. **Jangan dilakukan sekarang** — hanya setelah UAT final dan persetujuan go/no-go.

| Item | Aksi | Catatan |
|---|---|---|
| Log server stdout/stderr | Hapus file `server_*.log` di root repo | Sudah di `.gitignore`; pastikan tidak ikut commit |
| Folder kosong tidak digunakan | Hapus direktori kosong di `.local/` yang tidak dipakai (backup, test artifacts lama) | Pertahankan struktur `.local/` yang diperlukan |
| Cache dan artefak sementara | Bersihkan `.pytest_cache/`, `playwright-report/`, `test-results/`, `coverage/`, `node_modules/.cache/` | Semua sudah di `.gitignore` |
| Audit `.gitignore` | Pastikan semua pola ignorasi sudah mencakup log, db, backup, cache, build artifacts, node_modules, evidence PNG yang tidak distage | Review isi `.gitignore` vs status `git status --ignored` |
| Dependency manifest | Sinkronkan `backend/requirements.txt`, `backend/requirements-test.txt`, `frontend/package.json` dengan runtime & test deps aktual (Pillow, reportlab, pytest, PyMuPDF) | `PyMuPDF` hanya di `requirements-test.txt` |
| README dan panduan instalasi | Perbarui `README.md` bagian Dependencies, How to Start, Development/Test DB Isolation jika ada perubahan | Sudah diperbarui untuk Pillow/reportlab |
| Pertahankan automated test & evidence | Jangan hapus test suite (backend, Vitest, Playwright) dan bukti evidence yang diperlukan (`docs/evidence/`, `.local/f8-artifacts/`) | 48 PNG evidence read-only tetap dipertahankan |

Checkpoint ini **harus** diselesaikan sebelum merge ke `main`/`production` branch.

## 16. Addendum P0/P1–P4 — Audit inventory penutupan & visualisasi laporan

- Audit menemukan dan memperbaiki bug aplikasi: penutupan shift kini mencatat
  `duty_inventory_count` stage `close` untuk seluruh stock holder independent
  (5 holder), bukan hanya `catalog_id=5`; preview-close mengembalikan daftar
  `inventory` dan close menerima `inventory_counts` + `preview_inventory`.
- Grafik laporan Owner dan PDF (tren, bruto vs net, komposisi pembayaran, top
  produk, jumlah transaksi) memakai satu sumber backend F6 `charts`; PDF
  memakai ReportLab dengan logo/brand, KPI cards, tabel wrapping, header tabel
  berulang, filter aktif, dan nomor halaman.
- Seed demo final: 4.183 sale, bruto Rp289.623.500, refund Rp1.191.500, net
  Rp288.432.000, 7.300 duty_inventory_count, 730 shift, 183 kiriman, 12 header
  + 120 event QRIS reconciliation, 32 discrepancy, 14 foto produk.
- Verifier demo 48/48 PASS; full regression final dan laporan
  `docs/REPORT_VISUALIZATION_IMPLEMENTATION_REPORT.md` menjadi acuan final review.

---

## 14. Keputusan dan persetujuan

F7 dimulai hanya setelah: (a) F6 gate lulus dan commit/push normal selesai, (b) F8 teknically closed pada 19 Desember 2026 12.00 WIB, (c) environment UAT dan persistent storage siap, (d) persetujuan lanjutan dari Owner/pengelola. Urutan final: F6 → F8 → F7 → UAT final → deployment. F8 tidak lagi di luar target; implementasi F8 menunggu persetujuan eksplisit. UAT final dan persetujuan bisnis/akademik/mitra tetap pending sampai tersedia.