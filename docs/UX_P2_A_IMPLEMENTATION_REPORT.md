# UX P2-A — Implementasi Navigasi Riwayat Transaksi

- **Repository:** `Fahmi2680/cihuy-web`
- **Baseline:** `main` @ `53ee365`
- **Branch kerja:** `feature/ux-p2-a` (dibuat dari `53ee365`)
- **Tanggal:** 25 Desember 2026
- **Cakupan:** F-04 — filter dan nomor halaman Riwayat Transaksi hilang setelah membuka Detail lalu kembali.
- **Status:** Selesai dan disetujui untuk commit P2-A.

## Ringkas

Riwayat Transaksi sebelumnya menyimpan filter dan halaman di state React (`filters`, `offset`), lalu mengirimnya hanya saat tombol “Terapkan filter”/paginasi. Tombol Detail membuka `/transactions/:id` tanpa informasi kembali. Saat pengguna menekan Back, halaman Riwayat remount dengan state awal, sehingga filter dan halaman hilang. Refresh juga kehilangan semuanya karena URL tidak memuat parameter.

Perbaikan membuat URL query parameter menjadi sumber tunggal untuk filter dan halaman. Detail menerima `returnTo` ke URL Riwayat dan menyediakan tombol “Kembali”; Browser Back tetap bekerja karena entri histori berisi URL Riwayat yang lengkap.

## Temuan final review dan perbaikan tambahan

Final review menemukan tiga hal yang perlu ditangani setelah implementasi awal:

1. **Respons stale pada permintaan berurutan.** Bila filter/halaman berubah cepat, respons halaman 1 bisa datang setelah respons halaman 2 dan menimpa data halaman 2. `TransactionHistoryPage` sekarang memakai `requestId` untuk melewati respons/usulan yang tidak lagi terbaru; `loading` hanya dihentikan oleh permintaan aktif.
2. **Parameter query tidak valid tidak dinormalkan.** `parseFilters` dan `canonicalSearchParams` kini memvalidasi `date`, `period`, `shift_id`, `payment_method`, `status`, dan `page`. Nilai tidak valid dihapus/dibuang; halaman tidak valid kembali ke halaman 1. URL menjadi kanonik dengan `replace`.
3. **`returnTo` belum teruji untuk redirect jahat.** Ditambahkan spesifikasi keamanan yang mencoba URL absolut, protocol-relative (`//evil`), path lain (`/admin`), dan `javascript:`; semuanya tetap fallback `/history`. Tombol “Kembali” juga diuji dengan `returnTo` valid agar filter/halaman tetap.

Perbaikan ini hanya frontend dan tidak mengubah API, bisnis, atau backend. Regression ditambal agar menunggu baris halaman 2 berubah, bukan hanya indikator “Halaman 2 dari”, agar test tidak flake bila respons masih berjalan.

## Root cause

1. `TransactionHistoryPage` memakai `useState` untuk `filters` dan `offset`; perubahan filter/halaman tidak ditulis ke URL.
2. Link Detail membuka `/transactions/${sale_id}` tanpa `returnTo`, jadi tidak ada informasi state Riwayat yang perlu dipulihkan.
3. `TransactionDetailPage` hanya membaca parameter route; tidak ada fallback/penanganan kembali ke Riwayat.
4. Karena navigasi Detail unmount Riwayat, state memory hilang. Back/Refresh tidak dapat memulihkan filter/halaman.

## Perubahan

### `frontend/src/features/f6/TransactionHistoryPage.tsx`

- Membaca `date`, `period`, `shift_id`, `operator`, `payment_method`, `status`, dan `page` dari `useSearchParams()`.
- `filters`/`page` dihitung dari URL; input form memakai state draft terpisah. Tidak ada state aplikasi terduplikasi.
- “Terapkan filter” menulis URL dengan halaman 1. Paginasi menulis `page` pada URL. Reset mengosongkan URL dan kembali ke halaman 1.
- Offset API dihitung dari `page` (`(page - 1) * LIMIT`, `LIMIT = 20`).
- `parseFilters`/`canonicalSearchParams` memvalidasi dan menormalkan `date`, `period`, `shift_id`, `payment_method`, `status`, dan `page`; nilai invalid dibuang dan halaman invalid kembali ke halaman 1 dengan `replace`.
- `requestId` menolak respons/usulan lama bila filter/halaman berubah berurutan, sehingga respons halaman 1 tidak menimpa halaman 2.
- Jika URL meminta halaman di luar jumlah halaman, URL diperbaiki dengan `replace` ke halaman 1.
- Tombol Detail menyertakan `returnTo=/history<search>` sehingga filter/halaman ikut terangkul.
- Tidak ada perubahan backend dan tidak ada perubahan logika bisnis.

### `frontend/src/features/f6/TransactionDetailPage.tsx`

- Membaca parameter `returnTo`, memvalidasi origin dan path (`/history` saja), lalu tombol “Kembali” menavigasi ke sana.
- Fallback `returnTo` ke `/history` bila parameter tidak ada atau tidak aman; URL absolut, protocol-relative, path lain, dan `javascript:` ditolak.
- Tombol “Kembali” dengan `returnTo` valid tetap mempertahankan filter/halaman; browser Back/Forward juga diuji.
- Browser Back tetap berfungsi karena riwayat browser berisi URL Riwayat yang lengkap.

### `frontend/src/tests/e2e/f6-history-navigation.spec.ts` (baru)

Regression E2E untuk Owner dan Kasir:

- Menyisihkan 25 transaksi uji dengan operator yang sama, tanggal `2026-12-20`, metode `Tunai`, status `aktif`.
- Menerapkan filter tanggal/operator/metode/status, pindah ke halaman 2, buka Detail, tekan Back, lalu refresh.
- Mengassert URL (`date`, `operator`, `payment_method`, `status`, `page=2`), nilai input, indikator “Halaman 2 dari”, dan baris halaman 2.
- Setelah Back/Refresh, ulangi pengassertan; lalu klik Reset dan assert URL `/history`, input kosong, dan halaman 1.
- Menangkap screenshot sebelum/sesudah di `docs/evidence/UX_P2_A/`.

### `frontend/src/tests/e2e/f6-history-query-validation.spec.ts` (baru)

Regression untuk parameter query tidak valid, Back/Forward, dan perubahan jumlah transaksi:

- `page=999` -> halaman 2 (total 25, 2 halaman); `page=0`, `page=abc`, `shift_id=abc`, `status=invalid`, `payment_method=invalid`, `date=2026-13-99`, dan `period=2026-13` -> halaman 1 dengan parameter invalid dibuang.
- Back lalu Forward kembali ke URL halaman 2 yang sama; lalu Back lagi.
- Menghapus 20 transaksi hingga halaman 2 kosong -> URL otomatis halaman 1, filter tetap, baris 001 muncul dan 006 tidak.
- Menambah 10 transaksi -> halaman 2 tetap valid dan URL `page=2`.

`preparePage2` kini menunggu total 25 dan perubahan baris halaman 2, bukan hanya indikator halaman.

### `frontend/src/tests/e2e/f6-history-return-to-security.spec.ts` (baru)

Owner membuka Detail dengan `returnTo` absolut `https://evil.example/path`, `//evil.example/path`, `/admin`, dan `javascript:alert(1)`; menekan “Kembali” dan memastikan URL akhirnya `/history`. Test juga mencakup tombol “Kembali” dengan `returnTo` valid pada halaman 2 (di test navigasi Owner).

## Uji dan hasil aktual

### Regression baru

```text
$ npx playwright test src/tests/e2e/f6-history-navigation.spec.ts src/tests/e2e/f6-history-query-validation.spec.ts src/tests/e2e/f6-history-return-to-security.spec.ts src/tests/e2e/f6-history-report-reconciliation.spec.ts --reporter=list
Running 10 tests using 1 worker
  ok  1 ... Owner: filter operator dan halaman 2 bertahan setelah Detail/Back/Refresh
  ok  2 ... Kasir: filter operator dan halaman 2 bertahan setelah Detail/Back/Refresh
  ok  3 ... F6 bukti navigasi riwayat transaksi (screenshot)
  ok  4 ... Owner: parameter query tidak valid dinormalkan tanpa error
  ok  5 ... Owner: Back dan Forward kembali ke halaman 2 yang sama
  ok  6 ... Owner: halaman otomatis kembali ke 1 bila jumlah transaksi berkurang
  ok  7 ... Owner: halaman 2 tetap bila jumlah transaksi bertambah
  ok  8 ... F6 riwayat, bukti QRIS, laporan, rekonsiliasi dan backup
  ok  9 ... F6 upload PDF bukti QRIS menyembunyikan form dan bertahan setelah refresh
  ok 10 ... Owner: returnTo absolut/tautan jahat tidak membuka redirect
  10 passed (42.3s)
```

Repeatability:

```text
$ npx playwright test <spec P2-A> --repeat-each=2 --reporter=list
Running 16 tests using 1 worker
  ... 16 passed (1.1m)
```

Regression F6 yang sudah ada ikut dijalankan dalam 10 test di atas (2 test rekonsiliasi).

### Unit, typecheck, lint, build

```text
$ npm run test -- --reporter=dot
Test Files  29 passed (29)
Tests       264 passed (264)

$ npm run typecheck
(tidak ada error)

$ npm run lint
(tidak ada error)

$ npm run build
✓ 83 modules transformed
✓ built in 1.79s
```

### Bukti “sebelum” (baseline)

Untuk membuktikan regresi, halaman Riwayat sementara dipulihkan ke versi `HEAD` (tanpa perbaikan), lalu regression Owner dijalankan. Test gagal di titik yang sesuai: setelah Detail/Back, input Tanggal kosong (`expected "2026-12-20", received ""`). Bukti:

- `docs/evidence/UX_P2_A/before-history-after-back.png`
- Output Playwright: `expect(locator).toHaveValue` failed pada `getByLabel('Tanggal')`.

Setelah pengujian, versi perbaikan dipulihkan; working tree tidak lagi memakai versi baseline.

### Bukti “sesudah”

Screenshot dari test pada kode perbaikan:

- `01-history-page2-filter.png` — halaman 2 dengan filter tanggal/operator/metode/status.
- `02-history-after-back.png` — Back mempertahankan filter dan halaman 2.
- `03-history-after-refresh.png` — Refresh mempertahankan filter dan halaman 2.
- `04-history-reset-page1.png` — Reset kembali ke halaman 1 dan filter kosong.

Verifikasi gambar dilakukan dengan OCR (`tesseract`, bahasa Inggris) dan perbandingan piksel:

- 01/02/03 memuat `#F6NAV-e2e.owner-005` s/d `001`, `Halaman 2 dari 2`, `20/12/2026`, dan `Tunai`.
- 01 dan 03 identik (0 piksel berubah); 02 hanya berbeda 302 piksel pada area tabel (indikator scroll/pointer), bukan perubahan state.
- `before-history-after-back.png` memuat `#F6NAV-e2e.owner-025` s/d `020` dan tidak ada filter/halaman 2 (bukti baseline hilang).
- 04 memuat halaman 1 dengan baris `024`/`018`/`017` dan filter kosong, sesuai Reset.

Test juga mengassert baris: halaman 2 memuat `F6NAV-e2e.owner-001`, sedangkan halaman 1 setelah Reset memuat `F6NAV-e2e.owner-025`, sehingga bukti bukan hanya indikator teks.

## Penerapan acceptance test

| Langkah | Hasil |
|---|---|
| 1. Buka Riwayat Transaksi | ✅ Owner/Kasir |
| 2. Terapkan filter operator | ✅ filter tanggal/operator/metode/status disimpan di URL |
| 3. Pindah ke halaman 2 | ✅ URL `page=2`, 5 baris pada data 25 transaksi |
| 4. Buka Detail | ✅ link memuat `returnTo` |
| 5. Tekan Back | ✅ filter dan halaman 2 tetap; input terisi |
| 6. Pastikan filter dan halaman 2 aktif | ✅ URL dan UI diassert |
| 7. Refresh browser | ✅ filter dan halaman 2 tetap |
| 8. Pastikan state konsisten | ✅ URL sebagai sumber tunggal |
| 9. Hapus filter | ✅ Reset mengosongkan URL |
| 10. Halaman kembali sesuai aturan pagination | ✅ halaman 1 |

Uji dijalankan untuk **Owner** dan **Kasir** terpisah dengan fixture backend yang aman (bukan database operasional).

## Catatan teknis

- `TransactionHistoryPage` tidak lagi memakai `offset` state; halaman berasal dari URL.
- `returnTo` divalidasi: origin sama, path hanya `/history`; parameter lain diabaikan. Ini mencegah open redirect.
- `parseFilters` membuang nilai `date`/`period`/`payment_method`/`status`/`shift_id`/`page` yang tidak valid; URL kanonik memakai `replace`.
- `requestId` mencegah respons lama menimpa data saat filter/halaman berubah berurutan.
- Halaman tidak memiliki field search, sehingga tidak ada state search yang perlu diautomasikan. Filter yang tersedia (tanggal, periode, shift, operator, metode, status) semuanya dibaca dari URL.
- Perubahan formatting pada dua file JSX dijalankan dengan Prettier gaya repository (single quote, tanpa semicolon, CRLF); logika tidak diubah oleh formatting.
- `git diff --check` tidak ada warning.
- Base commit `feature/ux-p2-a` adalah `53ee365`; persetujuan commit P2-A diberikan dan perubahan akan di-commit.

## Berkas yang berubah

- `frontend/src/features/f6/TransactionHistoryPage.tsx`
- `frontend/src/features/f6/TransactionDetailPage.tsx`
- `frontend/src/tests/e2e/f6-history-navigation.spec.ts` (baru)
- `frontend/src/tests/e2e/f6-history-query-validation.spec.ts` (baru)
- `frontend/src/tests/e2e/f6-history-return-to-security.spec.ts` (baru)
- `docs/UX_P2_A_IMPLEMENTATION_REPORT.md` (laporan ini)
- `docs/UX_P2_A_FINAL_REVIEW.md` (hasil final review)
- Bukti lokal di `docs/evidence/UX_P2_A/` (gitignored; bukan artefak kode)