# F4 Technical Closure Report — POS & Pembayaran

Tanggal: 17 Desember 2026
Branch: `feature/f4`
Base: `47d5c1d9addc2efc7216b9a2bf1a40dc5c260333`
Status teknis: FINAL GATE LULUS / SIAP UAT — bukan UAT final, bukan persetujuan bisnis/akademik.
Repository: `Fahmi2680/cihuy-web`
Scope: F4 POS web satu cabang, keranjang, Tunai/QRIS/Kombinasi, idempotency, pending journal/recovery, schema v6, RBAC/CSRF, dan integrasi frontend.

---

## 1. Requirement dan acceptance criteria

| ID | Requirement | Acceptance | Status |
|---|---|---|---|
| FR-EXT-POS-001 | POS sederhana satu cabang: produk aktif, qty, keranjang, subtotal/total, checkout atomik, histori minimum | Keranjang/keranjang multi-item, checkout satu transaksi, tidak ada mutasi parsial, receipt dari server | Lulus otomatis + UAT manual pending |
| FR-EXT-POS-002 | Pembayaran Tunai/QRIS/Kombinasi sesuai OD-EXT-1 | Tunai/QRIS/Kombinasi valid; kembalian konsisten; QRIS penuh tanpa input nominal manual; konfirmasi manual | Lulus otomatis; gateway/webhook tidak termasuk |
| FR-EXT-POS-003 | Stok/aggregate `safe_available`, shared_pool/untracked/independent, pending discrepancy | Penjualan melebihi safe_available ditolak; untracked tanpa movement; shared_pool agregat; tidak ada mutasi parsial | Lulus otomatis |
| FR-EXT-POS-004 | Idempotency key + fingerprint; replay tidak menggandakan | Key sama/fingerprint sama replay hasil; key/fingerprint berbeda 409 tanpa penulisan baru; concurrent satu sale | Lulus otomatis |
| FR-EXT-POS-005 | Pending recovery setelah reload/offline/request ambigu | IndexedDB menyimpan request asli; recorded selesai; not_recorded retry key asli; conflict/unverifiable menahan/eskalasi; tanpa force retry/delete | Lulus otomatis; recovery lintas device/restart nyata pending |
| FR-EXT-POS-006 | Harga final dari backend, tidak pernah mencatat harga berbeda dari tagihan disetujui | `expected_total` wajib; server recompute total; berbeda → 409 `PRICE_CHANGED` tanpa sale/stock movement/replay | Lulus otomatis (targeted regression) |
| FR-EXT-POS-007 | RBAC/CSRF/Origin/session; kasir hanya shift aktif miliknya | Kasir owner shift 403; owner/kasir sah; CSRF/Origin deny-by-default | Lulus otomatis |
| FR-EXT-POS-008 | Schema v6: `rejected_uuid`, `sale.idempotency_key`, `sale.fingerprint`; v5 legacy | Fresh v6 dan v5→v6 lulus; default init 5 bukan F4-ready; operasional v5/v6 tidak diubah | Lulus otomatis |
| FR-EXT-POS-009 | Cross-tab: dua tab user/shift sama | Dua tab independen boleh dua key/transaksi sah; retry transaksi sama memakai key sama; tanpa dedupe item/nominal; batas operasional didokumentasikan | Lulus E2E 2/2; koordinasi transaksi baru lintas tab TIDAK dijamin |
| DOC-01 | Dokumen sinkron: API_CONTRACT, OPENAPI, PRD, DATABASE_DESIGN, F4 plan/report, closure report | Status 501/schema v5 lama dihapus; endpoint sale/status aktual; YAML valid; v5/v6 jelas | Lulus |
| DOC-02 | Status upload bukti QRIS | UI F4 belum upload; `qr_photo_ref` opsional API; gateway/webhook tidak ada; requirement UI terbuka | Terbuka/didokumentasikan |
| UAT-01 | UAT perangkat nyata | UAT CihuyQA/device nyata: jaringan mundur, reload/restart, tab paralel, mobile | Pending — bukan UAT final |

Acceptance yang tidak boleh diklaim: UAT final, persetujuan bisnis/akademik, gateway QRIS, upload bukti QRIS UI, koreksi stok/approval F5, atau perlindungan transaksi baru lintas tab.

---

## 2. Implementasi final F4

### 2.1 Backend

- `backend/server.py`: `POST /api/sale` dan `POST /api/sale` action `status`. Validasi shift/owner/kasir, produk aktif/non-internal, qty 1..1000, harga dari katalog, snapshot `sale_item`, agregasi holder, `safe_available`, pembayaran OD-EXT-1, `expected_total`/409 `PRICE_CHANGED`, tombstone definitif, replay, status, dan transaksi atomik.
- `backend/inventory.py`: `safe_available`, `expand_sale_requirements`, agregasi independent/shared_pool, untracked tanpa movement, pending discrepancy konservatif.
- `backend/schema.py`: schema v6 dengan `rejected_uuid`, `sale.idempotency_key`, `sale.fingerprint`; migrasi v5→v6 fail-closed; default init 5 dokumentasikan bukan F4-ready.
- `backend/test_sale_f4.py`: 21 test POS/price/idempotency/recovery/status/RBAC/atomic.
- `backend/test_migration_v6.py`: 3 test fresh v6 dan upgrade v5→v6.
- `backend/f1_integration_test.py`: runner aktual 59 kasus/61 check, 0 failure.

### 2.2 Frontend

- `frontend/src/features/cashier/PosPage.tsx`: katalog, keranjang, Tunai/QRIS/Kombinasi, kembalian, konfirmasi QRIS, struk digital, pending panel, `expected_total`, guard submit, recovery.
- `frontend/src/features/f4/pendingSale.ts`: IndexedDB `cihuy-pos`/store `pending-sales`, request/payment asli + fingerprint, tanpa password/session/CSRF.
- `frontend/src/features/f4/saleFingerprint.ts`: SHA-256 kanonik, key tidak termasuk, termasuk payment/`qr_photo_ref`.
- `frontend/src/features/f4/pendingRecovery.ts` dan test: keputusan recorded/not_recorded/conflict/unverifiable/definitive rejection.
- `frontend/src/types/index.ts`: `SaleRequest.expected_total` wajib; payload sinkron.
- `frontend/src/tests/e2e/f4-cross-tab.spec.ts`: dua test E2E cross-tab.
- `frontend/src/tests/e2e/f4-pos-double-submit.spec.ts` dan smoke: double-submit/retry/reload/offline.

### 2.3 Dokumen

- `docs/API_CONTRACT.md` §13.11: status terimplementasi, `expected_total`, 409 `PRICE_CHANGED`, 503 `DB_UNAVAILABLE`, batas definitif/pending.
- `docs/OPENAPI.yaml`: `SaleRequestF4`, `SaleStatusRequest`, `SaleF4`, `SaleResponseF4`, `SaleStatusResponseF4`; `/api/sale` oneOf sale/status; response 400/401/403/409/422/503; YAML valid.
- `docs/PRD.md`: OD-EXT-1 diputuskan F4; `/api/sale` bukan 501; upload UI QRIS belum tersedia; batas residual.
- `docs/DATABASE_DESIGN.md` v1.4: catatan schema v6, default init 5 bukan F4-ready, v5→v6 fail-closed, operasional tidak diubah.
- `docs/F4_EXECUTION_PLAN.md`: status SELESAI/FINAL GATE, baseline/final counts, keputusan OD-EXT-1/schema/QRIS, final gate.
- `docs/F4_IMPLEMENTATION_REPORT.md`: remediasi FIX-01..05/A-D, defect register D-01..D-12, regresi, kandidat, risiko.
- `docs/F4_TECHNICAL_CLOSURE_REPORT.md`: laporan ini.
- Rencana F5 akan disiapkan setelah push di `docs/F5_EXECUTION_PLAN.md` (bukan implementasi).

---

## 3. Defect register

| ID | Defect | Status | Bukti/tes |
|---|---|---|---|
| D-01 | `checkStatus` not_recorded hanya set pesan, bukan `statusState`; retry disabled | Fixed | Playwright retry PASS; Vitest 150/150 |
| D-02 | Test rapid force-click mengubah state/modal; bukan duplikasi server | Test harness fixed | Playwright rapid PASS |
| D-03 | Test retry route abort menahan status/server | Test harness fixed (503 fulfilled; server tidak melihat percobaan pertama) | Playwright retry PASS |
| D-04 | Ekspektasi Vitest conflict belum mengikuti copy escalation final | Test expectation fixed | Vitest 150/150 |
| D-05 | DeliveryPage test flaky (finish dicek sebelum enabled) | Wait `toBeEnabled` ditambahkan | Vitest 150/150 |
| D-06 | Ketiadaan test perubahan harga C | Test unit baru | Vitest 150/150 |
| D-07 | Kebutuhan FIX-02/A-D belum punya test | 4 test backend baru | Backend 190/190 |
| D-08 | API_CONTRACT tanpa `DB_UNAVAILABLE` | Dokumentasi diperbarui | API_CONTRACT §7/§13.11 |
| D-09 | Race harga antara konfirmasi frontend dan penyimpanan backend | Fixed: `expected_total` wajib + server recompute + 409 `PRICE_CHANGED` tanpa sale/movement | `test_price_change_after_confirmation_is_rejected_without_sale` 409, tanpa sale/movement; backend 190/190 |
| D-10 | Checkout lintas tab: dua tab independen dapat membuat dua key/transaksi; belum ada koordinasi transaksi baru | Terbatas/dokumentasi: dua key sah; retry key sama via IndexedDB; tanpa dedupe item/nominal | E2E cross-tab 2/2; residual operasional |
| D-11 | `f1_integration_test.py` masih menuntut 501/not_implemented untuk `/api/sale` | Test runner diperbarui ke 200/400/422; 59/59 | F1 59/59 |
| D-12 | API_CONTRACT/OPENAPI/PRD/DATABASE_DESIGN/F4_PLAN masih menyatakan 501/schema v5 lama | Dokumen disinkronkan | YAML valid; grep 501 untuk `/api/sale`; docs diff |
| D-13 | Angka 118/118 pada permintaan gate bukan assertion F1 runner aktual | Dokumentasi perbedaan: F1 runner 59 kasus/61 check/0 failure; 118/118 historis Vitest F3, bukan F1; tidak ada pemetaan 1:1 | F1 59/59; Vitest 150/150; catatan ketidaksesuaian |

Tidak ada blocker Critical/High terbuka. D-10 residual operasional, D-13 dokumentasi ketidaksesuaian, dan UAT device nyata bukan blocker kode/tes; keduanya wajib ditutup pada UAT/final review.

---

## 4. Regression evidence (output aktual)

- Backend: `python3 -m unittest discover -s backend -t . -p 'test*.py' -v` → **190/190 OK** (196.418s). Termasuk `SaleF4Tests` 21/21, migration v6 3/3, F1/F3/F4 existing.
- F1 integration runner: `python3 backend/f1_integration_test.py` → **Total: 59, Failures: 0 / ALL TESTS PASSED**. Runner memancarkan 59 hasil dan 61 call `check`; tidak ada klaim 118 assertion F1. Angka 118/118 pada dokumen F3 adalah historis Vitest, bukan F1; tidak ada pemetaan 1:1.
- Vitest: `npx vitest run` → **18 files, 150/150 OK** (7.55s). Termasuk `PosPage.test.tsx` 11/11.
- Playwright: `npx playwright test --reporter=list` → **129/129 OK** (6.2m), termasuk 5 `f4-pos-double-submit.spec.ts` dan 2 `f4-cross-tab.spec.ts`.
- Typecheck/lint/build: `tsc -b --noEmit`, `eslint ... --max-warnings 0`, `npm run build` → PASS. Build `dist/assets/index-C6LXGtUA.js` 434.98 kB.
- `py_compile backend/server.py backend/test_sale_f4.py backend/test_migration_v6.py backend/f1_integration_test.py` → OK.
- `git diff --check` → 0 (warning CRLF pada file yang memang LF/CRLF; tidak ada error whitespace).
- Targeted cross-tab: 2/2 (dua tab independen dua key/transaksi; retry key sama via IndexedDB).
- Targeted price: `SaleF4Tests` 21/21, termasuk `test_price_change_after_confirmation_is_rejected_without_sale` (409 `PRICE_CHANGED`, tanpa sale/movement).
- Full backend/Vitest/Playwright dijalankan setelah perubahan `expected_total`, F1 runner, test `expected_total`, dan cross-tab spec; hasil di atas adalah final.

Catatan: test memakai fixture/`:memory:`/database sementara, bukan database operasional. Screenshot baru di `frontend/test-results/` (terisolasi), bukan menimpa `docs/evidence/`.

---

## 5. Price consistency dan race konfirmasi

- Frontend mengirim `expected_total` = total yang disetujui setelah refresh katalog; server menghitung subtotal/total/harga ulang dari katalog dan membandingkan.
- Jika total berbeda: server menolak 409 `PRICE_CHANGED` sebelum `sale`, `sale_item`, `stock_movement`, `replay` ditulis; tidak ada transaksi pada harga berbeda tanpa konfirmasi.
- Harga final/subtotal/total/kembalian tetap dihitung backend; harga klien tidak dipercaya.
- Target: satu transaksi berhasil, satu sale, satu set movement; price change tanpa sale/movement; replay key identik tidak menggandakan.
- Residual: harga bisa berubah antara refresh dan submit; karena `expected_total` wajib, transaksi ditolak, bukan dicatat salah. Kasir perlu refresh/re-confirm; ini perilaku aman, bukan bug.
- Targeted regression `test_price_change_after_confirmation_is_rejected_without_sale` lulus; backend 190/190.

---

## 6. Cross-tab checkout: bukti dan batas

Bukti E2E `f4-cross-tab.spec.ts` (2/2):

1. Dua tab, user/shift sama, checkout Tunai terpisah: dua request `/api/sale` dengan dua key berbeda; DB `sale` 2, `sale_item` 2 per transaksi, `stock_movement` 1 per transaksi; keduanya struk. Ini dua intent pelanggan yang sah; dedupe berdasarkan item/nominal sengaja tidak ada.
2. Tab pertama gagal 503 sebelum commit (pending disimpan); tab kedua reload, membaca IndexedDB, memakai `Kirim ulang` dengan key asli; satu sale/satu movement untuk key itu; tab pertama tetap pending/ambiguous sampai status dicek.

Batas:

- Tidak ada koordinasi "checkout intent baru" lintas tab; dua tab dapat membuat dua key/transaksi sah. Ini batas operasional, bukan klaim perlindungan lintas tab untuk transaksi baru.
- Retry transaksi yang sama memakai key/fingerprint/payload asli via IndexedDB; server idempotency mencegah duplikat.
- Tanpa deduplikasi berdasarkan kesamaan item/nominal; dua pelanggan dengan nominal/item sama tetap transaksi terpisah.
- IndexedDB dibagi per origin/Profil browser; tidak lintas device/profil; backend sumber status.
- Tab kedua yang dibuka sebelum pending ada perlu reload/re-evaluasi untuk membaca journal; UAT manual mencakup skenario ini.

---

## 7. Batas pending recovery

- Journal IndexedDB per operator/shift; request asli + fingerprint; tanpa password/session token/CSRF.
- `recorded` → tutup pending/struk; `not_recorded` → retry key asli sekali; `conflict`/`unverifiable` → tahan/eskalasi; `definitive_rejection` cocok → tombstone/pending sesuai bukti; generik/4xx/503/offline → pending tetap.
- Tanpa force retry/force delete tanpa bukti transaksi; 503 `DB_UNAVAILABLE` transien/retryable, bukan definitif.
- Recovery lintas device/server tidak dijamin client-only; central status reconciliation wajib.
- UAT: reload/restart nyata, jaringan mundur, tab paralel, perangkat mobile — pending.

---

## 8. QRIS manual tanpa gateway dan status upload bukti

- F4: QRIS statis/manual; konfirmasi merchant/operator; tanpa gateway/webhook/integrasi merchant otomatis. `qr_amount=total`, `cash_amount=0`, `received=total`.
- `qr_photo_ref` boleh dikirim lewat API sebagai referensi opsional, tetapi UI F4 belum memiliki upload/preview/bukti foto. Status requirement upload bukti QRIS UI: **belum tersedia/terbuka**.
- Tidak ada klaim bahwa bukti QRIS tersedia/terverifikasi otomatis; konfirmasi QRIS tetap manual operator.
- SCR-K-15/SCR-K-16 (upload bukti QRIS UI) open; belum termasuk acceptance F4 teknis.
- F5/F6 dapat menyiapkan upload/verifikasi bukti dan rekonsiliasi QRIS, tetapi tidak dimulai sekarang.

---

## 9. UAT perangkat nyata yang masih pending

- CihuyQA/emulator atau device nyata: POS Tunai/QRIS/Kombinasi, kembalian, struk, pending/reload/restart, jaringan mundur, retry 503/ambiguous, tab paralel, mobile 320/390/768/1440.
- UAT fixture DB, bukan database operasional; catat hasil dan retest.
- UAT final dan persetujuan bisnis/akademik belum dijalankan/diklaim.
- Deadline Capstone: 21 Desember 2026 12.00 WIB; saat ini 17 Desember 2026.

---

## 10. Technical closure vs operational acceptance

- Technical closure F4: final gate lulus — code, targeted/full regression, schema v6, dokumentasi, dan kandidat commit diaudit. Status: **SIAP UAT**.
- Operational acceptance: manual UAT perangkat/jaringan/tab, hasil bisnis/akademik, dan keputusan QRIS/upload UI masih pending. Tidak diklaim selesai.
- Teknis "lulus" tidak sama dengan "UAT final"; laporan ini tidak mengklaim persetujuan bisnis/akademik atau UAT final.

---

## 11. Persiapan F5 (bukan implementasi)

`docs/F5_EXECUTION_PLAN.md` menyusun rencana F5 berdasarkan PRD dan API_CONTRACT §13.12, dengan prioritas:
1. Approval/reject discrepancy dan stock adjustment (F5; exact one `penyesuaian` movement on approve; reject → `recount_required`, no movement).
2. Retur/refund dan fungsi Owner wajib (akun, approval/reject, discrepancy, adjustment, retur, backup/recovery sesuai PRD/API §13.12).
3. F5/F6 dependencies: approval/adjustment tetap F5; history/reports/reconciliation F6; F5 tidak memulai implementasi sebelum persetujuan owner.
4. F5 tetap schema v6; pending_delta/approve logic; no automatic adjustment; no force delete/retry; operasional tidak disentuh.
5. Acceptance F5: owner-only approval/reject, stale 409, one movement, retur/refund, audit; F6 reconciliation after F5.

F5 belum dimulai; ini hanya rencana/persiapan.

---

## 12. Commit/push verification

- Base: `47d5c1d9addc2efc7216b9a2bf1a40dc5c260333`; branch `feature/f4`; HEAD awal sama.
- Kandidat diaudit individual (35 non-evidence file: 22 modified + 13 untracked individual, termasuk isi `frontend/src/features/f4/`); 49 PNG `docs/evidence/` tetap di luar commit; tidak ada `git add -A`.
- Tidak ada file credential/database/log/build artifact dalam kandidat; `git diff --check` 0; index awal kosong.
- Commit message: `feat(f4): implement POS payments and resilient transaction recovery`.
- Push normal, tanpa force-push/amend/rebase/merge; upstream `origin/feature/f4` ditetapkan.
- Setelah push: SHA lokal/remote harus identik, ahead/behind 0/0, index bersih; working tree boleh masih berisi 49 PNG evidence yang tidak ikut commit.
- Jika gate gagal: hentikan sebelum commit/push. Pada gate ini, regression/acceptance teknis lulus; UAT final/bisnis/akademik masih pending.

---

## 13. Risiko residual dan batas

- Dua tab independen dapat membuat dua transaksi sah; tanpa koordinasi transaksi baru (D-10).
- IndexedDB tidak lintas device/profil; recovery manual/status backend.
- QRIS manual; tanpa gateway/webhook; upload bukti UI belum tersedia.
- Guard harga hanya katalog; harga lain/divisi tetap server-side; price change ditolak 409, bukan dicatat salah.
- 503/ambiguous butuh "Periksa status"; jangan retry otomatis berdasarkan HTTP status.
- Test harness D-02/D-03 memakai 503/click sinkron, bukan jaringan nyata; UAT nyata pending.
- F1 59/59; angka 118/118 historis Vitest, bukan assertion F1 (D-13).
- UAT final/bisnis/akademik pending.

---

## 14. Status dan rekomendasi

- Technical closure F4: **SIAP UAT / final gate lulus**.
- Rekomendasi: lanjut UAT manual CihuyQA/device nyata; tutup D-10/D-13 dan UAT-01; jangan mulai F5 implementasi tanpa persetujuan owner.
- Commit/push: dilakukan setelah audit kandidat; verifikasi SHA/ahead-behind/index di akhir gate. Jika UAT menemukan blocker, perbaikan terpisah dan UAT ulang, bukan klaim closure operasional.
