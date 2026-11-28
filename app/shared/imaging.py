from __future__ import annotations

import os
from io import BytesIO

from fastapi import HTTPException, UploadFile
from PIL import Image, UnidentifiedImageError

# Match Gemini defaults — used for every upload before providers run
_DEFAULT_MAX_SIDE = 768
_DEFAULT_JPEG_QUALITY = 60


async def load_image(upload: UploadFile) -> Image.Image:
    """Load a multipart upload into a Pillow image, then resize/compress."""
    raw = await upload.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file upload")

    try:
        image = Image.open(BytesIO(raw))
        image.load()
    except UnidentifiedImageError as exc:
        raise HTTPException(status_code=400, detail="File is not a valid image") from exc

    return normalize_image(image)


def normalize_image(
    image: Image.Image,
    max_side: int | None = None,
    quality: int | None = None,
) -> Image.Image:
    """Downscale/re-encode only when the long edge exceeds max_side.

    Small uploads (e.g. client already sent 768px) are returned as-is.
    """
    if max_side is None:
        max_side = _env_int("GEMINI_IMAGE_MAX_SIDE", _DEFAULT_MAX_SIDE)
    if quality is None:
        quality = _env_int("GEMINI_JPEG_QUALITY", _DEFAULT_JPEG_QUALITY)

    width, height = image.size
    longest = max(width, height)
    if longest <= max_side:
        # Already small enough — avoid a second JPEG pass
        if image.mode == "RGB":
            return image
        return image.convert("RGB")

    rgb = image.convert("RGB")
    scale = max_side / longest
    rgb = rgb.resize(
        (max(1, int(width * scale)), max(1, int(height * scale))),
        Image.Resampling.LANCZOS,
    )

    quality = max(40, min(95, quality))
    buffer = BytesIO()
    rgb.save(buffer, format="JPEG", quality=quality, optimize=True)
    buffer.seek(0)
    out = Image.open(buffer)
    out.load()
    return out


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if value > 0 else default
