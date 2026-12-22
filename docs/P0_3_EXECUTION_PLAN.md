# P0-3 — Execution Plan: Backup, Restore & QRIS Integrity Hardening

Status: P0-3.1 audit completed and P0-3.2–P0-3.5 implementation is in `backend/f6.py` and `backend/test_p03_backup_integrity.py`. Targeted P0-3 suite: 16 tests, 15 OK, 1 skipped (symlink creation unavailable on Windows); focused F6/F8/P03 run: 43 OK, 1 skipped. Full backend sequential rerun: 310 tests, OK (skipped=2), 0 fail/error. No production/UAT/testing/operational database was opened for mutation. All probes used isolated temporary databases under `.local/test/`.

Scope: harden backup creation, full verification, isolated restore, rollback, QRIS evidence, product photos, manifest compatibility, API RBAC/CSRF, and regression for P0-3. Non-goals: POS business logic, payments, inventory, corrections, QRIS reconciliation logic, RBAC rules, Railway deployment, operational data changes, and deleting old backups.

## 1. Safety rules (absolute)

1. Never use the operational database, an active UAT/testing database, or a live application database as a restore target.
2. Never restore over the active database. The API target must be isolated under the backup root and must not be the operational DB or a hardlink/symlink to it.
3. Use only temporary isolated databases and media directories for all implementation tests. Do not read/write operational, UAT, or active testing data for P0-3.
4. Do not reset, reseed, delete evidence, delete old backups, or replace existing databases.
5. Do not run POS/payment/inventory/correction/QRIS mutations on existing databases.
6. If a potential risk to existing data is found, stop and report before proceeding.
7. Preserve all pre-existing working-tree changes. No destructive git operations.
8. Do not deploy Railway, create/change Railway projects, or claim production-ready until P0-3 acceptance and final review pass.

## 2. Baseline and audit record

- Branch: `feature/f7`
- HEAD: `009b8684f5df015ba4a1678320228e817269e0e1`
- Working tree: 107 modified/untracked entries before P0-3; these include pre-existing P0-1/P0-2 and earlier work. They are preserved.
- Relevant baseline SHA-256 recorded in `.local/test/p03-baseline-sha256.txt`:
  - `backend/f6.py`: `e01b3d70e4ea9833c048954424d30f48e27b10aed255edb24a8302874be6f755`
  - `backend/server.py`: `d5c718962f810a762a01cb1d0793ca6589b9452e95e32e531f3232dca867f338`
  - `backend/schema.py`: `a6b5b3e7771a171247b4b8936c227bfd5011e4cee79caf46698f3e8e49d9ff5d`
- Existing backup/restore tests baseline:
  - `backend.test_f6_api.F6ApiTests.test_backup_create_verify_restore_isolated` — OK
  - `backend.test_f6_api.F6ApiTests.test_backup_with_concurrent_upload_is_consistent` — OK
  - `backend.test_f8_api.F8ApiTests.test_backup_restore_includes_product_photos_and_old_manifest_compat` — OK
  - Log: `.local/test/p03-baseline-backup.log`

### 2.1 Audit findings (actual probes)

Probe setup: temporary fixture DB with one QRIS sale and one JPEG evidence; create backup through owner API; inspect manifest, verify, restore, and tamper copies. No operational data touched.

A1. Restore omits QRIS `photos/`.

Evidence: backup contained one QRIS evidence row and one file under `backup/photos`. Restore to an isolated subdirectory returned HTTP 200 with `smoke_ok: true`; target files were only `restore.sqlite`. Target `qr_payment_evidence` still contained `photo/<uuid>.jpg`, but `target/photos` did not exist. The target DB therefore references missing QRIS evidence. This reproduces issue #1 and is a high-severity restore defect.

A2. Verify does not detect missing/corrupted QRIS media.

Evidence: after deleting the backup QRIS file, `action: verify` returned HTTP 200/`ok: true`; the manifest still said `photos_verified: 1` and the DB still had the evidence row. `verify_backup` checks product photos when manifest product keys exist, but never checks `qr_payment_evidence` files.

A3. Verify does not validate manifest integrity, counts, or DB checksum.

Evidence probes on copies:
- Corrupt manifest JSON → verify HTTP 200 with `manifest: null`.
- Remove manifest → verify HTTP 200 with `manifest: null`.
- Modify a non-count row in the backup DB (sale status) while leaving the manifest untouched → verify HTTP 200; the manifest SHA/counts were not compared.
- Current manifest contains only five counts (`sale`, `correction`, `stock_discrepancy`, `qr_reconciliation`, `qr_payment_evidence`), product SHA map only, no per-file QRIS hash/size list, no full record counts, no manifest hash, no schema enforcement in verify, and no backup-path allowlist.

A4. Restore accepts a backup outside the isolated backup root.

Evidence: copied a valid backup to `.local/test/.../outside-backup/`; `verify` and `restore` with that outside backup path and a target inside the allowed backup root both returned HTTP 200. `restore_backup` validates the target containment but not the backup containment. This is a path/escape risk.

A5. Restore does not validate the manifest before copying, and does not restore/verify QRIS.

Evidence: restore returned 200 even after the backup QRIS file was missing; it copied product photos (when present) but never `photos/`, never compared manifest DB SHA/counts, and returned success. Product-only verification masked the QRIS gap.

A6. Restore partial-state/rollback behavior is weak.

Evidence: restore writes/validates product media before the DB and has no rollback snapshot or staging atomic swap. A failure after media copy can leave target media/DB partial; the current API also forbids an existing target, so there is no documented rollback to a previous isolated target. BK-15/BK-16 require explicit staging, failure cleanup, and rollback coverage.

A7. Backup media copy is not fully symlink-safe/exact-set.

Current product copy skips symlinks, while QRIS copy does not reject symlinks; manifest counts copied files vs verified DB rows but does not record an exact file list for QRIS or reject extra/unlisted media. New backups must fail closed on symlinks/special files and record every file.

## 3. Risks and residual limitations

- Docker/Railway actual deployment/volume is not executed in this environment; Docker is unavailable (`docker: command not found`). Verification is direct Python/API plus temp volumes. Label image/container/Railway runtime as not run.
- Windows directory symlink/permission-denied tests may be limited by OS privileges; use file symlinks/component checks and a regular-file blocker where directory symlink creation is unavailable. POSIX CI confirmation remains a limitation.
- Full backend on Windows can produce teardown-only `PermissionError` on temporary fixture SQLite files while test bodies pass (observed in earlier runs). A clean rerun is required before calling full regression pass; do not mask it.
- Full backend log may contain a pre-existing unhandled traceback in `test_security_cross_user_and_csrf` (`_handle_report_export_pdf` → `_f6_context` None) that does not fail the test; it is outside P0-3 and must not be changed without separate approval.
- Manifest v2 is new. Legacy manifests without new file lists/hashes remain supported only by documented legacy verification (available counts/refs, not full manifest hash). Backups with no manifest at all will fail closed after this pass; this is intentional and must be documented.
- Multi-file rename is not a single atomic filesystem operation. The implementation uses staging + verification + rollback on exceptions; a hard crash between final renames can leave an incomplete isolated target. It must never be reported as success; recovery procedure is documented and tested for application-level failures.
- Single instance remains required; backup/restore locks are in-process. Multi-replica SQLite/backup is unsupported.
- P0-3 does not replace an offline/offsite backup strategy; Railway volume durability and platform backup policy remain separate risks.

## 4. Design

### 4.1 Backup manifest v2

New backups write `<backup_id>.manifest.json` with:
- `manifest_version: 2`; `backup_id`, `created_at`, `created_by`.
- Relative `backup_path`, `photos_path`, `product_photos_path` (forward slashes, no absolute paths, no `..`, no symlink components in the manifest file).
- Database identity: `sha256`, `size_bytes`, `schema_version` (must be 7), `integrity_check`, `foreign_key_check`.
- Complete record counts for all non-internal tables (not only the five legacy counts).
- Media inventories:
  - `photos_path`, `photos_copied`, `photos_verified` (evidence rows), `photos_bytes`, `photos_files[]` with relative path, `size_bytes`, `sha256`.
  - `product_photos_path`, `product_photos_copied`, `product_photos_verified` (catalog refs), `product_photos_bytes`, `product_photos_files[]` with relative path, `size_bytes`, `sha256`.
  - Keep `product_photos_sha256` for compatibility, but the file arrays are authoritative.
- `manifest_sha256` = SHA-256 of the canonical JSON body with `manifest_sha256` excluded (sorted keys, compact separators, UTF-8). Verify recomputes it.
- API response may include resolved absolute `backup_path`/`photos_path`/`product_photos_path` for existing clients, but the on-disk manifest uses relative paths.

Backup procedure:
1. Acquire `_PHOTO_LOCK` (already serializes QRIS/product uploads/deletes with backup).
2. Validate DB path/media root; create backup root/staging under it; reject symlinked media dirs and symlinks/special files in media (fail closed).
3. Create DB via SQLite backup API (consistent WAL-aware snapshot), then copy `photos/` and `product_photos/` recursively as regular files, preserving relative paths and bytes.
4. Verify the staged DB: schema 7, integrity_check, foreign_key_check, full table counts, and no accidental extra DB tables? (Allowed; counts recorded.)
5. Enumerate media exactly; compute size/SHA-256; reject symlinks/special files; cross-check every `qr_payment_evidence` row and every non-empty `catalog.photo_ref` against the corresponding file; reject missing/mismatched/unknown references. Extra unreferenced files are included in the manifest and verified, not silently ignored.
6. Build manifest v2 with full counts and file arrays; compute `manifest_sha256`; write manifest; re-read and verify hash; then atomically publish the backup set (DB, manifest, media) with unique names; cleanup staging on failure. Old backups remain untouched.
7. Return the manifest plus resolved paths; include `photos_verified` = QRIS evidence rows, `product_photos_verified` = catalog product refs, `photos_copied`/`product_photos_copied` = all regular files.

### 4.2 Verify

`verify_backup` must:
1. Require a regular backup DB and sibling manifest; missing/corrupt manifest fails closed (`BACKUP_MANIFEST_INVALID`/`BACKUP_MANIFEST_MISSING`).
2. Verify manifest hash for v2; validate relative paths/containment; reject symlinks/path traversal.
3. Verify DB: schema 7, `integrity_check=ok`, `foreign_key_check` empty, SHA/size match manifest, full counts match manifest.
4. Resolve media directories from the manifest relative to the backup location (legacy: support absolute/old fields with documented fallback); reject symlinks/special files and path traversal; compare exact file sets to manifest entries; verify every size/SHA-256.
5. Cross-check DB→files: every QRIS evidence row and every product catalog photo ref must exist with matching size/SHA; every manifest media file is known (either unreferenced but recorded, or referenced); missing/extra/unlisted files fail for v2. For legacy manifests, verify available counts and all DB refs/files; document that absent manifest metadata cannot be fully attested.
6. Return success only when all checks pass; no partial success. Error codes must be clear and generic enough for API, without leaking sensitive paths in user-facing messages where possible (internal logs may include paths).

Legacy behavior:
- Manifests with `manifest_version` absent/1 and no v2 file arrays remain verifiable using their available counts and `photos_path`/`product_photos_path`/SHA maps, plus DB refs. The existing F8 old-manifest test must continue to pass.
- A manifest missing required v2 fields but present is treated as legacy, not invalid, only if it has the legacy core fields and passes DB/media cross-checks; a corrupt JSON or missing manifest fails.
- New backups always have v2; restore of a v2 backup requires full verification.

### 4.3 Restore

Default behavior (backward compatible): target must not exist, must be `.sqlite`, under the isolated backup root, not the operational DB, and not a symlink/hardlink to it. Target parent must be a dedicated restore directory (not the backup root containing source media) to avoid media collisions; this corrects the old test/target layout.

Procedure:
1. Validate paths/containment/symlinks; require backup under allowed root and manifest sibling; reject backup outside allowed root (A4).
2. Run full `verify_backup` on the source before any writes.
3. Create a staging directory under the allowed root; copy the backup DB byte-for-byte and both media trees into staging; verify staging (DB SHA vs manifest, integrity/FK/counts, exact media hashes/sets, QRIS/product refs).
4. For a new target: ensure target and target media dirs do not exist; move staged media into `target.parent/photos` and `target.parent/product_photos`, then move staged DB to `target` (DB last so the target is not visible without media). If any step fails, remove any target/media created and return a clear error; no partial target is reported valid.
5. Optional explicit overwrite for isolated existing targets: body `overwrite_target: true` (owner-only) allows an existing target under the backup root. Before replacement, snapshot the existing target DB and media to a rollback directory; on any failure after replacement, restore the snapshot; on success, keep rollback for operator retention or clean per policy. Default remains 409 for existing target.
6. After final placement, re-verify the final target/media against the manifest. If verification fails, roll back (new target: remove target/media; overwrite: restore snapshot) and return 500; never return `ok:true`.
7. Do not open/modify the operational DB; do not restore over it. Return counts, schema, file counts, and verification status; no business data mutation.

Rollback coverage:
- New target: rollback = remove any partial target/media; pre-restore state was absent.
- Overwrite isolated target: rollback = restore snapshot of previous target DB/media.
- Application-level failures and verification failures are tested. Hard-crash between final renames remains a documented residual risk; recovery requires operator inspection and is not reported as success.

### 4.4 API/security

- Backup/verify/restore remain owner-only and CSRF-protected through the existing F6 handler.
- `verify`/`restore` must reject backup paths outside the isolated backup root (resolve + containment + no symlink escape), path traversal, and target outside allowed root.
- Preserve existing error codes where possible: 403 `RESTORE_FORBIDDEN`, 409 `TARGET_EXISTS`/`RESTORE_CONFLICT`, 404 `NOT_FOUND`, 400 `INVALID_PARAMETER`; add clear codes for manifest/QRIS/file failures.
- No new unauthenticated endpoints; no client-selected active DB path.

### 4.5 Backward compatibility

- Existing backups with old manifests (five counts, product SHA map, optional product keys) verify via legacy path; old manifest without product keys but with media/DB refs still verifies DB refs against the actual media directory.
- Schema v7 remains required for new/restore; older schema versions fail closed with a clear code.
- Existing API response fields remain; new fields are additive.
- Old backup without any manifest will fail closed; document that such backups are not verifiable without manifest metadata. Current application writes manifests, so normal old backups remain compatible.

### 4.6 Required tests (BK-01..BK-20 plus API/regression)

Add backend tests with temp DB/media only:
- BK-01 backup DB succeeds; BK-02 all QRIS backed up; BK-03 all product photos backed up.
- BK-04 manifest/checksum valid (v2 file lists, full counts, manifest hash).
- BK-05 full verify succeeds (DB+QRIS+product+counts+schema).
- BK-06 restore DB succeeds; BK-07 restore QRIS `photos/`; BK-08 restore product photos.
- BK-09 post-restore checksums match (media byte hashes; DB SHA for copied backup / logical integrity+counts).
- BK-10 integrity_check and foreign_key_check pass.
- BK-11 missing QRIS file makes verify fail (and restore fail without partial valid target).
- BK-12 corrupted product photo makes verify/restore fail.
- BK-13 DB checksum mismatch/tampered DB makes verify fail (manifest SHA/counts).
- BK-14 corrupt/missing manifest makes verify/restore fail (missing manifest fail closed).
- BK-15 failed restore leaves no target/media that looks valid; cleanup/rollback tested.
- BK-16 rollback restores previous isolated target when `overwrite_target` is used and a post-snapshot failure is induced; default existing target still 409.
- BK-17 restore does not touch operational/active DB; target under allowed root only.
- BK-18 legacy manifest verifies (including existing F8 old-manifest test).
- BK-19 backup/restore consistent after restart/process reuse.
- BK-20 path traversal/symlink escape rejected for backup path, target path, manifest paths, and media; backup outside root rejected; target outside root rejected; operational/hardlink rejected.
- Additional: QRIS missing file, extra/unlisted media, manifest count mismatch, schema !=7, foreign key/integrity failure, concurrent upload during backup, restore target exists/conflict, RBAC kasir 403, CSRF missing 403, list still works, old manifest compatibility, backup with no QRIS/product, empty media, nested/odd filenames, symlink in media, special file.
- API tests must use real HTTP routes, owner auth + CSRF, and isolated temp DB; direct helper tests supplemented, not only helper-level.

### 4.7 Regression and docs

- Full backend unittest with `-t .`; P0-3 targeted; F1 integration; Vitest; Playwright full (record known P0-1 harness failures separately; do not change business logic to hide them); typecheck/lint/build; production entrypoint tests; P0-2 persistent volume tests; production build.
- Update `docs/P0_3_EXECUTION_PLAN.md` status/results, `docs/P0_3_BACKUP_RESTORE_REPORT.md`, `docs/RAILWAY_DEPLOYMENT_GUIDE.md`, `docs/PRODUCTION_ENVIRONMENT_REFERENCE.md`, and `docs/API_CONTRACT.md`/OpenAPI manifest fields as needed.
- Final report includes audit findings, file changes, design/manifest format, test counts, restore QRIS/product evidence, rollback evidence, legacy compatibility, DB existing condition, residual risks, Railway status, Git status/HEAD.
- No commit/push/deploy. If all acceptance criteria pass, report `P0-3: PASS — READY FOR DEPLOYMENT DRILL`; otherwise `P0-3: NOT READY` with blockers. Do not claim production-ready merely from unit tests.

## 5. Acceptance mapping

| Criterion | Plan evidence |
|---|---|
| Backup includes DB/manifest/QRIS/product photos | BK-01..04, manifest v2 |
| All files SHA-256 | BK-04, BK-09, verify file lists |
| Manifest validated | BK-05, BK-14 |
| Record/file counts match | BK-04, BK-05, BK-09, BK-10 |
| Verify detects missing/corrupt files | BK-11, BK-12, BK-13 |
| Restore DB and all media | BK-06..09 |
| QRIS/product reopen after restore | BK-07..09, API download probe |
| Integrity/FK pass | BK-10 |
| Failed restore no valid partial | BK-15 |
| Rollback tested | BK-16 |
| Legacy compatibility | BK-18, existing F8 test |
| RBAC/CSRF remain | API tests |
| Existing DB unchanged | BK-17, safety rules, final DB baseline |
| New tests pass | BK-01..20 + extras |
| No new product regression | full suite/F1/frontend/Playwright triage |
| Docs updated | plan/report/Railway/env/API/OpenAPI |

## 6. Implementation status

Implemented in this pass: manifest v2 with per-file SHA-256/size, full DB/media verification, consistent backup snapshot, isolated restore with staging and overwrite rollback, containment/path/symlink guards, legacy v1 compatibility, and owner/RBAC/CSRF API coverage. A regression found by F7 restart verification was fixed: `/api/backup` list previously returned the manifest's relative `backup_path`, so the new server could not match the prior backup; list responses now resolve backup/media paths to absolute paths. `backend/test_p03_backup_integrity.py` adds BK-01..20 scenarios (16 tests total, 15 OK, 1 skipped on Windows for symlink creation). Focused F6/F8/P03 run: 43 OK, 1 skipped. The full backend unittest was run as part of the final validation; its result is recorded below/report. No commit/push/deploy was performed.

## 7. Implementation order / validation order

1. Add manifest v2/verification helpers and backup staging in `backend/f6.py`; keep old manifest compatibility. (done)
2. Replace restore with staging/full verify/rollback/target isolation; enforce backup containment. (done)
3. Add BK-01..20/API/path/RBAC/CSRF tests; run targeted. (done)
4. Run full backend/F1/frontend/Playwright/entrypoint/P0-2/build; fix only P0-3 regressions; classify pre-existing failures. (in progress)
5. Update docs/report; final diff/security/status review; no commit/push/deploy.
6. Stop before any deployment or P0-4 unless instructed.