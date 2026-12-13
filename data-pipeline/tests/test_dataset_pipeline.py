from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from scripts.pipeline.class_mapping import normalize_class_name
from scripts.pipeline.download_manager import http_download
from scripts.pipeline.duplicates import exact_duplicates
from scripts.pipeline.extraction import safe_extract
from scripts.pipeline.inspection import inspect_image
from scripts.pipeline.reporting import dataset_summary
from scripts.pipeline.yolo_validation import validate_annotation_file


def test_normalize_class_name() -> None:
    assert normalize_class_name("Green pepper") == "capsicum"
    assert normalize_class_name("eggplant") == "brinjal"
    assert normalize_class_name("unknown vegetable") == "unknown vegetable"


def test_http_download_skips_completed(tmp_path: Path) -> None:
    destination = tmp_path / "archive.zip"
    destination.write_bytes(b"already complete")
    result = http_download("https://example.invalid/archive.zip", destination)
    assert result["status"] == "completed"
    assert result["sha256"]


def test_http_download_failed_response_retries(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    import scripts.pipeline.download_manager as download_module

    def fail(*args, **kwargs):
        raise TimeoutError("offline")

    monkeypatch.setattr(download_module.urllib.request, "urlopen", fail)
    monkeypatch.setattr(download_module.time, "sleep", lambda _: None)
    result = http_download("https://example.invalid/archive.zip", tmp_path / "archive.zip", retries=3)
    assert result["status"] == "failed"
    assert "offline" in result["error"]


def test_safe_zip_extraction_and_marker(tmp_path: Path) -> None:
    archive = tmp_path / "data.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("train/image.jpg", b"image")
    result = safe_extract(archive, tmp_path / "out")
    assert result["status"] == "completed"
    assert (tmp_path / "out" / "train" / "image.jpg").exists()


def test_safe_zip_rejects_traversal(tmp_path: Path) -> None:
    archive = tmp_path / "unsafe.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("../outside.txt", "bad")
    result = safe_extract(archive, tmp_path / "out")
    assert result["status"] == "failed"
    assert "Unsafe ZIP path" in result["error"]


def test_corrupted_zip_rejected(tmp_path: Path) -> None:
    archive = tmp_path / "corrupt.zip"
    archive.write_bytes(b"not a zip")
    result = safe_extract(archive, tmp_path / "out")
    assert result["status"] == "failed"


def test_image_validation_flags_corrupted(tmp_path: Path) -> None:
    image = tmp_path / "bad.jpg"
    image.write_bytes(b"not an image")
    result = inspect_image(image)
    assert result["status"] == "corrupted"


def test_exact_duplicate_detection(tmp_path: Path) -> None:
    image_a = tmp_path / "a.jpg"
    image_b = tmp_path / "b.jpg"
    image_a.write_bytes(b"same")
    image_b.write_bytes(b"same")
    duplicates = exact_duplicates(tmp_path)
    assert sum(map(len, duplicates.values())) == 2


def test_yolo_annotation_validation(tmp_path: Path) -> None:
    annotation = tmp_path / "image.txt"
    annotation.write_text("0 0.5 0.5 0.4 0.3\n", encoding="utf-8")
    assert validate_annotation_file(annotation, ["tomato"]) == []
    annotation.write_text("0 1.2 0.5 0.4 0.3\n", encoding="utf-8")
    assert validate_annotation_file(annotation, ["tomato"])


def test_dataset_summary_is_not_invented(tmp_path: Path) -> None:
    summary = dataset_summary(tmp_path)
    assert "datasets" in summary


def test_consolidation_keeps_labels_for_split_images_layout(tmp_path: Path) -> None:
    """Roboflow-style <split>/images + <split>/labels must carry labels through, with remapped class ids."""
    from PIL import Image

    from scripts.pipeline.consolidation import consolidate

    source = tmp_path / "src" / "ds"
    for split, color in (("train", "red"), ("valid", "blue")):
        (source / split / "images").mkdir(parents=True)
        (source / split / "labels").mkdir(parents=True)
        Image.new("RGB", (16, 16), color).save(source / split / "images" / "a.jpg")
        (source / split / "labels" / "a.txt").write_text("1 0.5 0.5 0.2 0.2\n")
    (source / "data.yaml").write_text("names: ['Apple', 'Aubegine']\n")

    result = consolidate(tmp_path / "src", tmp_path / "out")
    assert result["names"] == ["apple", "brinjal"]  # misspelling folded into brinjal
    for split in ("train", "valid"):
        labels = list((tmp_path / "out" / "labels" / split).glob("*.txt"))
        assert len(labels) == 1
        assert labels[0].read_text().startswith("1 ")
