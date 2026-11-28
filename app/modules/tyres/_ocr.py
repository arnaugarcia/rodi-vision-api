from __future__ import annotations

import re

from PIL import Image, ImageEnhance, ImageOps
from pytesseract import TesseractNotFoundError, image_to_string

_SIZE_HINT = re.compile(r"\d{3}\s*/\s*\d{2}", re.IGNORECASE)

_TESS_CONFIGS = (
    "--oem 3 --psm 6 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz/ ",
    "--oem 3 --psm 11 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz/ ",
    "--oem 3 --psm 4 -c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz/ ",
)


class OcrUnavailableError(RuntimeError):
    """Raised when the Tesseract binary is not installed."""


def extract_text(image: Image.Image) -> str:
    """
    OCR a sidewall photo with several preprocess variants.

    Large phone photos are downscaled first — full 5K frames produce noise.
    Candidates are ranked by tyre-size signal, not raw length.
    """
    try:
        candidates: list[str] = []
        for prepared in _preprocess_variants(image):
            for config in _TESS_CONFIGS:
                text = image_to_string(prepared, lang="eng", config=config)
                if text and text.strip():
                    candidates.append(text.strip())
    except TesseractNotFoundError as exc:
        raise OcrUnavailableError(
            "Tesseract is not installed. Install with: brew install tesseract"
        ) from exc

    if not candidates:
        return ""

    scored = sorted(candidates, key=_candidate_score, reverse=True)
    best = scored[0]
    # If nothing looks like a size code, still return best effort (for debug UI)
    return best


def _candidate_score(text: str) -> tuple[int, int, int]:
    upper = text.upper()
    size_hits = len(_SIZE_HINT.findall(upper))
    has_r = 1 if re.search(r"\d{2}\s*R\s*\d{2}", upper) else 0
    has_brand = 1 if any(
        b in upper
        for b in (
            "GOODYEAR",
            "MICHELIN",
            "CONTINENTAL",
            "PIRELLI",
            "BRIDGESTONE",
            "NEXEN",
            "HANKOOK",
        )
    ) else 0
    has_dot = 1 if "DOT" in upper else 0
    # Penalize huge garbage blobs
    length_penalty = 0 if len(text) < 800 else -len(text) // 500
    return (size_hits, has_r + has_brand + has_dot, length_penalty)


def _preprocess_variants(image: Image.Image) -> list[Image.Image]:
    gray = _fit(image.convert("L"), max_side=1800)
    contrast = ImageOps.autocontrast(gray)
    sharp = ImageEnhance.Sharpness(contrast).enhance(2.0)
    strong = ImageEnhance.Contrast(sharp).enhance(2.4)
    inverted = ImageOps.invert(strong)
    # Two thresholds for raised lettering at different brightnesses
    thr_a = strong.point(lambda p: 255 if p > 100 else 0)
    thr_b = strong.point(lambda p: 255 if p > 140 else 0)
    return [strong, inverted, thr_a, thr_b, contrast]


def _fit(gray: Image.Image, max_side: int) -> Image.Image:
    width, height = gray.size
    longest = max(width, height)
    if longest == max_side:
        return gray
    scale = max_side / longest
    return gray.resize(
        (max(1, int(width * scale)), max(1, int(height * scale))),
        Image.Resampling.LANCZOS,
    )
