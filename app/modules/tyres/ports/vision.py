from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from app.modules.tyres.domain.analysis import TyreAnalysis


@dataclass(frozen=True)
class VisionResult:
    tyre: TyreAnalysis
    ocr_text: str
    provider: str


class TyreVisionPort(Protocol):
    name: str

    def available(self) -> bool: ...

    def extract(self, image: Image.Image) -> VisionResult: ...
