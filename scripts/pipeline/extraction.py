from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

from .common import RAW_ROOT, ensure_layout, iter_images, read_json, write_json


def safe_extract(archive: Path, destination: Path) -> dict:
    if not zipfile.is_zipfile(archive):
        return {"archive": str(archive), "status": "failed", "error": "Corrupted or invalid ZIP archive"}

    marker = destination / ".extraction_complete"
    if marker.exists():
        return {"archive": str(archive), "status": "completed", "destination": str(destination),
                "skipped": True, "image_count": sum(1 for _ in iter_images(destination))}

    destination.mkdir(parents=True, exist_ok=True)
    destination_resolved = destination.resolve()
    extracted = 0
    try:
        with zipfile.ZipFile(archive, "r") as handle:
            names = handle.namelist()
            for member in handle.infolist():
                target = (destination / member.filename).resolve()
                if destination_resolved not in target.parents and target != destination_resolved:
                    return {"archive": str(archive), "status": "failed",
                            "error": f"Unsafe ZIP path rejected: {member.filename}"}
                if member.is_dir():
                    continue
                handle.extract(member, destination)
                extracted += 1
        marker.write_text("extraction verified\n", encoding="utf-8")
        return {"archive": str(archive), "status": "completed", "destination": str(destination),
                "extracted_files": extracted, "image_count": sum(1 for _ in iter_images(destination))}
    except (zipfile.BadZipFile, OSError) as exc:
        return {"archive": str(archive), "status": "failed", "error": f"{type(exc).__name__}: {exc}"}


def extract_all(root: Path) -> list[dict]:
    ensure_layout()
    results = []
    for archive in sorted(root.rglob("*")):
        if archive.is_file() and archive.suffix.lower() == ".zip":
            destination = archive.parent / "extracted"
            results.append(safe_extract(archive, destination))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Safely extract downloaded ZIP archives")
    parser.add_argument("--directory", type=Path, default=RAW_ROOT)
    args = parser.parse_args()
    results = extract_all(args.directory)
    write_json(RAW_ROOT / "extraction_log.json", {"archives": results})
    print(__import__("json").dumps(results, indent=2))


if __name__ == "__main__":
    main()
