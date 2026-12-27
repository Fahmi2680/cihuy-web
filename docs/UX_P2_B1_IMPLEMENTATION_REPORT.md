# P2-B.1 — Refinement Layout Owner Dashboard

## Ringkasan

- Branch: `feature/ux-p2-b`
- Baseline: `f24bf71`
- Scope: layout Owner Dashboard setelah P2-B (grid enam kartu statistik)
- Keputusan: **PASS untuk lingkup P2-B.1** berdasarkan bukti DOM/E2E, typecheck, ESLint, build, dan test.
- Tidak ada perubahan backend, database, API, business logic, atau komponen grafik.

## Root cause

Berdasarkan source dan pengukuran DOM pada `before`:

1. **Lebar konten tidak memakai lebar viewport.** Pada 1920×1080 dan 1440×900, `main` terukur 1120 px dan `metricsGrid` 1056 px; konten tidak memakai ruang samping yang tersedia. Pada 1920, bagian di luar `main` menjadi ruang kosong besar (terutama sisi kanan).
2. **Baris grafik + metode pembayaran hanya 2/3 + 1/3.** Grid `lg:grid-cols-3` membuat grafik 699 px dan metode pembayaran 341 px pada 1440/1920. Panel grafik tinggi 1369 px, sedangkan isi metode pembayaran hanya sekitar 403 px (header 48 + metode 214 + footer 45 + gap/padding). Karena grid item stretch, panel pembayaran diperpanjang ke 1369 px dan `justify-between` menyebarkan konten, menghasilkan ~966 px ruang kosong vertikal di dalam panel.
3. **Panel “Penjualan” terpisah di bawah.** Panel penjualan lebar penuh 1056×260, tidak sejajar dengan baris grafik/pembayaran; distribusi kolom tidak seimbang.
4. **Tinggi kartu metode pembayaran tidak proporsional.** Panel pembayaran tinggi mengikuti grafik, bukan isi sendiri, sehingga ada banyak ruang kosong internal.
5. **Tidak ada overflow horizontal**, tetapi distribusi dan stretching tidak optimal; masalah utamanya adalah lebar konten dan stretching baris, bukan overlap atau teks terpotong.

Perbaikan fokus pada tiga hal: memakai lebar konten proporsional, membuat grafik memenuhi lebar baris, dan menempatkan metode pembayaran + penjualan dalam satu baris proporsional tanpa stretching berlebihan.

## File yang berubah

- `frontend/src/features/owner/OwnerDashboard.tsx`
  - `main` memakai `max-w-[1280px]` (dari `max-w-7xl`) di tiga posisi `main`.
  - Bagian grafik diubah menjadi `<section className="min-w-0">` penuh lebar; tidak lagi `lg:col-span-2`.
  - Metode pembayaran dan penjualan ditempatkan dalam satu grid `grid-cols-1 lg:grid-cols-3 gap-gutter-md items-stretch`:
    - metode pembayaran: lebar 1 kolom (`1/3`);
    - penjualan: `lg:col-span-2` (`2/3`).
  - Panel penjualan berisi 4 `SummaryCard` dengan grid `grid-cols-1 sm:grid-cols-2` (sebelum `lg:grid-cols-4`), agar proporsional pada lebar 2/3.
  - `Prettier` dengan gaya proyek (`--single-quote --no-semi`) diterapkan untuk konsistensi indentasi/quote; tidak ada perubahan logika.
- `frontend/src/tests/e2e/p2-owner-dashboard-b1-audit.spec.ts` (baru)
  - Audit 6 viewport; mengambil `dom.json`, screenshot top/chart/payment/sales/recent/products/full-page, dan assertion `maxChildGap` serta overflow/teks.
- `docs/evidence/UX_P2_B1/`
  - Bukti `before` dan `after` untuk 1920×1080, 1440×900, 1366×768, 768×1024, 390×844, 320×700, termasuk screenshot dan `dom.json`.
- `docs/UX_P2_B1_IMPLEMENTATION_REPORT.md` (file ini)

Catatan: `frontend/src/features/owner/OwnerDashboard.test.tsx` sudah ada dari P2-B dan tidak diubah dalam sesi ini; 8 unit test OwnerDashboard tetap pass.

## Perbaikan

- Grafik memakai lebar penuh area konten, bukan 2/3. Ini memecah masalah “ruang kosong sisi kanan” dan membuat grafik memakai lebar secara proporsional.
- Metode pembayaran dan penjualan sejajar di desktop:
  - metode pembayaran 1/3;
  - penjualan 2/3;
  - tinggi panel dikendalikan isi, bukan stretching grafik.
- Panel penjualan memakai grid 2 kolom pada `sm` untuk 4 kartu di lebar 2/3; tidak ada kartu terlalu sempit.
- Jarak internal panel tetap `gap-gutter-md` (16 px); jarak antarseksi `gap-gutter-lg` (24/32 px menurut breakpoint).
- Tidak ada perubahan data, endpoint, label, komponen grafik, navigasi, atau perilaku.

## Hasil per viewport

Satuan: px. `docW` = document scroll width, `vw` = viewport width.

| Viewport | main before→after | metricsGrid before→after | Grafik before→after | Metode pembayaran before→after | Penjualan before→after | Tinggi halaman before→after | docW/vw after |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1920×1080 | 1120→1280 | 1056→1216 | 699×1369→1216×1953 | 341×1369→395×380 | 1056×260→805×380 | 2536→3240 | 1920/1920 |
| 1440×900 | 1120→1180 | 1056→1116 | 699×1369→1116×1830 | 341×1369→361×389 | 1056×260→739×389 | 2536→3127 | 1440/1440 |
| 1366×768 | 1106→1106 | 1042→1042 | 689×1361→1042×1740 | 337×1361→337×389 | 1042×260→689×389 | 2528→3036 | 1366/1366 |
| 768×1024 | 768→768 | 720→720 | 720×1894→720×1894 | 720×371→720×371 | 720×380→720×380 | 3705→3705 | 768/768 |
| 390×844 | 390→390 | 358→358 | 358×1491→358×1491 | 358×389→358×389 | 358×708→358×710 | 4299→4301 | 390/390 |
| 320×700 | 320→320 | 288→288 | 288×1480→288×1480 | 288×389→288×389 | 288×742→288×766 | 4396→4420 | 320/320 |

Pengukuran tambahan `after` (DOM):

| Viewport | Gap anak grafik | Gap anak pembayaran | Gap anak penjualan | Gap anak transaksi terbaru | Text issues |
|---|---:|---:|---:|---:|---:|
| 1920×1080 | 16 | 20.375 | 16 | 0 | 0 di semua panel |
| 1440×900 | 16 | 16 | 16 | 0 | 0 |
| 1366×768 | 16 | 16 | 16 | 0 | 0 |
| 768×1024 | 16 | 16 | 16 | 0 | 0 |
| 390×844 | 16 | 16 | 16 | 0 | 0 |
| 320×700 | 16 | 16 | 16 | 0 | 0 |

Catatan: gap pembayaran 20.375 px pada 1920 berasal dari sisa vertical setelah konten mengisi panel; masih di bawah ambang 64 px dan tidak menciptakan blank besar. Tidak ada horizontal overflow; `documentScrollWidth === viewportWidth` di semua viewport.

Screenshot before/after tersimpan:
- `docs/evidence/UX_P2_B1/before/<viewport>/dashboard-top.png`, `chart.png`, `payment.png`, `sales-today.png`, `recent.png`, `products.png`, `full-page.png`
- `docs/evidence/UX_P2_B1/after/<viewport>/...` dengan struktur yang sama.

## Hasil regression

| Kegiatan | Hasil |
|---|---|
| OwnerDashboard unit test (`OwnerDashboard.test.tsx`) | **PASS** — 8/8 |
| Full unit suite (`npm test`) | **PASS** — 29 files, 266/266 tests (run final) |
| Playwright P2-B dashboard layout (`p2-owner-dashboard-layout.spec.ts`) | **PASS** — 6/6 viewport |
| Playwright P2-B1 layout audit (`p2-owner-dashboard-b1-audit.spec.ts`) | **PASS** — 6/6 viewport |
| Typecheck (`npm run typecheck`) | **PASS** |
| ESLint (`npm run lint`, `--max-warnings 0`) | **PASS** — 0 warning |
| Build (`npm run build`) | **PASS** — Vite build berhasil; warning chunk >500 kB (existing, bukan error) |

Catatan: satu run awal full unit suite menunjukkan 2 kegagalan di `CashierDashboard.test.tsx` dan `DeliveryPage.test.tsx` yang tidak berhubungan dengan OwnerDashboard dan tidak reproducible pada run final (266/266). Tidak ada assertion yang dilemahkan; run final dan targeted OwnerDashboard tetap pass.

## Bukti visual / DOM

- Evidence sebelum/sesudah tersedia untuk keenam viewport, termasuk screenshot dashboard top, grafik, komposisi pembayaran, produk terlaris, penjualan hari ini, transaksi terbaru, dan full-page.
- `dom.json` setiap viewport memuat box, style, text issues, chart frames, metric cards, dan gap anak.
- Assertions audit mencakup: 6 kartu metrik, `maxWidth` 1280, tanpa horizontal overflow, tanpa text issues, gap anak ≤64 px, dan pada desktop grafik memenuhi lebar metricsGrid serta panel pembayaran/penjualan tinggi <600 px.

## Temuan yang belum terselesaikan / catatan

1. **Tinggi halaman meningkat** pada desktop karena grafik kini lebar penuh dan menumpuk 5 frame chart; pada 1920 halaman naik dari ~2536 menjadi ~3240 px. Ini trade-off yang disengaja untuk memakai lebar penuh. Jika diperlukan, langkah lanjutan bisa membatasi tinggi chart/panel grafik atau merapikan `ReportChartsSection`, tetapi itu di luar lingkup “tidak mengubah komponen grafik” dan tidak dilakukan.
2. Panel grafik 1920×1953 tetap tinggi; isinya memanjang mengikuti 5 frame chart, bukan blank internal. Tidak ada text overflow atau gap besar.
3. Full unit suite run awal punya 2 kegagalan flaky di area non-OwnerDashboard; run final 266/266. Bila dipakai sebagai gate CI, sebaiknya diulang/di-isolasi agar flakiness teridentifikasi, tetapi tidak ada indikasi regresi dari P2-B.1.
4. Tidak ada commit, staging, push, merge, atau deploy. Perubahan P2-B yang belum di-commit tetap ada.

## Keputusan

**PASS** untuk lingkup P2-B.1: enam kartu statistik P2-B tetap ada dan benar, data/API tidak berubah, grafik dan panel pembayaran memakai lebar secara proporsional, tidak ada overflow horizontal atau text issue di keenam viewport, dan regression yang diminta lulus.