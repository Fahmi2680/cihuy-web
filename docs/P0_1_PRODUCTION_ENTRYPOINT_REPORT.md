# P0-1 — Production Entrypoint

Project: Dimsum Cihuy Web
Branch: `feature/f7`
Status: **PASS untuk lingkup P0-1 (entrypoint/routing/security/regression)**. Bukan berarti siap deploy production: P0-2 (path volume/database) dan P0-3 (backup/restore QRIS) masih wajib.

## 0. Ringkasan

P0-1 menambahkan satu production entrypoint yang menyajikan `frontend/dist` dan API `/api/*` dalam satu origin, satu proses, satu port, dengan health check read-only dan graceful shutdown. Backend Python tetap menjadi server aplikasi; Vite preview tidak dipakai sebagai production server. Docker multi-stage membuild frontend dengan `npm ci` dan backend dengan `backend/requirements.txt`.

Perubahan kode bisnis POS, pembayaran, inventori, koreksi, QRIS, dan RBAC **tidak** diubah. Yang ditambahkan adalah `backend/production.py`, test entrypoint, Dockerfile/entrypoint, dan dokumentasi.

### Persentase tahap

| Tahap | Status | Bukti utama |
|---|---:|---|
| P0-1.1 Audit arsitektur | 100% | Baca audit + kode aktual; konfirmasi bind loopback, tanpa `PORT`, tanpa `dist`, tanpa Dockerfile |
| P0-1.2 Pemilihan desain | 100% | Pendekatan B (single Python process static+API) dipilih; A (Caddy/Nginx) dievaluasi |
| P0-1.3 Production entrypoint | 100% | `backend/production.py`; health, static, SPA fallback, guard mode, shutdown |
| P0-1.4 Dockerfile/build | 100% | Build podman 13 step sukses; runtime container sukses |
| P0-1.5 Routing/health | 100% | `/`, SPA deep-link, `/api/health`, 404 JSON, traversal/dotfile 404 |
| P0-1.6 Security | 100% (dengan residual P2) | Same-origin, no CORS, production guard, static root, no fixture; residual: root container, tanpa rate limit/CSP |
| P0-1.7 Regression | 100% (P0-1 regression) | Backend 282 OK; frontend 199 OK; Docker runtime OK; full repo E2E 146/6 failure katalog/recovery terpisah |
| P0-1.8 Dokumentasi | 100% | Tiga dokumen baru |
| P0-1.9 Final review | 100% | Diff/dos-dos diperiksa; tidak ada DB/media/evidence dihapus; tidak ada commit/push |

## 1. Audit arsitektur (P0-1.1)

Dibaca dan diperiksa langsung, bukan hanya laporan:

- `backend/server.py`: `ThreadingHTTPServer` bind `127.0.0.1`; `server()` memanggil `initialize_database(..., schema_version=7)`; handler API memakai `server.db_path`; `do_GET`/`do_POST` hanya `/api/`.
- `backend/database.py`: `resolve_database_path` mewajibkan path di approved roots (`.local/dev`, `.local/test`, `.local/uat`, `.local/demo`, `.local/testing`) dan menolak fragment `production`/`cihuy-android`/operational. Volume `/data` tidak disetujui — itu P0-2.
- `backend/schema.py`: fixture owner/kasir hanya masuk saat `CIHUY_DEV_MODE=true` atau `CIHUY_TEST_MODE=true`; production tidak boleh memakai fixture.
- `frontend`: React 19 + TypeScript + Vite; API memakai URL relatif `/api`; `vite preview` bukan production server.
- `frontend/dist`: build Vite tersedia; index memakai asset hash; deep-link React butuh fallback ke `index.html`.

Temuan P0-1 di audit konfirmasi: backend tidak membaca `PORT`, tidak menyajikan `dist`, tidak ada entrypoint/Dockerfile/Railway config. Perbaikan hanya di lapisan entrypoint/production; tidak ada perubahan routing API atau logic bisnis.

## 2. Pemilihan desain (P0-1.2)

Dievaluasi:

- **A. Caddy/Nginx reverse proxy + backend Python loopback.** Lebih tepat untuk skala besar/compression/http2, tetapi menambah proses, config, lifecycle, dan cara menjalankan dua proses di satu container Railway. Tidak diperlukan untuk POS internal.
- **B. Backend Python menyajikan static `dist` dan API dalam satu server.** Dipilih.

Alasan B:

1. Satu origin dan satu proses: session/CSRF, rate-limit counter, foto lock, dan backup/restore tetap konsisten; tidak ada proxy yang bisa berbeda konfigurasi.
2. Lifecycle sederhana: `SIGTERM` ke satu proses; `serve_forever` di thread terpisah, `shutdown()`/`server_close()` di main; tidak ada proses yatim.
3. Static server diimplementasikan dengan root allowlist, tolak dotfile/traversal/symlink keluar root, SPA fallback, dan MIME/cache; API unknown tetap JSON 404, tidak bisa ditaken-over fallback.
4. Docker image lebih kecil dan build deterministik; no Caddy/Nginx binary/config.
5. Kinerja cukup untuk POS internal; kompresi/http2 dapat ditambahkan di Railway/CDN atau P2 jika perlu.

Kompromi: B tidak menyediakan http2/compression bawaan dan berjalan sebagai proses tunggal (single instance). Untuk multi-replica SQLite, arsitektur perlu reconsidered; P0-1 single instance.

## 3. Production entrypoint (P0-1.3)

File: `backend/production.py`

Karakteristik:

- `ProductionAPI` mewarisi `API` yang ada; `/api/*` tetap ke handler existing. `/api/health` ditambahkan di production handler; route bisnis tidak diubah.
- Static root default `frontend/dist`; bisa diisi `CIHUY_STATIC_DIR` atau `--static-dir`.
- `GET`/`HEAD` static; `POST`/mutasi tetap ke API existing.
- Path static: resolve kanonik, wajib di bawah root; dotfile/segment dimulai dengan titik ditolak; directory tanpa `index.html` tidak di-listing; symlink keluar root ditolak.
- SPA fallback hanya untuk route non-asset dan non-`/api`; `/api/unknown` tetap JSON 404; `/assets/...` yang hilang 404.
- MIME map, `Content-Length`, cache (`no-cache` untuk HTML/non-asset; `immutable` untuk `/assets/*`), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `X-Frame-Options: DENY`.
- `/api/health` read-only: `SELECT 1`, `PRAGMA quick_check`, `PRAGMA user_version=7`, keberadaan/writability `photos`, `product_photos`, `backup`, dan `index.html` static. Response JSON boolean/`schema_version`; **tidak** mengembalikan path, kredensial, atau isi data. Status 503 bila salah satu check gagal. Tidak memigrasi/mengubah data.
- Guard production: `CIHUY_DEV_MODE=true` atau `CIHUY_TEST_MODE=true` ditolak exit 2; `CIHUY_ALLOWED_ORIGINS` wajib diisi; `CIHUY_DB_PATH`/`--db` wajib; static index wajib ada.
- Port: `--port` jika ada, else `PORT`, else `CIHUY_BACKEND_PORT`, else 8080. Host default `0.0.0.0` (Railway), `--host` bisa override.
- Startup: resolve DB, init schema v7, buat `photos`/`product_photos`/`backup` bila perlu, binding, log listen, `SIGTERM`/`SIGINT` -> stop event -> `http.shutdown()`/`server_close()` -> exit 0.
- Logging: method/path tanpa query string (query bisa membawa idempotency key), status, ukuran; tidak mencatat cookie/authorization/header sensitif.
- Tidak ada CORS ditambahkan. `OPTIONS` tetap behavior API existing (same-origin only).
- Tidak ada `Vite preview`; static file berasal dari `dist` hasil build.

### Health check

`GET /api/health` public/read-only:

```json
{
  "ok": true,
  "checks": {
    "database": true,
    "schema": true,
    "media": true,
    "storage": true,
    "static": true
  },
  "schema_version": 7
}
```

Catatan ketergantungan P0-2: health/startup tetap memakai `resolve_database_path`. Jika path volume `/data` belum diizinkan (P0-2), startup/health gagal closed. Ini bukan bug entrypoint; ini batas P0-2.

## 4. Dockerfile/build (P0-1.4)

File: `Dockerfile`, `.dockerignore`, `docker/entrypoint.sh`.

Arsitektur image multi-stage:

1. `node:22.12.0-alpine` — copy `package.json`/`package-lock.json`, `npm ci`, copy frontend, `npm run build` (`tsc -b && vite build`).
2. `python:3.12.8-slim` — venv `/opt/venv`, install `backend/requirements.txt` (`Pillow`, `reportlab`, dependency), copy `backend`, `frontend/dist` dari stage build, `frontend/src/assets/logo.jpg` untuk PDF, `docker/entrypoint.sh`.
3. Env production: `CIHUY_DEV_MODE=false`, `CIHUY_TEST_MODE=false`, `PYTHONUNBUFFERED=1`.
4. Entrypoint `exec python -m backend.production` dengan `--host "${BIND_HOST:-0.0.0.0}"`, `--port "$PORT"`, `--db "$CIHUY_DB_PATH"`, `--static-dir "$CIHUY_STATIC_DIR"`.
5. `EXPOSE 8080` (dokumentasi; Railway memberi `PORT`). Railway health check diarahkan ke `/api/health`, bukan `vite preview`.
6. Tidak ada secret/kaidah di image; `.dockerignore` mengabaikan `.local`, sqlite/WAL/SHM, backup/photos/product_photos, `docs/evidence`, `.env`, log, node_modules/dist host.

Build evidence (WSL/podman 5.7, karena Docker Desktop tidak tersedia):

```text
podman build --network host -t cihuy-p01:test .
...
Successfully tagged localhost/cihuy-p01:test
a1e34a93229d715e85aa3427011cfcd51989a512795947618df33410dac34977
```

`--network host` hanya cara kerja WSL karena nftables/netavark di environment ini; build Docker Desktop/CI normal tidak perlu flag tersebut. Image runtime diuji dengan container `--network none` (loopback internal), `PORT=18080`, DB clean schema v7 di `/app/.local/test/p01-docker.sqlite` (bukan database operasional/testing/UAT).

Runtime evidence:

- `/api/health` 200; semua check true; `schema_version=7`.
- `/`, `/owner/dashboard`, `/pos` 200 HTML dengan `#root`.
- `/api/does-not-exist` 404 JSON (bukan HTML).
- `/.env` 404 JSON.
- login fixture pada DB clean (tanpa fixture) -> 401; membuktikan production image tidak menyuntikkan akun fixture.
- `podman stop` -> exit code 0, log `shutting down`, container tidak running lagi.

## 5. Routing dan health (P0-1.5)

Hasil uji host production (Python 3.12, `frontend/dist` baru, DB temp `.local/test/p01-manual.sqlite`, `CIHUY_DEV_MODE=false`, `CIHUY_ALLOWED_ORIGINS` sesuai port):

| Request | Hasil | Catatan |
|---|---|---|
| `GET /` | 200 `text/html` | index Vite |
| `GET /owner/dashboard` | 200 `text/html` | SPA fallback |
| `GET /pos` | 200 `text/html` | SPA fallback |
| `GET /api/health` | 200 JSON | semua check true, no path |
| `GET /api/does-not-exist` | 404 JSON | tidak HTML |
| `GET /.env` | 404 JSON | dotfile tertolak |
| `GET /../backend/server.py` (raw) | 404 JSON | traversal ditolak |
| `GET /assets/index-D_9eqshG.js` | 200 JS | asset build |
| login Owner | 200 | session + CSRF; `/api/session` 200 |
| login Kasir | 200 | session + CSRF; `/api/session` 200 |
| Owner `POST /api/report` | 200 | RBAC owner |
| Kasir `POST /api/report` | 403 | RBAC kasir |

Health tidak mengembalikan path DB/static atau isi data. Static tidak mengekspos `database.py`, SQLite, backup, foto, atau `.env`; request traversal/dotfile 404 JSON. Cookie production false: `session_token` dan `csrf_preauth` terverifikasi `Secure; HttpOnly; SameSite=Lax`.

## 6. Security review (P0-1.6)

Diterapkan/terverifikasi:

- Same-origin: static dan API di host/port yang sama; tidak ada CORS solusi sementara. `OPTIONS` tidak menambahkan header CORS.
- Cookie: existing `session_token` HttpOnly, SameSite=Lax, `Secure` saat production (`CIHUY_DEV_MODE=false`); preauth CSRF juga Secure di production. Session rotate pada login; CSRF terikat session.
- Origin validation: `CIHUY_ALLOWED_ORIGINS` wajib; production tidak memakai default localhost.
- CSRF: login memakai preauth token; mutation memakai session-bound token; stale/cross-context ditolak oleh existing logic.
- RBAC: owner/kasir tetap di handler existing; uji `/api/report` owner 200/kasir 403.
- Static: root allowlist, dotfile/traversal/symlink, no directory listing, no hidden DB/backup/media; API unknown JSON.
- Error: response API JSON tanpa traceback/path; startup error ke stderr; production guard exit 2.
- Production guard: dev/test true ditolak; `CIHUY_ALLOWED_ORIGINS` wajib; DB path wajib; static index wajib; schema v7.
- Fixture: `initialize_database` hanya menyisipkan fixture saat dev/test true; image runtime dengan DB clean -> login fixture 401.
- Logging: tanpa query string/cookie/token; no secret di kode/dokumen baru.

Residual P2 (bukan blocker P0-1):

- Container berjalan root (Dockerfile belum `USER`); volume P0-2 perlu kepemilikan/permission; rencanakan non-root + volume chown.
- Tanpa rate limiting/WAF/CSP di server ini; Railway/CDN dapat menambahkan. CSP harus diuji terhadap SPA/assets.
- Single process/instance; multi-replica SQLite perlu arsitektur baru.
- Tanpa compression/http2 bawaan; Railway/proxy dapat menambah.
- Graceful shutdown teruji di Linux/WSL/podman; Windows `terminate()` bukan setara SIGTERM (test POSIX skip).

## 7. Regression (P0-1.7)

- Backend full (Python 3.12, `unittest discover -s backend -t .`): **282 tests, OK, 1 skip** (skip POSIX SIGTERM di Windows; 468.078s). Tidak ada failure.
- Backend production entrypoint targeted: **4 tests OK**; `test_graceful_shutdown` skip di Windows.
- Linux/WSL `python3 -m unittest backend.test_production_entrypoint -v`: **4/4 OK**, termasuk SIGTERM exit 0 dan port tidak listening setelah stop.
- Docker/podman runtime: health/static/SPA/404 JSON/no fixture/SIGTERM exit 0 (lihat §4).
- Frontend: `npm run typecheck` OK; `npm run lint` OK; `npm run test` **24 files/199 tests OK**; `npm run build` OK.
- Playwright full: `npm run test:e2e -- --workers=1 --retries=0` pada port 54173 — **146 passed, 6 failed** (10.4m). Failure ada pada spesifikasi katalog/recovery (`f3-evidence-flow`, `f3-ext`, `f3-manual-uat`, `f3-recovery`), bukan pada jalur production entrypoint (Playwright memakai Vite dev + fixture backend, bukan `backend.production`). Uji target ulang untuk 4 file spesifikasi gagal menghasilkan 29 passed/6 failed yang sama; ini regression repo-wide terpisah, bukan perubahan P0-1. Jangan diklaim full E2E hijau.
- Manual probe: login Owner/Kasir, `/api/report` 200/403, health/static/traversal/404 JSON; lihat §5.
- Tidak ada perubahan source POS/payment/inventory/correction/QRIS/RBAC; test baru hanya entrypoint/static/health/mode guard/shutdown.

## 8. Dokumentasi (P0-1.8)

- `docs/P0_1_PRODUCTION_ENTRYPOINT_REPORT.md` — laporan ini.
- `docs/RAILWAY_DEPLOYMENT_GUIDE.md` — setup Railway, env, drill, rollback, limitasi P0-2/P0-3.
- `docs/PRODUCTION_ENVIRONMENT_REFERENCE.md` — variabel, mode, cookie/CSRF, path, health, logging, daftar periksa.

Dokumen tidak memuat secret/password; fixture password test tidak dicantumkan.

## 9. Final review (P0-1.9)

- `git status`: file baru P0-1 = `Dockerfile`, `.dockerignore`, `docker/entrypoint.sh`, `backend/production.py`, `backend/test_production_entrypoint.py`, tiga dokumen. Modifikasi tracked sebelumnya (f5/schema/server/test/frontend/docs/evidence) tetap ada dan tidak dihapus/ditimpa; P0-1 tidak menulis ulang file itu.
- Tidak ada `reset`, `clean`, `checkout --force`, `amend`, `commit`, `push`, `merge`.
- Tidak ada perubahan database operasional/testing/UAT; temp DB hanya di `.local/test/` dan container test. Foto/backup/media/evidence tidak dihapus.
- P0-2/P0-3 tidak diubah: `database.py` allowlist masih ketat; `f6.restore_backup`/`verify_backup` tidak disentuh.
- Build/frontend dist di-host diubah artifact (`frontend/dist`, gitignored) untuk uji; tidak ada source frontend berubah.
- P0-1 bukan deploy produksi; Railway actual deployment tidak dilakukan sesuai larangan.

### Acceptance criteria

| Kriteria | Status | Bukti |
|---|---|---|
| Production Docker image berhasil dibangun | PASS | podman build 13 step sukses |
| Frontend dapat disajikan | PASS | `/`, `/owner/dashboard`, `/pos` 200 |
| API melalui same-origin | PASS | `/api/*` host/port sama; no CORS |
| SPA deep-link | PASS | 3 route 200 |
| PORT Railway berfungsi | PASS | container `PORT=18080` listen 18080 |
| Login Owner/Kasir | PASS | host probe 200 + session/CSRF |
| CSRF/RBAC lulus | PASS | login CSRF; report 200/403 |
| Production tidak memakai fixture | PASS | clean DB login fixture 401; guard dev/test |
| Static tidak mengekspos file sensitif | PASS | `/.env`/traversal 404; root allowlist |
| Graceful shutdown teruji | PASS | WSL 4/4; podman exit 0/no listener |
| Regression relevan lulus | PASS | backend 282 OK; frontend 199 OK; Docker runtime |
| Dokumentasi lengkap | PASS | 3 dokumen |
| Tidak ada perubahan tidak disengaja DB/media | PASS | temp DB only; no media/evidence deletion |

## 10. Temuan tersisa dan status

- **P0-2**: path volume `/data`/produksi masih ditolak oleh allowlist; deployment volume Railway belum bisa dipakai untuk data sebenarnya. Wajib sebelum production.
- **P0-3**: backup/restore/verify QRIS belum diperbaiki; rollback data QRIS tidak dapat diklaim aman.
- **P2**: container root, non-root/volume permission, rate limit/CSP/compression/http2, multi-replica, optional logging aggregator.
- **Railway actual deployment**: tidak dilakukan (larangan); deployment drill local/podman sudah dieksekusi.
- **Playwright full**: 146 passed/6 failed pada spesifikasi katalog/recovery; Uji target ulang mempertahankan 6 kegagalan yang sama. Ini regression repo-wide di luar jalur P0-1 (Playwright memakai Vite dev/fixture backend, bukan production entrypoint). Perlu perbaikan/terminal terpisah; P0-1 tidak mengubah frontend/katalog.
- **Status**: P0-1 PASS untuk lingkup entrypoint/routing/security/regression P0-1; namun full repo E2E belum hijau (6 failure katalog/recovery). Jangan menyatakan seluruh repo siap deployment hanya berdasarkan P0-1.

Status P0-1: **PASS untuk lingkup entrypoint/routing/security/regression**. Kelayakan deployment drill produksi: **CONDITIONAL** — P0-1 selesai, tetapi P0-2/P0-3 masih wajib. Jangan menandai aplikasi siap production hanya karena P0-1 PASS.