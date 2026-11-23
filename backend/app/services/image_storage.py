from __future__ import annotations

import re
from pathlib import Path
from uuid import UUID

from app.core.image_config import UPLOAD_DIRECTORY

_IMAGE_KEY = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.jpg$")


class LocalImageStorage:
    """Private local storage adapter; keys are UUID JPEG names, never user paths."""

    def __init__(self, root: Path = UPLOAD_DIRECTORY) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)

    def _path_for(self, key: str) -> Path:
        if not _IMAGE_KEY.fullmatch(key):
            raise ValueError("Invalid storage key")
        path = (self.root / key).resolve()
        if path.parent != self.root:
            raise ValueError("Invalid storage key")
        return path

    def save(self, image_id: UUID, data: bytes) -> str:
        key = f"{image_id}.jpg"
        path = self._path_for(key)
        with path.open("xb") as image_file:
            image_file.write(data)
        path.chmod(0o600)
        return key

    def read(self, key: str) -> bytes:
        return self._path_for(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path_for(key).unlink(missing_ok=True)

    def delete_if_expired(self, key: str) -> None:
        """Retention service hook; callers decide expiry from stored upload metadata."""
        self.delete(key)
