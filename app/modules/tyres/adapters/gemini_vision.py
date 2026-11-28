from __future__ import annotations

from PIL import Image

from app.modules.tyres.domain.analysis import DotCode, TyreAnalysis
from app.modules.tyres.ports.vision import VisionResult
from app.modules.tyres.providers.gemini_provider import GeminiVisionProvider


class GeminiVisionAdapter:
    """Driving-independent adapter wrapping the existing Gemini implementation."""

    name = "gemini"

    def __init__(self) -> None:
        self._inner = GeminiVisionProvider()

    def available(self) -> bool:
        return self._inner.available()

    def extract(self, image: Image.Image) -> VisionResult:
        legacy = self._inner.extract(image)
        tyre = legacy.tyre
        domain = TyreAnalysis(
            brand=tyre.brand,
            model=tyre.model,
            width=tyre.width,
            aspect_ratio=tyre.aspect_ratio,
            construction=tyre.construction,
            rim_diameter=tyre.rim_diameter,
            load_index=tyre.load_index,
            speed_index=tyre.speed_index,
            dot=(
                None
                if tyre.dot is None
                else DotCode(week=tyre.dot.week, year=tyre.dot.year)
            ),
        )
        return VisionResult(tyre=domain, ocr_text=legacy.ocr_text, provider=self.name)
