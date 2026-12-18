# F5 Execution Plan — Approval/Reject Discrepancy, Stock Adjustment, Return, Owner

Tanggal: 18 Desember 2026
Branch: `feature/f5`
Base commit: `7eda0e59315d0cf9d549c1f65d4497ed1750bf5c` (`feat(f4): implement POS payments and resilient transaction recovery`)
Status: IMPLEMENTASI TEKNIS SELESAI / TECHNIS CLOSURE. UAT final, UAT perangkat nyata, dan persetujuan bisnis/akademik tetap pending. Commit/push bersyarat dieksekusi hanya bila seluruh gate lulus.
Referensi: `docs/PRD.md` §26.9, `docs/API_CONTRACT.md` §13.12, `docs/DATABASE_DESIGN.md` schema v6, `backend/schema.py`, `backend/inventory.py`.

---

## 1. Status F4 dan dasar F5

- F4 technical closure: FINAL GATE LULUS / SIAP UAT. Full backend 190/190, Vitest 150/150, Playwright 129/129, F1 59/59, targeted 21/21/11/2.
- F4 commit/push terverifikasi: local `7eda0e59315d0cf9d549c1f65d4497ed1750bf5c`, remote `origin/feature/f4` sama, ahead/behind 0/0, index clean, 35 file commit, 0 PNG evidence di commit, 49 PNG `docs/evidence/` tetap modified di luar commit.
- F4 UAT final, UAT perangkat nyata, dan persetujuan bisnis/akademik masih pending.
- F5 telah diimplementasikan pada `feature/f5` (`backend/f5.py`, endpoint `/api/stock-discrepancy`, `/api/correction`, `/api/cashier`, UI owner, dan migration v6 aditif).
- Hasil teknis aktual: full backend 209/209 OK, F1 integration 59/59 OK, Vitest 150/150 OK, Playwright 137/137 OK, typecheck/lint/build PASS, Android build APK berhasil. UAT final dan persetujuan bisnis/akademik tetap pending.
- Commit/push F5: gate teknis lulus dan dieksekusi; SHA/ahead-behind/index diverifikasi pada laporan final.

F5 fokus memenuhi dependensi API §13.12: keputusan approve/reject Owner, mutasi `penyesuaian`, penyelesaian `pending_delta`, stale protection, dan audit. F3-EXT tidak melakukan penyesuaian otomatis; discrepancy tetap dibatasi `safe_available`.

---

## 2. Lingkup F5

### Diklaim / direncanakan

1. Approval/reject discrepancy oleh Owner:
   - Hanya Owner; kasir tidak boleh approve/reject/menyesuaikan.
   - View pending: `book_stock`, `anchor_physical`, `anchor_book_stock`, `projected_physical`, `pending_delta`, `safe_available`, `case_version`, observasi terakhir, shift/operator, alasan.
   - Approve: wajib `case_version` yang dilihat Owner; anchor/versi berubah → 409 stale tanpa movement; kasus bukan `pending` → 409; sukses tepat satu movement `penyesuaian` sebesar `pending_delta` efektif terbaru, status `approved`, `book_stock` = `projected_physical` sebelum approval, dalam satu transaksi atomik.
   - Dua approval bersamaan: yang pertama menang; yang berikutnya 409.
   - Reject: tanpa movement; status `recount_required`; identitas Owner/waktu/alasan tersimpan; `safe_available` tidak meningkat; recount wajib.
   - Recount: fisik == `book_stock` → `reconciled_without_adjustment` (tertutup, tanpa movement); fisik == `projected_physical` → kembali `pending` untuk diajukan ulang; berbeda → anchor diperbarui dan kembali `pending`. Histori `duty_inventory_count` tidak pernah diubah.
2. Stock adjustment terkontrol Owner:
   - Alasan/kategori wajib; efek terhadap stok dan audit; tepat satu movement `penyesuaian` per keputusan approve; tidak ada penyesuaian otomatis F3-EXT.
   - Perlu kontrol idempotency/status agar dua request tidak membuat dua movement.
3. Retur/refund:
   - Retur transaksi asli: reversal sale/item, stok kembali sesuai kebijakan, refund tunai atau adjustment stok, audit, idempotency, mencegah retur ganda.
   - PRD §8: retur oleh Owner dengan cash refund atau stock adjustment; tidak otomatis.
4. Fungsi Owner wajib:
   - Approval/reject discrepancy, review discrepancy, stock adjustment, retur/refund, dan fungsi Owner lain yang tercakup API §13.12/PRD (akun, koreksi, rekonsiliasi sesuai ruang lingkup).
   - RBAC kasir vs Owner; CSRF/Origin/session; deny-by-default; tanpa force delete/force retry tanpa bukti transaksi.
5. F6 dependency:
   - History/reports/reconciliation (F6) memakai hasil approve/reject/adjustment/return F5. F6 tidak dimulai sebelum F5 lulus; reconciliation QRIS/harian/shift memakai saldo dan movement final, bukan angka sementara.
   - F6 tidak mengubah approval logic; F6 hanya konsumsi/melaporkan.

### Di luar F5

- Integrasi gateway QRIS/webhook, pembayaran kartu/digital, cetak fisik, upload bukti QRIS UI, dan fitur F6.
- Perubahan global default schema v5/v6 tanpa alasan; database operasional.
- Force delete/force retry/tombstone definitif untuk kegagalan transien.

---

## 3. Requirement dan acceptance

| ID | Requirement | Acceptance | Sumber |
|---|---|---|---|
| F5-01 | Approve discrepancy Owner | Hanya Owner; `case_version`/stale 409; tepat satu `penyesuaian` sebesar `pending_delta`; status approved; `book_stock` = `projected_physical`; atomic; concurrent first wins | API §13.12; PRD §26.9 |
| F5-02 | Reject discrepancy Owner | Tanpa movement; `recount_required`; audit Owner/waktu/alasan; `safe_available` tidak naik; recount rules | API §13.12; PRD §26.9 |
| F5-03 | Recount/resolve | `reconciled_without_adjustment` tanpa movement; `pending` resubmit; anchor update jika berbeda; audit immutable | API §13.12 |
| F5-04 | Stock adjustment | Owner-only; alasan/kategori; tepat satu movement per keputusan; idempotency; audit; tanpa otomatis F3-EXT | PRD §26.9; BUG-10 |
| F5-05 | Return/refund | Reversal asli; cash refund atau stock adjustment; idempotency; no double return; audit | PRD §8 |
| F5-06 | Owner wajib/RBAC | Approval/reject/adjustment/return Owner-only; kasir 403; CSRF/Origin/session; deny-by-default | API §13.12; PRD |
| F5-07 | Schema/migration v6 | v5→v6 fail-closed; fresh v6; operasional tidak diubah; default 5 bukan F5-ready | DATABASE_DESIGN; schema.py |
| F5-08 | F6 handoff | Reports/reconciliation memakai data final; F6 tidak menulis approval; F6 setelah F5 | API §13.12; PRD |

Acceptance F5: tidak ada penyesuaian otomatis; approve/reject hanya Owner; stale 409; tepat satu movement per approve; reject tanpa movement; retur idempoten; audit lengkap; regression/UAT lulus.

---

## 4. Fase eksekusi (status implementasi)

| Fase | Status | Bukti/catatan |
|---|---|---|
| F5-P0 Kontrak, schema, fixture, test | Selesai | OPENAPI/API_CONTRACT/DATABASE_DESIGN disinkronkan; migration v6 aditif; test migration/discrepancy/correction/cashier |
| F5-P1 Approval/reject/recount | Selesai | `backend/f5.py`; stale/concurrent/recount; 16 test discrepancy |
| F5-P2 Stock adjustment | Selesai | Approve menghasilkan movement `penyesuaian` tepat satu; tanpa auto-adjust F3-EXT |
| F5-P3 Return/refund | Selesai | `create_correction`; cumulative/limit/atomik/shared_pool historis |
| F5-P4 Owner UI/RBAC | Selesai | `/owner/corrections`, `/owner/accounts`, `/owner/inventory`; Playwright 5 test aksi F5 |
| F5-P5 Regression/handoff F6 | Selesai untuk gate teknis | Full backend/F1/Vitest/Playwright/build PASS; UAT final pending; F6 belum dimulai |


### F5-P0 — Kontrak, schema, fixture, test
- Perbarui API/OPENAPI untuk approve/reject/adjustment/return; definisikan request/response/error/stale/idempotency.
- Schema v6/ tabel `stock_discrepancy` status/versi/audit; migration v5→v6 fail-closed; fixture terpisah.
- Test: approve/reject, stale, concurrent, satu movement, reject tanpa movement, recount, return/refund, RBAC, audit, migration.
- Exit: kontrak + test merah/red-green, tanpa perubahan operasional.

### F5-P1 — Approval/reject discrepancy
- Endpoint Owner approve/reject; validasi pending/owner/`case_version`; stale 409; transaksi atomik; movement `penyesuaian` tepat satu; status; audit.
- Reject → `recount_required`; recount logic; `reconciled_without_adjustment`; anchor update; tidak ada movement pada reject.
- Exit: backend test approve/reject/stale/concurrent/recount lulus; UAT owner.

### F5-P2 — Stock adjustment terkontrol
- Alasan/kategori, efek stok, idempotency, audit, integrasi approval; pastikan tepat satu movement per keputusan; tidak ada auto-adjust F3-EXT.
- Exit: test adjustment/undo? (jika ada), idempotency, audit, regression.

### F5-P3 — Return/refund
- Reversal sale/item, stok kembali/kebijakan, refund tunai atau adjustment, idempotency, cegah retur ganda, audit.
- Exit: test return full/partial, refund vs adjustment, double return, RBAC, regression.

### F5-P4 — Owner UI/RBAC dan fungsi wajib
- Owner dashboard/form: discrepancy, approve/reject, adjustment, return; kasir terlindungi 403; CSRF/Origin/session; tanpa force action.
- Exit: Vitest/Playwright owner/kasir, UAT.

### F5-P5 — Regression, UAT, handoff F6
- Backend full, migration, Vitest, Playwright, typecheck/lint/build/py_compile/diff check; UAT fixture/device; dokumentasikan batas.
- Handoff F6: data final, schema, endpoint/report; F6 baru dimulai setelah F5 lulus dan disetujui.
- Exit: gate F5 lulus; F6 plan; no claim UAT final/bisnis/akademik.

---

## 5. Regression dan UAT F5

- Backend full suite + migration v6 + targeted approve/reject/stale/concurrent/return/RBAC/audit.
- Vitest owner/kasir UI; Playwright UAT fixture: approve/reject, stale, concurrent, recount, return/refund, mobile/tab, error/pending.
- Typecheck/lint/build/py_compile/diff check; no test weakening; no skip for critical path.
- UAT fixture/device, bukan database operasional; catat hasil dan retest.
- UAT final/bisnis/akademik tetap pending; tidak diklaim dari test otomatis.
- Hasil aktual: full backend 209/209, F1 59/59, Vitest 150/150, Playwright 137/137, typecheck/lint/build PASS, Android build PASS. F5 targeted: migration 3/3, discrepancy/correction/cashier 16/16.
- Flake yang dievaluasi: Vitest DeliveryPage 6/6, Playwright F4 cross-tab 2/2, dan PosPage pending-after-definitive-rejection (aserti diubah menunggu refresh asinkron IndexedDB; bukan rerun tersembunyi).

---

## 6. Risiko dan batas

- Stale anchor/`case_version`: approval must be rejected 409 without movement; owner must re-read.
- Concurrent approve: first wins, second 409; no duplicate `penyesuaian`.
- Return/refund: double return/cash duplication; require idempotency/original sale/balance checks.
- F6 dependency: reconciliation/report must not run on pre-F5 adjustment; sequence F5 → F6.
- No force delete/retry/no automatic adjustment; no operational DB; no force tombstone for transient errors.
- UAT device/network/tab pending; F5 plan bukan bukti implementasi.

---

## 7. Gate dan persetujuan F5

- Persetujuan finalisasi F5 telah diberikan untuk implementasi dan remediation terbatas; commit/push hanya bila seluruh gate teknis lulus dan tidak ada blocker Critical/High.
- F5-P0 s.d. F5-P5 telah dijalankan dengan test tiap fase dan output aktual dilaporkan; gate F5 dipisahkan dari UAT final.
- F4 tetap teknis siap UAT; F5 tidak mengklaim closure F4 atau UAT final. Commit/push F5 dieksekusi setelah gate lulus; SHA/ahead-behind/index diverifikasi pada laporan final.

---

## 8. Requirement wajib Capstone dan dependensi F6

- F5 wajib untuk kelengkapan alur discrepancy/stok/retur: approval/reject, adjustment, return/refund, dan fungsi Owner. Ini prioritas utama menurut gate dan PRD/API §13.12.
- F6 (history/reports/reconciliation) bergantung pada F5: data final setelah approval/adjustment/return; F6 tidak menggantikan keputusan Owner.
- Requirement akademik/bisnis dan UAT final tetap di luar dokumen ini; tidak ada klaim persetujuan.
