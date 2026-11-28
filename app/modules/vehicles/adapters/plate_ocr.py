from __future__ import annotations

import os

from PIL import Image

from app.modules.vehicles.ports.ocr import PlateOcrPort, PlateOcrResult
from app.modules.vehicles.providers.gemini_plate import GeminiPlateProvider
from app.modules.vehicles.providers.tesseract_plate import TesseractPlateProvider


class GeminiPlateOcrAdapter:
    name = "gemini"

    def __init__(self) -> None:
        self._inner = GeminiPlateProvider()

    def available(self) -> bool:
        return self._inner.available()

    def extract(self, image: Image.Image) -> PlateOcrResult:
        result = self._inner.extract(image)
        return PlateOcrResult(
            plate=result.plate, ocr_text=result.ocr_text, provider=self.name
        )


class TesseractPlateOcrAdapter:
    name = "tesseract"

    def __init__(self) -> None:
        self._inner = TesseractPlateProvider()

    def available(self) -> bool:
        return self._inner.available()

    def extract(self, image: Image.Image) -> PlateOcrResult:
        result = self._inner.extract(image)
        return PlateOcrResult(
            plate=result.plate, ocr_text=result.ocr_text, provider=self.name
        )


_OCR: dict[str, PlateOcrPort] = {
    "gemini": GeminiPlateOcrAdapter(),
    "tesseract": TesseractPlateOcrAdapter(),
}


def resolve_plate_ocr(name: str | None = None) -> PlateOcrPort:
    configured = (
        name
        or os.getenv("VEHICLE_OCR_PROVIDER")
        or os.getenv("TYRE_VISION_PROVIDER")
        or "gemini"
    ).strip().lower() or "gemini"
    if configured in _OCR and _OCR[configured].available():
        return _OCR[configured]
    for provider in _OCR.values():
        if provider.available():
            return provider
    if configured not in _OCR:
        raise ValueError(f"Unknown plate OCR provider '{configured}'")
    raise RuntimeError(f"Plate OCR provider '{configured}' is not available")
