"""Image uploads: only real image files, stored under a random name."""
from uuid import uuid4

from fastapi import HTTPException, UploadFile

from .config import MEDIA_DIR

MAX_UPLOAD_BYTES = 5 * 1024 * 1024

_SIGNATURES = {
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".gif": (b"GIF87a", b"GIF89a"),
    ".webp": (b"RIFF",),
}


def save_image(upload: UploadFile, subdir: str) -> str:
    """Validate and store an uploaded image; return its path relative to MEDIA_DIR."""
    filename = upload.filename or ""
    ext = filename[filename.rfind(".") :].lower() if "." in filename else ""
    if ext not in _SIGNATURES:
        raise HTTPException(400, "Image must be a JPG, PNG, GIF or WEBP file")

    data = upload.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "Image must be 5 MB or smaller")
    if not data.startswith(_SIGNATURES[ext]) or (ext == ".webp" and data[8:12] != b"WEBP"):
        raise HTTPException(400, "The file is not a valid image")

    relative = f"{subdir}/{uuid4().hex}{ext}"
    destination = MEDIA_DIR / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(data)
    return relative
