from __future__ import annotations

from PIL import Image, ImageEnhance, ImageOps
from pytesseract import TesseractNotFoundError, image_to_string

from app.modules.vehicles._plate import extract_plate_from_text
from app.modules.vehicles.providers.port import PlateOcrResult

_TESS_CONFIG = (
    "--oem 3 --psm 7 "
    "-c tessedit_char_whitelist=0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-"
)


class TesseractPlateProvider:
    name = "tesseract"

    def available(self) -> bool:
        try:
            from pytesseract import get_tesseract_version

            get_tesseract_version()
            return True
        except Exception:
            return False

    def extract(self, image: Image.Image) -> PlateOcrResult:
        try:
            candidates: list[str] = []
            for prepared in _preprocess_variants(image):
                text = image_to_string(prepared, lang="eng", config=_TESS_CONFIG)
                if text and text.strip():
                    candidates.append(text.strip())
        except TesseractNotFoundError as exc:
            raise RuntimeError(
                "Tesseract is not installed. Install with: brew install tesseract"
            ) from exc

        ocr_text = "\n".join(candidates)
        plate = extract_plate_from_text(ocr_text)
        if plate is None:
            # Try each candidate alone in case joining confuses the regex.
            for chunk in candidates:
                plate = extract_plate_from_text(chunk)
                if plate:
                    break
        return PlateOcrResult(plate=plate, ocr_text=ocr_text, provider=self.name)


def _preprocess_variants(image: Image.Image) -> list[Image.Image]:
    gray = _fit(image.convert("L"), max_side=1600)
    contrast = ImageOps.autocontrast(gray)
    sharp = ImageEnhance.Sharpness(contrast).enhance(2.0)
    strong = ImageEnhance.Contrast(sharp).enhance(2.2)
    inverted = ImageOps.invert(strong)
    thr = strong.point(lambda p: 255 if p > 120 else 0)
    return [strong, inverted, thr, contrast]


def _fit(gray: Image.Image, max_side: int) -> Image.Image:
    width, height = gray.size
    longest = max(width, height)
    if longest <= max_side:
        return gray
    scale = max_side / longest
    return gray.resize(
        (max(1, int(width * scale)), max(1, int(height * scale))),
        Image.Resampling.LANCZOS,
    )
