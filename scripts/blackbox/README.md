# Black Box lokal

Gunakan Python 3.12 dengan dependensi `backend/requirements-test.txt`, Node dan npm. Di `frontend/` jalankan `npm ci` dan `npx playwright install chromium` bila browser belum tersedia. Kembali ke akar repo:

`python scripts/blackbox/bb-round.py --seed 20260101 --port 0`

Runner membuat DB baru dengan 51 koreksi, memulai backend dan Vite di loopback, menjalankan 31 tes Chromium (1 worker, 0 retry), lalu menghentikan server. Port 0 otomatis; port eksplisit 49152–65535. Hasil, screenshot, log Vite dan DB berada di `.local/testing/blackbox/bb-*/`. Tidak memakai DB bersama. Seed testing biasa tetap 48 koreksi.

Password acak dibuat per eksekusi jika `BB_TEST_PASSWORD` tidak disediakan. Untuk hanya membuat fixture, isi variabel itu melalui lingkungan privat lalu jalankan `python scripts/blackbox/seed_blackbox.py --seed 20260101`. Jangan simpan kredensial di repo. Setiap pemanggilan membuat direktori baru, bukan menimpa fixture lama.
