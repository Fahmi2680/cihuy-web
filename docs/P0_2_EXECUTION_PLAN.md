# P0-2 — Execution Plan: Persistent Volume & Production Database Path

Status: implemented and verified (P0-2.2–P0-2.8); final report and acceptance evidence in `docs/P0_2_PERSISTENT_VOLUME_REPORT.md`. Branch `feature/f7`. No deploy, no Railway project change, no operational/UAT/testing data mutation, no business logic change.
Scope: production database/storage path on an explicit Railway mount. No deploy,
no Railway project change, no operational/UAT/testing data mutation, no business
logic change.

## 1. Goal

Allow a single-instance production deployment to use a Railway Persistent Volume
mounted at `/data` with:

```text
/data/cihuy.sqlite
/data/photos/
/data/product_photos/
/data/backup/
```

Development, test, UAT, demo, and testing environments must keep their existing
approved roots and behavior. No operational or Android database may be opened.

## 2. Initial audit findings (P0-2.1; addressed below)

The following was true before implementation. It is retained as the audit record, not as current behavior.

- `backend/database.py:resolve_database_path()` only accepts paths under the
  repository `.local/dev`, `.local/test`, `.local/uat`, `.local/demo`, and
  `.local/testing` roots. `/data/cihuy.sqlite` is rejected.
- The same function rejects the path component `production` and `operational`,
  and follows symlinks before checking the approved roots. A symlinked parent
  can therefore escape the intended root unless the final path is also checked.
- Media locations are derived from `Path(db_path).parent` in `f6.py` and `f8.py`:
  `photos/`, `product_photos/`, and `backup/` siblings of the database. This is
  correct for `/data/cihuy.sqlite`, but there is no explicit storage-root policy
  or symlink/permission validation at startup.
- SQLite WAL is not explicitly enabled by `database.connect()` or schema
  initialization. `busy_timeout` is not explicitly set. Health uses
  `quick_check`, read-only opening, and `os.access`; it does not prove WAL,
  writable media, or a real integrity check.
- Production startup creates runtime directories after database initialization,
  so a media permission failure can leave a newly created database behind.
- The Docker entrypoint requires `CIHUY_DB_PATH` but has no default `/data` root
  and does not create the volume directories.

Changing only the allowlist is insufficient: the storage root, media directories,
WAL/SHM, startup ordering, health assertions, and permissions must be handled
together.

## 3. Design (P0-2.2 through P0-2.5)

### 3.1 Explicit production root

- Add `CIHUY_DATA_ROOT` (environment) and `--data-root` (production CLI) as the
  explicit mount root. Docker/Railway defaults it to `/data` in the entrypoint.
- When `CIHUY_DATA_ROOT` is set, the database path must resolve under that root.
  Paths under development/test/UAT/demo/testing roots are not allowed in a
  non-dev/non-test production process. This prevents a testing database from
  being used as production.
- When `CIHUY_DATA_ROOT` is not set, retain the existing approved development
  roots for backward compatibility. Direct production usage must set the root;
  the Docker entrypoint supplies `/data`.
- Validate the root: absolute, not `/`, not inside the Android repository, and
  not the Android operational database. Reject traversal and symlink components
  in both the root and the database path.
- Keep forbidden fragments (`cihuy-android`, `plaju-central.sqlite`,
  `operational`, `production`) checked against the path relative to the explicit
  root, so a legitimate mount named e.g. `/mnt/production/data` is not rejected
  by its mount name, while accidental operational paths inside the volume remain
  blocked.
- Resolve canonically only after rejecting `..` and symlink components. Reject
  any symlink in the database path, including a symlink parent or final file.
  This is fail-closed and avoids TOCTOU-style path surprises.

### 3.2 SQLite and WAL

- Set `busy_timeout=5000` and `journal_mode=WAL` on every read/write connection
  through `database.connect()` / `connect_validated()`. Preserve existing
  `foreign_keys=ON`, `row_factory=sqlite3.Row`, and transaction behavior.
- Schema initialization remains transactional and idempotent. An existing v7
  database is validated, not rebuilt. Existing data is never reset.
- Do not create the database implicitly when the path/root is invalid. Validate
  the root and path before opening; require the production root directory to
  exist so a missing volume fails closed instead of creating an ephemeral `/data`.
- First boot with a valid empty volume may create the database and apply schema
  v7. This is the intended creation path, not a fallback.

### 3.3 Media and backup

- Keep `photos/`, `product_photos/`, and `backup/` as siblings of the database,
  so `/data/cihuy.sqlite` yields `/data/photos`, `/data/product_photos`, and
  `/data/backup`.
- Production startup creates these directories only under the validated database
  parent, rejects symlinked media directories, and verifies writability with a
  real temporary file before opening/creating the database.
- Upload, download, replace, and delete continue to use the validated database
  parent. Product photos must not be reachable through traversal or symlinks.
- Backups continue to include QRIS and product photos and are verified. The
  operational database is never restored over.

### 3.4 Health check

`GET /api/health` must return 200 only when all checks pass, otherwise 503:

- database opens (read-write health probe, not implicit creation),
- schema version is 7,
- SQLite `integrity_check` returns `ok`,
- WAL mode is active,
- database parent and `photos/`, `product_photos/`, `backup/` are directories,
  not symlinks, and writable by a real temporary file,
- static frontend `index.html` is present and readable.

The response must not contain filesystem paths, credentials, or other internal
details. It may contain boolean checks and the schema version.

### 3.5 Docker/Railway

- Entrypoint defaults `CIHUY_DATA_ROOT=/data`, requires `CIHUY_DB_PATH`, creates
  the three media directories, and passes the explicit root to production.
- Dockerfile keeps the production image and adds the default data root. No
  Railway project is created or changed.
- Document backup/restore, single instance, startup order, health, permissions,
  and rollback. Production readiness remains blocked until P0-3.

## 4. Tests (P0-2.6)

New `backend/test_p02_persistent_volume.py`, all data under a temporary directory
inside `.local/test/`; no real `/data`, operational, UAT, or existing testing
databases.

Coverage:

1. `/data/cihuy.sqlite` accepted only with explicit production root `/data`.
2. Path outside the mount rejected.
3. Traversal (`..`) rejected.
4. Symlink parent and final-file symlink escape rejected.
5. Unauthorized root and testing-database-as-production rejected.
6. Database create/reopen and schema v7 idempotent.
7. Data survives production process restart.
8. WAL mode, `busy_timeout`, WAL/SHM files, and concurrent access.
9. Media directories created; QRIS and product photo upload/download/delete
   use the volume paths; files persist across restart.
10. Permission failure fails startup and health with 503 using a cross-platform regular-file blocker; POSIX chmod branch runs only when privileges allow.
11. v7 migration is safe and idempotent; existing data preserved.
12. Development/test/UAT/demo/testing approved roots still resolve without a production root.
13. Fresh production startup creates schema v7 (regression guard for the production default).

Regression: full backend, production entrypoint, frontend typecheck/lint/vitest/
build. The six P0-1 Playwright harness failures remain known and are not masked
by business-logic changes.

## 5. Documentation

- Update `docs/PRODUCTION_ENVIRONMENT_REFERENCE.md`.
- Update `docs/RAILWAY_DEPLOYMENT_GUIDE.md`.
- Add `docs/P0_2_PERSISTENT_VOLUME_REPORT.md` with actual command output,
  persistence evidence, acceptance criteria, risks, and working-tree/HEAD status.
- Add this execution plan before code edits.

## 6. Rollback

- Stop the single instance before changing volume layout.
- Keep the old database and media directories untouched; do not delete evidence.
- If the new root is unhealthy, restore the previous configuration/database from
  a verified backup, verify schema/integrity, and start the previous image.
- Do not run migrations against the operational database. Do not reset the
  working tree or discard existing changes.

## 7. Residual risks

- Container still runs as root unless a future non-root image/user is added; the
  volume must be writable by that user. This is documented, not silently fixed.
- Railway volume mount failure is detected as a missing/unwritable root, but an
  empty volume can legitimately create a new database on first boot.
- WAL requires a local POSIX volume; a network filesystem that does not support
  WAL must fail closed rather than silently use another journal mode.
- P0-3 backup/restore QRIS remains outside this scope.