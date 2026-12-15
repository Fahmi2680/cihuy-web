# Laporan Manual UAT F3 dan Koreksi F3-UAT-R

Status: **F3 MANUAL UAT FUNCTIONAL FLOWS PASSED — TARGETED CORRECTIONS PENDING USER RETEST AND FINAL ACCEPTANCE**

Baseline kode yang di-UAT manual: `927b45e9e9dcfbf1eb363ceb1b0c97fef09f765f` (branch `feature/f3`). Laporan ini memisahkan status manual pengguna dari verifikasi otomatis; tes otomatis tidak mengubah status manual NOT TESTED menjadi PASS.

## 1. Hasil manual UAT pengguna

Hasil yang dilaporkan pengguna: **36 PASS, 0 FAIL, 4 NOT TESTED** dari 40 skenario. Tidak ada FAIL fungsional.

| Modul | Hasil manual pengguna |
|---|---|
| Authentication/dashboard | 5/5 PASS |
| Shift/delivery | 5/5 PASS |
| Close/discrepancy | 7/7 PASS |
| Catalog | 6/6 PASS |
| Owner operational shift | 5/5 PASS |
| Responsive/navigation | 7/8 PASS (1 NOT TESTED: nama akun panjang) |
| Recovery/scope | 1/4 PASS (3 NOT TESTED: /api/state gagal, unknown outcome, reload) |
| **Total** | **36 PASS, 0 FAIL, 4 NOT TESTED** |

Rekonsiliasi 40 skenario (penomoran diringkas per modul; redaksi item per item adalah catatan UAT pengguna):

| Rentang | Modul | Status manual |
|---|---|---|
| AUTH-01..05 | Authentication/dashboard | PASS |
| SHIFT-01..05 | Shift/delivery | PASS |
| CLOSE-01..07 | Close/discrepancy | PASS |
| CAT-01..06 | Catalog | PASS |
| OWNER-01..05 | Owner operational shift | PASS |
| RESP-01..07 | Responsive/navigation | PASS |
| RESP-08 (UAT-NT-01) | Nama akun panjang tanpa overflow | NOT TESTED |
| REC-01 | Recovery/scope teruji pengguna | PASS |
| REC-02 (UAT-NT-02) | /api/state gagal bukan berarti tidak ada shift | NOT TESTED |
| REC-03 (UAT-NT-03) | Outcome tidak dikenal mengunci form & payload asli | NOT TESTED |
| REC-04 (UAT-NT-04) | Reload tab mempertahankan pending | NOT TESTED |

## 2. Insiden lingkungan login (bukan temuan fungsional)

Selama UAT manual awal, satu browser menerima HTTP 401 pada login; pengguna berhasil masuk dengan browser lain. Penyebab persis **tidak terkonfirmasi**. Insiden ini dicatat sebagai insiden lingkungan UAT yang telah teratasi (resolved, unconfirmed root cause). Tidak ada perubahan logika autentikasi atau kata sandi fixture atas bukti ini.

## 3. Temuan F3-UAT-01..04 dan koreksi

### F3-UAT-01 & F3-UAT-03 — Input rupiah bersama — TERKOREKSI (menunggu retest manual)
- Masalah: format hanya saat blur, prefix Rp dapat diedit/dihapus, menambah digit pada Rp5.000 menghasilkan Rp5.0000, pengetikan valid dapat memicu pesan tidak valid.
- Akar masalah: NumericField menyimpan draft mentah dan hanya memformat dari nilai pada blur; Rp adalah bagian dari nilai input.
- Perbaikan: CurrencyInput memakai mode currency pada NumericField yang sama. Prefix Rp adalah elemen visual non-editable di luar nilai input. Pengetikan langsung dikelompokkan ribuan gaya Indonesia (5 → 5, 5000 → 5.000, 50000 → 50.000), nilai yang diteruskan ke API tetap integer mentah. Caret dipertahankan berdasarkan jumlah digit sebelum caret. Paste angka polos dan Rupiah terformat valid diterima; desimal/malformed (12.34, 1,5), negatif (bila min melarang), dan integer tidak aman ditolak sebagai invalid tanpa konversi diam-diam. Kosong dibedakan dari nol. Suntingan satu karakter dari tampilan terformat dinormalisasi dari urutan digitnya (menambah 0 pada 5.000 menjadi 50.000), sedangkan paste tetap strict.
- Tes: unit `angka.test.tsx` (live-format, paste valid/malformed, nol vs kosong, unsafe) dan E2E `f3-manual-uat.spec.ts` (mengetik nyata, ArrowLeft+insert, Backspace, Ctrl+A, insertText paste valid & desimal invalid, validity API).

### F3-UAT-02 — Marker wajib ganda — TERKOREKSI (menunggu retest manual)
- Masalah: asterisk pada label FormField dan asterisk yatim dari NumericField berlabel kosong.
- Akar masalah: NumericField selalu me-render elemen label; bila label kosong, isinya hanya marker required.
- Perbaikan: NumericField kini hanya me-render label bila teks label tidak kosong. TextInput sudah berperilaku sama. FormField memberi tepat satu marker; atribut required dan aria-label/testid dipertahankan.
- Tes: unit marker tunggal/label kosong; E2E pada form buka shift (4 label) dan katalog+komposisi (6 label) memastikan tepat satu asterisk per label wajib dan nol asterisk yatim.

### F3-UAT-04 — Tata letak form komposisi paket — TERKOREKSI (menunggu retest manual)
- Masalah: kontrol Paket/Komponen/Jumlah bertumpuk dengan dropdown melebar melewati sel grid, label tidak sejajar, tombol wrap janggal, dan daftar memakai Paket #ID.
- Akar masalah: grid memakai `sm:grid-cols-4` tanpa min-width:0 pada sel; select tidak dibatasi lebar sel; daftar tidak memetakan nama produk.
- Perbaikan: grid menjadi 1 kolom mobile, 2 kolom tablet (`sm`), dan `xl` dengan porsi minmax(0,...) untuk paket/komponen/jumlah plus kolom tombol auto. Select dan wrapper memakai w-full/min-w-0. Tombol w-full pada mobile/tablet dan nowrap pada desktop. Daftar komposisi dan ringkasan pending kini memakai nama produk nyata dari data katalog (fallback ID hanya bila nama tidak ada); ID tetap internal untuk API. Aturan komponen 5 x 8, draft paket, validasi aktivasi, dan proteksi stok internal tidak berubah.
- Tes: E2E komposisi pada 1440/1024/768/390/320 memastikan kontrol di dalam viewport, tanpa overflow horizontal, daftar menampilkan nama panjang nyata.

## 4. Residual R03 — pemulihan hasil belum pasti

Koreksi atas keterbatasan yang ditemukan re-review independen:

- Panel rekonsiliasi kini hanya mengaktifkan penyelesaian bila bukti berhasil dimuat, tidak gagal, konklusif (expected outcome bukan null), dan pilihan operator sama dengan bukti. Handler penyelesaian di Open/Close/Catalog memvalidasi syarat yang sama (bukan hanya properti disabled tombol).
- Tanpa bukti, bukti gagal, atau bukti tidak konklusif (mis. shift operator lain), penyelesaian tetap disabled dan kunci tetap aktif.
- Delivery `not_recorded` kini memiliki jalur aman eksplisit: tombol "Kirim ulang tuple asli yang sama" hanya tampil setelah status server menyatakan belum tercatat. Handler memverifikasi ulang pemilik sesi dan shift asli masih menjadi shift aktif milik operator yang sama; tuple lama tidak pernah dikirim ke shift baru. Pengiriman ulang adalah tindakan manual eksplisit (bukan retry otomatis) dan dilindungi idempotensi server (shift, ref) sehingga tidak dapat menggandakan gerakan stok.
- Kegagalan sessionStorage kini ditandai `storageFailed`; halaman membatalkan pengiriman sebelum mutasi apa pun dilakukan daripada melanjutkan tanpa pengaman reload. Tes unit membuktikan penandaan; tes browser membuktikan kunci lintas reload.
- Tidak ada jurnal pending F4 yang diimplementasikan.

Keterbatasan tersisa yang tidak disembunyikan:

- Kunci pending disimpan di sessionStorage per tab/browser. Tab baru atau browser lain tidak otomatis mewarisi kunci; menutup tab kehilangan pengaman reload tersebut. Keterbatasan lintas-tab/lintas-browser ini tetap ada pada scope F3.
- Untuk open/close/catalog tidak ada endpoint status operasi asli, sehingga bukti berupa keadaan server yang cocok (slot/shift aktif, daftar katalog) plus atestasi operator; ini bukan bukti kriptografis identitas operasi. Bila bukti tidak konklusif, form tetap terkunci (fail-closed).

## 5. Empat skenario NOT TESTED — verifikasi otomatis

Status manual tetap **NOT TESTED** sampai pengguna me-retest. Verifikasi otomatis berikut adalah bukti terpisah:

| ID | Skenario | Bukti otomatis |
|---|---|---|
| UAT-NT-01 | Nama akun panjang tanpa overflow/clipping/navigasi rusak | `f3-ui01.spec.ts` nama panjang 4 lebar + `f3-manual-uat.spec.ts` lima lebar (1440/1024/768/390/320) dengan drawer dan logout desktop pendek |
| UAT-NT-02 | /api/state gagal bukan berarti tidak ada shift | `f3-audit.spec.ts` (route /api/state di-abort → "Status shift tidak dapat dimuat", formulir tidak ada) |
| UAT-NT-03 | Outcome tidak dikenal mengunci form dan payload asli | `f3-recovery.spec.ts` (commit-lalu-hilang, abort, malformed) + `f3-manual-uat.spec.ts` (tanpa bukti/bukti gagal tetap disabled; delivery not_recorded) |
| UAT-NT-04 | Reload tab sama mempertahankan pending | `f3-recovery.spec.ts` reload delivery/open/close/catalog + `f3-manual-uat.spec.ts` reload delivery & open |

## 6. Bukti visual koreksi

Direktori baru `docs/evidence/f3-manual-uat/corrections/` (bukti historis tidak ditimpa):

- `open-shift-currency-1440x900.png`, `close-shift-currency-1440x900.png` — prefix Rp tetap dan format ribuan langsung.
- `catalog-composition-{1440x900,1024x600,768x1024,390x844,320x640}.png` — komposisi dengan nama paket panjang.
- `long-account-{1440x900,1024x600,768x1024,390x844,320x640}.png` — nama akun panjang.
- `recovery-evidence-failed-1440x900.png` — panel terkunci saat bukti gagal.

## 7. Berkas yang dikoreksi

Frontend: `components/ui/NumericField.tsx`, `CurrencyInput.tsx`, `FormField.tsx`, `features/f3/pendingMutation.ts`, `PendingMutationPanel.tsx`, `features/shifts/OpenShiftPage.tsx`, `features/cashier/DeliveryPage.tsx`, `features/cashier/CloseShiftPage.tsx`, `features/owner/CatalogPage.tsx`. Tes: `tests/unit/angka.test.tsx`, `features/f3/pendingMutation.test.ts`, `tests/e2e/f3-manual-uat.spec.ts`, penyesuaian assertion nilai currency/nama komposisi pada `f3-evidence-flow.spec.ts` dan `f3-recovery.spec.ts`.

Tidak ada perubahan backend, skema, autentikasi, atau endpoint pada koreksi putaran ini.

Koreksi F3-FINAL pada Bagian 9 terpisah dari putaran ini: `backend/server.py`, `backend/database.py`, `frontend/src/api/client.ts`, `frontend/src/components/ui/IntegerInput.tsx`, `frontend/src/components/ui/NumericField.tsx`, `frontend/src/features/auth/LoginPage.tsx`, `frontend/src/features/cashier/DeliveryPage.tsx`, `frontend/src/features/owner/InventoryPage.tsx`, `frontend/src/features/f3/stockMovement.ts`, `start-backend.ps1`, `start-frontend.ps1`, `start-uat.ps1`, `.gitignore`, `README.md`, dan tes baru. Bukti screenshot historis di `docs/evidence/` dipertahankan; jalankan bukti baru ke `docs/evidence/f3-final/`.

## 8. Regresi otomatis

Dijalankan pada DB sintetis terisolasi dan server uji milik tes (bukan port UAT manual 5174/8781, bukan DB pengembangan/pengguna/Android):

| Suite | Perintah | Exit | Hasil |
|---|---|---:|---|
| Backend unittest penuh (migration, shift, open, close, close R02, catalog, CSRF, dashboard, preflight defensif) | `python -m unittest backend.test_migration backend.test_shift backend.test_shift_open backend.test_shift_close backend.test_shift_close_r02 backend.test_catalog_inventory backend.test_csrf_classification backend.test_dashboard backend.test_f1_preflight` | 0 | **100/100 OK** (89.938s) |
| F1 integration runner | `python backend/f1_integration_test.py` | 0 | **Total: 59, Failures: 0 — ALL TESTS PASSED** |
| TypeScript | `npm run typecheck` | 0 | PASS |
| ESLint | `npm run lint` | 0 | PASS |
| Vitest | `npm test -- --run` | 0 | **113/113** (12 berkas, termasuk `f3-stale-session.test.ts` dan `angka.test.tsx` baru) |
| Production build | `npm run build` | 0 | PASS |
| Playwright penuh | `npx playwright test --retries=0` | 0 | **111/111 passed** (termasuk `f3-integer-zero.spec.ts` dan `f3-stale-session-ui.spec.ts` baru; assertion label inventori pada `f3-evidence-flow.spec.ts` diselaraskan ke label F3-UAT-07) |

Tidak ada tes yang di-skip. Status pada tabel ini adalah status otomatis dan terpisah dari status manual pengguna pada Bagian 1 dan 5.

## 9. Temuan F3-UAT-05..07 dan DEV-01 (koreksi terpasang, menunggu retest manual)

Koreksi berikut diterapkan setelah hasil retest 13/14 pada Bagian 1. Status otomatis dan bukti sumber disebutkan; status manual pengguna tetap belakangan sampai pengguna melakukan retest.

### F3-UAT-05 — Pemulihan login sesi lama

- `backend/server.py`: `/api/csrf-token` kini memperlihatkan bootstrap anonim (`200`, `preauth: true`, cookie `csrf_preauth` baru, cookie sesi tidak valid dibersihkan) bila cookie sesi sudah kedaluwarsa/dicabut/tidak diketahui, alih-alih `401`. `/api/session` tetap `401` dengan `code: "bootstrap_stale"` agar klien tidak menamai kenyataan ini sebagai kata sandi salah.
- `frontend/src/api/client.ts`: `login()` melakukan satu kali bootstrap anonim lalu ulang kredensial yang sama bila respons `401` beraksi `bootstrap_stale`; tidak ada retry mutasi ambigu. `classifyApiError` membedakan `bootstrap_stale` dari sesi biasa.
- `frontend/src/features/auth/LoginPage.tsx`: pesan "Sesi lama tidak berlaku..." hanya muncul bila kode server `bootstrap_stale`; kegagalan kredensial yang sebenarnya tetap menampilkan "Username atau kata sandi tidak sesuai...".
- `frontend/src/tests/unit/f3-stale-session.test.ts` dan `tests/e2e/f3-stale-session-ui.spec.ts`: menyediakan sesi kedaluwarsa, dicabut, tidak diketahui, dan lintas-basis data; UI memastikan login berhasil tanpa menghapus cookie manual.
- Perilaku dipertahankan: guard sesi, generasi auth, cek Origin, RBAC, HttpOnly/SameSite/Secure, CSRF terikat sesi untuk mutasi terautentikasi, dan penyimpanan mutasi pending. Tidak ada kata sandi fixture diubah dan database tidak direset.

### F3-UAT-06 — Nol depan input integer

- `frontend/src/components/ui/NumericField.tsx` + `IntegerInput.tsx`: `stripLeadingZeros` menormalkan draf integer saat mengetik (0 → 1, 0 → 25, 0 → 100) tanpa mengubah caret; nol tunggal tetap valid dan tetap berbeda dari input kosong.
- Diterapkan ke jumlah incoming stock, stok fisik buka/tutup, jumlah pengiriman, dan komposisi paket. Kurangan, fraksi, karakter tidak sah, dan integer tak aman ditolak tanpa koersi; validasi min/max/required per bidang tetap.
- `tests/e2e/f3-integer-zero.spec.ts` menguji pengetikan nyata (bukan `fill()`) pada 1440/768/390/320, termasuk Backspace, Ctrl+A, paste, dan penolakan "2.5".

### F3-UAT-07 — Label gerakan stok

- `frontend/src/features/f3/stockMovement.ts` memetakan `awal` → "Stok awal", `masuk` → "Masuk", `keluar` → "Keluar", `penyesuaian` → "Penyesuaian"; tipe tak dikenal menjadi "Tidak diketahui" (bukan "Keluar").
- Diterapkan pada Delivery dan Owner Inventory. Rekaman stok, kuantitas, riwayat, dan perhitungan stok tidak diubah.

### DEV-01 — Otomasi startup UAT

- `start-uat.ps1` (perintah utama), `start-backend.ps1`, `start-frontend.ps1`. Konfigurasi UAT: backend 8781/CIHUY_DEV_MODE=true/CIHUY_TEST_MODE=false/allowed origins 5174, frontend 5174 menuju `http://127.0.0.1:8781`.
- Skrip memecahkan path relatif terhadap lokasi skrip, bekerja di PowerShell 5.1, membuka terminal terpisah, memverifikasi kesiapan backend sebelum frontend, memeriksa port 8781/5174 tanpa mematikan proses lain, dan melaporkan dependensi Python/Node/npm yang hilang.
- Database: pilihan eksplisit via `-Database`, pembuatan baru hanya lewat `-InitDatabase`, pemilihan eksplisit bila ada lebih dari satu database UAT, jalur di bawah `.local/uat/` (disetujui backend), dan tidak pernah reset/menghapus/menimpa database. Pilihan disimpan di `.f3-uat.config.json` yang diabaikan Git. `-Stop` mematikan proses yang dilacak. `.local/uat` ditambahkan ke akar database yang disetujui.
- Dokumentasi penggunaan di README.md dan laporan ini. Pengujian skrip: syntax parse PowerShell, `-CheckMode`, dan hidup-matikan UAT pada port terisolasi 8791/5177 (backend dan frontend terjaga, login owner berhasil dengan fixture uji). Port UAT default 8781/5174 tidak diuji live karena backend pengguna sedang berjalan di 8781 dan skrip diminta tidak mengganggu proses pengguna.

Keterbatasan yang tetap: pemulihan F3 scope tab browser yang sama melalui sessionStorage; pemulihan lintas browser tidak dijamin. UAT-05..07 dan DEV-01 belum punya retest manual pengguna.

## 10. Sisa dan tindak lanjut

1. Retest manual pengguna atas F3-UAT-01..04, residual R03, dan UAT-NT-01..04.
2. Retest manual pengguna atas UAT-05, UAT-06, UAT-07, dan DEV-01 (termasuk `.\start-uat.ps1` dengan port default 8781/5174 setelah backend berjalan di 8781 dihentikan).
3. Keterbatasan sessionStorage lintas tab/browser tetap dinyatakan di atas.
4. BUG-10 tetap pending approval mitra. SEC-03 tetap hardening produksi F7.
5. F3 belum dinyatakan diterima; F4 tidak dimulai.

## 11. F3-ENH-01 dan residual DEV-01 (menunggu retest manual)

Hasil manual sebelumnya dipertahankan persis (initial 36/40 PASS; final targeted 13/14 PASS; 0 FAIL; NT-01 tetap manual NOT TESTED; UAT-01..04 dan NT-02..04/R03-A/B tetap closed/PASS). Koreksi berikut terpasang setelah baseline `147ddf1` dengan bukti otomatis terpisah:

- **F3-ENH-01 nomor kiriman otomatis**: `POST /api/delivery-reference` mengalokasikan `KRM-DDMMYYYY-NN` (Asia/Jakarta, per branch PLAJU per hari, lintas shift, 01→99→100) secara atomik dan idempoten per `operation_id` yang terikat operator+shift asli. DeliveryPage menampilkan nomor read-only ("Nomor kiriman dibuat otomatis oleh sistem."), memblokir submit saat alokasi gagal, dan hanya mengambil nomor berikutnya setelah kiriman sebelumnya selesai. Draf belum diserahkan mengikuti tanggal bisnis baru; tuple pending uncertain mempertahankan referensi asli lintas tengah malam. Referensi historis dan `@open` tidak diubah. Detail: `docs/F3_DELIVERY_REFERENCE_REPORT.md`.
- **DEV-01 residual startup**: resume eksplisit database UAT manual `.local/test/f3-uat-*.sqlite` via `-Database`, atau impor aman via `-ImportDatabase` (online backup read-only + integrity_check, asli tidak diubah); urutan backend→frontend→proxy dengan allowed origins/proxy turunan port terpilih; `-Stop` hanya mematikan pohon proses terverifikasi identitas (PID+nama+waktu mulai) dan memverifikasi port bebas. Ctrl+C pada orkestrator hanya menghentikan pemantauan dan mempertahankan file PID untuk `-Stop` berikutnya.

Regresi ENH-01: backend **108/108**, F1 **59/59**, Vitest **118/118**, typecheck/lint/build **0**, Playwright penuh retries=0 **113/113**. Bukti screenshot baru di `docs/evidence/f3-enh01/`; bukti historis tidak ditimpa. Keterbatasan sessionStorage lintas tab/browser tetap berlaku dan tidak dinyatakan selesai hanya karena nomor kini persisten di server. Retest manual ENH-01/DEV-01 residual tetap pending pengguna.
