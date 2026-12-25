# UX P2-A — Final Review

- **Repository:** `Fahmi2680/cihuy-web`
- **Branch:** `feature/ux-p2-a`
- **Baseline:** `53ee365` (commit base branch; semua perubahan masih di working tree)
- **Tanggal:** 25 Desember 2026
- **Cakupan:** F-04 — filter/nomor halaman Riwayat Transaksi bertahan setelah Detail/Back/Refresh, plus validasi query, `returnTo`, dan pagination saat jumlah transaksi berubah.
- **Batasan review:** tidak push/merge/deploy; commit P2-A disetujui pada tahap berikutnya. Tidak mengerjakan P2-B/C/D; tidak menghapus artefak lama; working tree dipertahankan.

## Keputusan

**PASS** untuk working tree saat ini.

Catatan penting: final review menemukan dua defect P2-A yang perlu diperbaiki agar kriteria uji stabil, lalu keduanya diperbaiki di working tree:

1. Respons stale saat filter/halaman berubah berurutan (respons halaman 1 menimpa halaman 2) — diperbaiki dengan `requestId` guard.
2. Parameter query tidak valid belum dinormalkan — diperbaiki dengan `parseFilters`/`canonicalSearchParams` dan regression test.

Keduanya frontend P2-A, tidak mengubah API/bisnis/backend. Persetujuan commit P2-A diberikan; dua diff tambahan ini akan di-commit bersama P2-A. Tidak ada push/merge/deploy.

## Ringkas

- URL query parameter menjadi sumber tunggal untuk filter dan halaman; Detail menerima `returnTo` dan tombol “Kembali”.
- `returnTo` divalidasi origin/path hanya `/history`; fallback `/history`.
- Parameter `date`, `period`, `shift_id`, `payment_method`, `status`, `page` divalidasi/dinormalkan; halaman invalid ke halaman 1.
- `requestId` menolak respons/usulan lama saat filter/halaman berubah cepat.
- Tidak ada perubahan backend, API, database, atau logika bisnis.

## 1. Audit seluruh Git diff P2-A

Perintah aktual:

```text
$ git diff --name-status
M   frontend/src/features/f6/TransactionDetailPage.tsx
M   frontend/src/features/f6/TransactionHistoryPage.tsx

$ git diff --stat
 frontend/src/features/f6/TransactionDetailPage.tsx | 300 ++++++++++++++---
 .../src/features/f6/TransactionHistoryPage.tsx     | 357 ++++++++++++++++++---
 2 files changed, 558 insertions(+), 99 deletions(-)

$ git diff --check
(tidak ada warning)
```

Isi diff:

- `TransactionHistoryPage.tsx`: query param source of truth, draft form, pagination dari URL, sanitisasi, canonical URL, clamp halaman, `requestId`, `returnTo` pada link Detail, tombol Reset.
- `TransactionDetailPage.tsx`: `returnTo`/`safeReturnTo`, tombol “Kembali”, formatting JSX. Tanggapan API dan alur bisnis tidak diubah.
- Sebagian besar baris tambahan adalah formatting Prettier (single quote, tanpa semicolon, CRLF); logika yang berubah dilacak pada dua file di atas.
- Tidak ada file backend, schema, migration, API client, atau fitur bisnis di diff.

## 2. Acceptance criteria

Uji E2E Owner dan Kasir dengan fixture backend aman (bukan database operasional).

| Kriteria | Hasil |
|---|---|
| Buka Riwayat Transaksi | ✅ Owner/Kasir |
| Terapkan filter operator + tanggal/metode/status | ✅ URL berisi parameter; input terisi |
| Pindah halaman 2 | ✅ `page=2`, 5 baris pada data 25 transaksi |
| Buka Detail | ✅ link memuat `returnTo=/history...` |
| Tekan Back | ✅ filter dan halaman 2 tetap |
| Pastikan filter/halaman 2 aktif | ✅ URL dan UI diassert |
| Refresh browser | ✅ filter/halaman 2 tetap |
| State konsisten | ✅ URL sumber tunggal; draft form terpisah |
| Hapus filter | ✅ Reset kosong URL, halaman 1 |
| Halaman sesuai aturan pagination | ✅ halaman 1 |

Eksekusi aktual: **10 passed (42.3s)** untuk spesifikasi P2-A + F6 rekonsiliasi; **16 passed (1.1m)** dengan `--repeat-each=2`.

## 3. Keamanan `returnTo`

`safeReturnTo` memakai `new URL(value, window.location.origin)`, menolak origin berbeda dan path selain `/history`; hasilnya pathname/search/hash same-origin. `javascript:`, `//evil`, URL absolut luar, dan path lain jatuh ke `/history`.

Test `f6-history-return-to-security.spec.ts` mencoba:

- `https://evil.example/path`
- `//evil.example/path`
- `/admin`
- `javascript:alert(1)`

Semua tombol “Kembali” berakhir di `/history`. Test navigasi Owner juga memastikan tombol “Kembali” dengan `returnTo` valid tetap mempertahankan filter/halaman 2. Tidak ada open redirect yang teramati.

## 4. Invalid query parameters

Test `f6-history-query-validation.spec.ts` memverifikasi 8 kasus:

| Input | Hasil |
|---|---|
| `page=999` (25 transaksi, 2 halaman) | halaman 2, URL `page=2` |
| `page=0`, `page=abc` | halaman 1, `page` dihapus |
| `shift_id=abc` | parameter dihapus, halaman 1 |
| `status=invalid` | parameter dihapus, halaman 1 |
| `payment_method=invalid` | parameter dihapus, halaman 1 |
| `date=2026-13-99` | parameter dihapus, halaman 1 |
| `period=2026-13` | parameter dihapus, halaman 1 |

Semua kasus tanpa alert error dan URL dikanonkan dengan `replace`. Test juga memastikan parameter invalid benar-benar hilang dari URL, bukan hanya tampilan halaman.

## 5. Browser Back/Forward

- Test terpisah: buka halaman 2 dengan filter, buka Detail, `goBack` -> halaman 2 dengan filter; `goForward` -> Detail; `goBack` -> halaman 2.
- Test Owner/Kasir: filter halaman 2 -> Detail -> Back -> Refresh -> Reset; input/URL/indikator/baris diassert.
- Tombol “Kembali” dengan `returnTo` valid diuji pada halaman 2; `returnTo` jahat diuji terpisah.

Semua lulus; hasil 10/10 dan repeatability 16/16.

## 6. Pagination saat jumlah transaksi berubah

- **Pengurangan:** hapus 20 transaksi hingga halaman 2 kosong, reload -> URL halaman 1, filter tetap, baris `001` muncul, `006` tidak ada.
- **Penambahan:** tambah 10 transaksi, reload -> halaman 2 tetap valid (`page=2`, filter tetap).
- **Temuan tambahan:** test awal flake karena respons halaman 1 lama bisa menimpa halaman 2. Dipastikan dengan menunggu baris halaman 2 berubah, lalu ditambal `requestId` di `TransactionHistoryPage`; test tidak lagi hanya menunggu indikator teks.
- Repeatability: 16 test P2-A dua kali, semua pass.

## 7. Screenshot before/after

Files di `docs/evidence/UX_P2_A/` (gitignored, bukan artefak kode):

- `before-history-after-back.png` — baseline: halaman 1, filter hilang, baris `025` s/d `020`.
- `01-history-page2-filter.png` — halaman 2, filter aktif, baris `005` s/d `001`.
- `02-history-after-back.png` — Back mempertahankan halaman 2/filter.
- `03-history-after-refresh.png` — Refresh mempertahankan halaman 2/filter.
- `04-history-reset-page1.png` — Reset -> halaman 1, filter kosong.

Verifikasi gambar via OCR (`tesseract`) dan perbandingan piksel:

- 01/02/03 memuat `#F6NAV-e2e.owner-005` s/d `001`, `Halaman 2 dari 2`, `20/12/2026`, `Tunai`.
- 01 dan 03 identik (0 piksel berubah); 02 hanya 302 piksel berbeda di area tabel (scroll/pointer), bukan state.
- before memuat `025` s/d `020` dan halaman 1 tanpa filter — bukti regresi baseline.
- 04 memuat halaman 1 dengan baris `024`/`018`/`017` dan filter kosong.
- Test juga mengassert baris, bukan hanya indikator teks.

## 8. Tidak ada perubahan backend/fitur bisnis

- `git diff --name-status` hanya dua file frontend.
- Tidak ada perubahan API, schema, migration, SQL, backend service, atau logika bisnis.
- Build frontend tetap sukses; typecheck/lint tanpa error.
- Perubahan P2-A hanya navigasi/state URL/validasi input dan regression test.

## 9. Pekerjaan lama tidak tertimpa

- Base branch tetap `53ee365`; tidak ada commit/push/merge/deploy.
- `git status` menunjukkan hanya dua file sumber P2-A diubah; artefak lama (`docs/*.md`, `frontend/res-*.txt`, evidence) tetap ada dan tidak dihapus.
- File baru yang ditambahkan: tiga spec E2E P2-A, laporan implementasi, dan laporan final review ini.
- `git diff --check` bersih; tidak ada marker merge/conflict.
- Working tree dipertahankan sesuai batasan.

## 10. Dokumentasi dan regression tests

- `docs/UX_P2_A_IMPLEMENTATION_REPORT.md` diperbarui: temuan final review, perbaikan `requestId`/sanitisasi, test baru, hasil 10/10 dan 16/16, bukti OCR, serta daftar berkas.
- `docs/UX_P2_A_FINAL_REVIEW.md` — dokumen ini.

Hasil aktual:

```text
$ npx playwright test <4 spec P2-A/F6> --reporter=list
Running 10 tests using 1 worker
  ... 10 passed (42.3s)

$ npx playwright test <spec P2-A> --repeat-each=2 --reporter=list
Running 16 tests using 1 worker
  ... 16 passed (1.1m)

$ npm run test -- --reporter=dot
Test Files  29 passed (29)
Tests       264 passed (264)

$ npm run typecheck && npm run lint
(tidak ada error)

$ npm run build
✓ 83 modules transformed
✓ built in 1.79s
```

Catatan residual: satu test `CashierDashboard` bila dijalankan **sendiri** gagal konsisten karena assertion nama operator langsung setelah heading (timing/state pustaka); full suite 264 pass dan ini pre-existing/isolation, di luar P2-A. Tidak diubah karena batasan tugas dan bukan regression P2-A. Test P2-A yang relevan semuanya pass.

## Keputusan dan langkah berikutnya

**PASS** untuk P2-A pada working tree ini. Persetujuan commit P2-A diberikan; dua perbaikan tambahan (`requestId`, sanitisasi query) di-commit bersama P2-A. Tidak ada push/merge/deploy.