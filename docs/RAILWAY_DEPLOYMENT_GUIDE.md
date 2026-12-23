# Panduan Deployment Railway — P0-2 / P0-3

Lingkup: production entrypoint P0-1 + persistent volume/database P0-2 (static + API same-origin, health, Dockerfile, graceful shutdown, `/data` volume). P0-3 (backup/restore/QRIS integrity) telah diimplementasikan dan lolos test targeted; deployment Railway sungguhan belum dilakukan dalam sesi ini. Ini panduan drill, bukan pengesahan production.

## 1. Prasyarat

- Repo `cihuy-web` di branch `feature/f7` dengan `Dockerfile`, `docker/entrypoint.sh`, `backend/production.py`.
- Railway project/service dengan builder Dockerfile (Railway mendeteksi `Dockerfile` di root).
- Domain HTTPS resmi (mis. `https://app.example.com`) dan origin yang persis dipakai browser.
- Volume/state yang disepakati untuk SQLite, `photos/`, `product_photos/`, `backup/` di mount `/data` (P0-2). Target: `/data/cihuy.sqlite`, `/data/photos/`, `/data/product_photos/`, `/data/backup/`.
- Backup eksternal sebelum menyentuh data; P0-3 restore/verify QRIS belum tervalidasi.

Dilarang: memakai database testing/UAT sebagai production, fixture account, secret di repo, atau mendeploy dengan `CIHUY_DEV_MODE=true`/`CIHUY_TEST_MODE=true`.

## 2. Build lokal/drill image

Docker Desktop:

```bash
docker build -t cihuy-p01:test .
```

Podman/WSL (environment ini punya nftables/netavark yang perlu `--network host` saat build):

```bash
podman build --network host -t cihuy-p01:test .
```

Build memakai `npm ci` + `npm run build` di stage Node, lalu venv Python + `backend/requirements.txt` di stage runtime. Image hasil: runtime Python 3.12.8, static dist, entrypoint, tanpa dev/test.

Smoke container (Docker Desktop, port host 18080 -> container 8080; `PORT` container 8080):

```bash
docker run --rm -p 18080:8080 \
  -e PORT=8080 \
  -e CIHUY_DB_PATH=/app/.local/test/p01-docker.sqlite \
  -e CIHUY_STATIC_DIR=/app/frontend/dist \
  -e CIHUY_ALLOWED_ORIGINS=http://127.0.0.1:18080 \
  -e CIHUY_DEV_MODE=false \
  -e CIHUY_TEST_MODE=false \
  -v "$PWD/.local/test:/app/.local/test:Z" \
  cihuy-p01:test
```

Untuk Podman/WSL dengan network tidak bisa mapping, jalankan `--network none` dan akses lewat `podman exec` (loopback internal), atau gunakan Docker Desktop/CI normal dengan port mapping. Jangan jalankan dua instance pada database yang sama.

Smoke minimum:

```bash
curl -fsS http://127.0.0.1:18080/api/health
curl -fsS http://127.0.0.1:18080/ | head
curl -fsS http://127.0.0.1:18080/owner/dashboard | head
curl -fsS http://127.0.0.1:18080/pos | head
curl -sS -o /tmp/body -w '%{http_code}\n' http://127.0.0.1:18080/api/does-not-exist
# harus 404 dan JSON, bukan HTML
curl -sS -o /tmp/body -w '%{http_code}\n' http://127.0.0.1:18080/.env
# harus 404
```

Uji auth/RBAC hanya dengan DB uji sementara yang punya akun fixture; jangan menempelkan DB produksi. Login Owner/Kasir, `/api/session`, lalu endpoint RBAC (mis. `/api/report` owner 200/kasir 403). Setelah drill, hentikan container (`SIGTERM`); pastikan exit 0 dan port tidak listening.

Drill volume P0-2 (bukan deploy Railway):

```bash
docker run --rm -p 18081:8080 \
  -e PORT=8080 \
  -e CIHUY_DATA_ROOT=/data \
  -e CIHUY_DB_PATH=/data/cihuy.sqlite \
  -e CIHUY_STATIC_DIR=/app/frontend/dist \
  -e CIHUY_ALLOWED_ORIGINS=http://127.0.0.1:18081 \
  -e CIHUY_DEV_MODE=false \
  -e CIHUY_TEST_MODE=false \
  -v "$PWD/.local/test/p02-volume:/data" \
  cihuy-p02:test
```

Cek health 200 dengan `wal:true`, `media:true`, `storage:true`; uploads QRIS/product photo; restart container dengan volume yang sama; buka ulang media dan data; hentikan. Pastikan `/data/photos`, `/data/product_photos`, `/data/backup` terbuat dan tidak symlink. Jangan memakai smoke ephemeral sebagai data produksi.

## 3. Konfigurasi Railway

- **Build**: Dockerfile di root. Build command tidak perlu dioverride; stage frontend menjalankan `npm ci` dan `npm run build`, stage runtime memasang `backend/requirements.txt`.
- **Start**: entrypoint image (`/app/entrypoint.sh`) yang `exec python -m backend.production`. Jangan memakai `vite preview`, `npm run dev`, atau server dua process.
- **Port**: biarkan Railway menyuntikkan `PORT`; entrypoint membaca `PORT` dan meneruskannya ke `--port`. Jangan hard-code 8080 di Railway. `BIND_HOST` default `0.0.0.0`.
- **Health check**: path `/api/health`, interval 30s, timeout 3s, retries 3, start period 20s. Endpoint membuka DB read-write untuk probe (tanpa migrasi/mutasi data), memeriksa integrity, schema v7, WAL, media/storage writable, dan static.
- **Instances**: 1 (single instance). SQLite dan cache in-process tidak aman untuk multi-replica; jangan scale horizontal untuk P0-2.
- **Volume**: mount Railway di `/data`; DB `/data/cihuy.sqlite`, media/backup di bawah `/data`. Entrypoint membuat `photos/`, `product_photos/`, `backup/` dan menolak path di luar root. Tanpa volume, state hilang saat redeploy.
- **Environment** (nilai contoh; ganti domain):
  - `CIHUY_DEV_MODE=false`
  - `CIHUY_TEST_MODE=false`
  - `CIHUY_ALLOWED_ORIGINS=https://app.example.com` (jangan wildcard; jika ada subdomain, daftarkan eksplisit, tanpa trailing slash/path)
  - `CIHUY_DATA_ROOT=/data`
  - `CIHUY_DB_PATH=/data/cihuy.sqlite`
  - `CIHUY_STATIC_DIR=/app/frontend/dist` (default; boleh tidak diset)
  - `PORT` disuntik Railway; jangan override kecuali memang perlu
  - `BIND_HOST=0.0.0.0` (default)
- Tanpa variabel secret wajib untuk P0-2; sesi/CSRF ada di database dan mechanism existing. Jangan menambahkan secret ke repo; Railway secret store boleh dipakai bila suatu saat diperlukan.

## 4. Deployment drill (urut)

1. Build image di CI/lokal; pastikan exit 0 dan tidak ada warning yang menyembunyikan error.
2. Jalankan container dengan volume `/data` dan DB uji bersih (schema v7, tanpa fixture) di path uji; cek `/api/health` semua true dan `wal:true`.
3. **Bootstrap Owner pertama** (sekali saja pada volume baru):
   ```bash
   # Di container yang mengakses volume /data yang sama
   docker exec -it <container> python -m backend.bootstrap_owner
   # Atau di Railway: gunakan `railway run` atau shell container
   # Akan meminta username, lalu password dua kali (getpass pada TTY, tanpa echo)
   # Password minimal 12 karakter; non-TTY hanya membaca stdin pipe/file tanpa echo
   ```
   Verifikasi: Owner dapat login ke `/owner/dashboard`.
4. Cek `/`, `/owner/dashboard`, `/pos` 200 HTML; `/api/does-not-exist` 404 JSON; `/.env` 404; traversal raw 404.
5. **Owner mencatat Saldo Awal sebelum Kasir membuka shift pertama**: buka Inventori → Saldo Stok → **Catat Saldo Awal**, isi jumlah fisik produk (0 secara eksplisit bila toko memang belum berstok), periksa ringkasan, lalu konfirmasi. Jangan membuka shift terlebih dahulu; setelah shift pertama, pencatatan saldo awal tidak tersedia lagi. Jika volume production schema v7 sudah ada sebelum rilis fitur ini, selesaikan migrasi eksplisit di bagian “Kompatibilitas database production v7 pre-rilis” sebelum langkah ini.
6. Owner membuat akun Kasir melalui `/owner/accounts` (action: add, role: kasir).
7. Kasir login, buka shift pertama setelah saldo awal Owner tercatat; isi hitung fisik sesuai saldo aktual. Jangan mencatat saldo awal sebagai kiriman fiktif.
8. POS menampilkan produk aktif, transaksi pertama berhasil, stok berkurang sesuai komposisi.
9. Kirim `SIGTERM`/stop; cek exit 0, log `shutting down`, proses tidak tinggal, port tidak listening.
10. Restart container dengan volume yang sama; verifikasi Owner dan Kasir persist, data utuh.
11. Deployment Railway preview/staging jika disiplin data: gunakan DB ephemeral/tujuan uji, bukan produksi; cek health dan static di URL HTTPS; pastikan `Secure` cookie aktif (HTTPS), CSRF/origin benar.
12. Setelah P0-2, ulangi dengan volume production dan backup; P0-3 (backup/restore QRIS) telah diimplementasikan dan lolos test targeted, tetapi drill cutover/rollback pada Railway produksi belum dijalankan — jangan mengklaim deployment production/data-ready tanpa drill itu.
13. Catat waktu build, start, health, request contoh, exit code stop, dan gambar/image digest.

## 5. Rollback

- Railway: rollback ke deployment/image sebelumnya (previous deploy/golden image), hentikan instance baru, periksa health/log.
- Kode: image sebelumnya; entrypoint/static tidak boleh kehilangan `dist`.
- Data: pakai backup eksternal yang sudah diverifikasi. P0-3 telah diimplementasikan: `/api/backup/verify` harus lulus dan `/api/backup/restore` menujukan per-backup media, staging, verifikasi ulang, dan rollback. Untuk drill, gunakan volume/DB uji terpisah, bukan produksi. Restore tidak menujukan `/data/cihuy.sqlite` yang sedang dipakai.
- Jika volume/database rusak: hentikan service, jangan jalankan migrasi otomatis ke DB rusak; amankan salinan, periksa schema/integrity, lalu prosedur P0-2/P0-3.
- Setelah rollback, uji health, login, satu transaksi read-only/RBAC, dan static/deep-link; jangan langsung terima transaksi baru sampai valid.

## 5b. Drill P0-3 pada volume uji

1. Siapkan volume/DB uji terpisah (bukan `/data/cihuy.sqlite` operasional) dengan QRIS dan foto produk.
2. Ambil backup v2 melalui `/api/backup` (owner, CSRF), lalu `/api/backup/verify` sampai 200.
3. Restore ke path target terpisah (mis. `/data/restore-<uuid>/restore.sqlite`), bukan direktori aplikasi aktif; `overwrite` hanya untuk drill.
4. Buka database target dan pastikan QRIS/file produk, SHA-256, `integrity_check`, dan `foreign_key_check` cocok manifest.
5. Uji kegagalan: pilih file QRIS, ubah isi, dan pastikan verify/restore gagal; target tidak berubah/parsial.
6. Uji rollback overwrite: jalankan backup lama, restore backup baru dengan `overwrite=true`, lalu paksa gagal verifikasi dan pastikan target kembali ke kondisi lama.
7. Catat path, manifest SHA-256, jumlah file/record, hasil verify, hasil restore, dan log rollback.
8. Setelah drill lulus, terapkan prosedur yang sama pada Railway dengan volume produksi melalui jalur maintenance; jangan lakukan restore saat aplikasi aktif.

## 6. Limitasi / bloker

- P0-2: path volume `/data`/produksi kini didukung dengan root eksplisit dan kebijakan containment; deployment Railway data sungguhan belum diuji (tidak ada volume platform), dan P0-3 backup/restore QRIS sudah diimplementasikan dengan test targeted tetapi drill Railway belum dijalankan.
- P0-3: backup/restore/verify QRIS dan manifest v2 tervalidasi dengan test targeted; rollback setelah overwrite uji; drill produksi dan cutover Railway belum dijalankan.
- Single instance only; multi-replica SQLite tidak didukung.
- Container root (P2); volume permission/non-root perlu perbaikan.
- Tanpa rate limit/CSP/compression/http2 bawaan; tambahkan di platform/CDN bila perlu.
- Railway actual deployment tidak dilakukan; panduan ini untuk drill.
- Jika health 503: periksa DB path/schema, media/backup dir, static index, permission; jangan mengubah mode dev/test untuk menyembunyikan.

## 7. Daftar periksa sebelum deploy

- [ ] Image build sukses dari `Dockerfile` (npm ci/build, requirements).
- [ ] `CIHUY_DEV_MODE=false`, `CIHUY_TEST_MODE=false`.
- [ ] `CIHUY_ALLOWED_ORIGINS` = origin HTTPS eksplisit.
- [ ] `CIHUY_DATA_ROOT=/data` dan `CIHUY_DB_PATH=/data/cihuy.sqlite`; DB/media/backup di bawah volume; tidak ada path testing/UAT/operasional.
- [x] `/api/health` 200 dan semua check true (`wal`, `media`, `storage`).
- [x] `photos/`, `product_photos/`, `backup/` writable/non-symlink; permission sesuai user container.
- [x] Backup v2 mencakup database, manifest, QRIS (`photos/`), dan foto produk (`product_photos/`), lengkap dengan SHA-256 dan record counts.
- [x] `/api/backup/verify` mendeteksi file hilang/rusak, checksum mismatch, manifest rusak, dan target/database aktif tidak berubah.
- [x] `/api/backup/restore` memverifikasi, memulihkan media `photos/` + `product_photos/`, staging, verifikasi ulang, dan rollback.
- [ ] Drill restore pada Railway (cutover/rollback) dengan backup verifikasi dari volume production — belum dilakukan.
- [ ] `/` dan deep-link 200; `/api/unknown` 404 JSON; `/.env`/traversal 404.
- [ ] Login Owner/Kasir + CSRF/RBAC di DB uji; production tanpa fixture.
- [ ] Owner mencatat Saldo Awal **sebelum** Kasir membuka shift pertama; tombol hilang setelah tercatat.
- [ ] Tidak ada `backend/test_*.py` atau kredensial fixture di runtime image (`podman/docker run ... find /app/backend -name 'test_*.py'` kosong).
- [ ] `SIGTERM` exit 0, tidak ada proses yatim.
- [ ] Tidak ada secret/password/fixture di repo/image.

## Ganti, reset, dan pemulihan kata sandi

Owner dan Kasir: pilih identitas akun di sidebar → Ganti Kata Sandi. Isi kata sandi saat ini, kata sandi baru (12–128 karakter, bukan spasi saja, berbeda dari sebelumnya) dan konfirmasi. Setelah disimpan, masuk kembali. Semua sesi akun tersebut dicabut.

Owner: setelah memverifikasi identitas Kasir lewat kontak terdaftar, buka Manajemen Akun → Reset Kata Sandi pada akun Kasir yang tepat. Verifikasi dengan kata sandi Owner sendiri. Jangan gunakan kata sandi Owner sebagai kata sandi Kasir. Serahkan kata sandi baru melalui saluran rahasia terverifikasi dan minta Kasir segera menggantinya. Reset tidak menutup shift; masuk kembali dengan akun Kasir yang sama. Jika verifikasi dibatasi, tunggu hingga jendela pembatasan berakhir. Batas verifikasi berlaku per akun pelaksana dalam proses server, terpisah dari login.

### Pemulihan Owner yang sudah ada (bukan bootstrap)

1. Admin berwenang memeriksa permintaan terhadap daftar Owner yang telah disahkan, menghubungi kembali nomor terdaftar yang diperoleh secara independen dan meminta persetujuan penanggung jawab kedua. Jika identitas atau otorisasi meragukan, hentikan. Catat nomor tiket, waktu, admin, persetujuan dan hasil saja, tanpa rahasia.
2. Gunakan terminal interaktif privat pada layanan produksi dengan volume yang sama, dari direktori aplikasi. Pastikan `CIHUY_DATA_ROOT` dan `CIHUY_DB_PATH` menunjuk ke volume dan berkas yang benar, schema v7, serta `CIHUY_DEV_MODE=false` dan `CIHUY_TEST_MODE=false`. Jangan gunakan shell lokal tanpa volume, salinan DB, perekaman terminal, pipe, variabel kata sandi atau argumen rahasia.
3. Jalankan `python -m backend.recover_owner`. Masukkan nama pengguna Owner aktif, lalu kata sandi baru dua kali lewat prompt tersembunyi. CLI ini tidak membuat atau mengaktifkan akun, tidak mengganti peran, dan mencabut seluruh sesi target. Tidak ada tautan atau endpoint pemulihan publik. Jangan memakai `bootstrap_owner` untuk pemulihan.
4. Konfirmasikan pencabutan sesi lama dan login baru kepada Owner melalui saluran terverifikasi. Jika admin mengetahui kata sandi pengganti, Owner harus langsung menggantinya sendiri. Jika gagal, periksa akun, status aktif dan volume; jangan mengubah tabel secara manual.

### Saldo awal inventori sebelum shift pertama

Setelah Owner pertama dibuat dan login, buka Inventori → Saldo Stok → **Catat Saldo Awal** sebelum membuka shift pertama. Fitur ini hanya tersedia untuk database production baru yang dibuat oleh entrypoint production (memiliki penanda origin), belum memiliki aktivitas operasional, dan belum pernah mencatat saldo awal. Database legacy atau database yang sudah memiliki shift/penjualan/kiriman tidak dapat memakai fitur ini dan tidak diinisialisasi ulang.

Masukkan jumlah fisik untuk produk independent aktif (termasuk Stok Gabungan Dimsum ID 5) dalam satuan produk. Nol adalah nilai sah bila toko memang belum memiliki persediaan. Isi alasan/catatan opsional bila diperlukan (default “Saldo awal inventori”); ringkasan menampilkan total jumlah lintas produk tanpa konversi satuan. Periksa ringkasan pada dialog konfirmasi lalu simpan. Setelah berhasil, saldo sistem langsung bertambah, mutasi bertipe Stok awal terlihat di Riwayat Mutasi, dan tombol Catat Saldo Awal tidak tersedia lagi. Untuk database non-origin/legacy halaman menampilkan alasan mengapa tombol tidak tersedia dan tidak melakukan inisialisasi ulang. Restart, backup, dan restore mempertahankan saldo serta status. Jangan mencatat saldo awal sebagai kiriman fiktif atau mengubah tabel secara manual.

### Kompatibilitas database production v7 pre-rilis

Database production schema v7 yang dibuat oleh implementasi first-run sebelum penanda origin tidak otomatis mendapatkan `production_origin_marker` saat restart (fail-closed). Jangan reset, reseed, menghapus, atau membuat marker manual. Jika database tersebut benar-benar belum memiliki aktivitas operasional dan masih default production, admin dapat menjalankan migrasi eksplisit berikut pada volume yang sama:

1. Hentikan service dan buat backup database yang terverifikasi. Pastikan `CIHUY_DATA_ROOT`, `CIHUY_DB_PATH`, `CIHUY_DEV_MODE=false`, dan `CIHUY_TEST_MODE=false` menunjuk volume production; jalankan dari direktori aplikasi pada terminal privat.
2. Jalankan `python -m backend.migrate_production_origin --confirm`. Perintah memverifikasi bukti ketat: schema v7, tidak ada aktivitas operasional (shift/penjualan/kiriman/koreksi/selisih/QRIS), hanya satu mutasi awal sistem nol untuk ID 5, lima paket default `shared_pool` terhubung kategori Dimsum dengan komposisi 8, produk internal ID 5 aktif independent, dan kategori Dimsum/Lainnya aktif. Perintah hanya menambahkan `production_origin_marker` dalam satu transaksi; tidak mengubah akun, katalog, stok, atau riwayat.
3. Jika verifikasi gagal (`OPERATIONAL_ACTIVITY`, `UNSAFE_STATE`, `UNSAFE_MOVEMENTS`, `UNSAFE_CATALOG`, `UNSAFE_CATEGORY`, `UNSAFE_COMPOSITION`, `UNSAFE_BRANCH`), migrasi ditolak dan database tidak diubah. Untuk database yang sudah beroperasi, jangan memaksakan marker: saldo awal historis tidak dapat direkonstruksi tanpa mutasi fiktif; pertahankan data, lanjutkan operasional normal (kiriman/koreksi sesuai kejadian), dan gunakan volume baru hanya untuk deployment baru bila diperlukan. Jangan memakai `git clean`/reset database untuk mengatasi ini.
4. Setelah migrasi berhasil, restart service, login Owner, dan lanjutkan langkah 5 (Catat Saldo Awal) sebelum shift pertama.

Database production baru yang dibuat oleh entrypoint production sudah memiliki origin marker dan tidak perlu menjalankan migrasi ini. Database legacy dev/test tanpa marker tetap ditolak permanen.