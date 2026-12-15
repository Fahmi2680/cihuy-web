# Laporan F3 — Preflight, Implementasi Backend F3-A/B/C, UI F3-D/E, dan Status Checkpoint

Status: **F3 IMPLEMENTATION COMPLETE — PENDING INDEPENDENT REVIEW AND MANUAL UAT**.

## Ringkasan Eksekutif

Prasyarat F3 **PASS**: frontend lolos penuh (E2E 75/75, unit 70/70, typecheck/lint/build 0) dan keamanan backend lolos (F1 runner 59/59, tes defensif 14/14, dashboard 7/7).

Implementasi backend **F3-A/B/C selesai & diuji**: migrasi v4.1 (`stock_discrepancy`, 14 kolom), `/api/open`, `/api/delivery`, `/api/preview-close`, `/api/close` (rekam selisih pending tanpa menimpa stok), `/api/catalog`, `/api/package-composition`, `/api/stock-movement`, `/api/stock-discrepancy` (list). Total backend **61/61 PASS**, termasuk 17 tes pembukaan shift, 6 tes close/delivery, 6 tes katalog, 7 tes dashboard, 14 tes preflight defensif, dan 5 tes migrasi v4→v5/idempoten. F3-D (UI React/Stitch + integrasi dashboard) dan F3-E (regresi penuh + verifikasi browser) SELESAI: 5 halaman + 6 tes bukti browser (termasuk K20 pending list) + 10 tes F3-UI-01 di 4 lebar × 2 peran. Regresi penuh: E2E 75/75, backend 61/61, F1 59/59, Vitest 70/70, typecheck/lint/build 0. F4–F8 tidak diizinkan. BUG-10 kebijakan tetap menunggu approval mitra; tanpa penyesuaian stok otomatis; bukan persetujuan produksi.

## 1. Hasil Manual F2 (Diterima Pengguna)

- 12 temuan manual F2 semua ditutup.
- F2-UI-07: Keluar Owner dan Keluar Kasir terlihat tanpa gulir pada desktop 1440×900, 1366×768, 1280×720, 1024×600; drawer logout mobile 390×320 preserved; konfirmasi dan batal Keluar terverifikasi manual.
- Bukti sebelum/sesudah: 24 PNG di `docs/evidence/f2-manual-uat/screenshots/f2-ui07/{before,after}/`.
- F2-Completion-Report: gate F2 PASS. F3 masih belum diizinkan (belum ada verifikasi preflight yang hilang).

## 2. Baseline Frontend (Saat Ini)

| Tes | Perintah | Keluaran aktual | Status |
|---|---|---|---|
| TypeScript typecheck | `npm run typecheck` (`tsc -b --noEmit`) | 0 | PASS |
| ESLint | `npm run lint` (`eslint src --ext .ts,.tsx --max-warnings 0`) | 0 | PASS |
| Vitest full unit suite | `npm test -- --run` | 0 | PASS 70/70 (9 berkas) |
| Build produksi | `npm run build` | 0 | PASS 60 modul, `index-P2iwXs0f.js` 354.21 kB |
| E2E Playwright penuh | `CIHUY_E2E_PORT=54173 CIHUY_E2E_SCREEN_DIR=... npm run test:e2e -- --workers=1` | 0 | PASS 75/75 |
| F2 UI-07 visual | `f2-ui07-live.spec.ts` | 10/10 | PASS (8 desktop + 2 drawer) |
| F3-UI-01 greeting | `f3-ui01.spec.ts` | 10/10 | PASS (2 peran × 4 lebar + 2 nama panjang) |
| Bukti F3 state | `f3-evidence-flow.spec.ts` | 6/6 | PASS (termasuk K20 pending list) |
| Aksesibilitas login | `manual-login.spec.ts` | 4/4 | PASS |
| Suar (deep link/login) | `smoke.spec.ts` | 1/1 | PASS |

Catatan penting: tes screenshot lama asli (`screenshot.spec.ts`) dipasang ulang untuk memakai harness fixture yang sama (`support.ts`) dan port tes tersendiri `CIHUY_E2E_SCREEN_DIR`. Ini bukan penurunan; refactor ini diperlukan karena tes asli pakai port 5173 server pengguna dan kredensial fixture tidak ada di database development.

## 3. Gate Keamanan Backend — Rekonsiliasi 59 vs 31

### A. Runner aktual F1 — PASS 59/59

Perintah: `python backend/f1_integration_test.py`
Keluaran: `Total: 59, Failures: 0` / `ALL TESTS PASSED`.

Cakupan yang diuji aktual:
- CSRF pre-autentikasi: anonim mengasilkan token, konteks server-issued diterima, token arbitrari ditolak, token kadaluarsa/konsumsi ditolak, token konteks lain ditolak.
- Origin: invalid dan missing ditolak pada login.
- Login/Kasir: generic pesan 401 tanpa enumerasi pengguna, malformed input 400, missing CSRF 403.
- Sesi: validasi 200, cookie hilang/invalid/kadaluarsa/dicabut 401, logout 200 dan cookie dihapus, rotasi sesi login baru.
- CSRF sesi: valid diterima, invalid 403, sesi lama ditolak.
- RBAC: kasir 403 pada operasi owner-only; owner 501 (not implemented) bukan 403.
- Operasi bisnis F1 tidak diizinkan: semua 501.
- Isolasi dua server/dua database: port terpisah, DB terpisah, kasir aktif di satu server.
- Jalur basis data: jalur Android dan forbidden ditolak; jalur dev diterima; konfigurasi hilang ValueError.
- Akun fixture: hanya dev/test, development database tidak disentuh.
- Rate limiting login: 429.
- Cookie: HttpOnly, SameSite=Lax, Path=/; Secure tidak ada di dev lokal, Secure di jalur produksi (verifikasi kode).

### B. Runner regresi F2 — PASS 31/31

Perintah: `python3 backend/f1_integration_test.py` pada salinan historis (`cihuy-web/backend/f1_integration_test.py`).
Keluaran: `Total: 59, Failures: 0`. Laporan F2 menyebutnya sebagai 31 tes backend, tetapi run aktual menunjukkan file tersebut tetap berisi 59 pernyataan.

**Perbedaan aktual:** tidak ada perbedaan dalam hasil tes. 59 skenario protokoler berjalan dalam satu runner yang sama. Selisih 59 vs 31 adalah **label laporan yang salah di F2_COMPLETION_REPORT.md**, bukan perbedaan cakupan sebenarnya. Hal ini belum dicover secara menyeluruh oleh tes browser (gap yang dilaporkan F2), yang sesuai dengan dokumentasi.

### C. Tes Tambahan Saya — 13/13 PASS (setelah koreksi)

`backend/test_f1_preflight.py` adalah regresi defensif (bukan pengganti runner F1). Memulai backend sendiri pada port 0 dengan DB `tempfile` di `.local/test/`, tanpa menyentuh server pengguna.

Dua kegagalan awal telah diperbaiki dan kini lolos:
- Fixture accounts: default dev mode di `schema.py`/`server.py` diubah ke "false"; opt-in eksplisit dev/test. Tes `test_unconfigured_mode_has_no_fixture_accounts`, `test_explicit_non_dev_has_no_fixture_accounts`, `test_explicit_test_mode_creates_fixture_accounts`, `test_explicit_dev_mode_creates_fixture_accounts` lolos.
- Cookie atribut: `secure_attr` diubah dari `" Secure"` menjadi `"; Secure"` dan clear cookie memakai `Max-Age=0`; tes `test_cookie_attributes_in_non_dev_mode` lolos.

| Tes | Hasil |
|---|---|
| Explicit dev/test mode (4 kasus) | PASS |
| Preauth expiry enforced at login | PASS |
| Distinct pre-auth contexts | PASS |
| Second login revokes previous session | PASS |
| Rejected logout preserves session | PASS |
| Loopback isolated port / rejected mutation | PASS |
| Login requires preauth | PASS |
| Invalid input/JSON after genuine bootstrap | PASS |
| Cookie attributes in non-dev mode | PASS |

**Kesimpulan gate preflight B/C: PASS.** F3 dibuka untuk implementasi backend.

## 4. Kontrak dan Desain F3 (Sumber Baca Saja)

Sumber yang diperiksa tanpa modifikasi:
- Android `central/service.py` dan aset SQL (`shift.sql`, `ledger.sql`, `delivery.sql`, `mvp.sql`) — perilaku referensi saja.
- `OPENAPI.yaml`: `/api/open`, `/api/delivery`, `/api/preview-close`, `/api/close`, `/api/catalog`, `/api/package-composition`, `/api/report`, `/api/stock-movement`, serta skema `OpenShiftRequest`, `CloseShiftRequest`, `PreviewCloseRequest`, `CatalogRequest`, `PackageCompositionRequest`.
- `API_CONTRACT.md`: EP-004 sampai EP-015, validasi `ref`, `slot` Pagi/Sore, `qty` ≥1, `shift` milik kasir, `expected = float_cash + cash_sales - expenses`, QRIS tidak masuk kas fisik.
- `DATABASE_DESIGN.md`: `stock_discrepancy` PROPOSED v4.1 untuk BUG-10 (id, duty_id, sys_stock_at_audit, phys_stock_at_audit, diff, reason, reporter, reported_at, check_status, checker, checked_at, decision_reason, correction_ref_id, idempotency_key).
- `IMPLEMENTATION_PLAN.md`: SCR-K-04, SCR-K-17, SCR-K-18, SCR-K-19, SCR-K-20, SCR-O-04–O-08, v4.1 dan v4.2 PROPOSED test fixtures only.
- 10 desain Stitch: `k_04`, `k_17`, `k_18`, `k_19`, `k_20`, `o_04`, `o_05`, `o_06`, `o_07`, `o_08`.

**Backend F3-A/B/C telah diimplementasi dan diuji** (lihat §5). UI React/Stitch F3-D dan integrasi dashboard masih berjalan. Migrasi v4.1 (discrepancy) diterapkan; v4.2 (rejected_uuid) tetap ditunda sebelum F4 sesuai rencana.

## 5. Implementasi Backend F3-A/B/C (Selesai & Diuji)

### 5.1 Migrasi v4.1 — `backend/schema.py`
- Tabel `stock_discrepancy` (14 kolom), FK `duty_id`, `idempotency_key UNIQUE`, `check_status default 'pending'`.
- Transactional, idempotent (`CREATE TABLE IF NOT EXISTS`), non-merusak, FK enforced, `user_version` 4→5. Fresh→v5, v4→v4.1→v5, v5→no-op. Terverifikasi.

### 5.2 `/api/open` (F3-A) — `backend/server.py`
- `{slot, incoming, physical, float_cash}` non-negatif int, slot Pagi/Sore; `sys_open = stock() + incoming`; satu shift aktif (trigger `one_open` + 409). Tes: buka aktif (physical 0 diterima), tolak shift kedua 409 (termasuk owner), slot/negatif 400, auth/CSRF 401/403, konkurensi 8 thread → 1 berhasil + 7×409.

### 5.3 `/api/delivery` (F3-B) — `backend/server.py`
- `{shift, qty 1–1000000, ref 1–48}`; shift aktif milik operator. Ref unik per (duty_id, ref): qty sama idempotent, qty berbeda 409. Satu gerakan stok via `stock_movement` + tabel `delivery`. Tes: 85+40=125, duplikat tidak menambah stok, qty/ref invalid 400, shift tertutup/lain 409.

### 5.4 `/api/preview-close` dan `/api/close` (F3-B) — `backend/server.py`
- Preview `{shift, expenses?}` → `{expected, cash_sales, qr_sales, float_cash, expenses, stock}`; tidak mutasi; QRIS tidak masuk expected. Close `{shift, physical, expenses, deposit, idempotency_key?, reason?}` → `{expected, cash_diff, phys_diff}`; revalidasi server; duplikat/sudah tutup/shift orang lain 409.
- Rekam selisih stok ke `stock_discrepancy` (`pending`) bila `phys_diff != 0` — **tidak menimpa stok sistem**. Approval/adjustment F5. Tes: expected/diffs benar (QRIS dikecualikan), duplikat & owner-on-kasir-shift 409, selisih pending tanpa stok berubah, tanpa selisih tidak ada rekam.

### 5.5 `/api/catalog`, `/api/package-composition`, `/api/stock-movement`, `/api/stock-discrepancy` (F3-C)
- catalog: list (kasir aktif & harga>0; owner semua harga>0), add/update HANYA owner (validasi server: nama, harga>0 int, tipe, unit, is_active; 403/404/400). package-composition: add owner-only (duplikat 409, qty>0), list semua. stock-movement: list (limit 1–500/offset), semua baca. stock-discrepancy: list owner only (filter check_status).
- Tes: role-scoping list, add/update owner-only, validasi, duplikat 409, stock-movement limit, discrepancy owner-only.

## 6. Pengujian Backend F3 (Baru)

- `backend/test_shift.py` — 17 tes `/api/open`: buka aktif, tolak ganda 409, slot/negatif/boolean 400, auth/CSRF/origin 401/403, physical 0, incoming 40 → 115, konkurensi 8 thread → 1×200 + 7×409, dan isolasi DB.
- `backend/test_shift_open.py` — 6 tes `/api/open` (aktif, tolak ganda 409, slot/negatif 400, auth/CSRF, konkurensi).
- `backend/test_shift_close.py` — 6 tes delivery/preview-close/close (idempoten, QRIS dikecualikan, diffs, pending discrepancy tanpa stok berubah, duplikat/owner 409).
- `backend/test_catalog_inventory.py` — 6 tes catalog/package-composition/stock-movement/stock-discrepancy (owner-only, validasi, duplikat 409, limit, ownership).
- `backend/test_dashboard.py` — 7 tes dashboard.
- `backend/test_f1_preflight.py` — 14 tes defensif (bukan pengganti runner F1).
- `backend/test_migration.py` — 5 tes migrasi v4→v5, 14 kolom, idempotensi `idempotency_key`, upgrade berulang no-op, dan stok sistem tidak berubah.
- Total backend: **61/61 PASS** (termasuk F1 runner 59/59 yang terpisah).

## 7. Perubahan di Disk (F3)

Backend:
- `backend/schema.py` — default dev mode "false"; migrasi v4.1 (`_apply_v41`); `user_version=5`.
- `backend/server.py` — default dev mode "false"; serialisasi cookie (`; Secure`, `Max-Age=0` clear); endpoint `/api/open`, `/api/delivery`, `/api/preview-close`, `/api/close`, `/api/catalog`, `/api/package-composition`, `/api/stock-movement`, `/api/stock-discrepancy`; helper `_auth_ctx`; drain body POST kecil setelah respons untuk mencegah reset koneksi klien saat menjawab 401/403.
- `backend/rbac.py` — operasi F3 terdaftar.
- `backend/test_shift.py` — diperluas menjadi 17 tes `/api/open`; `backend/test_shift_open.py` — 6 tes; `backend/test_shift_close.py` — 6 tes; `backend/test_catalog_inventory.py` — 6 tes.
- `backend/test_migration.py` — baru, 5 tes migrasi v4→v5/14 kolom/idempoten/no-op/stok tidak berubah.
- `backend/test_dashboard.py` — opt-in dev/test mode eksplisit di `setUp`.
- `backend/test_f1_preflight.py` — regresi defensif (14/14 PASS; dua asersi kode path diganti perilaku nyata).

Frontend (tahap sebelumnya, dipertahankan): `CashierDashboard.tsx` (Operator Lain), e2e harness refactor (`support.ts`, `CIHUY_E2E_SCREEN_DIR`), `playwright.config.ts` port 49152–65535, `README.md`.
- F3-D UI: `features/shifts/OpenShiftPage.tsx`, `features/cashier/DeliveryPage.tsx`, `features/cashier/CloseShiftPage.tsx`, `features/owner/CatalogPage.tsx`, `features/owner/InventoryPage.tsx`, `features/f3/{api,activeShift}.ts`, API methods di `api/client.ts`.
- `App.tsx`: route F3 + guard owner-only untuk `/owner/*`; deep-link diperpanjang (redirect hanya untuk `/`/`/login`, bukan semua halaman).
- `AppShell.tsx`: nav ke route F3 (Buka Shift/Terima Kiriman/Tutup Shift/Produk/Inventori).
- `components/ui/NumericField.tsx`: forward aria-label/data-testid ke input (aksesibilitas).
- `components/layout/Header.tsx` dan dashboard: sapaan personal `Selamat datang, [Nama]!`; subtitle redundan dihapus; nama panjang di-truncate dengan `title` penuh; branch/shift status tetap desktop.
- `src/tests/e2e/f3-flow.spec.ts`: 5 tes browser flow + screenshot di `docs/evidence/f3/screens/`.
- `src/tests/e2e/f3-ui01.spec.ts`: 10 tes (2 peran × 4 lebar + 2 nama panjang) dan 8 PNG greeting di `docs/evidence/f3-ui01/`.
- `src/tests/e2e/f3-evidence-flow.spec.ts`: 6 tes bukti state, termasuk K20 pending list setelah transisi kasir→owner; screenshot di `docs/evidence/f3-ui-verifikasi/stitch/`.

## 8. Hal yang Sengaja Tidak Diubah

- Tidak ada POS/cart/payment (`/api/sale` tetap 501).
- Tidak ada approval/adjustment stok owner (F5) dan tidak ada penyesuaian stok otomatis saat close.
- Tidak ada akses database Android/operasional, komit/push/deploy.
- Server pengguna 5173/8780 tidak dihubungkan untuk regresi otomatis.
- BUG-10 kebijakan operasional tetap menunggu approval mitra.

## 9. Status & Langkah Berikutnya

- F3-A/B/C backend: SELESAI (61/61 tes backend OK, termasuk migrasi 5/5; F1 59/59 terpisah).
- F3-D UI React/Stitch: SELESAI — 5 halaman (OpenShiftPage, DeliveryPage, CloseShiftPage, CatalogPage, InventoryPage) + routing/nav + deep-link/role guard di App.tsx & AppShell.
- F3-E regresi & verifikasi browser: SELESAI — E2E penuh 75/75 (termasuk 6 tes bukti state, 10 tes F3-UI-01, dan 5 tes flow F3), backend 61/61, Vitest 70/70, typecheck/lint/build 0.
- F3-UI-01: SELESAI — sapaan personal, fallback username, tanpa subtitle redundan, branch/shift status desktop, nama panjang ter-truncate, logout F2-UI-07 terjaga; 10/10 di 1440/768/390/320.
- Bukti visual: 10 referensi Stitch memiliki setidaknya satu tangkapan nyata; K20 pending list dan O06/O07 kini tertangkap. Approval/reject/detail K20 dan penyesuaian stok tetap F5.
- F4–F8: tidak diizinkan.

Status F3: **F3 IMPLEMENTATION COMPLETE — PENDING INDEPENDENT REVIEW AND MANUAL UAT**. F4–F8 tidak diizinkan.

## 10. Cakupan Layar Stitch & Bukti Visual (Task 2)

Lima halaman F3 memetakan ke sepuluh referensi Stitch F3. Lima screenshot `docs/evidence/f3/screens/` **tidak** dengan sendirinya membuktikan cakupan sepuluh referensi; peta dan celahnya jujur di bawah ini.

| Referensi Stitch | Halaman / State | Bukti visual |
|---|---|---|
| SCR-K-04 Buka Shift | `OpenShiftPage` (`/inventory/open`): formulir + sukses + sudah-aktif | `01-open-shift.png` (sukses) |
| SCR-K-17 Terima Kiriman | `DeliveryPage` (`/inventory/delivery`): formulir + idempoten + riwayat | `02-delivery.png` |
| SCR-K-18 Tutup Shift | `CloseShiftPage` (`/inventory/close`): input + konfirmasi | `03-close-discrepancy.png` (setelah tutup) + `k18-form-filled-1440.png` |
| SCR-K-19 Pratinjau Tutup | bagian pratinjau pada `CloseShiftPage` (expected/cash/qris/stok) | `k19-preview-1440.png` (pratinjau sebelum submit) |
| SCR-K-20 Selisih | rekam pending saat close + daftar pada `InventoryPage` | `03` (pesan close), `05` (daftar kosong fixture owner), `k20-pending-list-1440.png` (pending setelah close kasir→login owner); approval/reject/detail tetap F5 |
| SCR-O-04 Manajemen Katalog | `CatalogPage` daftar produk | `04-catalog.png` + `o04-management-1440.png` |
| SCR-O-05 Tambah Produk | formulir tambah pada `CatalogPage` | `o05-add-form-filled-1440.png` + `o04-after-add-1440.png` |
| SCR-O-06 Edit Produk | formulir edit pada `CatalogPage` | `o06-edit-form-filled-1440.png` + `o06-after-edit-1440.png` |
| SCR-O-07 Komposisi Paket | bagian komposisi pada `CatalogPage` | `o07-composition-after-add-1440.png` |
| SCR-O-08 Inventori & Mutasi | `InventoryPage` (`/owner/inventory`) | `05-inventory.png` + `o08-inventory-1440.png` |

Bukti F3-UI-01 (sapaan): `docs/evidence/f3-ui01/` — greeting-owner & greeting-kasir pada 1440/768/390/320 (8 PNG); `docs/evidence/f3-ui-verifikasi/sapaan/` juga memuat `panjang-kasir/owner-1440/768.png`. Tes terkini 10/10, termasuk nama panjang di 1440/768/390/320.

Keadaan yang tidak didukung/tidak diimplementasikan (jujur):
- SCR-K-20 approval/penyesuaian/detail: sengaja tidak di F3 (F5); tabel hanya menampilkan status pending dan catatan "persetujuan tetap F5".
## 12. Checkpoint Git & UAT Manual (akan diisi setelah push)

- **Branch**: `feature/f3`
- **Remote**: `https://github.com/Fahmi2680/cihuy-web.git` (private, verified)
- **Commit**: checkpoint `c6f078525a17d2fa5b948b4fb1f83b6234a07928` + koreksi audit `689185a180418948a5152f14fe364a1ec39ec860` + frontend `bb18623dbccff33a6306292def1be43f0c39a9eb`. TREE TER-BERSIH; push berhasil sampai `bb18623`.
- **Push status**: SELESAI. Branch `feature/f3` di-push ke `origin/feature/f3` (mode non-interactive, tanpa force-push). `git status -sb` menunjukkan `## feature/f3...origin/feature/f3`.
- **Working tree**: bersih (hanya file ter-track; `.gitignore` mengabaikan env/DB/log/build/evidence.rar/cihuy-web duplicate)
- **Status checkpoint**: F3 IMPLEMENTATION COMPLETE — PENDING INDEPENDENT REVIEW AND MANUAL UAT.
- **Kredensial**: literal `..._pass_test_fixture_2026` hanya pada fixture/dev/test dan README dokumentasi; tidak ada kredensial produksi. `frontend/.env`, database lokal, log, arsip, dan artefak build/dependensi diabaikan oleh `.gitignore`.
- **UAT manual steps**:
  1. Jalankan backend dev: `CIHUY_DB_PATH=.local/dev/cihuy-web.sqlite CIHUY_BACKEND_PORT=8780 CIHUY_DEV_MODE=true python -m backend.server --port 8780 --db .local/dev/cihuy-web.sqlite`
  2. Jalankan frontend dev: `cd frontend && CIHUY_BACKEND_TARGET=http://127.0.0.1:8780 npm run dev`
  3. Buka `http://localhost:5173/login` di 4 lebar (1440/768/390/320).
  4. Login `owner` / `owner_pass_test_fixture_2026` → sapaan `Selamat datang, Owner!`, dashboard owner, navigasi drawer/logout.
  5. Login `kasir` / `kasir_pass_test_fixture_2026` → sapaan `Selamat datang, Kasir!`, dashboard kasir.
  6. Verifikasi Buka Shift/Terima Kiriman/Tutup Shift/Katalog/Inventori di 4 lebar.
  7. Laporkan temuan ke reviewer independen.
- **Reviewer independen**: memeriksa kode (no secrets, no hardcoded prod creds, linter/typecheck/build 0, tes 75/75, backend 61/61, F1 59/59), lalu memutuskan lanjutkan F4.

## 11. Investigasi Socket 10053 dan Regresi Final

### 11.1 Gejala dan bukti

Beberapa run E2E mencetak traceback server-side `ConnectionAbortedError: [WinError 10053] An established connection was aborted by the software in your host machine` dan kadang `WinError 10054` di `backend/server.py` `_json_response` (`handler.wfile.write(data)`) saat `_handle_state`/`_handle_report` menulis respons. Traceback ini muncul saat klien (browser/Playwright) menutup atau membatalkan koneksi sebelum server selesai menulis; **bukan** kegagalan asersi tes. Tes tetap lulus dan respons yang diharapkan diterima klien.

Penanganan yang ditambahkan:
- `_drain_small_post` di `backend/server.py`: setelah dispatch POST dan pengiriman respons, buang sisa body kecil (maks. 5 KB) dengan batas waktu 0.5 s. Error saat dispatch/penulisan respons tidak ditelan; error saat membuang sisa input setelah respons hanya diabaikan.
- `backend/test_f1_preflight.py::test_small_post_split_across_writes_returns_complete_denial`: 80 iterasi untuk GET control, POST body kosong, POST JSON, POST JSON terpisah, dan POST tanpa sesi; setiap respons harus status yang diharapkan dan `ok: false`, tanpa retry. Hasil: `TRANSPORT_FAILURES=0` (401/403 konsisten).

Status investigasi: sumber 10053 yang teramati adalah abort sisi klien saat menulis respons server, bukan kegagalan logika bisnis. Perbaikan drain mengurangi kemungkinan reset untuk penolakan POST kecil, tetapi **root cause deterministik dan reproduksi produksi belum terbukti**. Run yang lulus bukan bukti tunggal bahwa isu ini "selesai"; log intermittent tetap dicatat dan harus dipantau pada UAT/manual. Tidak ada asersi yang dilemahkan.

### 11.2 Regresi final (perintah dan hasil aktual)

Frontend (`cd frontend`):
- `npm run typecheck` — exit 0.
- `npm run lint` — exit 0, 0 warning.
- `npm test -- --run` — 9 berkas, 70 tes lulus.
- `npm run build` — exit 0, 60 modul, `index-P2iwXs0f.js` 354.21 kB (gzip 99.77 kB).
- `CIHUY_E2E_PORT=54173 CIHUY_E2E_SCREEN_DIR=... npm run test:e2e -- --workers=1` — **75 passed, exit 0**.

Backend (`cd ..`):
- `python -m unittest -v backend.test_migration backend.test_shift backend.test_shift_open backend.test_shift_close backend.test_catalog_inventory backend.test_dashboard backend.test_f1_preflight` — **61 tests, OK, exit 0** (50.667s).
- `python backend/f1_integration_test.py` — `Total: 59, Failures: 0`, `ALL TESTS PASSED`, exit 0.
- `python -m unittest -v backend.test_migration` — 5/5 OK (diperiksa terpisah).

Tidak ada tes yang di-skip atau di-weakens. Semua server/DB uji adalah fixture sintetis di port 0/`.local/test/`; server dev 5173/8780 dan DB operasional tidak disentuh.

## 13. Koreksi Audit Residual F3-R (setelah review independen)

Baseline `c6f0785` gagal review independen pada 13 temuan (F3-AUD-01..13) + 4 residual keamanan (SEC-01..04). Seluruh koreksi kritis diterapkan tanpa memulai ulang F0-F3 dan tanpa F4. Matriks ketertelusuran lengkap (masalah asli, akar masalah, berkas, perilaku kini, nama tes, bukti, verdict) ada di `docs/F3_RESIDUAL_AUDIT_REPORT.md`.

Regresi akhir F3-R: E2E **81/81**, backend **73/73**, F1 **59/59**, Vitest **70/70**, typecheck/lint/build **0** (retries=0, DB sintetis terisolasi). Status tetap **F3 IMPLEMENTATION COMPLETE — PENDING INDEPENDENT RE-REVIEW AND MANUAL UAT**; F3 tidak dinyatakan diterima dan F4 tidak dimulai.

## 14. Koreksi Final F3-R2 (setelah review independen a61bde9)

Review independen atas HEAD `a61bde9` menutup 9/13 temuan lama dan menyisakan R01–R06: aktivasi paket tanpa komposisi, alasan selisih kas tidak persisten, kunci hasil belum pasti pada katalog, konsistensi transaksi close/delivery, klasifikasi CSRF generik, serta validasi integer/snapshot/migrasi yang belum lengkap. Seluruhnya dikoreksi tanpa memulai ulang F0–F3 dan tanpa F4. Detail reproduksi RED, akar masalah, perbaikan, nama tes, dan keterbatasan ada di `docs/F3_RESIDUAL_AUDIT_REPORT.md` bagian Koreksi final F3-R2.

Regresi akhir F3-R2: E2E **98/98**, backend **100/100**, F1 **59/59**, Vitest **99/99**, typecheck/lint/build **0**, OpenAPI valid (retries=0, DB sintetis terisolasi). Status tetap **F3 IMPLEMENTATION COMPLETE — PENDING INDEPENDENT RE-REVIEW AND MANUAL UAT**; F3 tidak dinyatakan diterima dan F4 tidak dimulai.

## 15. Manual UAT pengguna dan koreksi F3-UAT-R

UAT manual pengguna atas baseline F3-R2 melaporkan 36 PASS, 0 FAIL, 4 NOT TESTED. Empat temuan UI (input rupiah, marker wajib ganda, layout komposisi katalog) dan residual pemulihan R03 diperbaiki; insiden login 401 pada satu browser yang kemudian berhasil di browser lain dicatat sebagai insiden lingkungan dengan akar penyebab tidak terkonfirmasi, tanpa perubahan logika autentikasi. Detail lengkap, pemetaan UAT-NT-01..04 ke bukti otomatis (status manual tetap NOT TESTED), dan keterbatasan sessionStorage ada di `docs/F3_MANUAL_UAT_REPORT.md`.

Regresi akhir koreksi ini: E2E **106/106**, backend **100/100**, F1 **59/59**, Vitest **105/105**, typecheck/lint/build **0** (retries=0, DB sintetis terisolasi). Status: **F3 MANUAL UAT FUNCTIONAL FLOWS PASSED — TARGETED CORRECTIONS PENDING USER RETEST AND FINAL ACCEPTANCE**. F3 belum dinyatakan diterima dan F4 tidak dimulai.

## 16. F3-ENH-01 nomor kiriman otomatis dan koreksi startup final

Atas baseline `147ddf1` (F3-FINAL), permintaan pengguna menerapkan nomor kiriman otomatis server `KRM-DDMMYYYY-NN` (Asia/Jakarta, per branch PLAJU per hari bisnis, lintas shift, 01→99→100) dengan alokasi atomik counter+allocation yang terikat operator, shift asli, dan `operation_id` stabil; delivery receive wajib memakai referensi hasil alokasi, referensi manual historis dan `@open` tidak diubah, dan recovery sessionStorage F3 dipertahankan persis (keterbatasan lintas-tab/browser tetap dinyatakan, bukan diklaim selesai oleh persistensi nomor). Skema tetap `user_version=5` dengan marker aditif `delivery_reference_marker` revision 1; versi 6 tetap untuk F4. Residual startup DEV-01 juga dikoreksi: resume/impor database UAT manual `.local/test/f3-uat-*.sqlite` secara eksplisit dan aman, urutan backend→frontend→proxy, allowed origins/target turunan port kustom, serta `-Stop` terverifikasi identitas proses. Detail desain, migrasi, recovery, dan instruksi retest ada di `docs/F3_DELIVERY_REFERENCE_REPORT.md`.

Regresi ENH-01: backend **108/108**, F1 **59/59**, Vitest **118/118**, typecheck/lint/build **0**, Playwright penuh retries=0 **113/113** (DB sintetis terisolasi, server pengguna dan database manual pengguna tidak disentuh). Status tetap **F3 PENDING FINAL USER ACCEPTANCE**; F3-EXT dan F4 tidak dimulai.
