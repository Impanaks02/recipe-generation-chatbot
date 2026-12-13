from __future__ import annotations

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user, resolve_user_id
from app.core.image_config import MAX_IMAGE_BYTES
from app.core.rate_limit import enforce_upload_rate_limit
from app.database.dependencies import get_db
from app.models import UploadedImage, User
from app.schemas.image_schema import ImageUploadResponse
from app.services.image_service import process_and_store, receive_upload
from app.services.image_storage import LocalImageStorage
from app.utils.image_utils import ImageTooLargeError, InvalidImageError

logger = logging.getLogger(__name__)
router = APIRouter(tags=["images"])


@router.post("/upload", response_model=ImageUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_image(
    request: Request,
    file: UploadFile = File(...),
    user_id: Optional[UUID] = Form(default=None),
    db: Session = Depends(get_db),
    current: Optional[User] = Depends(get_optional_user),
    _: None = Depends(enforce_upload_rate_limit),
) -> ImageUploadResponse:
    user_id = resolve_user_id(current, user_id)
    if user_id is not None and db.get(User, user_id) is None:
        raise HTTPException(status_code=404, detail="User not found")
    if request.headers.get("content-length"):
        try:
            if int(request.headers["content-length"]) > MAX_IMAGE_BYTES + 512 * 1024:
                raise HTTPException(status_code=413, detail="Image exceeds the maximum upload size")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid Content-Length")

    storage = LocalImageStorage()
    storage_key: str | None = None
    committed = False
    try:
        raw, filename = await receive_upload(file)
        stored = process_and_store(raw, filename, storage)
        storage_key = stored.storage_key
        asset = UploadedImage(
            id=stored.image_id,
            user_id=user_id,
            storage_key=stored.storage_key,
            original_filename=stored.original_filename,
            mime_type=stored.mime_type,
            original_size_bytes=stored.original_size_bytes,
            original_width=stored.processed.original_width,
            original_height=stored.processed.original_height,
            processed_width=stored.processed.processed_width,
            processed_height=stored.processed.processed_height,
            processed_format="JPEG",
        )
        db.add(asset)
        db.commit()
        committed = True
        return ImageUploadResponse(
            image_id=asset.id,
            filename=asset.storage_key,
            original_width=asset.original_width,
            original_height=asset.original_height,
            processed_width=asset.processed_width,
            processed_height=asset.processed_height,
            format=asset.processed_format,
        )
    except (ImageTooLargeError, InvalidImageError) as exc:
        db.rollback()
        code = 413 if isinstance(exc, ImageTooLargeError) else 415
        raise HTTPException(status_code=code, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        message = str(exc)
        code = 413 if "size" in message.lower() or "dimension" in message.lower() else 415
        raise HTTPException(status_code=code, detail=message) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.error("Could not store uploaded image metadata (%s)", type(exc).__name__)
        raise HTTPException(status_code=503, detail="Image metadata could not be saved") from exc
    except Exception as exc:
        db.rollback()
        logger.error("Image upload failed (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Image upload failed") from exc
    finally:
        if storage_key is not None and not committed:
            storage.delete(storage_key)
        await file.close()
