from app.modules.vehicles.domain.plate import normalize_plate, extract_plate_from_text
from app.modules.vehicles.domain.vehicle import Vehicle, VehicleTireSlot

__all__ = [
    "Vehicle",
    "VehicleTireSlot",
    "normalize_plate",
    "extract_plate_from_text",
]
