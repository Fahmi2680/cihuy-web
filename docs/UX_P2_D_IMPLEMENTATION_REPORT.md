# P2-D — Final UX Refinement (Dimsum Cihuy Web)

## 1. Baseline

- Branch: `feature/ux-p2-d`
- HEAD: `f24bf719b66dacd4f112b5cfd325ffd021f2b490`
- Working tree disimpan utuh; tidak ada `git clean`, `reset --hard`, amend, commit, push, merge, atau deploy.
- Database operasional, UAT, backup, dan data pelanggan tidak disentuh.
- Semua fixture/E2E memakai database/fixture terisolasi.
- Perubahan P2-C yang sudah ada (`OwnerDashboard.tsx`, `InventoryPage.tsx`, laporan/bukti prior) tetap ada dan tidak dihapus.

Hash file penting:

| File | SHA-256 HEAD | SHA-256 working tree |
|---|---|---|
| `frontend/src/features/cashier/PosPage.tsx` | `543c85cf976681c91eb72a6e9d8d2396c0d2cece7a8b6ca0262007929569d1e1` | `1ee5cece60be0f6b503c8d755349f27f0576672dcfd479362a4c44a210ea14c1` |
| `frontend/src/features/f6/ReportCharts.tsx` | `ad5774a2d3f57ca30016703b90b55299cadb0af10f45688a177ab5c7e3e464e2` | `941220c6900a517e3fd8d1c9d693fcca27ff060230ccf58ac17cc8be711b25ca` |
| `frontend/src/features/owner/CatalogPage.tsx` | `28015abcf355797bab97c2919b79f6a8bee47d61467ab4cd2dc29222ba5e3a28` | `66cd4c0118b98206d2c1251b9aff39499d362fe5ca59ad5e85d4623520d0fa4c` |
| `frontend/src/tests/unit/report-charts.test.tsx` | `31d5c7874f846afae016b1882a4b1b041cc4ae035e9437870ac693c63874b2d9` | `74695f96df058aab4310d187247727e9ed01a53a0e5320e66666c4a6ce5db3aa` |

## 2. Temuan audit

### A. Donut Komposisi Pembayaran

- Donut sebelumnya memakai ukuran tetap `h-52 w-52` (208 px) di dalam panel yang jauh lebih besar. Pada 1920x1080, panel tampil 1216x1952.8 px sedangkan donut hanya 182x182 px; banyak ruang kosong dan rasio tidak memanfaatkan container.
- Total/persentase dan sumber data tidak diubah. Perhitungan `tunai`, `qr`, `total`, `circumference`, dan `qrLength` tetap.
- Ada celah aksesibilitas di dialog Foto Produk dan modal Edit Produk: dialog inline belum memakai batas fokus `DialogSurface`/title id yang konsisten.

### B. POS dan keranjang

- Audit 16 area: grid produk, kartu, gambar, tombol tambah, kuantitas, keranjang kosong/isi, input jumlah, subtotal, uang tunai, QRIS, kombinasi, kembalian, tombol Bayar, modal struk, dan responsive.
- Metrik POS setelah perbaikan: 5 kartu, ukuran kartu 195.3x221.5 px di 1440/1920 dan 254x265.5 px di 320; tanpa `cardIssues`; document scroll = client width di semua viewport.
- Keranjang 2 item terukur 346 px wide; modal struk 392x403 px desktop dan 288x419 px di 320; tidak ada overflow.
- Ditemukan satu bug aksesibilitas: setelah struk ditutup, `DialogSurface` memindahkan fokus ke tombol Bayar yang sudah disabled, sehingga fokus berhenti di body. Perbaikan: fokus dipindah ke judul "Katalog produk" (`tabIndex={-1}`) setelah tutup.
- Tidak ada perubahan logika bisnis F4, idempotency, IndexedDB journal, atomic sale, validasi harga, pembayaran, rollback, CSRF, recovery, atau stock movement.

### C. Konsistensi dan dialog

- `CatalogPage` memakai `DialogSurface` untuk Foto Produk dengan `labelledBy={photoTitleId}`, focus containment, Escape, dan restorasi fokus.
- Modal Edit Produk diberi `titleId={modalTitleId}` sehingga `aria-labelledby` konsisten.
- Ukuran donut responsif memakai container clamp, bukan hardcoded 208 px.

## 3. Root cause

1. Donut pakai ukuran tetap; panel besar tetapi SVG kecil.
2. Dialog Foto Produk inline tanpa `DialogSurface`/title id, sehingga batas fokus dan restorasi fokus tidak konsisten.
3. Modal Edit Produk tidak meneruskan `titleId` ke `Modal`.
4. Setelah struk, tombol Bayar menjadi disabled; restorasi fokus ke elemen disabled tidak berhasil.

## 4. Implementasi

- `frontend/src/features/f6/ReportCharts.tsx`: SVG donut diganti menjadi `aspect-square h-auto w-[clamp(220px,55%,320px)] shrink-0`; `viewBox="0 0 180 180"` dan geometry tetap. Tidak ada perubahan nilai/persentase.
- `frontend/src/features/cashier/PosPage.tsx`: menambahkan `catalogHeadingRef`, `closeReceipt`, `tabIndex={-1}` pada judul Katalog produk, dan `onClose={closeReceipt}` pada modal struk.
- `frontend/src/features/owner/CatalogPage.tsx`: menambahkan `useId`, `modalTitleId`, `photoTitleId`; modal edit memakai `titleId`; dialog foto diganti `DialogSurface` dengan `labelledBy` dan `data-testid="catalog-photo-dialog"`.
- `frontend/src/tests/unit/report-charts.test.tsx`: assertion ukuran donut diubah dari `h-52 w-52` ke `aspect-square`, `shrink-0`, dan `w-[clamp(220px,55%,320px)]`; assertion parent `min-h-[220px]`/`flex-1` tetap. Ini update kontrak responsif, bukan penghapusan cek.
- E2E baru: `p2d-donut-audit.spec.ts`, `p2d-pos-audit.spec.ts`, `p2d-photo-dialog.spec.ts`.
- Bukti: `docs/evidence/UX_P2_D/before` dan `after` (60 file masing-masing: screenshot + DOM/layout JSON).

## 5. Daftar file berubah

Tracked:

- `frontend/src/features/f6/ReportCharts.tsx`
- `frontend/src/features/cashier/PosPage.tsx`
- `frontend/src/features/owner/CatalogPage.tsx`
- `frontend/src/tests/unit/report-charts.test.tsx`

Baru:

- `frontend/src/tests/e2e/p2d-donut-audit.spec.ts`
- `frontend/src/tests/e2e/p2d-pos-audit.spec.ts`
- `frontend/src/tests/e2e/p2d-photo-dialog.spec.ts`
- `docs/evidence/UX_P2_D/**` (before/after)
- `docs/UX_P2_D_IMPLEMENTATION_REPORT.md`

Tidak ada perubahan API, schema database, atau endpoint.

## 6. Before/after

| Area | Sebelum | Sesudah |
|---|---|---|
| Donut 1920x1080 | panel 1216x1952.8; SVG 182x182 | panel 575x444.7; SVG 297.5x297.5 |
| Donut 320x700 | donut kecil di panel besar | panel 238x406; SVG 220x220 |
| Kartu POS 1920 | 195.3x221.5 | 195.3x221.5 (tetap konsisten) |
| Kartu POS 320 | 254x265.5 | 254x265.5 (tetap konsisten) |
| Modal struk 1920 | 392x403 | 392x403 |
| Modal struk 320 | 288x419 | 288x419 |
| Fokus setelah struk | fokus ke tombol Bayar disabled/body | fokus ke judul "Katalog produk" |
| Dialog Foto Produk | inline `div role=dialog` tanpa title id | `DialogSurface` dengan `labelledBy`, focus containment, Escape, restorasi |

Semua 6 viewport donut: `textIssues = []`, `documentScrollWidth == documentClientWidth`, `bodyScrollWidth <= clientWidth`.

## 7. Hasil per viewport

Donut after:

| Viewport | Panel | SVG | Overflow | Text issues |
|---|---|---|---|---|
| 1920x1080 | 575x444.7 | 297.5x297.5 | none | 0 |
| 1440x900 | 525x411.3 | 270x270 | none | 0 |
| 1366x768 | 488x386.7 | 249.7x249.7 | none | 0 |
| 768x1024 | 670x404 | 320x320 | none | 0 |
| 390x844 | 308x388 | 220x220 | none | 0 |
| 320x700 | 238x406 | 220x220 | none | 0 |

POS after:

| Viewport | Card count | Card size | Keranjang item | Overflow |
|---|---|---|---|---|
| 1920x1080 | 5 | 195.3x221.5 | 2 | none |
| 1440x900 | 5 | 195.3x221.5 | 2 | none |
| 1366x768 | 5 | 190.7x218 | 2 | none |
| 768x1024 | 5 | 335x326.3 | 2 | none |
| 390x844 | 5 | 324x318 | 2 | none |
| 320x700 | 5 | 254x265.5 | 2 | none |

Modal struk after: 1920/1440/1366/768 = 392x403; 390 = 358x403; 320 = 288x419. Input cash/QRIS/Bayar terukur > 0 dan tidak ada overflow.

## 8. Hasil regression

- `npm test`: **29 files passed, 266 tests passed**.
- `npm run typecheck`: pass.
- `npm run lint`: pass (`--max-warnings 0`).
- `npm run build`: pass; Vite 8.4.2, 83 modules; warning existing chunk >500 kB, bukan error.
- P2-D E2E after: **13/13 passed** (POS 6 viewport, donut 6 viewport, photo dialog 1).
- Full Playwright sequential (`--workers=1`, 218 tests): **201 passed, 10 failed, 7 skipped**.
  - 8 kegagalan P1 closure/drawer/evidence karena spec memakai port hardcode `5173`/`5174` yang tidak dijalankan oleh harness P2-D (`ECONNREFUSED`); ini bukan regresi kode P2-D.
  - 2 kegagalan `f3-evidence-flow` karena selector `getByText` strict mode: teks yang sama ada di `<h2>` dan `<caption class="sr-only">`. Ini defect selector test, bukan perilaku app; tidak diubah agar assertion tidak dilunakkan.
  - P2-D sendiri 13/13 pass; unit 266/266 pass; typecheck/lint/build pass.

## 9. Bukti screenshot

Before/after di:

- `docs/evidence/UX_P2_D/before/` dan `after/`
- Dashboard/donut: `dashboard-*.png`, `donut-*.png` + `*-dom.json` untuk 6 viewport.
- POS: `pos-empty-*.png`, `pos-filled-*.png`, `pos-modal-*.png` + JSON; `pos-payment-*.png`.
- Metadata PNG diverifikasi (mis. donut panel 575x445, POS mobile 390x844, modal mobile 390x844).
- Screenshot dihasilkan Playwright dari halaman live; bukti kontra/overflow utama adalah DOM JSON, bukan nama file.

Catatan: verifikasi visual pakai model vision tidak dapat dijalankan karena kredit model habis; maka validasi ketat memakai DOM metrics, assertion Playwright, dan metadata PNG.

## 10. Risiko dan keterbatasan

- Full suite belum 218/218 karena 8 kegagalan port P1 dan 2 selector f3; keduanya non-P2-D dan tidak ditimbulkan perubahan ini.
- Tidak ada visual inspection otomatis; screenshot dan DOM metrics sudah ada.
- Perubahan fokus setelah struk mengalihkan fokus ke judul Katalog produk, bukan tombol aksi; ini disengaja untuk menghindari fokus ke elemen disabled.
- Jumlah kartu/keranjang dan nilai bisnis tidak diubah.
- Tidak ada deploy; perubahan tetap di working tree/branch.

## 11. Keputusan

**PASS untuk lingkup P2-D**: donut proporsional dan responsif, legend/total terbaca, POS/keranjang nyaman, tanpa overflow/clipping, pembayaran tidak regresi, P2-D E2E 13/13, unit 266/266, typecheck/lint/build pass, bukti before/after tersedia, dokumentasi lengkap.

Full repository masih menunjukkan 10 kegagalan non-P2-D pada full suite (8 port P1 + 2 selector f3); ini dicatat sebagai keterbatasan/risiko, bukan regresi P2-D. Tidak ada commit/push sebelum persetujuan eksplisit.