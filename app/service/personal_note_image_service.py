"""Store raster images embedded in personal event notes."""

import hashlib
import re
from io import BytesIO

from PIL import Image

from app.core.performance import measure_phase
from app.core.storage_keys import user_storage_root
from app.mapper.base_resume_file_storage import ResumeFileStorage


MAX_NOTE_IMAGE_BYTES = 8 * 1024 * 1024
_IMAGE_TYPES = {"png": "image/png", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}
_IMAGE_FORMATS = tuple(extension.upper() for extension in _IMAGE_TYPES)


def _object_key(owner_id: str, image_name: str) -> str:
    return f"{user_storage_root(owner_id)}/schedule-notes/{image_name}"


def restore_invisible_png(content: bytes, mode: str | None = None) -> bytes:
    """Recover varying RGB data in a PNG whose clipboard alpha was entirely zero."""
    if mode is not None and mode != "RGBA":
        return content
    with Image.open(BytesIO(content), formats=("PNG",)) as image:
        if image.mode != "RGBA":
            return content
        red, green, blue, alpha = image.getextrema()
        if alpha[1] or all(low == high for low, high in (red, green, blue)):
            return content
        output = BytesIO()
        image.convert("RGB").save(output, format="PNG")
        return output.getvalue()


def save_note_image(storage: ResumeFileStorage, owner_id: str, content: bytes) -> str:
    """Inspect the actual image format and store it under the current account."""
    try:
        with measure_phase("note_image_validate"), Image.open(BytesIO(content), formats=_IMAGE_FORMATS) as image:
            if not 0 < image.width * image.height <= 24_000_000:
                raise ValueError("图片尺寸过大，请缩小后再粘贴。")
            extension = image.format.lower()
            mode = image.mode
            image.verify()
            if extension == "png":
                content = restore_invisible_png(content, mode)
                if len(content) > MAX_NOTE_IMAGE_BYTES:
                    raise ValueError("修复后的图片超过 8 MB，请缩小后再粘贴。")
    except Image.DecompressionBombError as exc:
        raise ValueError("图片尺寸过大，请缩小后再粘贴。") from exc
    except (OSError, SyntaxError) as exc:
        raise ValueError("图片损坏或格式不支持，请粘贴 PNG、JPEG、GIF 或 WebP 图片。") from exc
    name = f"{hashlib.sha256(content).hexdigest()}.{extension}"
    with measure_phase("note_image_storage"):
        storage.save_document(content, _object_key(owner_id, name), content_type=_IMAGE_TYPES[extension])
    return name


def read_note_image(storage: ResumeFileStorage, owner_id: str, image_name: str) -> tuple[bytes, str]:
    """Read an allowed image key from the current account's storage prefix."""
    digest, _, extension = image_name.partition(".")
    content_type = _IMAGE_TYPES.get(extension)
    if content_type is None or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise FileNotFoundError(image_name)
    with measure_phase("note_image_storage"):
        return storage.read_document(_object_key(owner_id, image_name), content_type=content_type), content_type
