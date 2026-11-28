from __future__ import annotations

from app.modules.vehicles.domain.vehicle import Vehicle
from app.modules.vehicles.ports.repositories import VehicleRepository


class ListVehicles:
    def __init__(self, vehicles: VehicleRepository) -> None:
        self._vehicles = vehicles

    def execute(self) -> list[Vehicle]:
        return self._vehicles.list_all()
