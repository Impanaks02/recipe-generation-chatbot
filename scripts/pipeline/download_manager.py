from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv

from .common import RAW_ROOT, DATASETS_ROOT, ensure_layout, sha256_file, write_json


DATASETS = {
    "fruits-360": {
        "name": "Fruits-360",
        "source": "https://github.com/fruits-360/fruits-360-100x100",
        "kind": "classification",
    },
    "food-ingredients-4196": {
        "name": "Food Ingredients Dataset",
        "source": "https://universe.roboflow.com/foodai-gtltk/food-ingredients-dataset-xvg17",
        "workspace": "foodai-gtltk",
        "project": "food-ingredients-dataset-xvg17",
        "kind": "object-detection",
    },
    "food-ingredients-9780": {
        "name": "Food Ingredients Dataset",
        "source": "https://universe.roboflow.com/deteccion-de-alimentos/food-ingredients-dataset-z7iyx",
        "workspace": "deteccion-de-alimentos",
        "project": "food-ingredients-dataset-z7iyx",
        "kind": "object-detection",
    },
    "multiclass-fruits-vegetables": {
        "name": "Multi-Class Fruit and Vegetable Detection",
        "source": "https://zenodo.org/records/18904638",
        "kind": "object-detection",
    },
}


def http_download(
    url: str,
    destination: Path,
    timeout: float = 30.0,
    retries: int = 4,
    progress: Callable[[int, int | None], None] | None = None,
) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > 0:
        return {"status": "completed", "path": str(destination), "sha256": sha256_file(destination)}

    delay = 1.0
    last_error: str | None = None
    for attempt in range(retries):
        try:
            existing = destination.stat().st_size if destination.exists() else 0
            headers = {"Range": f"bytes={existing}-"} if existing else {}
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=timeout) as response:
                response_code = getattr(response, "status", 200)
                content_range = response.headers.get("Content-Range")
                if existing and not (content_range or response_code == 206):
                    destination.unlink(missing_ok=True)
                    existing = 0
                total_header = response.headers.get("Content-Length")
                total = int(total_header) if total_header else None
                if content_range:
                    total = int(content_range.rsplit("/", 1)[1])
                mode = "ab" if existing else "wb"
                downloaded = existing
                with destination.open(mode) as output:
                    while True:
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
                        downloaded += len(chunk)
                        if progress:
                            progress(downloaded, total)
                return {"status": "completed", "path": str(destination), "sha256": sha256_file(destination),
                        "bytes": destination.stat().st_size}
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            time.sleep(delay)
            delay *= 2
    return {"status": "failed", "path": str(destination), "error": last_error}


def download_fruits(destination: Path) -> dict:
    destination.mkdir(parents=True, exist_ok=True)
    if (destination / ".git").exists():
        subprocess.run(["git", "-C", str(destination), "fetch", "--all", "--quiet"], check=False)
        return {"status": "completed", "path": str(destination), "method": "existing-git-clone"}
    if any(destination.iterdir()):
        return {"status": "failed", "path": str(destination),
                "error": "Destination is non-empty but is not a Git clone; refusing to overwrite"}
    try:
        subprocess.run(["git", "clone", "--depth", "1", DATASETS["fruits-360"]["source"], str(destination)], check=True)
        return {"status": "completed", "path": str(destination), "method": "git-clone"}
    except (subprocess.CalledProcessError, FileNotFoundError) as exc:
        return {"status": "failed", "path": str(destination), "error": str(exc)}


def download_roboflow(dataset_key: str, destination: Path) -> dict:
    load_dotenv(DATASETS_ROOT.parent / ".env")
    api_key = os.getenv("ROBOFLOW_API_KEY", "").strip()
    if not api_key or api_key == "your_roboflow_api_key":
        return {"status": "skipped", "path": str(destination),
                "error": "ROBOFLOW_API_KEY is not configured"}
    try:
        from roboflow import Roboflow
        meta = DATASETS[dataset_key]
        rf = Roboflow(api_key=api_key)
        project = rf.workspace(meta["workspace"]).project(meta["project"])
        versions = getattr(project, "versions", None)
        if callable(versions):
            versions = versions()
        if not versions:
            return {"status": "failed", "path": str(destination), "error": "No Roboflow versions returned"}
        version_numbers = []
        for item in versions:
            number = getattr(item, "version", None)
            if number is None and isinstance(item, dict):
                number = item.get("version")
            if number is not None:
                version_numbers.append(str(number))
        if not version_numbers:
            return {"status": "failed", "path": str(destination), "error": "Could not identify an available version"}
        selected = sorted(set(version_numbers), key=lambda value: int(value) if value.isdigit() else value)[-1]
        destination.mkdir(parents=True, exist_ok=True)
        version = project.version(selected)
        version.download("yolov8", location=str(destination))
        return {"status": "completed", "path": str(destination), "method": "roboflow",
                "available_versions": version_numbers, "selected_version": selected}
    except Exception as exc:
        return {"status": "failed", "path": str(destination), "error": f"{type(exc).__name__}: {exc}"}


def download_zenodo(destination: Path) -> dict:
    import urllib.request
    api_url = "https://zenodo.org/api/records/18904638"
    try:
        with urllib.request.urlopen(api_url, timeout=30) as response:
            record = json.load(response)
        title = record["metadata"]["title"]
        if "Multi-Class Fruit and Vegetable" not in title:
            return {"status": "failed", "error": "Zenodo record title does not match the requested dataset"}
        target = next((f for f in record["files"] if f["key"].lower().endswith(".zip")), None)
        if not target:
            return {"status": "failed", "error": "No ZIP archive found in Zenodo record"}
        destination.mkdir(parents=True, exist_ok=True)
        archive = destination / target["key"]
        result = http_download(target["links"]["self"], archive)
        result["zenodo_record"] = api_url
        result["license"] = record["metadata"].get("license")
        result["archive_size_expected"] = target["size"]
        if result["status"] == "completed" and archive.stat().st_size != target["size"]:
            result["status"] = "failed"
            result["error"] = f"Size mismatch: expected {target['size']} bytes, got {archive.stat().st_size}"
        return result
    except (urllib.error.URLError, TimeoutError, KeyError, StopIteration, json.JSONDecodeError) as exc:
        return {"status": "failed", "path": str(destination), "error": f"{type(exc).__name__}: {exc}"}


def run_download(dataset: str, custom_dir: Path | None = None) -> dict:
    ensure_layout()
    root = (custom_dir or RAW_ROOT).resolve()
    root.mkdir(parents=True, exist_ok=True)
    meta = DATASETS[dataset]
    destination = (DATASETS_ROOT / dataset) if dataset == "fruits-360" and custom_dir is None else root / dataset
    destination.mkdir(parents=True, exist_ok=True)
    if dataset == "fruits-360":
        default_existing = DATASETS_ROOT / "fruits-360-100x100"
        fruit_destination = default_existing if custom_dir is None and default_existing.exists() else destination
        if custom_dir is None:
            fruit_destination = default_existing
        result = download_fruits(fruit_destination)
    elif dataset in ("food-ingredients-4196", "food-ingredients-9780"):
        result = download_roboflow(dataset, destination)
    elif dataset == "multiclass-fruits-vegetables":
        result = download_zenodo(destination)
    else:
        result = {"status": "failed", "error": "Unknown dataset"}
    result.update({"dataset": dataset, "name": meta["name"], "source": meta["source"], "kind": meta["kind"]})
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Download configured ingredient datasets")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--all", action="store_true")
    group.add_argument("--dataset", choices=DATASETS.keys())
    parser.add_argument("--directory", type=Path, help="Custom download directory")
    args = parser.parse_args()

    keys = list(DATASETS) if args.all else [args.dataset]
    results = [run_download(key, args.directory) for key in keys]
    ensure_layout()
    write_json(RAW_ROOT / "download_log.json", {
        "datasets": results,
    })
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
