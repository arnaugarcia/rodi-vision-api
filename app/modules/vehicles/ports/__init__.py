from app.modules.vehicles.ports.lookup import VehicleLookupPort
from app.modules.vehicles.ports.ocr import PlateOcrPort, PlateOcrResult
from app.modules.vehicles.ports.repositories import VehicleRepository

__all__ = [
    "VehicleLookupPort",
    "PlateOcrPort",
    "PlateOcrResult",
    "VehicleRepository",
]
