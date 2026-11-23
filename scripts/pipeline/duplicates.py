from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

from .common import DATASETS_ROOT, iter_images, sha256_file, write_json


def exact_duplicates(root: Path) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for image in iter_images(root):
        try:
            groups[sha256_file(image)].append(str(image))
        except OSError:
            continue
    return {digest: paths for digest, paths in groups.items() if len(paths) > 1}


def perceptual_hashes(root: Path) -> dict[str, list[str]]:
    try:
        from PIL import Image
    except ImportError:
        return {}
    groups: dict[str, list[str]] = defaultdict(list)
    for image in iter_images(root):
        try:
            with Image.open(image) as source:
                small = source.convert("L").resize((16, 16))
                pixels = list(small.getdata())
            average = sum(pixels) / len(pixels)
            bits = "".join("1" if pixel >= average else "0" for pixel in pixels)
            digest = f"{int(bits, 2):032x}" if len(bits) == 256 else bits
            groups[digest].append(str(image))
        except Exception:
            continue
    return {digest: paths for digest, paths in groups.items() if len(paths) > 1}


def main() -> None:
    parser = argparse.ArgumentParser(description="Detect exact and perceptual duplicate images")
    parser.add_argument("--directory", type=Path, default=DATASETS_ROOT)
    args = parser.parse_args()
    exact = exact_duplicates(args.directory)
    similar = perceptual_hashes(args.directory)
    write_json(DATASETS_ROOT / "metadata" / "duplicate_images.json",
               {"exact_sha256": exact, "perceptual_hash": similar})
    print(f"Found {sum(map(len, exact.values()))} exact duplicate entries")


if __name__ == "__main__":
    main()
