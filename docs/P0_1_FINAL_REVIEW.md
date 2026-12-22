# P0-1 Final Review — sebelum P0-2

Tanggal: 2026-12-20  
Repositori: `<repo>`  
Branch: `feature/f7`  
HEAD: `009b8684f5df015ba4a1678320228e817269e0e1` (`009b868`)  
Tree HEAD: `c8289f3e961055cc341a3bf3dd1ec46ef9781462`  
Remote: `origin` = `https://github.com/Fahmi2680/cihuy-web.git`; `origin/feature/f7` sama dengan HEAD.

Status ringkas: P0-1 entrypoint/routing/security masih **PASS untuk lingkup P0-1**, tetapi full repo E2E **belum hijau** karena 6 kegagalahannya adalah masalah test harness, bukan bug fitur yang teramati. Laporan ini hanya verifikasi final; tidak ada perbaikan fitur, test, database, commit, push, merge, reset, atau deploy.

---

## 1. Working tree dan integritas perubahan

### 1.1 Kondisi awal/saat verifikasi

- `git status`: **72 file tracked modified**, **31 file untracked** sebelum laporan ini ditulis.
- `git diff --stat`: 72 file, 2494 insertion, 253 deletion.
- `git diff --check`: exit 0; hanya warning CRLF di beberapa file Windows, tidak ada whitespace error.
- Tidak ada `reset`, `clean`, `checkout --force`, `amend`, `commit`, `push`, `merge`, atau deploy.
- Tidak ada file foto/backup/media/evidence dihapus.
- Tidak ada operasi terhadap database operasional, testing, atau UAT. Test backend memakai temp DB; test Docker memakai clean schema v7 di `.local/test`.
- P0-1 tidak menulis ulang file tracked yang sudah dimodifikasi sebelumnya. File tracked yang berubah adalah pekerjaan sebelumnya, bukan hasil P0-1.

File baru P0-1 (8 path, termasuk direktori `docker/`):

- `Dockerfile`
- `.dockerignore`
- `docker/entrypoint.sh`
- `backend/production.py`
- `backend/test_production_entrypoint.py`
- `docs/P0_1_PRODUCTION_ENTRYPOINT_REPORT.md`
- `docs/PRODUCTION_ENVIRONMENT_REFERENCE.md`
- `docs/RAILWAY_DEPLOYMENT_GUIDE.md`

Sisa untracked lainnya dan semua 72 modified tracked bersifat pendahulu/lain-lingkup dan tetap ada. Setelah laporan ini ditambah, hitung untracked menjadi 32; tidak ada tracked file baru yang diubah oleh verifikasi ini.

### 1.2 Catatan important

Laporan P0-1 sebelumnya menyebut backend full 282 OK/1 skip. Pada verifikasi final, full backend pertama menghasilkan 1 error di teardown Windows (`PermissionError` saat menghapus fixture `ext.sqlite`), tetapi test itu sendiri tidak gagal dan isolated run **OK**. Full backend dijalankan ulang dengan hasil bersih:

```
Ran 282 tests in 444.885s
OK (skipped=1)
```

Jadi kesimpulan backend final memakai run bersih yang kedua; error pertama diklasifikasikan sebagai flaky teardown fixture Windows/OS file lock, bukan kegagalan aplikasi. Isolated test `test_insufficient_stock_is_definitive_and_atomic` juga OK (3.172s).

---

## 2. Bukti test final

### 2.1 Backend

- Full suite final: **282 tests, OK, 1 skip**, 444.885s.
- Skip: test POSIX SIGTERM di Windows.
- Isolated failing-cleanup test: OK.
- Tidak ada failure assersi pada run bersih.
- Test production entrypoint target: 4 tests OK; `test_graceful_shutdown` skip di Windows (sesuai laporan P0-1).

### 2.2 Frontend

- Unit: **24 files / 199 tests passed**.
- Typecheck: OK (`tsc -b --noEmit`).
- Lint: OK (`eslint src --ext .ts,.tsx --max-warnings 0`).
- Build: OK (`tsc -b && vite build`), 80 modules; output `dist/assets/index-D_9eqshG.js` tetap 544.88 kB. `frontend/dist` adalah artifact gitignored, bukan source.

### 2.3 Playwright

- Full: **146 passed, 6 failed** (10.4m), `--workers=1 --retries=0`.
- Retry 4 file spesifikasi: **29 passed, 6 failed** (4.5m); keenam kegagalan sama dan deterministik.
- Kegagalan ada di `f3-evidence-flow`, `f3-ext`, `f3-manual-uat`, dan `f3-recovery`; bukan pada jalur `backend.production`/Docker. Playwright memakai Vite dev + fixture backend, bukan production entrypoint.
- Full E2E **tidak boleh diklaim hijau** sampai test harness diperbaiki. Ini regression repo-wide, bukan perubahan P0-1.

### 2.4 Production entrypoint / Docker / smoke

Bukti dari laporan P0-1 dan probe manual masih berlaku untuk file yang tidak berubah:

- Docker build multi-stage sukses (13 step; image `cihuy-p01:test`, ID `a1e34a93229d715e85aa3427011cfcd51989a512795947618df33410dac34977`).
- Runtime `--network none`, `PORT=18080`, DB clean schema v7: `/api/health` 200, `/` dan route SPA 200, `/api/does-not-exist` 404 JSON, `/.env` 404, traversal 404, login fixture pada DB clean 401, stop graceful exit 0.
- Probe host production: health/static/deep link 200, `/api/does-not-exist` 404, `/.env` 404, `/../backend/server.py` 404, asset 200, login/session 200, RBAC owner/kasir sesuai.
- Pemeriksaan ulang image runtime (`podman run ... find`) tidak bisa diulang di shell ini karena binary `podman`/`docker` tidak ditemukan; audit di bawah dilakukan statis pada Dockerfile/.dockerignore/entrypoint/production.py plus bukti build/smoke sebelumnya. Ini keterbatasan alat, bukan temuan kebocoran.

---

## 3. Keenam kegagalan Playwright: analisis

Klasifikasi umum: **semua keenam adalah test harness/ekspektasi, bukan bug fitur aplikasi yang teramati**. Tidak ada perubahan frontend/backend/test yang dilakukan untuk membuat test lulus.

| # | Test / lokasi | Error | Expected | Actual / bukti | Root cause | Klasifikasi |
|---|---|---|---|---|---|---|
| 1 | `f3-evidence-flow.spec.ts:120` — captures management/add/edit/composition | `expect(locator).toBeVisible()` failed; `getByRole('heading', { name: /^Edit Produk \(#\d+\)$/ })` tidak ditemukan | Heading edit berbentuk `Edit Produk (#6)` | Modal terbuka dengan heading `Edit Produk #6` (tanpa tanda kurung); row id 6 ada | Ekspektasi test kedaluwarsa/ketersalahan format judul; app memakai `Edit Produk #6` | Test harness (stale expectation) |
| 2 | `f3-ext.spec.ts:8` — stock_mode/draft NULL | Row `/Paket Draft EXT/` tidak visible | Baris paket draft tampil dan dapat diedit | Page snapshot: 7 active/1 nonaktif, 8 total; `Paket Draft EXT` id 7 berada di tab Nonaktif; tabel aktif hanya 0–6 (Es Uji EXT id 6) | Backend membuat paket sebagai inactive draft (`server.py:2069-2071`); test memfilter tab aktif dan tidak berpindah ke Nonaktif | Test harness (asumsi tab/filter) |
| 3 | `f3-manual-uat.spec.ts:219` — nama paket panjang/responsive | Row/cell nama panjang tidak visible | Nama paket panjang terlihat di daftar | Page snapshot: 6 active/1 nonaktif, 7 total; paket panjang id 6 berada di Nonaktif dan muncul `(draft)`; tab aktif 6 | Sama: paket baru dibuat nonaktif draft; test memeriksa tab aktif tanpa switch | Test harness (asumsi tab/filter) |
| 4 | `f3-recovery.spec.ts:522` — update commit lalu hilang | `locator.fill` timeout 60s waiting `form` nth(1) `Nama produk` | Form edit terbuka dan dapat diisi | Page snapshot: dialog `Edit Produk #6` terbuka dengan heading dan form edit; row id 6 aktif | Test memakai locator `form` nth(1) yang rapuh; modal/form edit memang terbuka, tapi locator tidak menemukan textbox yang diharapkan | Test harness (locator/order) |
| 5 | `f3-recovery.spec.ts:556` — composition commit hilang/draft paket | Row `/Paket R03 Draft/` tidak visible | Baris draft paket tampil dan dapat dipilih | Page snapshot: 6 active/1 nonaktif, 7 total; `Paket R03 Draft` id 6 nonaktif/dipilih `(draft)`; tab aktif 6 | Backend membuat paket nonaktif draft; test harus pindah ke Nonaktif/Semua sebelum assertion | Test harness (asumsi tab/filter) |
| 6 | `f3-recovery.spec.ts:586` — composition aktif commit hilang | `locator.innerText` timeout 60s waiting row `/Paket R03 Komposisi/` | Baris paket komposisi ada dan dapat dibaca | Page snapshot: 6 active/1 nonaktif, 7 total; `Paket R03 Komposisi` id 6 nonaktif/dipilih `(draft)`; baris tidak ada di tab aktif | Sama: paket baru nonaktif draft; test macet di filter tab sebelum routing komposisi diuji | Test harness (asumsi tab/filter) |

Catatan:

- Penyebab dominan #2, #3, #5, #6 adalah perilaku yang dirancang backend: paket dibuat `is_active=0` sebagai draft, dan UI menampilkan `(draft)` di combobox serta memisahkannya ke tab Nonaktif. Ini bukan bug kasir/POS; test yang mengasumsikan paket baru langsung aktif pada tab aktif perlu disesuaikan.
- #1 bukan kegagalan modal: modal dan form edit terbuka; hanya format judul yang tidak cocok.
- #4 bukan kegagalan pembukaan modal: modal `Edit Produk #6` terbuka; masalah locator `form` nth(1).
- Tidak ada bukti bug business logic POS/pembayaran/inventori/koreksi/QRIS/RBAC dari keenam kegagalan ini.
- Saran perbaikan test (tidak diterapkan): gunakan `Edit Produk #\d+` atau samakan format judul bila produksinya memang memakai tanda kurung; untuk paket draft, klik tab `Nonaktif` (atau `Semua`) sebelum assertion; untuk #4 gunakan `form#catalog-edit-form`/dialog testid, bukan nth(1). Setelah itu ulang 4 file; jangan dianggap lulus hanya karena test dimodifikasi tanpa verifikasi ulang.

---

## 4. File `p01-docker-test.sh`

- Path: `<scratch>/p01-docker-test.sh` (di luar repo; tidak tertrack git).
- Ukuran/hash saat ini: 86 lines, 3176 bytes, sha256 `17b08d274b6fa05231155959924d91daf9d53f97b5b7d2f38e9e904d76596671`.
- Isi terkini masih memakai mapping port lama: `-p "${PORT}:8080"`, `PORT=8080`, container `p01docker`, health curl host, lalu stop/wait. Mode ini gagal di environment WSL/Podman karena jaringan port mapping; file ini tidak saya tulis ulang, overwrite, atau hapus pada verifikasi ini.
- Versi kerja terpisah: `p01-docker-test2.sh`, 106 lines, 3301 bytes, sha256 `53cd8380681a80972fc1c3ccd9b8596a6f69b92c2377d86046b94a92c968bbb7`; memakai `podman run --network none`, `PORT=18080`, `podman exec` untuk health/static/404/traversal, login fixture pada DB clean harus gagal, lalu stop/remove. Ini yang cocok untuk environment ini.
- File lama masih memuat password fixture sintetis dalam plaintext; itu fixture uji, bukan secret produksi, dan file di luar repo. Jangan dipakai sebagai kredensial nyata. Nilainya tidak dicantumkan di laporan ini.
- Tidak ada perubahan yang hilang/dihapus: file lama tetap ada dengan hash/isi di atas; modifikasi network-none hidup di file terpisah `p01-docker-test2.sh`. Jika nanti ingin digabung ke file lama, itu perubahan terpisah yang perlu persetujuan dan tidak dilakukan di fase ini.

---

## 5. Audit sensitif file: Dockerfile, production.py, entrypoint

### 5.1 Dockerfile

- Multi-stage: `node:22.12.0-alpine` untuk build (`npm ci`, `npm run build`), lalu `python:3.12.8-slim` runtime dengan venv.
- Runtime hanya menyalin eksplisit: `backend/requirements.txt`, `backend`, `frontend/dist` dari stage build, `frontend/src/assets/logo.jpg`, `docker/entrypoint.sh`.
- Tidak ada `COPY .` wildcard, sehingga `.local`, DB, backup, foto, `docs/evidence`, `.env`, log, dan `node_modules` host tidak ikut tersalin secara accidental.
- `frontend/.env` di workspace hanya berisi satu key `VITE_BACKEND_TARGET` (43 bytes), di-gitignore; nilainya tidak dicetak. Final runtime tidak menyalin source frontend, hanya dist/logo/backend; `.dockerignore` juga memakai `**/.env`.
- `EXPOSE 8080` adalah dokumentasi; entrypoint membaca `PORT` Railway dan bind `0.0.0.0` default.
- Residual P2: container berjalan root (belum `USER`), tanpa non-root/volume permission; ini hardening, bukan kebocoran file.

### 5.2 `backend/production.py`

- Menyajikan static `frontend/dist` dan API `/api/*` di host/port yang sama (same-origin); tidak ada CORS.
- `_serve_static`: menolak path bagian yang diawali `.`, resolve path dan pastikan berada di dalam static root; tidak ada directory listing; SPA fallback hanya untuk route non-asset dan non-`/api`; unknown `/api/*` tetap 404 JSON.
- `/.env`, `/../backend/server.py`, dan `/api/does-not-exist` 404; asset build 200; health read-only dan memeriksa DB/schema/media/static.
- Header `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`; cache immutable untuk asset, no-cache untuk index/SPA fallback; no cookie/token/log query string.
- Production guard menolak `CIHUY_DEV_MODE/CIHUY_TEST_MODE=true`, memerlukan `CIHUY_ALLOWED_ORIGINS`, DB path, dan static index; schema v7.
- Residual P2: CSP/HSTS/rate limit/compression/http2 tidak ada di server ini; single process/instance; root container.

### 5.3 `docker/entrypoint.sh`

- `set -eu`; `PORT` default 8080; `CIHUY_DB_PATH` wajib; static dir default `/app/frontend/dist`.
- `exec python -m backend.production --host "${BIND_HOST:-0.0.0.0}" --port "$PORT" --db "$CIHUY_DB_PATH" --static-dir "$CIHUY_STATIC_DIR"`.
- Tidak ada secret/password/token di script; hanya path/port/env. `exec` memastikan sinyal sampai proses; graceful shutdown telah diuji.
- Tidak ada perubahan P0-2/P0-3; path volume/database masih lingkup P0-2 dan tidak diubah.

### 5.4 Kesimpulan sensitif file

Tidak ada bukti file sensitif terekspos di final image menurut audit statis dan smoke sebelumnya: no `.env`/SQLite/backup/photos/product_photos/docs evidence di copy final, no directory traversal/dotfile, no fixture pada DB clean. Keterbatasan: image runtime tidak di-inspect ulang karena container runtime tidak ada di PATH; jika kewajiban audit berbasis image, jalankan ulang dengan Podman/Docker tersedia dan bandingkan `find /app` plus scan `.env`/SQLite/backup. Residual root/CSP/rate limit tetap P2, bukan temuan P0-1.

---

## 6. Kesimpulan dan rekomendasi

- P0-1 entrypoint: **PASS untuk lingkup P0-1** — single-origin static+API, `PORT`, health, SPA fallback, traversal/dotfile 404, production guard, graceful shutdown, Docker multi-stage, regression backend/frontend.
- Full repo E2E: **belum hijau**; 6 kegagalan adalah test harness (1 stale heading, 4 asumsi tab paket draft, 1 brittle form locator). Tidak ada bug fitur yang teramati; jangan klaim full E2E green.
- Working tree: 72 modified tracked/31 untracked sebelum laporan; P0-1 tidak menghapus/mengubah pekerjaan sebelumnya; laporan ini menambah 1 untracked. Tidak ada commit/push/merge/reset/deploy.
- P0-2 belum dimulai; path volume/database dan migrasi volume tetap lingkup P0-2. P0-3 restore/verify QRIS tetap blocker terpisah.
- Langkah berikutnya yang disarankan (perlu persetujuan): perbaiki 6 test harness sesuai §3, lalu jalankan ulang 4 file/full E2E; setelah itu baru evaluasi P0-2. Jangan mengubah perilaku paket menjadi aktif otomatis hanya untuk menyembunyikan test; itu perubahan business rule yang memerlukan keputusan dan regression terpisah.

Status final: **P0-1 PASS untuk lingkup entrypoint/routing/security/regression P0-1; full repo E2E CONDITIONAL/not green; P0-2/P0-3 masih wajib.**