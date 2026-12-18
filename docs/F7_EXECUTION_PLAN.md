# Rencana Eksekusi F7 — Integration, UAT, Deployment, dan Finalisasi

Tanggal: 18 Desember 2026
Deadline: **21 Desember 2026 pukul 12.00 WIB**
Status: RENCANA. F7 tidak dimulai sebelum persetujuan lanjutan. F8 (foto katalog dan ekspor PDF) tetap di luar target Capstone.

## 1. Tujuan dan lingkup

F7 mengintegrasikan F0–F6 end-to-end, menjalankan UAT Owner dan Kasir, menguji desktop/mobile, menutup security/RBAC final, menyiapkan deployment dengan persistent storage SQLite, menguji persistensi setelah restart, menguji backup/recovery, dan melengkapi ERD/UML/data dictionary/dokumentasi as-built serta checklist kesiapan demonstrasi Capstone.

Lingkup:

- Integrasi dan regresi end-to-end F0–F6.
- UAT pengalaman pengguna Owner dan Kasir, desktop dan mobile.
- Security/RBAC final, termasuk akses bukti QRIS, backup/restore, CSRF, rate limit, dan audit.
- Deployment preparation: persistent SQLite, konfigurasi, backup/restore, restart.
- Dokumentasi akhir: ERD, UML, data dictionary, as-built, dan checklist kesiapan.
- Uji persistensi data setelah restart dan backup/recovery.

Di luar F7/F8:

- F8: foto katalog dan ekspor PDF.
- Perubahan besar/konsep baru tanpa persetujuan.
- Uji produksi penuh dan disaster recovery nyata (bukan jaminan F7).
- APK Android dibangun ulang kecuali diminta; F6 target web.

## 2. Prasyarat

1. F6 commit/push normal ke `origin/feature/f6` selesai dan SHA/ahead-behind diverifikasi.
2. Lingkungan UAT terisolasi dengan fixture/basis data, bukan database operasional.
3. Akun Owner dan Kasir siap; data pemula: katalog, stok, shift, transaksi, refund, discrepancy, bukti QRIS, backup.
4. Persistent storage SQLite siap (volume/struktur direktori tersegel), dengan izin yang sama ke proses aplikasi.
5. Backup/restore dasar teruji; prosedur dan jalur target tercatat.
6. Laporan hasil F6 dan report evidence tersedia; 49 PNG evidence tetap sebagai artefak dan tidak diubah di commit F6.
7. Persetujuan Owner/Kasir untuk jadwal UAT dan persetujuan lanjutan F7.

## 3. Tujuan dan timeline

Target selesai: 21 Desember 2026 12.00 WIB.

| Waktu | Aktivitas | Keluaran |
|---|---|---|
| 18 Desember 2026 | Koordinasi, konfirmasi lingkup/akses, siapkan environment UAT, baseline test | Environment dan daftar test final |
| 19 Desember 2026 | Integrasi F0–F6, UAT awal Owner/Kasir, desktop/mobile, bugfix terbatas | Jalur integrasi dan bug list |
| 20 Desember 2026 | UIT akhir, security/RBAC, restart/persistensi, backup/recovery, dokumentasi final | Laporan UAT dan residual |
| 21 Desember 2026 12.00 WIB | Finalisasi, demo readiness checklist, keputusan go/no-go | Dokumen final dan kesimpulan |

Timeline fleksibel untuk bugfix hanya jika tidak melampaui deadline; perubahan produksi wajib di-review dan tidak melemahkan test.

## 4. Integrasi end-to-end F0–F6

Uji alur penuh dengan data fixture, bukan screenshot statis:

1. Login/logout Owner dan Kasir; session/CSRF; rate limit.
2. Buka shift kasir, buka shift owner; pembukaan dan penutupan; selisih dan pending discrepancy.
3. Katalog, stok, delivery, penjualan tunai/QRIS/kombinasi, koreksi, refund, retur.
4. Riwayat transaksi dan detail; filter/pagination; snapshot historis; akses milik sendiri/or lain.
5. Bukti QRIS upload (JPEG/PNG/PDF), magic bytes, akses owner/kasir, cross-user ditolak.
6. Laporan harian/bulanan: gross, tunai, QRIS, refund, net, jumlah, item, correction, stock adjustment, stok, pending discrepancy, atribusi.
7. Rekonsiliasi QRIS: POS vs merchant, selisih, catatan/operator/waktu, event, review.
8. Backup create/verify/restore terisolasi; smoke/counts/integrity/FK; foto bukti.
9. Restart aplikasi/service dan verifikasi data tetap; migrasi idempotent.
10. Demo end-to-end dengan satu alur transaksi → bukti → laporan → rekonsiliasi → backup.

Setiap fase memakai test yang ada dan test integrasi baru bila perlu. Tidak menambahkan test lemah atau melewati assert; hasil harus dieksekusi nyata.

## 5. UAT Owner dan Kasir; desktop dan mobile

### Peran

- Owner: laporan, rekonsiliasi, bukti QRIS semua transaksi, backup/restore owner, approval/peninjauan selisih.
- Kasir: buka/tutup shift, transaksi, delivery, upload bukti transaksi sendiri, riwayat miliknya, laporan terbatas.
- UAT harus mencakup alur nyata dengan data fixture dan skenario error (jaringan, disk penuh, file tidak valid, disk service berhenti).

### Matriks

| Perangkat | Ukuran/lingkungan | Fokus |
|---|---|---|
| Desktop | 1440×900, 1280×720, 1024×600 | Layout, tabel, form, modal, scroll, akses menu |
| Mobile | 390×844 dan 320×640 | Drawer, tombol, form, tabel, bukti, laporan, navigasi |
| Browser | Chrome/Edge latest, Firefox jika tersedia | Kompatibilitas dan CSRF |
| Android | Emulator UAT `CihuyQA` (jangan pakai Medium_Phone_API_36.1 sebagai main) | APK/Android bukan target web F6; hanya jika diminta |

UAT harus mencatat: actor, role, perangkat, URL/route, input, hasil, screenshot (jika relevan), status pass/fail, dan tindakan. Hasil UAT final dan persetujuan bisnis/akademik/mitra tetap tidak boleh diklaim sebelum ditandatangani.

## 6. Security dan RBAC final

- Verifikasi server-side semua endpoint F6: owner/kasir, scope cabang, pemilik transaksi/bukti, backup/restore owner-only.
- Kasir tidak mengakses bukti/riwayat transaksi pengguna lain; akses tidak sah 404/403 sesuai desain.
- CSRF, login rate limit, session invalidation, cookie/security header, dan error message tanpa bocorkan credential.
- Upload: magic bytes, tipe/jumlah, path aman, tanpa web root/publik; PDF/gambar tidak dianggap otomatis aman.
- Backup/restore: owner-only, target terisolasi, tidak overwrite operasional, log operasi, no path arbitrary.
- Audit: akses bukti, backup/restore, koreksi/refund, dan rekonsiliasi tercatat bila diizinkan.
- Dependency/config: tidak ada kredensial di repo; `.env`/credential tidak di-commit.
- Uji negatif: unauthorized, CSRF, path traversal, target ada/operasional, file salah tipe, upload berlebih, akses owner/kasir silang.

## 7. Deployment preparation dan persistent storage SQLite

- Persistent storage: volume/direktori tersegel untuk SQLite dan file bukti; izin proses tepat; tidak ada DB/credential/backup/log/build artifact di repo.
- Konfigurasi environment untuk UAT/produksi: host/bind, path DB, path upload, CSRF, allowed origin, log level.
- Migrasi schema v7 idempotent; backup sebelum migration; verifikasi schema/marker/data; smoke setelah deploy.
- Reverse proxy/TLS bila lingkungan nyata; bind host sesuai kebutuhan (loopback untuk USB debug, LAN untuk pilot dengan otorisasi).
- Log dan monitoring: error 503/403/409, latensi, disk, integritas DB; alert sederhana.
- Deployment checklist: build, test, backup, migrasi, smoke, restart, verifikasi data, rollback plan.
- Rollback: restore terisolasi, verifikasi, jangan menimpa operasional tanpa maintenance/otorisasi.

## 8. Pengujian persistensi setelah restart

1. Buat transaksi/shifts/backup bukti; catat SHA/counts.
2. Hentikan proses aplication dan service/DB sesuai skenario; jalankan ulang.
3. Verifikasi login, data, stok, shift state, bukti, laporan, rekonsiliasi, dan backup count.
4. Uji restart sebelum/mid migration dan setelah migration; migrasi idempotent.
5. Uji kegagalan disk/permission dengan hasil yang jelas dan tidak merusak data.
6. Uji restore setelah restart ke target terisolasi; smoke dan counts.
7. Simpan bukti output test, bukan klaim.

## 9. Backup dan recovery

- Backup create/verify/restore pada database terisolasi; foto bukti ikut; integrity/FK, SHA, counts, photos_copied/photos_verified.
- Restore target terisolasi/belum ada, bukan operasional; path luar 403, target ada 409, operasional 403.
- Prosedur produksi: backup sebelum perubahan, maintenance window, owner authorization, restore ke target, smoke, verifikasi, lalu cutover bila disetujui.
- Uji recovery drill: data hilang/korupsi disk atau file, restore, verifikasi; catat waktu dan batasan.
- Retensi/RPO/RTO: tetapkan keputusan bisnis/operasional; F7 tidak boleh mengklaim angka yang belum disetujui.
- Jaga 49 PNG evidence dan test-results/artefak dari commit; jangan commit DB/credential/backup/log/build.

## 10. Finalisasi dokumentasi as-built

- ERD final: entitas, relasi, kunci, constraint, migrasi v6→v7, legacy/F6.
- UML: use case, activity, sequence, state shift/discrepancy/backup/restore; cocok dengan implementasi.
- Data dictionary: field, tipe, nullable, default, constraint, maskapai/kebijakan atribusi, foto bukti.
- API/OpenAPI: sinkron dengan endpoint, auth/CSRF, status, error, file upload/restore; update bila ada perubahan.
- Batasan: atribusi refund/koreksi, threshold QRIS, retensi/RPO/RTO, APK/F8, restore produksi, malware PDF.
- Update PRD/implementation plan/completion report bila ada temuan; dokumentasi harus jujur tentang pending/risiko.

## 11. Checklist kesiapan demonstrasi Capstone

- [ ] F6 commit/push normal, SHA/ahead-behind 0/0, tanpa DB/credential/backup/log/build artifact dan 49 PNG tidak di-stage.
- [ ] Backend 223/223, F1 59/59, Vitest 150/150, Playwright 138/138 (atau hasil final F7 lebih lengkap/lebih banyak).
- [ ] Lint/build/typecheck/diff check PASS; OpenAPI valid.
- [ ] UAT Owner/Kasir desktop/mobile selesai; bug Critical/High nol atau tetap dengan mitigasi/approve.
- [ ] Security/RBAC negatif lulus: cross-user bukti, restore path/operasional, upload salah tipe, CSRF/rate limit.
- [ ] Restart/persistensi data lulus; migrasi idempotent.
- [ ] Backup/recovery drill lulus pada environment terisolasi; batasan produksi dicatat.
- [ ] ERD/UML/data dictionary/as-built/API docs final dan konsisten.
- [ ] Data UAT bersih/reset, akun dan langkah demo siap, evidence bukti tersimpan.
- [ ] Demo alur: login → shift → transaksi → bukti → laporan → rekonsiliasi → backup → restart.
- [ ] Keputusan go/no-go dan tanda tangan/persetujuan Owner/Kasir/bisnis/akademik (bila diminta).

## 12. Exit criteria dan keputusan

F7 dianggap siap bila:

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
| F8 masuk tanpa izin | F8 eksplisit di luar target; tidak dimulai tanpa persetujuan |
| Test flaky/race | Perbaiki test deterministik, jangan hapus/melemahkan; full suite diulang setelah perubahan |

## 14. Keputusan dan persetujuan

F7 dimulai hanya setelah: (a) F6 gate lulus dan commit/push normal selesai, (b) environment UAT dan persistent storage siap, (c) persetujuan lanjutan dari Owner/pengelola. F8 tetap di luar target Capstone. UAT final dan persetujuan bisnis/akademik/mitra tetap pending sampai tersedia.