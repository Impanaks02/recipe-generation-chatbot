from __future__ import annotations

import argparse
import hashlib
import shutil
from pathlib import Path

import yaml

from .common import DATASETS_ROOT, iter_images, sha256_file, write_json
from .class_mapping import normalize_class_name


def find_sources(root: Path) -> list[tuple[Path, list[str]]]:
    sources = []
    for yaml_path in root.rglob("data.yaml"):
        try:
            data = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            continue
        names = data.get("names") if isinstance(data, dict) else None
        if isinstance(names, dict):
            names = [names[key] for key in sorted(names, key=lambda item: int(item) if str(item).isdigit() else item)]
        if isinstance(names, list):
            sources.append((yaml_path.parent, names))
    return sources


def consolidate(source_root: Path, output_root: Path) -> dict:
    output_root.mkdir(parents=True, exist_ok=True)
    normalized_names = sorted({
        normalize_class_name(name)
        for _, names in find_sources(source_root)
        for name in names
    })
    name_to_id = {name: index for index, name in enumerate(normalized_names)}
    seen_by_split: dict[str, set[str]] = {}
    copies = 0
    skipped_duplicates = 0
    source_metadata = []

    for source_dir, names in find_sources(source_root):
        original_to_normalized = {index: normalize_class_name(name) for index, name in enumerate(names)}
        source_metadata.append({"source": str(source_dir), "original_classes": names})
        for split in ("train", "valid", "val", "test"):
            seen = seen_by_split.setdefault(split if split != "val" else "valid", set())
            for image in sorted(iter_images(source_dir / split)):
                try:
                    digest = sha256_file(image)
                except OSError:
                    continue
                if digest in seen:
                    skipped_duplicates += 1
                    continue
                if any(digest in hashes for other_split, hashes in seen_by_split.items()
                       if other_split != (split if split != "val" else "valid")):
                    skipped_duplicates += 1
                    continue
                seen.add(digest)

                split_name = "valid" if split == "val" else split
                output_images = output_root / "images" / split_name
                output_labels = output_root / "labels" / split_name
                output_images.mkdir(parents=True, exist_ok=True)
                output_labels.mkdir(parents=True, exist_ok=True)
                unique_name = f"{source_dir.name}_{digest[:12]}{image.suffix.lower()}"
                shutil.copy2(image, output_images / unique_name)

                candidate_labels = [
                    image.with_suffix(".txt"),
                    image.parent.parent / "labels" / f"{image.stem}.txt",  # <split>/images + <split>/labels
                    image.parent.parent / "labels" / split_name / f"{image.stem}.txt",
                    source_dir / "labels" / split_name / f"{image.stem}.txt",
                ]
                annotation = next((path for path in candidate_labels if path.exists()), None)
                if annotation:
                    remapped = []
                    for line in annotation.read_text(encoding="utf-8").splitlines():
                        values = line.split()
                        if len(values) != 5:
                            continue
                        try:
                            original_id = int(values[0])
                        except ValueError:
                            continue
                        normalized = original_to_normalized.get(original_id)
                        if normalized:
                            remapped.append(" ".join([str(name_to_id[normalized]), *values[1:]]))
                    (output_labels / f"{Path(unique_name).stem}.txt").write_text(
                        "\n".join(remapped) + ("\n" if remapped else ""), encoding="utf-8")
                copies += 1

    yaml_data = {
        "path": ".",
        "train": "images/train",
        "val": "images/valid",
        "test": "images/test",
        "names": normalized_names,
    }
    (output_root / "data.yaml").write_text(yaml.safe_dump(yaml_data, sort_keys=False), encoding="utf-8")
    write_json(output_root / "source_metadata.json", {"sources": source_metadata})
    return {"output": str(output_root), "class_count": len(normalized_names),
            "copied_images": copies, "skipped_duplicates": skipped_duplicates,
            "names": normalized_names}


def main() -> None:
    parser = argparse.ArgumentParser(description="Consolidate YOLO datasets without Fruits-360")
    parser.add_argument("--source", type=Path, default=DATASETS_ROOT)
    parser.add_argument("--output", type=Path, default=DATASETS_ROOT / "processed")
    args = parser.parse_args()
    print(consolidate(args.source, args.output))


if __name__ == "__main__":
    main()
