# UX P1 — Staging Review

Tanggal: 2026-12-25
Branch: `feature/f7`
Baseline: `1aef013` (`HEAD`, commit terakhir sebelum remediation)
Status: kandidat staging disiapkan; belum commit/push/merge/deploy; menunggu persetujuan eksplisit.

## 1. Baseline dan perbandingan working tree

- `HEAD` = baseline = `1aef013` (`feature/f7`). Tidak ada commit setelah baseline.
- `git diff --name-status 1aef013`: 17 `M`, 0 `D`.
- `git diff --stat 1aef013`: 17 file, 553 insertions, 372 deletions.
- `git diff HEAD`: sama dengan baseline karena `HEAD` = baseline.
- `git log --oneline -8`: `1aef013` diikuti commit lama (`4a9d5b3`, `b61a3e4`, `981e6f7`, dll.).
- Sebelum staging: `git status --short` = 17 `M` + 33 entri `??`; `git diff --cached` kosong; 0 file dihapus.
- Tidak ada `reset --hard`, `clean`, `amend`, commit, push, merge, deploy, atau penghapusan file. Semua file lama/excluded masih ada di working tree.

## 2. Manifest kandidat commit (50 file)

Kategori: source aplikasi, unit/integration test, Playwright/Black Box test, dokumentasi.

### 2.1 Source aplikasi (13)

| File | Status |
|---|---|
| `backend/dashboard.py` | M |
| `frontend/src/api/client.ts` | M |
| `frontend/src/components/layout/AppShell.tsx` | M |
| `frontend/src/components/layout/Header.tsx` | M |
| `frontend/src/components/ui/SummaryCard.tsx` | M |
| `frontend/src/features/cashier/CashierDashboard.tsx` | M |
| `frontend/src/features/cashier/CloseShiftPage.tsx` | M |
| `frontend/src/features/cashier/DeliveryPage.tsx` | M |
| `frontend/src/features/cashier/PosPage.tsx` | M |
| `frontend/src/features/f6/TransactionDetailPage.tsx` | M |
| `frontend/src/features/owner/OwnerDashboard.tsx` | M |
| `frontend/src/features/shifts/OpenShiftPage.tsx` | M |
| `frontend/src/features/f3/ShiftStatusProvider.tsx` | A |

### 2.2 Unit/integration test (7)

| File | Status |
|---|---|
| `backend/test_dashboard.py` | M |
| `frontend/src/features/cashier/CashierDashboard.test.tsx` | M |
| `frontend/src/features/owner/OwnerDashboard.test.tsx` | M |
| `frontend/src/tests/unit/greeting-projection.test.tsx` | M |
| `frontend/src/tests/unit/password-management.test.tsx` | M |
| `frontend/src/tests/unit/header-matrix-42.test.tsx` | A |
| `frontend/src/tests/unit/header-shift-status.test.tsx` | A |

### 2.3 Playwright/Black Box test + config (28)

| File | Status |
|---|---|
| `frontend/src/tests/e2e/p1-closure.spec.ts` | A |
| `frontend/src/tests/e2e/p1-closure-checkpoint.spec.ts` | A |
| `frontend/src/tests/e2e/p1-closure-scroll.spec.ts` | A |
| `frontend/src/tests/e2e/p1-drawer-diag.spec.ts` | A |
| `frontend/src/tests/e2e/p1-enabled-iso.spec.ts` | A |
| `frontend/src/tests/e2e/p1-evidence.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-01-auth.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-02-accounts.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-03-shifts.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-04-catalog.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-05-delivery.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-06-inventory.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-07-pos.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-08-movements.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-09-qris.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-10-reports.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-11-corrections.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-12-history.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-13-shift-history.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-14-backup.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-15-rbac.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-16-restore.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-17-validation.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-18-smoke.spec.ts` | A |
| `frontend/src/tests/e2e-blackbox/audit-full/bb-helpers.ts` | A |
| `frontend/audit-full.config.ts` | A |
| `frontend/vite.closure.config.mjs` | A |
| `frontend/vite.origincheck.config.ts` | A |

### 2.4 Dokumentasi (2)

| File | Status |
|---|---|
| `docs/UX_P1_FINAL_REVIEW.md` | A |
| `docs/UX_P1_STAGING_REVIEW.md` | A (file review ini) |

Total: 13 + 7 + 28 + 2 = 50 file. Sebelum file review ini ditambahkan, staging kandidat berisi 49 file (17 M + 32 A).

## 3. File yang dikecualikan dan alasan

### 3.1 Laporan audit internal (7)

| File | Alasan |
|---|---|
| `docs/FINAL_FIRST_RUN_CLOSURE_REPORT.md` | Laporan audit/closure internal, bukan dokumentasi UX P1 untuk repo publik. |
| `docs/FINAL_REGRESSION_EVIDENCE_CORRECTION.md` | Laporan koreksi bukti regression internal. |
| `docs/FINAL_REGRESSION_RECONCILIATION.md` | Laporan rekonsiliasi regression internal. |
| `docs/FINAL_REMEDIATION_REPORT.md` | Laporan remidiasi audit internal. |
| `docs/FINAL_REVIEW_FIRST_RUN_INITIAL_INVENTORY.md` | Laporan audit first-run/initial inventory internal. |
| `docs/PRE_DEPLOYMENT_FINAL_DIFF_REVIEW.md` | Laporan diff pre-deployment internal. |
| `docs/UX_P1_REMEDIATION_REPORT.md` | Laporan remediasi UX P1 internal/status PARTIAL, bukan laporan final. |

Alasan umum: laporan audit internal yang tidak ditujukan untuk repository publik; tidak mengubah perilaku aplikasi.

### 3.2 Log/evidence sementara (12)

| File | Alasan |
|---|---|
| `frontend/res-drawer-kasir-320.txt`, `res-drawer-kasir-390.txt`, `res-drawer-owner-320.txt`, `res-drawer-owner-390.txt` | Log/evidence sementara drawer; bukan source/test. |
| `frontend/res2-drawer-kasir-320.txt`, `res2-drawer-kasir-390.txt`, `res2-drawer-owner-320.txt`, `res2-drawer-owner-390.txt` | Log/evidence sementara drawer; bukan source/test. |
| `frontend/res3-drawer-kasir-320.txt`, `res3-drawer-kasir-390.txt`, `res3-drawer-owner-320.txt`, `res3-drawer-owner-390.txt` | Log/evidence sementara drawer; bukan source/test. |

### 3.3 Artefak ignored/temporary (tidak di-staging)

- `.local/` — screenshot evidence F-03, log/JSON acceptance, fixture/DB; di-ignore dan tidak di-commit.
- Database/media testing: `*.sqlite`, `*.sqlite3`, `*.db`, uploads; di-ignore; tidak ada yang di-staging.
- Log/temp: `*.log`, `test-results/`, `playwright-report/`, `trace/`, `coverage/`, `res*.txt`; di-ignore/dikecualikan.
- `node_modules/`, `dist/`, `.vitest/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`; di-ignore.
- `docs/evidence/`, `frontend/evidence_modal.mjs`; di-ignore.
- `.env`, `.env.*`; di-ignore.

## 4. Integritas: tidak ada pekerjaan lama hilang/tertimpal

- `git diff --name-status 1aef013` dan `git diff --name-status --diff-filter=D HEAD`: 0 file dihapus.
- Tidak ada `git clean`, `reset`, `amend`, atau penghapusan file. File lama/excluded tetap ada di working tree.
- Manifest hanya memuat 17 modifikasi tracked + 32 file baru UX P1; tidak ada file non-P1/CI/Docker/production lain.
- File excluded tetap tidak ter-staging; tidak ada overwrite atau penggantian isi lama.

## 5. Status git sebelum/sesudah dan check

### Sebelum staging

```text
17 M
33 ?? (termasuk direktori audit-full yang berisi 19 file)
0 staged
0 deleted
```

### Sesudah staging kandidat (49 file)

```text
17 M + 32 A = 49 staged
19 ?? (7 laporan audit internal + 12 log sementara)
0 deleted
```

### Setelah menambahkan file review ini (50 file)

```text
17 M + 33 A = 50 staged
19 ?? (7 laporan audit internal + 12 log sementara)
0 deleted
```

### `git diff --cached --check`

- Sesi awal: exit 2 karena trailing whitespace di `docs/UX_P1_FINAL_REVIEW.md` baris 3 (`Tanggal: 2026-12-25  `).
- Perbaikan: menghapus trailing whitespace pada baris tersebut; `git add docs/UX_P1_FINAL_REVIEW.md`.
- Final: `git diff --cached --check` exit 0, tanpa error whitespace. (Catatan: `git diff --check` working tree hanya warning LF/CRLF pada beberapa file, exit 0.)

## 6. Keputusan

**GO untuk commit kandidat ini** berdasarkan manifest dan `git diff --cached --check` exit 0. Catatan: full suite 172 gabungan 120/52 bukan blocker manifest (8 harness p1-* + beberapa app saat full gabungan berbagi fixture/DB/server); full app suite 164/164 dan Black Box 35/35 pass. Belum commit/push/merge/deploy; menunggu persetujuan eksplisit.