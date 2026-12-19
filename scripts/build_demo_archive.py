#!/usr/bin/env python3
"""Build the demo ZIP archive from the validated demo artifacts."""

from __future__ import annotations

import hashlib
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / ".local" / "demo"
ZIP_PATH = DEMO / "cihuy-demo-2026-archive.zip"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    entries: list[tuple[Path, str]] = []
    for name in ("cihuy-demo-2026.sqlite",):
        entries.append((DEMO / name, name))
    for directory in ("product_photos", "photos", "backups", "evidence"):
        root = DEMO / directory
        for path in sorted(root.rglob("*")):
            if path.is_file():
                entries.append((path, str(Path(directory) / path.relative_to(root))))
    for doc in ("DEMO_DATABASE_REPORT.md", "DEMO_ENVIRONMENT_GUIDE.md", "FINAL_PRE_UAT_REMEDIATION_REPORT.md", "REPORT_VISUALIZATION_IMPLEMENTATION_REPORT.md"):
        entries.append((ROOT / "docs" / doc, f"docs/{doc}"))
    report_viz = ROOT / ".local" / "evidence" / "report-visualization"
    if report_viz.is_dir():
        for path in sorted(report_viz.rglob("*")):
            if path.is_file():
                entries.append((path, str(Path("report-visualization") / path.relative_to(report_viz))))
    for script in ("seed_demo_2026.py", "verify_demo_2026.py", "demo_verify_api.py", "build_demo_archive.py"):
        entries.append((ROOT / "scripts" / script, f"scripts/{script}"))
    entries.append((ROOT / "start-demo.ps1", "start-demo.ps1"))

    manifest = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "seed": 20260101,
        "database": "cihuy-demo-2026.sqlite",
        "files": [],
    }
    for path, arcname in entries:
        manifest["files"].append(
            {"path": arcname, "size_bytes": path.stat().st_size, "sha256": _sha256(path)}
        )

    manifest_path = DEMO / "archive-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    entries.append((manifest_path, "archive-manifest.json"))

    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path, arcname in entries:
            zf.write(path, arcname)
    print(f"Archive: {ZIP_PATH}")
    print(f"Files: {len(entries)}")
    print(f"Size: {ZIP_PATH.stat().st_size} bytes")


if __name__ == "__main__":
    main()
