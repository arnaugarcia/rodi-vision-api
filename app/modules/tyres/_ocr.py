from __future__ import annotations

from PIL import Image, ImageOps
from pytesseract import TesseractNotFoundError, image_to_string


class OcrUnavailableError(RuntimeError):
    """Raised when the Tesseract binary is not installed."""


def extract_text(image: Image.Image) -> str:
    """Preprocess and OCR a sidewall image. Returns empty string on blank OCR."""
    prepared = _preprocess(image)
    try:
        text = image_to_string(prepared, lang="eng", config="--psm 6")
    except TesseractNotFoundError as exc:
        raise OcrUnavailableError(
            "Tesseract is not installed. Install with: brew install tesseract"
        ) from exc
    return text or ""


def _preprocess(image: Image.Image) -> Image.Image:
    # Upscale small camera crops so digit/letter shapes stay distinct for Tesseract
    gray = image.convert("L")
    width, height = gray.size
    if max(width, height) < 1200:
        scale = 1200 / max(width, height)
        gray = gray.resize(
            (max(1, int(width * scale)), max(1, int(height * scale))),
            Image.Resampling.LANCZOS,
        )
    return ImageOps.autocontrast(gray)
