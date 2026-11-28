from __future__ import annotations

from typing import Protocol

from app.modules.vehicles.domain.vehicle import Vehicle


class VehicleRepository(Protocol):
    def save(self, vehicle: Vehicle) -> None: ...

    def get(self, vehicle_id: str) -> Vehicle | None: ...

    def list_all(self) -> list[Vehicle]: ...

    def delete(self, vehicle_id: str) -> bool:
        """Remove vehicle and related rows. Returns False if not found."""

    def store_image(self, vehicle_id: str, image_bytes: bytes, suffix: str) -> str:
        """Persist image bytes; return relative path."""
