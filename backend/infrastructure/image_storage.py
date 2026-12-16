"""Supabase Storage adapter for event cover images (#14).

Handles validation (JPG, JPEG, PNG; max 2 MB), uploading to the public
`event-images` bucket, and removing old files when a cover photo is replaced.
"""

from __future__ import annotations

import logging
import os
import re
import uuid
from typing import Any
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

EVENT_IMAGES_BUCKET = "event-images"
MAX_IMAGE_BYTES = 2 * 1024 * 1024  # 2 MB
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/jpg", "image/png"}

_JPEG_MAGIC = b"\xff\xd8\xff"
_PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_PUBLIC_PATH_RE = re.compile(rf"/storage/v1/object/public/{re.escape(EVENT_IMAGES_BUCKET)}/(.+)$")
_LOCAL_PUBLIC_BASE = f"https://local.storage/storage/v1/object/public/{EVENT_IMAGES_BUCKET}"


class ImageUploadError(Exception):
    """Typed error raised when validating or storing an uploaded event image."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


def _detect_format(data: bytes) -> tuple[str, str] | None:
    if data.startswith(_JPEG_MAGIC):
        return (".jpg", "image/jpeg")
    if data.startswith(_PNG_MAGIC):
        return (".png", "image/png")
    return None


def validate_event_image(filename: str, content_type: str, data: bytes) -> tuple[str, str]:
    """Validate format (JPG/JPEG/PNG) and size (<= 2 MB) using extension, MIME and magic bytes.

    Returns `(canonical_extension, canonical_mime_type)` or raises `ImageUploadError`.
    """
    if not data:
        raise ImageUploadError(
            code="validation_error",
            message="Alege o imagine (JPG, JPEG sau PNG).",
            status_code=422,
        )

    if len(data) > MAX_IMAGE_BYTES:
        raise ImageUploadError(
            code="file_too_large",
            message="Imaginea trebuie să aibă cel mult 2 MB.",
            status_code=413,
        )

    ext = os.path.splitext((filename or "").strip().lower())[1]
    mime = (content_type or "").split(";", 1)[0].strip().lower()
    detected = _detect_format(data)

    if (
        ext not in ALLOWED_EXTENSIONS
        or (mime and mime not in ALLOWED_MIME_TYPES)
        or detected is None
    ):
        raise ImageUploadError(
            code="validation_error",
            message="Formate permise: JPG, JPEG, PNG.",
            status_code=422,
        )

    canonical_ext, canonical_mime = detected
    # Ensure extension matches actual file content (reject PNG disguised as .jpg or vice versa)
    if canonical_ext == ".png" and ext != ".png":
        raise ImageUploadError(
            code="validation_error",
            message="Formate permise: JPG, JPEG, PNG.",
            status_code=422,
        )
    if canonical_ext == ".jpg" and ext not in (".jpg", ".jpeg"):
        raise ImageUploadError(
            code="validation_error",
            message="Formate permise: JPG, JPEG, PNG.",
            status_code=422,
        )

    return canonical_ext, canonical_mime


def extract_event_image_path(url: str | None) -> str | None:
    """Extract the storage object key if `url` points to our `event-images` bucket."""
    if not isinstance(url, str) or not url.strip():
        return None
    parsed = urlparse(url.strip())
    match = _PUBLIC_PATH_RE.search(parsed.path)
    if not match:
        return None
    object_path = match.group(1).lstrip("/")
    if not object_path or ".." in object_path.split("/"):
        return None
    return object_path


class EventImageStorage:
    """Uploads and deletes event cover photos in Supabase Storage (with in-memory test fallback)."""

    BUCKET = EVENT_IMAGES_BUCKET

    def __init__(self, supabase_client: Any = None) -> None:
        self.supabase = supabase_client
        self._local_files: dict[str, bytes] = {}

    def _ensure_bucket(self) -> None:
        if self.supabase is None:
            return
        try:
            self.supabase.storage.create_bucket(
                self.BUCKET,
                options={
                    "public": True,
                    "file_size_limit": MAX_IMAGE_BYTES,
                    "allowed_mime_types": ["image/jpeg", "image/png"],
                },
            )
        except Exception as exc:  # noqa: BLE001
            # Bucket may already exist; let the caller's upload decide.
            logger.debug("Bucket ensure skipped: %s", exc)

    def upload(
        self,
        filename: str,
        content_type: str,
        data: bytes,
        owner_id: int | None = None,
    ) -> str:
        """Validate and store an event image, returning its public URL."""
        ext, mime = validate_event_image(filename, content_type, data)
        prefix = f"covers/u{int(owner_id)}" if owner_id is not None else "covers"
        object_path = f"{prefix}/{uuid.uuid4().hex}{ext}"

        if self.supabase is None:
            self._local_files[object_path] = bytes(data)
            return f"{_LOCAL_PUBLIC_BASE}/{object_path}"

        bucket = self.supabase.storage.from_(self.BUCKET)
        file_options = {"content-type": mime, "upsert": "false"}
        try:
            bucket.upload(path=object_path, file=data, file_options=file_options)
        except Exception as exc:
            msg = str(exc).lower()
            if "bucket" in msg and ("not found" in msg or "404" in msg):
                self._ensure_bucket()
                try:
                    bucket.upload(path=object_path, file=data, file_options=file_options)
                except Exception as retry_exc:
                    logger.warning(
                        "Failed to upload event image after bucket creation: %s", retry_exc
                    )
                    raise ImageUploadError(
                        code="upload_failed",
                        message="Nu am putut încărca imaginea. Încearcă din nou.",
                        status_code=502,
                    ) from retry_exc
            else:
                logger.warning("Failed to upload event image: %s", exc)
                raise ImageUploadError(
                    code="upload_failed",
                    message="Nu am putut încărca imaginea. Încearcă din nou.",
                    status_code=502,
                ) from exc

        public_url = str(bucket.get_public_url(object_path)).rstrip("?")
        return public_url

    def delete_by_url(
        self,
        url: str | None,
        required_owner_id: int | None = None,
    ) -> bool:
        """Delete an uploaded image from `event-images` if the URL belongs to this bucket.

        Returns True when a file removal was performed, False if skipped or failed.
        """
        object_path = extract_event_image_path(url)
        if not object_path:
            return False

        if required_owner_id is not None and not object_path.startswith(
            f"covers/u{int(required_owner_id)}/"
        ):
            return False

        if self.supabase is None:
            return self._local_files.pop(object_path, None) is not None

        try:
            self.supabase.storage.from_(self.BUCKET).remove([object_path])
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning("Could not delete old event image %s: %s", object_path, exc)
            return False
