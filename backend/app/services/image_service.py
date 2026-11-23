from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from fastapi import UploadFile

from app.core.image_config import MAX_IMAGE_BYTES
from app.services.image_storage import LocalImageStorage
from app.utils.image_utils import ProcessedImage, process_image


@dataclass(frozen=True)
class StoredImage:
    image_id: uuid.UUID
    storage_key: str
    original_filename: str
    mime_type: str
    original_size_bytes: int
    processed: ProcessedImage


def sanitize_filename(filename: str | None) -> str:
    # Treat Windows separators as separators too, even when running on POSIX.
    basename = Path((filename or "image").replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", basename).strip(" .")[:200]
    return cleaned or "image"


async def receive_upload(upload: UploadFile) -> tuple[bytes, str]:
    data = await upload.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds the maximum upload size")
    return data, sanitize_filename(upload.filename)


def process_and_store(data: bytes, filename: str, storage: LocalImageStorage) -> StoredImage:
    processed = process_image(data)
    image_id = uuid.uuid4()
    key = storage.save(image_id, processed.data)
    return StoredImage(
        image_id=image_id,
        storage_key=key,
        original_filename=sanitize_filename(filename),
        mime_type=f"image/{processed.source_format.lower()}",
        original_size_bytes=len(data),
        processed=processed,
    )
