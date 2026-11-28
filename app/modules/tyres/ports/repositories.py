from __future__ import annotations

from typing import Protocol

from app.modules.tyres.domain.tyre import Tyre, TyrePosition


class TyreRepository(Protocol):
    def get(self, tyre_id: str) -> Tyre | None: ...

    def save(self, tyre: Tyre) -> None: ...

    def list_by_vehicle(self, vehicle_id: str) -> list[Tyre]: ...

    def create_stubs(self, vehicle_id: str, positions: list[TyrePosition]) -> list[Tyre]: ...
