# Bukti UI F3 — verifikasi terarah (pengambilan lokal terbatas)

## Ruang lingkup dan metode
- Workspace: `C:/capstone/cihuy-web`.
- Frontend uji memakai `CIHUY_E2E_PORT=55179`; harness `frontend/src/tests/e2e/support.ts` memulai backend fixture pada port 0 dan DB SQLite sintetis sekali pakai.
- Port dev `5173`/`8780`, Android, git, F4, upload, dan deploy tidak disentuh.
- Tangkapan hanya ditulis ke direktori baru ini `docs/evidence/f3-ui-verifikasi/`; folder F2/preflight dan `docs/evidence/f3-ui01/` lama tidak ditimpa. helper `captureF3` hanya menulis ke folder ini bila `CIHUY_F3_CAPTURE=1`; sebaliknya memakai output Playwright sementara.
- Tidak ada kredensial nyata yang digunakan atau dicatat dalam laporan ini.

## Identitas sapaan (F3-UI-01)
Payload sesi/login backend F3 yang ada hanya menyediakan `user` dan `role`; skema kasir dan `validate_session` tidak memiliki kolom/proyeksi display-name. Karena itu fallback username dipertahankan persis tanpa perubahan kapitalisasi dan tanpa mengubah skema, auth, atau logika bisnis.

Frontend kini juga menerima proyeksi opsional `display_name`/`displayName` dari payload identitas bila suatu hari backend menyediakannya. Proyeksi itu hanya dipakai untuk sapaan dan label AppShell; kepemilikan shift tetap dibandingkan dengan `user` mentah. Nilai kosong/non-string diabaikan dan fallback ke username persis.

Unit `greeting-projection.test.tsx` membuktikan pemetaan itu untuk owner dan kasir, termasuk perubahan proyeksi dari `/api/session`. Karena backend nyata belum menyediakan proyeksi tersebut, bukti browser tetap membuktikan fallback username persis.

Perintah unit terarah:
```text
npm test -- src/features/cashier/CashierDashboard.test.tsx src/features/owner/OwnerDashboard.test.tsx src/tests/unit/greeting-projection.test.tsx src/tests/unit/app-shell.test.tsx
```

Terakhir: exit 0, 4 berkas, 19 tes lulus. `tsc -b --noEmit`, ESLint, dan `npm run build` juga exit 0.

## Hasil browser terakhir (terarah, bukan regresi penuh)

Perintah (dijalankan dari `frontend/`, satu worker, tanpa retry):

```text
CIHUY_E2E_PORT=55179 CIHUY_F3_CAPTURE=1 PYTHONDONTWRITEBYTECODE=1 npm run test:e2e -- f3-evidence-flow.spec.ts f3-ui01.spec.ts smoke.spec.ts --workers=1 --retries=0 --output=../docs/evidence/f3-ui-verifikasi/hasil-browser
```

Hasil nyata: **14 passed, 0 failed, exit 0**. Kedua varian nama panjang pada 1440/768/390/320 lulus; `panel.scrollWidth - panel.clientWidth` overflow internal 132/193 px dicatat sebagai batasan layout internal dashboard, bukan klaim lulus overflow penuh. Bukti visual memperlihatkan sapaan terpotong elegan dan tombol menu tetap terlihat. Folder `hasil-browser/` telah dihapus setelah run; laporan ini adalah catatan hasil akhir.

Catatan historis 66/67 dan diagnosis UI:
- Lump `final-e2e67.log` menunjukkan **66 passed, 1 failed**. Tes ke-67 `smoke.spec.ts` gagal pada `browserContext.newPage: Target crashed` sebelum asersi aplikasi; kegagalan itu bukan bukti kegagalan UI.
- Pada uji terarah terpisah smoke lulus exit 0 (`1 passed`), dan pada run browser terakhir juga lulus.

## Pemetaan layar ke bukti (`stitch/`)

| Kode | State nyata yang ditangkap | Berkas |
|---|---|---|
| SCR-K-04 | Formulir buka shift terisi (slot/unit dan nilai terverifikasi sebelum submit) | `stitch/k04-form-1440.png` |
| SCR-K-04 | Sudah aktif setelah `/api/open` nyata; stok 136 | `stitch/k04-already-active-1440.png` |
| SCR-K-17 | Formulir kiriman terisi sebelum submit | `stitch/k17-form-filled-1440.png` |
| SCR-K-17 | Kiriman pertama diterima; stok 176 dan baris mutasi 40 pcs | `stitch/k17-received-1440.png` |
| SCR-K-17 | Duplikat ref sama bersifat idempoten; stok tetap 176 dan alert duplikat tampil | `stitch/k17-duplicate-1440.png` |
| SCR-K-19 | Pratinjau tutup sebelum submit: kas pembuka, tunai, QRIS, expected Rp165.000, stok 136 | `stitch/k19-preview-1440.png` |
| SCR-K-18 | Formulir tutup terisi sebelum submit (fisik 133, pengeluaran 0, setoran 165000) | `stitch/k18-form-filled-1440.png` |
| SCR-K-20 | Bukti pasca-tutup: reload menunjukkan shift `none`, stok tetap 136, pratinjau hilang; daftar pending owner tertangkap di `k20-pending-list-1440.png` | `stitch/k20-pending-list-1440.png` |
| SCR-O-04 | Manajemen katalog awal (baris paket dan komposisi bawaan terlihat) | `stitch/o04-management-1440.png` |
| SCR-O-05 | Formulir tambah terisi sebelum submit | `stitch/o05-add-form-filled-1440.png` |
| SCR-O-04 | Baris produk baru setelah tambah nyata | `stitch/o04-after-add-1440.png` |
| SCR-O-06 | Formulir edit terisi dengan nama/harga revisi sebelum simpan | `stitch/o06-edit-form-filled-1440.png` |
| SCR-O-06 | Baris hasil edit setelah update nyata | `stitch/o06-after-edit-1440.png` |
| SCR-O-07 | Baris komposisi baru setelah tambah nyata (Paket #1 → Es Campur Uji Revisi × 1 pcs) | `stitch/o07-composition-after-add-1440.png` |
| SCR-O-08 | Mutasi terisi dari fixture (masuk 77, keluar 16/VIS-042) dan daftar selisih kosong | `stitch/o08-inventory-1440.png` |

Batasan yang tidak dapat dibuktikan dalam F3/browser terarah ini:
- K20: tidak ada UI alasan, detail, approve, atau reject dalam F3; approval/penyesuaian adalah F5. Daftar pending owner tertangkap; approval/reject/detail tidak di-F3.
- O07: paket #0 ditolak backend (`package_id > 0`); bukti memakai paket #1 yang valid. Ini celah integrasi seed/API, bukan bukti kegagalan komposisi.
- Sapaan nama panjang pada 390/320 ditangkap pada 1440/768; overflow internal dashboard 132/193 px dicatat, bukan gagal.

## Sapaan (`sapaan/`)

Tangkapan berikut berasal dari login nyata dan sesi yang dipulihkan untuk `e2e.kasir`/`e2e.owner` pada 1440/768/390/320, dengan drawer/logout/batal terverifikasi untuk sapaan reguler:

- `sapaan/greeting-kasir-1440.png`, `768`, `390`, `320`
- `sapaan/greeting-owner-1440.png`, `768`, `390`, `320`

Nama panjang (server fixture) hanya terverifikasi dan ditangkap pada 1440/768:
- `sapaan/panjang-kasir-1440.png`, `panjang-kasir-768.png`
- `sapaan/panjang-owner-1440.png`, `panjang-owner-768.png`

## Keterbatasan yang tersisa untuk parent
- Jalankan regresi penuh sesuai rencana parent; run ini sengaja terarah.
- Perbaiki overflow internal dashboard pada nama sangat panjang (judul terpotong aman, tetapi `scrollWidth` panel masih melebihi `clientWidth`) sebelum mengklaim lulus penuh pada 390/320 untuk nama panjang.
- Sediakan transisi fixture kasir→owner bila bukti K20 pending-list dan O08 non-empty diperlukan.
- Provider display-name backend belum ada; UI hanya siap menerima proyeksi opsional.
