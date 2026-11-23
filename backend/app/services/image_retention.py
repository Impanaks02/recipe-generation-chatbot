from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import UploadedImage
from app.services.image_storage import LocalImageStorage


def remove_expired_uploads(db: Session, storage: LocalImageStorage | None = None) -> int:
    """Remove expired local assets and metadata; invoke from an operator-managed scheduled job."""
    storage = storage or LocalImageStorage()
    cutoff = datetime.now(timezone.utc) - timedelta(days=settings.IMAGE_RETENTION_DAYS)
    expired = list(db.scalars(select(UploadedImage).where(UploadedImage.uploaded_at < cutoff)).all())
    for image in expired:
        storage.delete_if_expired(image.storage_key)
        db.delete(image)
    db.commit()
    return len(expired)
