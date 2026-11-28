from __future__ import annotations

from dataclasses import dataclass

from PIL import Image

from app.modules.tyres.domain.analysis import is_complete
from app.modules.tyres.domain.tyre import Tyre
from app.modules.tyres.ports.repositories import TyreRepository
from app.modules.tyres.ports.vision import TyreVisionPort


@dataclass(frozen=True)
class AnalyzeTyreResult:
    tyre: Tyre
    complete: bool


class AnalyzeTyre:
    def __init__(self, *, tyres: TyreRepository, vision: TyreVisionPort) -> None:
        self._tyres = tyres
        self._vision = vision

    def execute(self, *, tyre_id: str, image: Image.Image) -> AnalyzeTyreResult:
        tyre = self._tyres.get(tyre_id)
        if tyre is None:
            raise LookupError(f"Unknown tyreId '{tyre_id}'")

        result = self._vision.extract(image)
        tyre.merge_analysis(result.tyre)
        self._tyres.save(tyre)
        return AnalyzeTyreResult(tyre=tyre, complete=is_complete(tyre.analysis))

