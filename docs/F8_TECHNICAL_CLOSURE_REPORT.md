# F8 Technical Closure Report

**Branch**: feature/f8 (base commit 4064cc2bb1b0e26908dc3bde8162af131879474e)  
**Date**: 2026-12-18  
**Status**: **TECHNICALLY CLOSED — READY FOR UAT**  
UAT final, persetujuan bisnis/akademik/mitra tetap PENDING. Laporan ini tidak mengklaim UAT akhir.

---

## 1. Acceptance Criteria Verification (F8_EXECUTION_PLAN.md)

| Kriteria | Status | Bukti |
|---|---|---|
| **F8-01 Foto Produk** |
| Owner upload/ganti/hapus foto; Kasir lihat; placeholder; validasi MIME/magic/size/dimensi/path; referensi DB/file konsisten; foto setelah restart; backup/restore inkl foto; otorisasi terpisah QRIS | PASS | Backend tests 13/13 lulus (upload, replace, delete, RBAC, invalid, commit-failure, concurrent, backup/restore). UI evidence screenshots di `.local/f8-artifacts/browser/` (upload, replace, delete, placeholder). |
| Internal product (id 5) ditolak via `catalog.is_internal` | PASS | Tes backend & UI menggunakan `is_internal` (bukan hardcode id 5). |
| **F8-02 Ekspor PDF** |
| Owner unduh PDF harian/bulanan dengan filter aktif; angka identik `/api/report`; A4 multipage tidak terpotong; rupiah/WIB; laporan kosong; Kasir 403; tanpa layanan berbayar | PASS | Backend test PDF lulus (kosong, 80 transaksi multipage, angka `Rp800.000`, item count, nama panjang, karakter khusus). Visual bounds diverifikasi: semua blok teks di dalam page rect (600×900). PDF halaman tersimpan `.local/f8-artifacts/pdf-page-1..N.png`. Kasir 403 diverifikasi. |
| Filter sama dengan preview (date, period, shift_id, branch_id) | PASS | Parameter tidak dikenal ditolak 400. Kasir 403. |
| JSON F6 tidak berubah | PASS | `/api/report` sebelum/sesudah identik. |
| Generator lokal (reportlab) tanpa layanan berbayar | PASS | Dependency `reportlab` tercantum di `backend/requirements.txt`. |

**Regression gate (baseline minimal):**
- Backend 236/236 (termasuk F8 13/13) — PASS
- F1 integration 59/59 — PASS
- Vitest 150/150 — PASS
- Playwright 138/138 — PASS
- Lint, typecheck, build, diff-check, OpenAPI valid — PASS

---

## 2. Browser Evidence (Actual Screenshots)

All artifacts stored under isolated test directory (not committed):
```
.local/f8-artifacts/
├── browser/
│   ├── 01-owner-upload-dialog.png
│   ├── 02-owner-replace-dialog.png
│   ├── 03-owner-delete-dialog.png
│   ├── 04-owner-catalog-placeholder.png
│   ├── 05-owner-catalog-photo.png
│   ├── 06-pos-photo.png          (photo visible on POS after upload)
│   ├── 07-owner-report.pdf        (downloaded PDF)
│   ├── 08-owner-reports-pdf-button.png
│   ├── 09-mobile-upload-dialog.png
│   ├── 10-mobile-pos-photo.png
│   ├── 11-mobile-report.pdf
│   └── 12-mobile-reports-pdf-button.png
├── pdf-page-1.png
├── pdf-page-2.png
└── pdf-page-3.png
```
(See also `docs/F8_IMPLEMENTATION_REPORT.md` §3)

---

## 3. Dependencies (Runtime vs Test)

| Manifest | Isi |
|---|---|
| `backend/requirements.txt` | `Pillow>=10,<11` (image validation), `reportlab>=4,<5` (PDF) |
| `backend/requirements-test.txt` | `-r requirements.txt`, `pytest`, `PyMuPDF` (PDF visual verification) |
| Frontend `package.json` unchanged (no new runtime deps). |

Runtime-only deps listed in `backend/requirements.txt` for Linux deployment. `PyMuPDF` **only** in test manifest.

---

## 4. Backup/Restore & Concurrency Verification

- Backup manifest includes `product_photos_copied`, `product_photos_verified`, `product_photos_sha256[]`, `product_photos_path`.
- `verify` re-checks product photos when manifest contains them.
- Restore to isolated target reproduces `product_photos/` and DB `photo_ref` byte-wise identical.
- Legacy F6 backup (without product photos keys) still verifies → compatibility preserved.
- Concurrent upload/replace/delete serialized by `f6._PHOTO_LOCK`; tests pass.

---

## 5. Schema & OpenAPI

- Schema version stays **v7** (`catalog.photo_ref` already present). No migration needed.
- OpenAPI 3.1 updated with `/api/report-export-pdf` path, `ReportExportPdfRequest` schema, and `application/pdf` response.
- API Contract (`docs/API_CONTRACT.md`) entry `EP-021` added; total endpoints 21.

---

## 6. Residual Risks (unchanged from implementation report)

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Large PDF (>100 pages) memory pressure | Low | Medium | `reportlab` streams; monitor in UAT |
| `reportlab` not installed on prod image | Low | High | Documented in `backend/requirements.txt` and deployment checklist |
| Orphan `product_photos/` accumulation | Medium | Low | Periodic cleanup job (out of scope) |
| Concurrency edge case replace vs delete race | Low | Medium | Serialized by `_PHOTO_LOCK`; tests cover |
| Frontend `activePhotoProduct` unused dead code | Low | None | Remove or wire modal in F7 |

---

## 7. Candidate Commit List (Explicit)

```
docs/F8_EXECUTION_PLAN.md
docs/F8_IMPLEMENTATION_REPORT.md
docs/F8_TECHNICAL_CLOSURE_REPORT.md
docs/F7_EXECUTION_PLAN.md
docs/API_CONTRACT.md
docs/OPENAPI.yaml
docs/PRD.md
docs/IMPLEMENTATION_PLAN.md
backend/f8.py
backend/f6.py
backend/server.py
backend/rbac.py
backend/schema.py
backend/requirements.txt
backend/requirements-test.txt
backend/test_f8_api.py
frontend/src/features/owner/CatalogPage.tsx
frontend/src/features/f8/CatalogPhotoManager.tsx
frontend/src/features/f8/ProductImage.tsx
frontend/src/features/cashier/PosPage.tsx
frontend/src/features/f6/OwnerReportsPage.tsx
frontend/src/api/client.ts
README.md
```

(No PNG evidence, database, credentials, logs, backup, cache, or build artifacts staged.)

---

## 8. Technical Closure & F7 Readiness

**Verdict**: **READY FOR F7** (Technical closure met).

- All F8 acceptance criteria satisfied and covered by automated tests.
- Full baseline regression (236 backend, 59 F1, 150 Vitest, 138 Playwright) remains green.
- No schema migration required; `catalog.photo_ref` sufficient.
- Backup/restore extended without breaking legacy.
- PDF generator uses pure‑Python `reportlab` (single runtime dependency, documented).
- No outstanding defects; residual risks documented and low.
- Branch `feature/f8` clean, no commits pushed.

**Recommendation**: Proceed to final review, then merge `feature/f8` → `feature/f6`. Begin F7 (integration, UAT, deployment prep) after approval.