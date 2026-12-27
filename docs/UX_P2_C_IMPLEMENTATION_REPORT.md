# UX P2-C — Inventori Owner: Pagination Mutasi & Refinement Tabel Selisih

**Tanggal:** 25 Desember 2026
**Branch:** `feature/ux-p2-c`
**HEAD:** `f24bf71` (P2-A)
**Keputusan:** **PASS** — bukti akurat, dengan keterbatasan yang dinyatakan di bagian 8.

## 1. Ringkasan

P2-C menambahkan akses penuh ke riwayat mutasi stok lewat tombol **Muat Lebih Banyak** tanpa mengubah backend. Halaman default tetap memuat 50 mutasi terbaru; halaman berikutnya memakai `offset` sesuai kontrak API. Penggabungan data memakai dedupe berdasarkan `id`, sehingga tidak ada duplikat dan urutan tetap menurun (`id desc`).

Tabel selisih 12 kolom tetap lengkap. Perbaikan adalah kejelasan struktur tabel (`scope`, `caption`, `data-testid`), `min-w` agar kolom tidak terpaksa mengecil di layar kecil, dan `whitespace-nowrap` pada kolom numerik/waktu/status. Kolom dan perilaku aksi owner tidak diubah.

## 2. Baseline dan lingkup

- Repository: `C:\capstone\cihuy-web`
- P2-A: `f24bf71`
- P2-B dan P2-B.1 berada di working tree dan belum di-commit. Perubahan P2-B (`OwnerDashboard.tsx`, `OwnerDashboard.test.tsx`) tidak saya sentuh, staging, reset, atau commit.
- Branch kerja `feature/ux-p2-c` dipakai; seluruh perubahan uncommitted tetap terjaga.
- Tidak ada perubahan backend, database, migration, RBAC, approval/reject/recount, atau perhitungan stok.

Kontrak API yang sudah ada:

- `POST /api/stock-movement`
- Request: `{ limit?, offset? }`
- `limit` valid 1–500, default 50; `offset` integer >= 0.
- Response: `{ ok, stock_movement: [...] }`
- Query: `order by id desc limit ? offset ?`
- Tidak ada field `has_more` di response.

Karena response tidak memuat `has_more`, UI menentukan ada lagi dengan `items.length === 50`. Kondisi ini dapat memunculkan satu permintaan tambahan yang mengembalikan 0 baris bila jumlah data persis 50; UI kemudian menampilkan "Tidak ada mutasi tambahan".

## 3. Temuan audit sebelum implementasi

1. Halaman mutasi memuat tetap 50 baris dan tidak punya mekanisme halaman berikutnya.
2. API mendukung `offset`; 61 mutasi dapat dibagi 50 + 11 tanpa duplikat (bukti API sebelumnya).
3. Tidak ada indikator loading/error saat mengambil halaman berikutnya, tidak ada tombol retry, dan tidak ada kondisi akhir yang jelas.
4. Ganti tab/full refresh tidak me-reset pagination; state pagination bisa menempel pada data/filter yang berbeda.
5. Tabel selisih 12 kolom sebelumnya lebar 960 px di desktop, 708 px di 320/390, dan 720 px di 768; seluruhnya di dalam wrapper `overflow-x-auto`. Dokument tidak memiliki horizontal overflow di semua viewport, tetapi kolom di layar kecil sangat sempit dan aksi/header bisa terasa padat.
6. Tidak ada data yang dihapus: 12 kolom dan 7 kolom mutasi tetap ada.

Catatan penting: batas 50 bukan otomatis bug kehilangan data. Di sebelum implementasi, UI memang hanya menampilkan 50 baris; akses baris 51–61 tidak terbukti lewat browser. Setelah implementasi, akses itu terbukti.

## 4. Perubahan yang dilakukan

### 4.1 Pagination mutasi

`frontend/src/features/owner/InventoryPage.tsx`:

- `MOVEMENT_PAGE_SIZE = 50`.
- State baru: `movementOffset`, `movementLoading`, `movementError`, `movementHasMore`.
- `load()` memuat halaman pertama dengan `(50, 0)`, menyimpan `movementOffset` sebagai jumlah baris yang sudah dimuat, dan menetapkan `movementHasMore` berdasarkan panjang halaman.
- `loadMoreMovements()` memuat `(50, movementOffset)`, menggabungkan dengan dedupe `Set<id>`, menambah offset sesuai jumlah baris hasil, dan menetapkan `movementHasMore = items.length === 50`.
- Saat error, tampilkan pesan "Gagal memuat mutasi tambahan. Coba kembali." dan tombol **Coba lagi**.
- Saat loading, tombol berubah **Memuat...** dan status bawah menampilkan "Memuat mutasi tambahan...".
- Saat tidak ada lagi, tombol disembunyikan dan status menampilkan "Tidak ada mutasi tambahan."
- Saat data kosong, tampilkan `EmptyState` dan tombol muat lebih banyak tidak muncul.
- Ganti tab ke **Riwayat Mutasi** me-reset daftar/offset/has-more/error lalu memuat ulang. Ganti tab ke lain juga me-reset offset/has-more/error. Full refresh dan apply filter memakai `load()` sehingga kembali ke halaman pertama.
- Header menampilkan jumlah baris yang ditampilkan (`Menampilkan N mutasi`).

Perubahan ini hanya frontend. Backend tidak diubah karena `limit`/`offset` sudah memadai.

### 4.2 Refinement tabel selisih

- `data-testid="discrepancy-table"` dan `data-testid="mutation-table"`.
- `caption` sr-only untuk memberi nama tabel.
- `scope="col"` pada seluruh header.
- `min-w-[720px]` pada kedua tabel agar tidak menyusut ke lebar wrapper di layar sangat kecil.
- `whitespace-nowrap` pada ID, kolom numerik, waktu, dan status; kolom teks/produk/holder/operator tetap boleh membungkus.
- Tombol Detail/Setujui/Tolak/Hitung Ulang dan seluruh logika bisnis tidak diubah.

### 4.3 Test

`frontend/src/tests/e2e/p2-inventory-audit.spec.ts`:

- Test pagination 61: memastikan halaman pertama 50, halaman kedua 11, total 61 unik, ID 51/61 ada, dan urutan `61..1` (menurun).
- Test refresh/ganti tab: setelah reload, klik tab **Riwayat Mutasi** sebelum memeriksa 50 baris; ini keterbatasan state tab yang sah, bukan perubahan pagination.
- Test filter/tab reset: setelah 61, pindah ke Selisih, terapkan filter, kembali ke Mutasi; harus kembali 50 lalu 61.
- Test error/retry: `offset=50` di-block 500, verifikasi pesan error dan data 50 tetap utuh, lalu retry dan dapat 61.
- Test loading/kondisi akhir: halaman kedua dikembalikan 0 setelah delay; verifikasi loading dan 50 baris tetap.
- Test kosong: hapus `stock_movement`, verifikasi EmptyState dan tanpa tombol muat lebih banyak.
- Test RBAC Kasir: akses `/owner/inventory` diarahkan ke `/dashboard` dan judul Inventori tidak muncul.
- Test ini juga menulis `mutasi-61-ids.json` berisi daftar ID, jumlah unik, dan flag 51/61.

Penambahan `login(page, 'owner')` dan klik tab setelah reload di test pagination adalah perbaikan setup test yang sebelumnya tidak login/berasumsi state tab tersimpan. Assertion yang sudah ada tidak dilemahkan.

## 5. Bukti tabel 12 kolom

Data dari `docs/evidence/UX_P2_C/{before,after}/selisih-*-dom.json`.

| Viewport | Sebelum: table / wrapper | Sesudah: table / wrapper | Catatan |
|---|---|---|---|
| 1920×1080 | 960 / 960 | 960 / 960 | dokumen 1920/1920; tidak ada overflow halaman |
| 1440×900 | 960 / 960 | 960 / 960 | dokumen 1440/1440 |
| 1366×768 | 960 / 960 | 960 / 960 | dokumen 1366/1366 |
| 768×1024 | 720 / 720 | 786 / 720 | internal scroll 66 px di wrapper; dokumen 768/768 |
| 390×844 | 708 / 342 | 786 / 342 | internal scroll disengaja; dokumen 390/390 |
| 320×700 | 708 / 272 | 786 / 272 | internal scroll disengaja; dokumen 320/320 |

Seluruh tabel tetap punya 12 `columnheader` dan 3 baris data di fixture. Kedua tabel (selisih dan mutasi) memakai `min-w-[720px]`. Di 768, tabel 786 px menyisakan scroll internal 66 px karena kolom numerik/waktu/status tidak boleh terpuntir; ini trade-off keterbacaan. Di desktop, tabel 960 px pas di lebar konten dan tidak ada scroll tabel.

Screenshot before/after tersimpan untuk keenam viewport. Bukti pagination 61: `docs/evidence/UX_P2_C/after/mutasi-61-1920.png` dan `mutasi-61-ids.json`.

## 6. Bukti pagination 61

Test `mutasi 61: halaman pertama 50, muat lebih banyak 11, tanpa duplikat` lulus dan menghasilkan:

- Halaman pertama: 50 baris, ID `61…12`.
- Halaman kedua: 11 baris, ID `11…1`.
- Total: 61 baris, 61 ID unik.
- Urutan: menurun konsisten (`61, 60, …, 1`).
- ID 51 dan 61 muncul.
- Setelah halaman kedua, status "Tidak ada mutasi tambahan" tampil.

`mutasi-61-ids.json` memuat `firstPageIds` (50), `allIds` (61), `uniqueIds` (61), `contains51`, dan `contains61`.

Test lain:

- Refresh/ganti tab: 50 → 61, lalu ganti tab dan kembali → 50 → 61 tanpa duplikat.
- Filter/tab reset: 61 → filter → kembali Mutasi → 50 → 61, unik.
- Error/retry: halaman kedua 500 → pesan error, 50 baris tetap; unroute → **Coba lagi** → 61 unik.
- Loading: halaman kedua 0 setelah delay → loading terlihat, 50 baris tetap.
- Kosong: `stock_movement` dikosongkan → EmptyState "Belum ada mutasi", tanpa tombol muat lebih banyak.
- Kasir: akses owner inventory diarahkan ke dashboard, judul Inventori tidak muncul.

## 7. Hasil pengujian

Perintah dan hasil aktual:

```text
npm run typecheck   -> pass
npm run lint        -> pass (max-warnings 0)
npm run build       -> pass (Vite build; ada warning chunk >500 kB yang sudah ada)
npm test            -> 29 files / 266 tests pass (run kedua)
Playwright after    -> 13/13 pass (45.8 s)
```

Catatan:

- Full run Vitest pertama menghasilkan 1 failure di `CashierDashboard.test.tsx` (test yang tidak terkait P2-C); test itu lalu lulus saat dijalankan tunggal, dan full run kedua lulus 266/266. Tidak ada perubahan pada file CashierDashboard.
- `git diff --check` hanya menampilkan warning CRLF pada `OwnerDashboard.tsx` yang merupakan working tree P2-B, bukan file yang diubah P2-C.
- Build menghasilkan warning chunk >500 kB yang sudah ada; build tetap sukses.

## 8. Risiko, keterbatasan, dan hal belum teruji

1. API tidak punya `has_more`; implementasi memakai panjang halaman 50. Jika API berubah menganggap 50 baris sebagai akhir padahal masih ada, UI mungkin melakukan satu permintaan tambahan yang mengembalikan 0. Siklus ini aman dan hanya memunculkan kondisi akhir, tetapi bukan deteksi server-side yang eksplisit.
2. Tabel 768×1024 memiliki scroll internal 66 px karena `min-w` dan `nowrap`. Ini dipertahankan untuk keterbacaan kolom; jika persyaratan adalah nol scroll di 768, perlu menurunkan `min-w` atau menghentikan `nowrap`, dengan konsekuensi kolom lebih sempit.
3. Belum diuji skenario jaringan penuh offline, kegagalan DB 503, atau timeout lebih dari 900 ms; E2E menguji HTTP 500 dan delay 900 ms.
4. Belum diuji performa ribuan mutasi atau scrolling tabel besar; fixture 61 cukup untuk bukti pagination.
5. Suite black-box seluruh proyek dan UAT manual tidak dijalankan di sesi ini; regression yang dijalankan adalah Vitest, Playwright P2-C, typecheck, lint, dan build.
6. Tidak ada perubahan backend, jadi test backend tidak dijalankan ulangan untuk perubahan backend.

## 9. Definition of Done

- Akses mutasi ke-51 sampai ke-61 melalui UI: **terbukti** (13/13 Playwright; JSON ID).
- Tidak ada mutasi hilang/duplikat: **terbukti** (61 unik, urutan 61..1).
- Pagination stabil: **terbukti** (refresh, tab, filter reset).
- Error/loading/empty state: **terbukti**.
- Tabel selisih terbaca dan tetap 12 kolom: **terbukti** di 6 viewport; 768/mobile memakai scroll internal tabel.
- Tidak ada horizontal overflow halaman: **terbukti** (dokumen scrollWidth = clientWidth di semua viewport).
- Regression lulus: **terbukti** (Vitest 266/266 run kedua; Playwright 13/13; typecheck/lint/build pass).
- Dokumentasi dan bukti visual: **tersedia**.
- P2-B tetap utuh: **terbukti** (working tree P2-B tidak saya sentuh; tidak ada staging/commit/reset).

**Keputusan akhir: PASS**, dengan catatan risiko pada 768/mobile scroll internal dan keterbatasan pengujian di bagian 8.

## 10. Batasan git

Tidak ada commit, push, merge, deploy, `git clean`, `git reset --hard`, atau amend. Branch tetap `feature/ux-p2-c`; HEAD tetap `f24bf71`. Perubahan P2-B/P2-B.1 di working tree tetap ada dan tidak dihapus.