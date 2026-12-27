# P2-B — Owner Dashboard Grid Enam Kartu

- Repository: `Fahmi2680/cihuy-web`
- Branch: `feature/ux-p2-b`
- Baseline/HEAD: `f24bf719b66dacd4f112b5cfd325ffd021f2b490`
- Tanggal: 25 Desember 2026
- Lingkup: grid enam kartu statistik Owner Dashboard. Tanpa fitur baru, tanpa backend/API/database, tanpa perubahan business logic.

## Keputusan

**PASS**

Grid enam kartu kini proporsional di semua viewport uji, tanpa overlap, tanpa horizontal overflow, dan tanpa teks terpotong. Data statistik identik sebelum/sesudah.

## Root Cause Audit

Sebelum perubahan, OwnerDashboard memakai:

```tsx
<section aria-label="Metrik Utama Bisnis" className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 ...">
```

`xl:grid-cols-5` aktif dari lebar 1280px. Karena itu:

- 1920, 1440, dan 1366 memakai 5 kolom; kartu ke-6 terjadwal ke baris kedua sehingga pola **5+1**.
- 768 memakai `sm:grid-cols-2` (2 kolom), dan mobile memakai 1 kolom.
- Lebar kartu pada 5 kolom hanya sekitar 195–198px. Label kartu 2–4 terpotong/truncate.
- Loading state memakai 5 skeleton dengan grid yang sama, sehingga juga memunculkan 5+1.
- Kartu 5 kolom berukuran sekitar 196–198 × 166 px; setelah 3 kolom ukuran stabil sekitar 337–341 × 136 px.

Breakpoint yang dipakai aplikasi: `sm` 640px, `lg` 1024px, `xl` 1280px. Konten dibatasi `max-w-7xl` (1280px).

## Perubahan

1. `frontend/src/features/owner/OwnerDashboard.tsx`
   - Grid metrik utama: `lg:grid-cols-3`, menghapus `xl:grid-cols-5`; ditambah `min-w-0`.
   - Loading grid: 6 skeleton (bukan 5), grid 3 kolom dengan `min-w-0`.
2. `frontend/src/features/owner/OwnerDashboard.test.tsx`
   - Menambahkan penjagaan enam `article` di metrik aktif.
   - Menambahkan test loading enam skeleton.
   - Menambahkan test error state owner tanpa grid metrik.
3. `frontend/src/tests/e2e/p2-owner-dashboard-layout.spec.ts` (baru)
   - Uji enam viewport, enam kartu, jumlah kolom grid, overlap, teks terpotong, horizontal overflow, dan snapshot data.
   - Mode `before` hanya mengambil bukti; mode default `after` mengeksekusi asersi.

Tidak ada perubahan backend, API, database, business logic, atau fitur baru.

## Bukti Viewport

| Viewport | Sebelum | Sesudah | Catatan |
|---|---|---|---|
| 1920×1080 | 5 kolom, 198.4×166, 3 teks terpotong | 3 kolom, 341.3×136, 0 masalah | 3×2 seimbang |
| 1440×900 | 5 kolom, 198.4×166, 3 teks terpotong | 3 kolom, 341.3×136, 0 masalah | 3×2 seimbang |
| 1366×768 | 5 kolom, 195.6×166, 3 teks terpotong | 3 kolom, 336.7×136, 0 masalah | 3×2 seimbang |
| 768×1024 | 2 kolom, 352×136, 0 masalah | 2 kolom, 352×136, 0 masalah | 2×3 adaptif |
| 390×844 | 1 kolom, 358×136, 0 masalah | 1 kolom, 358×136, 0 masalah | mobile mudah dibaca |
| 320×700 | 1 kolom, 288×136, 0 masalah | 1 kolom, 288×136, 0 masalah | mobile kecil |

Semua viewport: enam kartu tampil, tidak ada overlap, tidak ada horizontal overflow (`scrollWidth <= innerWidth`), dan tidak ada teks terpotong.

Data statistik identik sebelum/sesudah di keenam viewport:

`Rp40.000` · `Rp15.000` · `Rp25.000` · `1 transaksi` · `136 buah` · `0`

## Screenshot dan Bukti

Lokasi: `docs/evidence/UX_P2_B/`

| Viewport | Screenshot before | Screenshot after |
|---|---|---|
| 1920×1080 | `before-1920x1080-full.png` | `after-1920x1080-full.png` |
| 1440×900 | `before-1440x900-full.png` | `after-1440x900-full.png` |
| 1366×768 | `before-1366x768-full.png` | `after-1366x768-full.png` |
| 768×1024 | `before-768x1024-full.png` | `after-768x1024-full.png` |
| 390×844 | `before-390x844-full.png` | `after-390x844-full.png` |
| 320×700 | `before-320x700-full.png` | `after-320x700-full.png` |

Setiap screenshot disertai file `-layout.json` yang memuat ukuran kartu, posisi, jumlah kolom grid, hasil cek overlap, hasil cek teks, dan snapshot data.

## Regression

Perintah dan hasil aktual:

```text
npx vitest run src/features/owner/OwnerDashboard.test.tsx --reporter=verbose
Test Files  1 passed (1)
Tests      8 passed (8)
```

Termasuk:

- enam kartu metrik aktif;
- enam skeleton saat loading;
- error state owner tanpa grid metrik;
- test error laporan yang sudah ada.

```text
CIHUY_E2E_PORT=55175 P2_B_PHASE=after npx playwright test src/tests/e2e/p2-owner-dashboard-layout.spec.ts --reporter=list
6 passed (19.9s)
```

```text
npm run typecheck
PASS

npm run lint
PASS (0 warning)

npm run build
PASS — 83 modules transformed; Vite melaporkan warning chunk >500 kB pada bundle aplikasi, bukan error.
```

`git diff --check` juga bersih.

## Batasan dan Penyimpanan

- Tidak ada commit, push, merge, atau deploy.
- Branch `feature/ux-p2-b` tetap di HEAD `f24bf71`; perubahan P2-B ada di working tree.
- P2-C/D tidak dikerjakan.
- Artefak lama dan file untracked lain tetap utuh; tidak ada `git clean`/`reset`/penghapusan file lama.
- Perubahan backend/API/database dan business logic: tidak ada.