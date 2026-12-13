from __future__ import annotations

import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
import jwt

from app.core.config import settings

logger = logging.getLogger(__name__)

# bcrypt only hashes the first 72 bytes; reject longer passwords instead of silently truncating.
MAX_PASSWORD_BYTES = 72

_ephemeral_secret: Optional[str] = None


def _secret() -> str:
    """Return the JWT signing key. Without JWT_SECRET, use a per-process key (tokens die on restart)."""
    global _ephemeral_secret
    if settings.JWT_SECRET:
        return settings.JWT_SECRET
    if _ephemeral_secret is None:
        logger.warning("JWT_SECRET is not set; using a temporary key. Sessions will reset on restart.")
        _ephemeral_secret = secrets.token_urlsafe(48)
    return _ephemeral_secret


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:MAX_PASSWORD_BYTES], password_hash.encode())
    except ValueError:
        return False


def create_access_token(user_id: uuid.UUID) -> str:
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)}
    return jwt.encode(payload, _secret(), algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Optional[uuid.UUID]:
    try:
        payload = jwt.decode(token, _secret(), algorithms=[settings.JWT_ALGORITHM])
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
