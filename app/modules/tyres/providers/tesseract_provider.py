from __future__ import annotations

from PIL import Image

from app.modules.tyres._ocr import OcrUnavailableError, extract_text
from app.modules.tyres._parser import parse_tyre_text
from app.modules.tyres.providers.port import VisionResult


class TesseractVisionProvider:
    name = "tesseract"

    def available(self) -> bool:
        try:
            import pytesseract
            from pytesseract import get_tesseract_version

            get_tesseract_version()
            return True
        except Exception:
            return False

    def extract(self, image: Image.Image) -> VisionResult:
        try:
            ocr_text = extract_text(image)
        except OcrUnavailableError as exc:
            raise RuntimeError(str(exc)) from exc
        return VisionResult(
            tyre=parse_tyre_text(ocr_text),
            ocr_text=ocr_text,
            provider=self.name,
        )
