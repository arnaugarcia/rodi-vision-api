from __future__ import annotations

from app.modules.vehicles.domain.vehicle import Vehicle
from app.modules.vehicles.ports.repositories import VehicleRepository


class GetVehicle:
    def __init__(self, vehicles: VehicleRepository) -> None:
        self._vehicles = vehicles

    def execute(self, vehicle_id: str) -> Vehicle | None:
        return self._vehicles.get(vehicle_id)
