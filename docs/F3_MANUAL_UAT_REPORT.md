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

Tidak ada perubahan backend, skema, autentikasi, atau endpoint pada koreksi ini.

## 8. Regresi otomatis

Dijalankan pada DB sintetis terisolasi dan server uji milik tes (bukan port UAT manual 5174/8781, bukan DB pengembangan/pengguna/Android):

| Suite | Perintah | Exit | Hasil |
|---|---|---:|---|
| Backend unittest penuh (migration, shift, open, close, close R02, catalog, CSRF, dashboard, preflight defensif) | `python -m unittest backend.test_migration backend.test_shift backend.test_shift_open backend.test_shift_close backend.test_shift_close_r02 backend.test_catalog_inventory backend.test_csrf_classification backend.test_dashboard backend.test_f1_preflight` | 0 | **100/100 OK** (89.938s) |
| F1 integration runner | `python backend/f1_integration_test.py` | 0 | **Total: 59, Failures: 0 — ALL TESTS PASSED** |
| TypeScript | `npm run typecheck` | 0 | PASS |
| ESLint | `npm run lint` | 0 | PASS |
| Vitest | `npm test -- --run` | 0 | **105/105** (11 berkas) |
| Production build | `npm run build` | 0 | PASS |
| Playwright penuh | `CIHUY_E2E_PORT=54174 npx playwright test --workers=1 --retries=0` | 0 | **106/106 passed** |

Tidak ada tes yang di-skip. Status pada tabel ini adalah status otomatis dan terpisah dari status manual pengguna pada Bagian 1 dan 5.

## 9. Sisa dan tindak lanjut

1. Retest manual pengguna atas F3-UAT-01..04, residual R03, dan UAT-NT-01..04.
2. Keterbatasan sessionStorage lintas tab/browser tetap dinyatakan di atas.
3. BUG-10 tetap pending approval mitra. SEC-03 tetap hardening produksi F7.
4. F3 belum dinyatakan diterima; F4 tidak dimulai.
