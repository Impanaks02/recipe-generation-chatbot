from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from .common import DATASETS_ROOT, METADATA_ROOT, REPORTS_ROOT, ensure_layout, iter_images, read_json, write_json


def dataset_summary(root: Path) -> dict:
    datasets = {}
    download_log = read_json(DATASETS_ROOT / "raw" / "download_log.json", {"datasets": []})
    status_by_key = {item["dataset"]: item for item in download_log["datasets"]}
    candidates = [
        DATASETS_ROOT / "fruits-360-100x100",
        DATASETS_ROOT / "raw" / "food-ingredients-4196",
        DATASETS_ROOT / "raw" / "food-ingredients-9780",
        DATASETS_ROOT / "raw" / "multiclass-fruits-vegetables",
    ]
    for dataset_root in candidates:
        if not dataset_root.exists():
            continue
        key = "fruits-360" if dataset_root.name == "fruits-360-100x100" else dataset_root.name
        images = list(iter_images(dataset_root))
        status = status_by_key.get(key, {})
        datasets[key] = {
            "dataset_name": status.get("name", dataset_root.name),
            "source": status.get("source", "https://github.com/fruits-360/fruits-360-100x100" if key == "fruits-360" else ""),
            "license": status.get("license", "Not verified" if key == "fruits-360" else None),
            "total_image_count": len(images),
            "valid_image_count": None,
            "corrupted_image_count": None,
            "annotation_count": sum(1 for path in dataset_root.rglob("*") if path.suffix.lower() == ".txt"),
            "class_count": None,
            "class_names": [],
            "train_count": None,
            "validation_count": None,
            "test_count": None,
            "image_formats": sorted(set(path.suffix.lower() for path in images)),
            "download_status": status.get("status", "existing"),
            "extraction_status": "existing" if key == "fruits-360" else "unknown",
        }
    return {"datasets": datasets}


def write_distribution_csv(summary: dict, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["dataset", "class", "count"])
        for dataset_name, metadata in summary["datasets"].items():
            for class_name in metadata["class_names"]:
                writer.writerow([dataset_name, class_name, 0])


def write_markdown_report(summary: dict, output: Path) -> None:
    lines = ["# Dataset Inspection Report", "",
              "This report reflects only datasets present on disk. Missing datasets are not assigned invented counts.",
              ""]
    for name, metadata in summary["datasets"].items():
        lines.extend([f"## {metadata['dataset_name']}",
                      f"- Source: {metadata['source'] or 'Not recorded'}",
                      f"- License: {metadata['license'] or 'Not verified'}",
                      f"- Total images: {metadata['total_image_count']}",
                      f"- Download status: {metadata['download_status']}",
                      f"- Extraction status: {metadata['extraction_status']}", "",
                      ])
    output.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate dataset metadata and reports")
    parser.add_argument("--directory", type=Path, default=DATASETS_ROOT)
    args = parser.parse_args()
    ensure_layout()
    summary = dataset_summary(args.directory)
    write_json(METADATA_ROOT / "dataset_summary.json", summary)
    write_distribution_csv(summary, REPORTS_ROOT / "class_distribution.csv")
    write_markdown_report(summary, REPORTS_ROOT / "dataset_inspection_report.md")
    print("Generated dataset summary and reports")


if __name__ == "__main__":
    main()
