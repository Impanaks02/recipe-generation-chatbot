from __future__ import annotations

import json
from typing import Any


def load_json(path: str) -> list[dict[str, Any]]:
    with open(path, "r", encoding="utf-8") as source:
        data = json.load(source)
    if isinstance(data, list):
        rows = data
    elif isinstance(data, dict):
        rows = data.get("recipes", [data])
    else:
        raise ValueError("JSON dataset must be an object or an array of objects")
    if not all(isinstance(row, dict) for row in rows):
        raise ValueError("Each JSON recipe record must be an object")
    return rows


def load_jsonl(path: str) -> list[dict[str, Any]]:
    rows = []
    with open(path, "r", encoding="utf-8") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            value = json.loads(line)
            if not isinstance(value, dict):
                raise ValueError(f"JSONL line {line_number} must contain an object")
            rows.append(value)
    return rows
