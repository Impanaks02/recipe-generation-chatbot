from pathlib import Path

from app.core.config import settings

MAX_IMAGE_BYTES = settings.MAX_IMAGE_SIZE_MB * 1024 * 1024
MAX_IMAGE_DIMENSION = 1536
MAX_IMAGE_PIXELS = 40_000_000
SUPPORTED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = PROJECT_ROOT / "backend"
_upload_path = Path(settings.UPLOAD_DIR).expanduser()
UPLOAD_DIRECTORY = _upload_path.resolve() if _upload_path.is_absolute() else (BACKEND_ROOT / _upload_path).resolve()
