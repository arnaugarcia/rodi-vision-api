from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from app.modules.vehicles.models import VehicleInfo


@dataclass(frozen=True)
class PlateOcrResult:
    plate: str | None
    ocr_text: str
    provider: str


class PlateOcrPort(Protocol):
    """Hexagonal port: read a licence plate from a photo."""

    name: str

    def available(self) -> bool:
        """True when this adapter can run (deps/keys present)."""

    def extract(self, image: Image.Image) -> PlateOcrResult:
        """Extract a plate. Raises RuntimeError-like on hard failure."""


class VehicleLookupPort(Protocol):
    """Hexagonal port: resolve vehicle technical data from a plate."""

    name: str

    def available(self) -> bool:
        """True when this adapter can run (deps/keys present)."""

    def lookup(self, plate: str) -> VehicleInfo:
        """Fetch vehicle info. Raises RuntimeError / LookupError on failure."""
