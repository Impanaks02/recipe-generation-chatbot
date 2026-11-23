from __future__ import annotations

import csv
from typing import Any


def load_csv(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as source:
        return [dict(row) for row in csv.DictReader(source)]
