# Dimsum Mentai Cihuy — Web POS (Foundation Stage)

Responsive Web POS & Inventory Management System for a single-branch culinary business in Plaju.

## Current Phase

Tahap 7 — F2 diterima pengguna (12 temuan manual ditutup). **F3 MANUAL UAT FUNCTIONAL FLOWS PASSED — TARGETED CORRECTIONS PENDING USER RETEST AND FINAL ACCEPTANCE**. UAT manual pengguna: 36 PASS, 0 FAIL, 4 NOT TESTED; koreksi F3-UAT-01..04 dan residual R03 selesai dengan regresi akhir E2E 106/106, backend 100/100, F1 59/59, Vitest 105/105, typecheck/lint/build 0. Rincian: `docs/F3_MANUAL_UAT_REPORT.md` dan `docs/F3_RESIDUAL_AUDIT_REPORT.md`. F4–F8 tidak diizinkan. BUG-10 kebijakan operasional tetap menunggu approval mitra; bukan persetujuan produksi.

Rancangan F3-EXT (inventori multiproduk, KRM multi-item, POS sederhana, stok aman saat discrepancy pending) telah difinalisasi pada dokumen `docs/PRD.md` §26, `docs/DATABASE_DESIGN.md` §15, dan `docs/API_CONTRACT.md` §13 berdasarkan keputusan bisnis 15 Des 2026 — statusnya masih rancangan yang menunggu persetujuan pengguna; belum ada kode F3-EXT yang terimplementasi. Approval+penyesuaian stok discrepancy tetap F5; model discrepancy finalnya satu kasus aktif per produk dengan anchor pemeriksaan terbaru (PRD §26.11).

Semua kredensial di kandidat checkpoint adalah fixture sintetis `..._pass_test_fixture_2026` untuk login dev/test; tidak ada kredensial produksi, dan akun uji ini tidak boleh dipakai di produksi. `frontend/.env`, database lokal, log, arsip, dan artefak build/dependensi diabaikan oleh `.gitignore`.

Lihat `docs/F3_COMPLETION_REPORT.md` untuk hasil aktual, pemetaan F1, dan syarat membuka kembali gate. Jangan gunakan server atau database development untuk regresi otomatis.

## Prerequisites

| Tool | Version |
|------|---------|
| OS | Windows 11 (MSYS bash / WSL) |
| Node.js | v26.10.0 |
| npm | 11.12.1 |
| Python | 3.14.9 |
| Git | 2.56.1 |
| SQLite | 3.47.2 |

Backend: Python stdlib HTTP+SQLite adapted from Android `central/service.py` (read-only reference), runs on `127.0.0.1:8780` (dedicated web backend port, NOT Android port 8765).

Database: Isolated SQLite at `cihuy-web/.local/dev/cihuy-web.sqlite` (development). Test databases at `cihuy-web/.local/test/` (unique per test execution).

## Dependency Installation

```bash
cd cihuy-web/frontend
npm install
```

Dependencies are installed locally within the project. A `package-lock.json` is maintained.

Backend runtime dependencies (for product photos & PDF export):
```bash
pip install -r cihuy-web/backend/requirements.txt
```
This installs `Pillow` (image validation) and `reportlab` (PDF generation). Test dependencies are in `backend/requirements-test.txt`.

Backend dependencies: Python stdlib only (no additional packages required for F1). Pillow optional for photo handling.

## How to Start the Backend

```bash
cd cihuy-web
CIHUY_DB_PATH=.local/dev/cihuy-web.sqlite CIHUY_BACKEND_PORT=8780 CIHUY_DEV_MODE=true python3 -m backend.server --port 8780 --db .local/dev/cihuy-web.sqlite
```

The backend runs on `http://127.0.0.1:8780`. Run from the `cihuy-web` repository root (not from `backend/`). Configure the backend target via `CIHUY_BACKEND_PORT` and `CIHUY_DB_PATH` environment variables.

## How to Start the Frontend

```bash
cd cihuy-web/frontend
npm run dev
```

The Vite dev server runs on `http://localhost:5173` and proxies `/api` requests to `http://127.0.0.1:8780` (backend development port).

Configure the backend target in `vite.config.ts` (server.proxy section). Do not hardcode production URLs into frontend source.

## How to Run Type Checks

```bash
cd cihuy-web/frontend
npm run typecheck
```

## How to Run Lint

```bash
cd cihuy-web/frontend
npm run lint
```

## How to Run Unit Tests

```bash
cd cihuy-web/frontend
npm test
```

Runs Vitest in headless mode (jsdom environment).

## Akun development untuk UAT manual

Untuk login di `http://localhost:5173/login` dengan database `.local/dev/cihuy-web.sqlite`, gunakan akun sintetis berikut. Kata sandi ditulis lengkap, tanpa titik atau elipsis.

| Peran | Username | Kata sandi |
|-------|----------|------------|
| Owner | owner | owner_pass_test_fixture_2026 |
| Kasir | kasir | kasir_pass_test_fixture_2026 |

`e2e.owner` dan `e2e.kasir` adalah nama yang digunakan oleh pengujian browser pada database sementara, bukan akun UAT di atas. Akun `owner` dan `kasir` dibuat saat inisialisasi database baru dalam mode development/test. Menyalakan ulang server dengan database yang sudah ada tidak mereset kata sandinya. Jangan gunakan akun uji ini di produksi.

## Manual Startup

### Terminal 1 — Backend
```bash
cd cihuy-web
CIHUY_DB_PATH=.local/dev/cihuy-web.sqlite CIHUY_BACKEND_PORT=8780 CIHUY_DEV_MODE=true python3 -m backend.server --port 8780 --db .local/dev/cihuy-web.sqlite
```

### Terminal 2 — Frontend
```bash
cd cihuy-web/frontend
CIHUY_BACKEND_TARGET=http://127.0.0.1:8780 npm run dev
```

Buka `http://localhost:5173/login` dan gunakan akun development di atas. Jika sesi lama terdeteksi, halaman login kini melakukan bootstrap anonim otomatis sehingga login berjalan tanpa menghapus cookie manual; cookie `session_token` yang tidak valid dibersihkan oleh server. `401` pada `GET /api/session` sebelum login saja adalah normal. Hapus manual hanya bila perlu memaksa state browser bersih.

## UAT Startup Otomatis (DEV-01)

Satu perintah membuka backend UAT dan frontend UAT di terminal terpisah:

```powershell
.\start-uat.ps1
```

Konfigurasi UAT: backend `CIHUY_BACKEND_PORT=8781`, `CIHUY_DEV_MODE=true`, `CIHUY_TEST_MODE=false`, allowed origins `http://localhost:5174,http://127.0.0.1:5174`; frontend `http://127.0.0.1:8781` pada port `5174`. Port pengembangan 5173/8780 tidak berubah.

Opsi:

- `.\start-uat.ps1 -InitDatabase` — membuat database UAT sintetis baru secara eksplisit.
- `.\start-uat.ps1 -Database <path>` — memakai database UAT tertentu di `.local/uat/*.sqlite`, atau melanjutkan database UAT manual lama secara eksplisit di `.local/test/f3-uat-*.sqlite` (path divalidasi per batas direktori kanonik; database regresi otomatis tidak dipilih).
- `.\start-uat.ps1 -ImportDatabase <path>` — mengimpor salinan aman (SQLite online backup, sebagai read-only) dari database UAT manual yang disetujui ke file baru di `.local/uat/`; asli tidak diubah/dipindah/direset, dan hasil impor diverifikasi `integrity_check` sebelum dipakai.
- `.\start-uat.ps1 -CheckMode` — memverifikasi dependensi, port, dan database tanpa membuka server.
- `.\start-uat.ps1 -Stop` — menghentikan hanya pohon proses yang dilacak skrip ini (identitas PID + nama proses + waktu mulai harus cocok; PID basi/terpakai ulang dilewati), lalu memverifikasi port backend/frontend sudah bebas.

Skrip memilih database secara eksplisit: memakai database yang disimpan di `.f3-uat.config.json`, atau bila ada lebih dari satu database UAT di `.local/uat`, meminta nomor pilihan. Skrip tidak memilih yang terbaru otomatis, tidak me-reset/menghapus/menimpa database, dan tidak menginstal dependensi. Database disimpan di bawah `.local/uat/` dan file konfigurasi serta database tersebut diabaikan Git. Urutan startup: cek konfigurasi/dependensi/port → backend → verifikasi kesiapan backend → frontend → verifikasi frontend dan proxy API → tampilkan URL aplikasi. Allowed origins dan target proxy diturunkan dari port yang dipilih (termasuk port kustom). Jalankan `.\start-uat.ps1` lagi untuk melanjutkan database UAT yang sama. Ctrl+C pada terminal orkestrator hanya menghentikan pemantauan dan mempertahankan file PID; jalankan `-Stop` (atau tutup kedua terminal) untuk benar-benar mematikan server. Skrip tidak mengubah execution policy sistem dan tidak mematikan proses lain. Dokumentasi mode pemakaian dan keterbatasan ada di `docs/F3_MANUAL_UAT_REPORT.md` Bagian 9 dan `docs/F3_DELIVERY_REFERENCE_REPORT.md`.

### Manual Browser Testing Checklist
- [ ] Login page renders at `/login`
- [ ] Kasir login redirects to `/dashboard`, shows shift status
- [ ] Owner login redirects to `/owner/dashboard`, shows management menu
- [ ] Session survives page reload
- [ ] Logout revokes session and redirects to `/login`
- [ ] Invalid credentials show error, retry succeeds
- [ ] Rate limiting triggers after 5 failed attempts (429)
- [ ] Kasir cannot access `/owner/dashboard`
- [ ] All four viewports: 1440px, 768px, 390px, 320px

## Screenshot Testing

Jalankan 24 skenario F2 pada frontend uji tersendiri (default 54173), backend dengan port pilihan OS, dan SQLite sintetis baru per tes. Jangan gunakan 5173/8780, menyalin database, atau menghentikan server lain. Jalur di bawah memisahkan gambar baru dari bukti UAT F2 yang sudah diterima:
```bash
cd cihuy-web/frontend
CIHUY_E2E_PORT=54173 CIHUY_E2E_SCREEN_DIR=C:/capstone/cihuy-web/frontend/test-results/manual-run npm run test:e2e -- src/tests/e2e/screenshot.spec.ts --workers=1
```
Untuk suite penuh, hilangkan nama `src/tests/e2e/screenshot.spec.ts` dan pertahankan kedua variabel serta `--workers=1`. Di Git Bash Windows dengan konversi path MSYS nonaktif, gunakan path absolut Windows untuk `CIHUY_E2E_SCREEN_DIR`, misalnya `C:/capstone/cihuy-web/frontend/test-results/manual-run`. Nama gambar dan hitungan regresi tersedia di `docs/evidence/f3-preflight/`. Untuk gate backend jalankan runner di `backend/`, bukan salinan lama di `cihuy-web/backend/` yang memakai port 8780.

## How to Build Production Assets

```bash
cd cihuy-web/frontend
npm run build
```

Output: `dist/`

## Development and Test Database Isolation

- Never use the Android operational database (`.local/plaju-central.sqlite`).
- Test databases must be independently created in `cihuy-web/.local/test/` or a temporary directory.
- Database paths must be configurable via `CIHUY_DB_PATH`.
- Use synthetic test fixtures only.
- Separate development and test database paths.
- Test cleanup must only delete explicitly designated temporary fixtures.

Development database: `cihuy-web/.local/dev/cihuy-web.sqlite`

## Current Implementation Phase

**F0 — Environment and project foundation** (complete)
**F1 — Backend & Authentication Foundation** (fondasi ada; regresi keamanan tambahan FAIL)
**F2 — Frontend Foundation & Stitch Design Implementation** (diterima pengguna)

Implemented:
- F0: Environment and project foundation
- F1: Backend authentication foundation (login, logout, session, CSRF, RBAC, database isolation)
- F2: Frontend foundation (React 19, TypeScript, React Router 7, Vite, Tailwind v3, Stitch design system, login page, cashier/owner dashboards, role-based routing, API client, shared components)

Not yet implemented:
- F3: Shift, inventory, catalog
- F4: POS, payments and pending transaction recovery
- F5: Accounts, corrections, returns, discrepancy approval and backup
- F6: History, reports, reconciliation
- F7: Integration, responsive, security hardening
- F8: Optional product photos, PDF export

## Documentation

- `docs/PRD.md` — Product requirements (v1.2.1)
- `docs/SYSTEM_ARCHITECTURE.md` — Technical architecture (v1.1)
- `docs/API_CONTRACT.md` — API contract (v1.1)
- `docs/DATABASE_DESIGN.md` — Database design (v1.1)
- `docs/OPENAPI.yaml` — OpenAPI 3.1 specification
- `docs/TEST_STRATEGY.md` — Test strategy (v1.1)
- `docs/IMPLEMENTATION_PLAN.md` — Implementation plan (Stage 6)
- `docs/F0_COMPLETION_REPORT.md` — F0 completion report
- `docs/F1_COMPLETION_REPORT.md` — laporan historis F1
- `docs/F2_COMPLETION_REPORT.md` — laporan historis F2
- `docs/F3_COMPLETION_REPORT.md` — hasil preflight, penghambat keamanan dan status fitur F3
- `design/stitch/` — Google Stitch design reference (read-only, 42 entries)

## Constraints

- No commit or push during F1.
- No Android source or operational database changes.
- No Google Stitch modifications.
- No production deployment.
