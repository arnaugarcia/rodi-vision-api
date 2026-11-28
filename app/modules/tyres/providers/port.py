from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from app.modules.tyres.models import TyreAnalysis


@dataclass(frozen=True)
class VisionResult:
    tyre: TyreAnalysis
    ocr_text: str
    provider: str


class TyreVisionPort(Protocol):
    """Hexagonal port: extract structured tyre data from a sidewall image."""

    name: str

    def available(self) -> bool:
        """True when this adapter can run (deps/keys present)."""

    def extract(self, image: Image.Image) -> VisionResult:
        """Extract tyre fields. Raises RuntimeError-like on hard failure."""
