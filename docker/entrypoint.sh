#!/bin/sh
set -eu

: "${PORT:=8080}"
: "${CIHUY_DATA_ROOT:=/data}"
: "${CIHUY_DB_PATH:?CIHUY_DB_PATH is required (production database path; P0-2 volume policy)}"
: "${CIHUY_STATIC_DIR:=/app/frontend/dist}"

umask 022
export CIHUY_DATA_ROOT CIHUY_DB_PATH CIHUY_STATIC_DIR

case "$CIHUY_DB_PATH" in
  "$CIHUY_DATA_ROOT"/*) ;;
  *)
    echo "CIHUY_DB_PATH must be below CIHUY_DATA_ROOT" >&2
    exit 2
    ;;
esac

# Fail early if the volume mount or its media directories are not writable.
mkdir -p "$CIHUY_DATA_ROOT/photos" "$CIHUY_DATA_ROOT/product_photos" "$CIHUY_DATA_ROOT/backup"

exec python -m backend.production \
    --host "${BIND_HOST:-0.0.0.0}" \
    --port "$PORT" \
    --db "$CIHUY_DB_PATH" \
    --data-root "$CIHUY_DATA_ROOT" \
    --static-dir "$CIHUY_STATIC_DIR"