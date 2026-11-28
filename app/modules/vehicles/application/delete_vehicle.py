from __future__ import annotations

from app.modules.vehicles.ports.repositories import VehicleRepository


class DeleteVehicle:
    def __init__(self, vehicles: VehicleRepository) -> None:
        self._vehicles = vehicles

    def execute(self, vehicle_id: str) -> bool:
        """Delete vehicle and related rows. Returns False if the vehicle was missing."""
        return self._vehicles.delete(vehicle_id)
