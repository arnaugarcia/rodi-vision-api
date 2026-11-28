from app.modules.vehicles.adapters.plate_ocr import resolve_plate_ocr
from app.modules.vehicles.adapters.sqlite_vehicle_repository import SqliteVehicleRepository
from app.modules.vehicles.adapters.vehicle_lookup import resolve_lookup_provider

__all__ = [
    "SqliteVehicleRepository",
    "resolve_lookup_provider",
    "resolve_plate_ocr",
]
