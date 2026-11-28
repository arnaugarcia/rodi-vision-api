from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from app.modules.tyres.domain.tyre import DEFAULT_POSITIONS
from app.modules.tyres.ports.repositories import TyreRepository
from app.modules.vehicles.domain.plate import normalize_plate
from app.modules.vehicles.domain.vehicle import Vehicle, VehicleTireSlot
from app.modules.vehicles.ports.lookup import VehicleLookupPort
from app.modules.vehicles.ports.ocr import PlateOcrPort
from app.modules.vehicles.ports.repositories import VehicleRepository


@dataclass(frozen=True)
class RegisterVehicleResult:
    vehicle: Vehicle


class RegisterVehicle:
    def __init__(
        self,
        *,
        vehicles: VehicleRepository,
        tyres: TyreRepository,
        lookup: VehicleLookupPort,
        ocr: PlateOcrPort,
    ) -> None:
        self._vehicles = vehicles
        self._tyres = tyres
        self._lookup = lookup
        self._ocr = ocr

    def execute(
        self,
        *,
        image: Image.Image,
        image_bytes: bytes,
        filename: str | None,
        plate: str | None,
    ) -> RegisterVehicleResult:
        form_plate = normalize_plate(plate) if plate and plate.strip() else None
        if form_plate:
            resolved = form_plate
        else:
            ocr_result = self._ocr.extract(image)
            if not ocr_result.plate:
                raise ValueError(
                    "Could not read a plate from the image. "
                    "Provide form field `plate` or upload a clearer photo."
                )
            resolved = ocr_result.plate

        attrs = self._lookup.lookup(resolved)
        suffix = _image_suffix(filename)
        # Temporary id path — create vehicle then rewrite image with real id.
        vehicle = Vehicle.create(plate=resolved, attrs=attrs, image_path="")
        relative = self._vehicles.store_image(vehicle.id, image_bytes, suffix)
        vehicle.image_path = relative
        self._vehicles.save(vehicle)

        stubs = self._tyres.create_stubs(vehicle.id, list(DEFAULT_POSITIONS))
        vehicle.tires = [VehicleTireSlot.from_tyre(t) for t in stubs]
        return RegisterVehicleResult(vehicle=vehicle)


def _image_suffix(filename: str | None) -> str:
    if not filename:
        return ".jpg"
    suffix = Path(filename).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".bmp"}:
        return ".jpg" if suffix == ".jpeg" else suffix
    return ".jpg"
