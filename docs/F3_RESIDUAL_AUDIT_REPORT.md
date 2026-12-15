# Laporan Audit Residual F3-R — Koreksi Temuan Review Independen

Baseline yang diaudit: `c6f078525a17d2fa5b948b4fb1f83b6234a07928` (branch `feature/f3`).
Status setelah koreksi: **F3 IMPLEMENTATION COMPLETE — INDEPENDENT REVIEW FAILED (baseline) — RESIDUAL CORRECTIONS APPLIED, PENDING INDEPENDENT RE-REVIEW AND MANUAL UAT**.
F3 **tidak** dinyatakan diterima. F4 tidak dimulai. Persetujuan bisnis/akademik tetap pending.

## Ringkasan regresi akhir (isolated synthetic DB/server, retries=0)

| Suite | Perintah | Exit | Hasil |
|---|---|---:|---|
| Backend unittest (migration+shift+open+close+catalog+dashboard+preflight) | `python -m unittest backend.test_migration backend.test_shift backend.test_shift_open backend.test_shift_close backend.test_catalog_inventory backend.test_dashboard backend.test_f1_preflight` | 0 | **73/73 OK** (59.8s) |
| F1 integration runner | `python backend/f1_integration_test.py` | 0 | **59/59, ALL TESTS PASSED** |
| TypeScript | `npm run typecheck` | 0 | PASS |
| ESLint | `npm run lint` | 0 | PASS, 0 warning |
| Vitest | `npm test -- --run` | 0 | **70/70** (9 berkas) |
| Production build | `npm run build` | 0 | PASS, logo ter-bundle (`logo-*.jpg`) |
| Playwright penuh | `CIHUY_E2E_PORT=54173 npx playwright test --workers=1 --retries=0` | 0 | **81/81 passed** (3.5m) |

Baseline lama 75/75 E2E dan 61/61 backend bertambah menjadi 81/81 dan 73/73 melalui tes audit baru (6 tes Playwright `f3-audit.spec.ts` + 12 tes backend/frontend terarah). Tidak ada tes yang di-skip; tidak ada assertion yang dilemahkan. Dua assertion lama memang diperbarui mengikuti kontrak audit (komposisi paket->paket kini ditolak; tombol Buka Shift kini aktif) dengan alasan domain yang dicatat pada tes terkait.

## Matriks ketertelusuran

### F3-AUD-01 — Pratinjau & konfirmasi tutup shift — PASS
- Masalah asli: pratinjau hanya dimuat sekali dengan `active.id`; mengubah pengeluaran tidak memperbarui expected; tidak ada langkah konfirmasi; kegagalan pratinjau menyisakan formulir yang tetap dapat dipakai.
- Akar masalah: `previewClose(active.id)` tanpa `expenses`, submit langsung menutup, state pratinjau tidak diinvalidasi.
- Berkas: `frontend/src/features/cashier/CloseShiftPage.tsx`, `backend/server.py` (`_handle_preview_close`, `_handle_close`), `frontend/src/api/client.ts`.
- Perilaku kini: pratinjau server-authoritative dengan `expenses` saat ini (invalid -> 400, tanpa fallback diam-diam); perubahan pengeluaran menandai pratinjau kedaluwarsa dan menonaktifkan tombol tutup sampai "Perbarui Pratinjau"; dialog konfirmasi menampilkan expected, selisih kas, selisih stok sebelum Confirm/Cancel; server memvalidasi ulang `preview_expected`/`preview_stock` di dalam transaksi dan menolak snapshot basi dengan 409. F3-R2 memperketat field tersebut menjadi wajib pada alur F3 (lihat R06).
- Tes: `test_preview_close_uses_supplied_expenses_and_rejects_invalid` (50000+48000-5000=93000, QRIS dikeluarkan), `test_close_rejects_stale_preview_snapshot_and_oversized_ints`; E2E `f3-flow` + `f3-evidence-flow` K18/K19 dengan dialog Confirm.
- Bukti: `docs/evidence/f3-ui-verifikasi/stitch/k19-preview-1440.png`, `k18-form-filled-1440.png`, `docs/evidence/f3/screens/03-close-discrepancy.png`.

### F3-AUD-02 — Alasan selisih wajib — PASS
- Masalah asli: selisih stok/kas dicatat dengan alasan generik bawaan bila operator tidak mengisi alasan.
- Akar masalah: `body.get("reason") or "Selisih stok saat tutup shift"`; tidak ada validasi frontend/backend.
- Berkas: `backend/server.py` (`_handle_close`), `CloseShiftPage.tsx`.
- Perilaku kini: bila `phys_diff != 0` atau `cash_diff != 0` (BR-SHIFT-003: selisih stok atau kas), alasan ter-trim wajib diisi di frontend dan backend; backend menolak 400 dan rollback (shift tetap aktif). Alasan aktual, operator (`reporter`), dan waktu (`reported_at`) dicatat; `check_status` tetap `pending`; stok sistem tidak pernah ditimpa. BUG-10 kebijakan operasional tetap pending mitra.
- Tes: `test_close_requires_reason_for_stock_and_cash_discrepancy_and_rolls_back`, `test_close_discrepancy_timestamp_is_parseable_and_reason_preserved`.
- Bukti: K20 pada `docs/evidence/f3-ui-verifikasi/stitch/` (daftar pending owner dengan alasan & waktu WIB).

### F3-AUD-03 — Integritas idempotensi selisih — PASS
- Masalah asli: bila kunci idempotensi sudah ada, backend melewatkan insert tetapi tetap menutup shift — audit record wajib hilang secara diam-diam.
- Akar masalah: cabang `if not existing: insert` tanpa konflik/rollback.
- Berkas: `backend/server.py` (`_handle_close`).
- Perilaku kini: kunci diikat ke duty + operator + payload (sys/phys/diff/reason). Pemakaian ulang dengan duty/operator/payload berbeda -> 409 dan rollback total; duplikat sejati pada duty yang sama -> 409 duplikat. Insert selisih bersifat atomik dengan penutupan shift di satu transaksi.
- Tes regresi: `test_close_idempotency_conflict_rolls_back_second_shift` (tutup A key A -> buka B -> tutup B key A -> 409, B tetap aktif, tepat 1 record).
- Bukti: output unittest di atas.

### F3-AUD-04 — Timestamp audit valid — PASS
- Masalah asli: `reported_at` di-bind literal string `"CURRENT_TIMESTAMP"`.
- Berkas: `backend/server.py`, `frontend/src/features/owner/InventoryPage.tsx`.
- Perilaku kini: insert memakai ekspresi database sesungguhnya `strftime('%Y-%m-%dT%H:%M:%SZ','now')`; frontend me-render waktu bisnis dalam Asia/Jakarta (`Intl.DateTimeFormat` timeZone `Asia/Jakarta`).
- Tes: `test_close_discrepancy_timestamp_is_parseable_and_reason_preserved` (parse `%Y-%m-%dT%H:%M:%SZ`, bukan literal).

### F3-AUD-05 — Integritas katalog & paket — PASS
- Masalah asli: stok internal id 5 dapat diubah sebagai produk; branch bebas; ID 0 selalu ditolak; komposisi paket->paket (nested) diterima; UI tidak dapat memilih stok gabungan karena katalog hanya memuat `price>0`.
- Akar masalah: validasi existence/type/branch tidak ada; `pkg<=0/comp<=0` menolak katalog sah id 0; list owner menyembunyikan id 5.
- Berkas: `backend/server.py` (`_handle_catalog`, `_handle_package_composition`), `CatalogPage.tsx`, `backend/test_catalog_inventory.py`.
- Perilaku kini: update id 5 ditolak 400; nama "Stok Gabungan Dimsum" tidak dapat dipakai produk baru; `branch_id` harus `PLAJU`; paket harus ada, bertipe `paket`, aktif, PLAJU; komponen hanya stok internal id 5 dengan jumlah baseline **8**; referensi diri, paket->paket, dan kuantitas selain 8 ditolak 400; ID 0 diterima bila produknya ada (duplikat seed 0->5 = 409). List owner menyertakan id 5 untuk pemilihan komponen; list kasir tetap hanya produk jual aktif. Harga dan referensi historis `sale_item` tidak diubah.
- Tes lama yang membuktikan paket->paket berhasil (`pkg1->comp2`) diperbarui: kini mengharapkan 400 karena melanggar BR-STOCK-001 (stok berkurang sesuai komposisi 8 unit stok gabungan). Perlindungan owner-only & duplikat dipertahankan.
- Tes: `test_catalog_protects_shared_stock_and_branch`, `test_package_composition_shared_stock_rules`, E2E O07 (paket baru -> Stok Gabungan Dimsum x8).

### F3-AUD-06 — Commit sebelum respons sukses — PASS
- Masalah asli: katalog/komposisi mengirim HTTP 200 di dalam konteks transaksi `with d:` sebelum commit selesai.
- Berkas: `backend/server.py` (`_handle_catalog`, `_handle_package_composition`, `_handle_close`).
- Perilaku kini: handler menghitung `pending` response, keluar dari transaksi (commit), baru mengirim respons. Kegagalan DB/commit -> rollback + error, tidak pernah sukses semu. Pola setara diperiksa pada open/delivery (sudah commit sebelum respons).
- Tes: `test_catalog_mutation_failure_rolls_back_without_success` (trigger `RAISE(ABORT)` pada insert katalog -> bukan 200, nol baris).

### F3-AUD-07 — Hasil mutasi tak dikenal — PASS (dengan instruksi rekonsiliasi)
- Masalah asli: timeout/putus koneksi dapat diperlakukan sebagai penolakan definitif sehingga operator mengirim ulang membabi buta.
- Berkas: `frontend/src/api/client.ts` (klasifikasi), `OpenShiftPage.tsx`, `DeliveryPage.tsx`, `CloseShiftPage.tsx`, `CatalogPage.tsx`, `backend/server.py` (`_handle_delivery`).
- Perilaku kini (diperketat F3-R2/R03): error jaringan/backend-tidak-terjangkau menandai hasil "belum pasti" — payload & identitas asli dibekukan, formulir terkunci sampai rekonsiliasi manual/status tuple selesai; server dapat dijangkau saja tidak membuka kunci. Delivery dengan `ref` sama persis bersifat idempoten; balapan konkuren diselesaikan sebagai duplicate tanpa menambah stok dua kali.
- Tes: `test_concurrent_same_ref_delivery_increments_once`; E2E K17 duplicate.

### F3-AUD-08 — Aksi dashboard terhubung — PASS
- Masalah asli: tombol Terima Kiriman/Tutup Shift/Buka Shift pada kedua dashboard `disabled`.
- Berkas: `CashierDashboard.tsx`, `OwnerDashboard.tsx`.
- Perilaku kini: tanpa shift -> Buka Shift aktif ke `/inventory/open`; shift sendiri -> Terima Kiriman (`/inventory/delivery`) dan Tutup Shift (`/inventory/close`) aktif; shift operator lain -> aksi operasional tidak ditampilkan sebagai milik pengguna; owner dengan shift sendiri dapat memakai alur delivery/close. POS tetap nonaktif sampai F4.
- Tes: `f3-audit.spec.ts` (entry dari tombol dashboard kasir & owner, bukan hanya deep-link).

### F3-AUD-09 — Navigasi mobile bersama — PASS
- Masalah asli: halaman F3 tidak konsisten memiliki kontrol hamburger yang dapat diakses.
- Berkas: `OpenShiftPage.tsx`, `DeliveryPage.tsx`, `CloseShiftPage.tsx`, `CatalogPage.tsx`, `InventoryPage.tsx` (Header bersama + Outlet context), bukti `docs/evidence/f3-audit/`.
- Perilaku kini: setiap halaman F3 memakai `Header` bersama dengan judul ringkas halaman dan hamburger mobile; dashboard tetap "Selamat datang, [Nama Akun]!"; tidak ada header identitas ganda; logout tetap fixed di desktop (F2-UI-07) dan tersedia lewat drawer di mobile; drawer/dialog konfirmasi berfungsi dari semua halaman terimplementasi.

### F3-AUD-10 — State shift aktif eksplisit — PASS
- Masalah asli: helper menyamakan tidak-ada-shift, shift orang lain, gagal jaringan, dan sesi invalid; ada retry loop yang menyembunyikan perbedaan.
- Berkas: `frontend/src/features/f3/activeShift.ts` (`fetchShiftState`: `none|own|other|unavailable` dari `shift_state`/`active`/`busy`), ketiga halaman operasional.
- Perilaku kini: fail-closed — status unavailable tidak menampilkan formulir mutasi; shift orang lain tidak menampilkan kontrol pemilik; retry loop penghapus perbedaan dihapus (Close memuat sekali).
- Tes: `f3-audit.spec.ts` (route `/api/state` di-abort -> "Status shift tidak dapat dimuat", formulir tidak ada).

### F3-AUD-11 — Metrik dashboard & inventori — PASS
- Masalah asli: jumlah pending diturunkan dari daftar terfilter; `supports_delivery` salah; angka pending palsu/nol saat gagal.
- Berkas: `backend/dashboard.py`, `backend/server.py` (`_handle_stock_discrepancy`: `pending_count`/`total_count`/`limit`), `OwnerDashboard.tsx`, `InventoryPage.tsx`.
- Perilaku kini: `pending_count` adalah hitungan DB otoritatif independen filter; filter hanya memengaruhi daftar (label "Menampilkan hingga 100 temuan terbaru"); `supports_delivery: true`; dashboard owner menampilkan `discrepancy_count` aktual; gagal muat menampilkan "Tidak tersedia", bukan 0; alasan & waktu WIB tampil pada record.
- Tes: `test_stock_discrepancy_list_owner_only` (+`pending_count`), `test_dashboard` (supports_delivery/shift_state/discrepancy_count).

### F3-AUD-12 — Placeholder & identitas — PASS
- Masalah asli: badge Koreksi "1" hardcoded, identitas sidebar `owner.cihuy`/`kasir.pagi`, navigasi Dashboard selalu aktif, hash-link seolah operasional, jadwal shift tidak didukung, path logo mentah `/src/assets/logo.jpg`, screen ID terlihat, typo label.
- Berkas: `AppShell.tsx` (NavLink route-aware, item belum tersedia dirender non-link "(Segera)", identitas dari sesi aktual + role/branch, logo via bundled Vite import, badge dihapus), `OpenShiftPage.tsx` (opsi slot tanpa jam), `LoginPage.tsx` (footer jadwal dihapus), halaman F3 (badge SCR dihapus dari tampilan; typo "Nomir" -> "Nomor").
- Perilaku kini: tidak ada jadwal yang diinventarisasi; logo ter-bundle pada build produksi (`dist/assets/logo-*.jpg`).

### F3-AUD-13 — Integritas migrasi & database — PASS
- Masalah asli: `user_version=5` langsung return tanpa validasi objek wajib.
- Berkas: `backend/schema.py` (`_validate_v5`), `backend/test_migration.py`.
- Perilaku kini: validasi tabel/kolom/view/trigger wajib, `foreign_key_check`, `integrity_check`, serta invariant selisih (`diff = phys - sys`, `check_status` valid) dijalankan juga untuk v5 dan sebelum stamp v5; precursor F4 `rejected_uuid` (v4.2) tidak dipakai/ditabrak. F3-R2 menambahkan revisi marker di dalam v5 untuk `cash_diff_reason` dan validasi `one_open`/`delivery_guard` (lihat R02/R06). Rollback transaksional teruji dengan kegagalan injeksi; tidak ada reset destruktif.
- Tes: `test_v5_malformed_schema_is_detected`, `test_v5_bad_discrepancy_invariant_is_detected`, `test_v4_upgrade_rolls_back_on_failure`.

### SEC-01 — Batas integer — PASS
- Perilaku kini: helper `_is_safe_int` menolak bool/fraksional/negatif dan integer JSON raksasa (> 2^53-1, kompatibel SQLite & JS safe integer) dengan 400 bersih pada open/preview/close/catalog/composition/report. Tes: oversized pada preview/close/catalog.

### SEC-02 — Perilaku CSRF pada `post()` — PASS
- Masalah asli: cabang `response.status === 403` setelah `await request()` tidak tercapai karena `request()` melempar error.
- Berkas: `frontend/src/api/client.ts`.
- Perilaku kini: refresh CSRF + retry tepat satu kali hanya untuk penolakan CSRF terkonfirmasi server (403 `FORBIDDEN`); tidak pernah untuk gagal jaringan, origin, atau hasil mutasi ambigu.

### SEC-03 — Rate limiting login — PASS (dipertahankan) / hardening produksi F7 — NOT VERIFIED di F3
- Rate limiting login dipertahankan apa adanya (tidak ada perubahan arsitektur auth). Sisa hardening produksi (HTTPS paksa, Secure cookie terverifikasi di balik proxy, rate-limit persisten lintas proses) tetap syarat F7 dan tidak diklaim selesai di F3.

### SEC-04 — Fixture dev/test eksplisit — PASS
- Opt-in fixture dipertahankan; tidak ada akun development pengguna yang dihapus/diubah. Database fixture dan provisioning akun produksi adalah hal terpisah (produksi tanpa fixture).

## Bukti visual
- K04 form & already-active, K17 delivery terkonfirmasi & uncertain, K18 input tutup, K19 pratinjau akurat & konfirmasi, K20 alasan wajib & hasil pending, O04 katalog, O05 tambah, O06 edit, O07 komposisi terdukung (stok gabungan x8), O08 inventori: `docs/evidence/f3-ui-verifikasi/stitch/` + `docs/evidence/f3/screens/`.
- Entry aksi dashboard & drawer mobile: `docs/evidence/f3-audit/`.
- Tidak diklaim kesetiaan piksel-sempurna tanpa perbandingan visual independen.

## Sisa blokir
1. Re-review independen atas commit koreksi ini + manual UAT (1440/768/390/320, tinggi desktop pendek, username panjang) belum dilakukan — status F3 tetap pending.
2. Push commit koreksi: lihat status push pada `docs/F3_COMPLETION_REPORT.md` (jangan force-push).
3. Kebijakan operasional BUG-10 tetap pending mitra; approval/penyesuaian stok tetap F5.

## Koreksi final F3-R2 — integritas transaksional & pemulihan

Baseline yang direview: `a61bde9b123d7f25fff8fe06a976f3f0e13e154e`. Sembilan dari 13 temuan F3-AUD sebelumnya sudah tertutup pada review statis; R01–R06 menutup celah tersisa tanpa membuka kembali F0–F3 atau memulai F4.

### R01 — Integritas aktivasi paket — PASS
- Reproduksi RED: paket baru terinsert `is_active=1` (`[('paket',1)] != [('paket',0)]`); aktivasi tanpa komposisi diterima (`200 != 400`).
- Akar masalah: `add` menyalin `is_active` dari body; update tidak memeriksa `package_composition`.
- Perbaikan: paket baru selalu draft `is_active=0`; komposisi kanonik komponen internal 5 x 8 boleh ditambahkan ke draft; aktivasi hanya lewat `catalog.update` bila komposisi persis valid, selain itu 400. Daftar kasir menyembunyikan paket legacy aktif tak lengkap tanpa mengubah baris/histori. Stok internal id 5 tetap terproteksi.
- Tes: `test_new_package_is_an_inactive_draft`, `test_composition_can_be_added_to_inactive_draft_only`, `test_missing_canonical_composition_rejects_only_package_activation`, `test_package_update_preserves_history_and_shared_stock_protection`, `test_legacy_active_package_without_canonical_composition_is_hidden_from_cashier`.

### AUD-06 lanjutan — kegagalan commit deferred — PASS
- Tes lama trigger statement dipertahankan. Tes baru membangun FK `package_composition` sebagai `DEFERRABLE INITIALLY DEFERRED` sehingga pelanggaran baru terdeteksi saat COMMIT: respons bukan 200 (503) dan isi `catalog`/`package_composition` persis kembali seperti sebelum untuk jalur catalog-add dan compose.
- Tes: `test_deferred_fk_failure_rolls_back_catalog_and_composition`.

### R02 — Persistensi alasan selisih kas — PASS
- Reproduksi RED gabungan awal `FAILED (failures=7, errors=1)`; skenario HTTP awal juga gagal karena alasan kas-only tidak tersimpan.
- Akar masalah: alasan wajib bila `cash_diff!=0 || phys_diff!=0`, tetapi hanya ditulis ke `stock_discrepancy` ketika `phys_diff!=0`.
- Perbaikan: kolom aditif nullable `duty.cash_diff_reason`; bila `cash_diff!=0` alasan ter-trim disimpan di sana, bila kas cocok tetap `NULL`. Tidak dibuat stock discrepancy palsu. Migrasi tetap `user_version=5` dengan marker eksplisit `duty_f3_r02_marker(revision=1)`; `user_version=6` dicadangkan untuk F4/`rejected_uuid`. Alasan tampil di `history` `/api/state` hanya untuk owner/pemilik duty.
- Tes: `test_close_claims_85_50000_48000_93000_90000_min3000` (stok 85=85, 50000+48000-5000=93000, deposit 90000, `cash_diff=-3000`; verifikasi koneksi DB dibuka ulang), `test_audit_history_authorized_visibility`, `test_close_requires_preview_snapshot_values`, `test_fresh_and_repeated_upgrade_preserve_historical_null`, `test_v5_without_column_upgrades_and_preserves_data`.

### R03 — Hasil mutasi belum pasti — PASS (rekonsiliasi manual untuk non-delivery)
- Reproduksi RED: unit helper belum ada; subset E2E recovery `10 failed, 1 passed`.
- Akar masalah: CatalogPage hanya menandai `uncertain` tetapi tombol/handler tetap dapat mengirim ulang; state terbaca dapat dianggap selesai.
- Perbaikan: payload & identitas asli dibekukan per pemilik di `sessionStorage`; kunci berlaku di handler dan semua kontrol pada Catalog/Open/Delivery/Close, bertahan reload/remount/navigasi, dan tidak dibuka oleh `/api/state` yang sukses. HTTP definitif 4xx (selain 429) membuka kunci; jaringan/5xx/429/respons sukses malformed tetap terkunci. Delivery direkonsiliasi lewat status read-only `POST /api/delivery {action:"status",shift,ref,qty}`; hanya `recorded` untuk tuple persis yang menyelesaikan operasi asli — tuple lama tidak pernah dikirim ke shift baru. Open/close/catalog memakai panel rekonsiliasi manual eksplisit (periksa bukti + atestasi); close menyimpan preview, `preview_expected/preview_stock`, dan idempotency key asli.
- Tes: `frontend/src/tests/e2e/f3-recovery.spec.ts` (17 skenario: commit-lalu-respons-hilang, gagal sebelum commit, state reachable, status gagal/malformed, tanpa duplikat produk/stok, lintas-shift) dan `pendingMutation.test.ts`.
- Keterbatasan tersisa: untuk open/close/catalog tidak ada endpoint status operasi asli pada kontrak F3, sehingga penyelesaian mengandalkan atestasi manual operator (bukan jurnal pending F4). Kunci frontend berada di `sessionStorage` per browser/origin/pemilik; membersihkan data situs dapat menghapus kunci lokal, tetapi server tetap diminta memeriksa bukti sebelum operasi baru.

### R04 — Konsistensi transaksi close/delivery — PASS
- Reproduksi RED: `AssertionError: 200 != 409` pada kedua urutan — close menerima snapshot basi setelah kiriman commit, dan kiriman sesudah close tercommit diterima 200.
- Akar masalah: close membaca stok/duty/penjualan tunai sebelum write pertama dalam transaksi deferred; delivery membaca duty sebelum insert tanpa reservasi awal.
- Perbaikan: close dan delivery penerimaan memakai `BEGIN IMMEDIATE` sebelum snapshot/validasi apa pun, ditambah kunci proses yang sama dalam satu proses server agar antrean HTTP deterministik; snapshot close (`sys_close`, expected, audit) dan insert dicommit atomik sebelum respons sukses. Delivery sesudah close ditolak guard aktif.
- Tes: `test_delivery_committed_before_close_snapshot_rejects_stale_preview` (kiriman commit selama close menunggu -> 409, shift tetap aktif, `sys_close` NULL, stok naik tepat 10) dan `test_close_committed_first_rejects_later_delivery` (close 200 dengan `sys_close/phys_close` benar -> delivery 409, nol baris kiriman baru, stok tidak bergerak). Tes konkuren ref sama yang lama dipertahankan terpisah.

### R05 — Klasifikasi error CSRF eksplisit — PASS
- Reproduksi RED: backend CSRF `Ran 8 — FAILED (failures=7, errors=1)`; frontend `24 tests — 17 failed | 7 passed`.
- Akar masalah: semua 403 diperlakukan sama; client tidak dapat membedakan CSRF pra-mutasi dari RBAC/origin dan tidak terikat pada sesi asal.
- Perbaikan: server mengembalikan `code` + `retryable` (`csrf_failed`, `session_changed`, `forbidden`, `invalid_origin`) dan `session_guard` opaque per sesi pada `/api/csrf-token` dan `/api/session`. Header `X-Session-Guard` yang tidak cocok ditolak sebagai `session_changed` sebelum mutasi. Client hanya refresh+retry satu kali untuk `csrf_failed` bila generation/token/guard masih sama dan refresh menghasilkan token baru dengan guard sama; RBAC/origin/401/429/5xx/jaringan/malformed tidak pernah di-retry.
- Tes: `backend/test_csrf_classification.py` (8 tes: RBAC vs CSRF, origin, guard stabil/rotasi sesi sama, guard salah blokir pre-mutation, login/logout stale) dan `frontend/src/tests/unit/csrf-client.test.ts` (24 tes).

### R06 — Validasi & invariant migrasi — PASS
- Perbaikan: `shift` delivery memakai batas safe-integer dua sisi (bool/fraksi/negatif/raksasa -> 400); `_is_safe_int` juga menolak nilai di bawah -2^53+1. Preview dan close sepakat memakai expected bertanda — `expenses` tidak dibatasi terhadap kas karena tidak ada aturan bisnisnya, sehingga expected negatif valid. `preview_expected`/`preview_stock` wajib pada alur F3 (absen -> 400, mismatch -> 409). Startup server selalu upgrade/validasi DB terpilih sebelum bind. `_validate_v5` memverifikasi SQL ternormalisasi `one_open` dan `delivery_guard`, kolom/marker/view R02, FK/integrity, dan invariant selisih.
- Tes: `test_delivery_status_lookup_and_oversized_shift_validation`, `test_close_requires_confirmed_preview_and_supports_signed_expected`, `test_close_requires_preview_snapshot_values`, `test_v5_rejects_missing_and_dummy_shift_guards`, `test_startup_rejects_existing_v5_without_delivery_guard`, `test_upgrade_recreates_missing_trigger_and_rolls_back_atomically`.

### Regresi akhir F3-R2 (isolated synthetic DB/server, retries=0)

| Suite | Hasil |
|---|---|
| Backend unittest penuh (`test_migration`, `test_shift`, `test_shift_open`, `test_shift_close`, `test_shift_close_r02`, `test_catalog_inventory`, `test_csrf_classification`, `test_dashboard`, `test_f1_preflight`) | **100/100 OK** (161.970s) |
| F1 integration runner | **59/59, ALL TESTS PASSED** |
| Defensive preflight (termasuk dalam 100 backend di atas) | PASS |
| TypeScript / ESLint | PASS 0 |
| Vitest | **99/99** (11 berkas) |
| Production build | PASS (62 modul; logo ter-bundle) |
| Playwright penuh `CIHUY_E2E_PORT=54174 --workers=1 --retries=0` | **98/98 passed** |
| OpenAPI YAML + validasi semantik | PASS |

Status tetap **F3 IMPLEMENTATION COMPLETE — PENDING INDEPENDENT RE-REVIEW AND MANUAL UAT**. F3 tidak dinyatakan diterima, F4 tidak dimulai, BUG-10 tetap pending mitra, dan hardening produksi SEC-03 tetap F7.

## Addendum F3-UAT-R — manual UAT pengguna (36 PASS, 0 FAIL, 4 NOT TESTED)

Manual UAT pengguna atas baseline F3-R2 tidak menemukan FAIL fungsional. Koreksi lanjutan (detail penuh di `docs/F3_MANUAL_UAT_REPORT.md`):

- F3-UAT-01/03: satu solusi CurrencyInput bersama — prefix Rp visual non-editable di luar nilai, format ribuan langsung saat mengetik dengan caret berbasis digit, paste strict, desimal/unsafe/negatif-terlarang ditolak tanpa konversi diam-diam, kosong dibedakan dari nol.
- F3-UAT-02: NumericField berlabel kosong tidak lagi me-render label/asterisk yatim; tepat satu marker per label wajib pada semua form F3.
- F3-UAT-04: grid komposisi paket responsif (1 kolom mobile, 2 kolom tablet, porsi minmax desktop) dengan min-w-0/w-full; daftar komposisi memakai nama produk nyata.
- Residual R03: penyelesaian manual mensyaratkan bukti berhasil yang konklusif dan cocok (panel dan handler); delivery `not_recorded` memiliki jalur kirim-ulang tuple asli eksplisit dengan verifikasi ulang shift/pemilik dan perlindungan idempotensi server; kegagalan sessionStorage membatalkan pengiriman sebelum mutasi. Keterbatasan lintas-tab sessionStorage tetap dinyatakan terbuka.
- Insiden login 401 pada satu browser (berhasil di browser lain) dicatat sebagai insiden lingkungan dengan akar penyebab tidak terkonfirmasi; logika autentikasi tidak diubah.

Regresi otomatis koreksi ini: backend **100/100**, F1 **59/59**, Vitest **105/105**, Playwright **106/106**, typecheck/lint/build PASS. Status manual empat skenario NOT TESTED tetap NOT TESTED sampai retest pengguna. Status keseluruhan: **F3 MANUAL UAT FUNCTIONAL FLOWS PASSED — TARGETED CORRECTIONS PENDING USER RETEST AND FINAL ACCEPTANCE**.
