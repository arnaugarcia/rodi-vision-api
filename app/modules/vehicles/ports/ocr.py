from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from PIL import Image


@dataclass(frozen=True)
class PlateOcrResult:
    plate: str | None
    ocr_text: str
    provider: str


class PlateOcrPort(Protocol):
    name: str

    def available(self) -> bool: ...

    def extract(self, image: Image.Image) -> PlateOcrResult: ...
