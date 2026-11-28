from __future__ import annotations

from app.modules.tyres.domain.tyre import Tyre
from app.modules.tyres.ports.repositories import TyreRepository


class GetTyre:
    def __init__(self, tyres: TyreRepository) -> None:
        self._tyres = tyres

    def execute(self, tyre_id: str) -> Tyre | None:
        return self._tyres.get(tyre_id)
