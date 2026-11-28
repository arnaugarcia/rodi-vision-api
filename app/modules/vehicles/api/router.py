from __future__ import annotations

from io import BytesIO

from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError

from app.modules.tyres.adapters.sqlite_tyre_repository import SqliteTyreRepository
from app.modules.tyres.api.dto import TyreRecordResponse, tyre_to_record_response
from app.modules.tyres.domain.analysis import missing_fields
from app.modules.vehicles.adapters.plate_ocr import resolve_plate_ocr
from app.modules.vehicles.adapters.sqlite_vehicle_repository import SqliteVehicleRepository
from app.modules.vehicles.adapters.vehicle_lookup import resolve_lookup_provider
from app.modules.vehicles.api.dto import RegisterVehicleResponse, VehicleRecordResponse
from app.modules.vehicles.application.get_vehicle import GetVehicle
from app.modules.vehicles.application.register_vehicle import RegisterVehicle
from app.shared.imaging import normalize_image

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])

_tyre_repo = SqliteTyreRepository()
_vehicle_repo = SqliteVehicleRepository(tyre_repo=_tyre_repo)


def _register_uc() -> RegisterVehicle:
    return RegisterVehicle(
        vehicles=_vehicle_repo,
        tyres=_tyre_repo,
        lookup=resolve_lookup_provider(),
        ocr=resolve_plate_ocr(),
    )


@router.post(
    "",
    response_model=RegisterVehicleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register vehicle",
    description=(
        "Upload a plate photo (+ optional `plate`), look up tech data, "
        "persist the vehicle, and **always create four tyre stubs** "
        "(`FRONT_LEFT`…`REAR_RIGHT`) with real `tyreId`s in `vehicle.tires[]`."
    ),
)
async def register_vehicle(
    file: UploadFile = File(..., description="Plate / vehicle JPEG or PNG"),
    plate: str | None = Form(
        default=None,
        description="Optional plate (e.g. 1234ABC). OCR used when omitted.",
        examples=["1234ABC"],
    ),
) -> RegisterVehicleResponse:
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Empty file upload")
    try:
        image = Image.open(BytesIO(raw))
        image.load()
    except UnidentifiedImageError as exc:
        raise HTTPException(status_code=400, detail="File is not a valid image") from exc
    image = normalize_image(image)

    try:
        result = _register_uc().execute(
            image=image,
            image_bytes=raw,
            filename=file.filename,
            plate=plate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    vehicle = result.vehicle
    return RegisterVehicleResponse(id=vehicle.id, vehicle=vehicle.to_public_dict())


@router.get(
    "/{vehicle_id}",
    response_model=VehicleRecordResponse,
    summary="Get registered vehicle",
)
async def get_vehicle(vehicle_id: str) -> VehicleRecordResponse:
    vehicle = GetVehicle(_vehicle_repo).execute(vehicle_id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    return VehicleRecordResponse(
        id=vehicle.id,
        vehicle=vehicle.to_public_dict(),
        createdAt=vehicle.created_at,
    )


@router.get(
    "/{vehicle_id}/tyres",
    response_model=list[TyreRecordResponse],
    summary="List tyres for a vehicle",
    description="Returns the four (or more) tyre stubs/analyses linked to this vehicle.",
    tags=["tyres"],
)
async def list_vehicle_tyres(vehicle_id: str) -> list[TyreRecordResponse]:
    vehicle = GetVehicle(_vehicle_repo).execute(vehicle_id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    tyres = _tyre_repo.list_by_vehicle(vehicle_id)
    return [
        tyre_to_record_response(tyre, missing_fields(tyre.analysis)) for tyre in tyres
    ]
