from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile

from app.modules.tyres.adapters.sqlite_tyre_repository import SqliteTyreRepository
from app.modules.tyres.adapters.vision_factory import resolve_vision_provider
from app.modules.tyres.api.dto import (
    AnalyzeResponse,
    TyreRecordResponse,
    tyre_to_analyze_response,
    tyre_to_record_response,
)
from app.modules.tyres.application.analyze_tyre import AnalyzeTyre
from app.modules.tyres.application.get_tyre import GetTyre
from app.modules.tyres.domain.analysis import missing_fields
from app.modules.vehicles.adapters.sqlite_vehicle_repository import SqliteVehicleRepository
from app.shared.imaging import load_image

# Always scoped to a registered vehicle (same pattern as reports).
router = APIRouter(
    prefix="/api/vehicles/{vehicle_id}/tyres",
    tags=["tyres"],
)
_tyre_repo = SqliteTyreRepository()
_vehicle_repo = SqliteVehicleRepository(tyre_repo=_tyre_repo)


def _require_vehicle(vehicle_id: str) -> None:
    if _vehicle_repo.get(vehicle_id) is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")


def _require_tyre_for_vehicle(vehicle_id: str, tyre_id: str):
    _require_vehicle(vehicle_id)
    tyre = GetTyre(_tyre_repo).execute(tyre_id)
    if tyre is None or tyre.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Tyre not found for this vehicle")
    return tyre


@router.get(
    "",
    response_model=list[TyreRecordResponse],
    summary="List tyres for a vehicle",
    description="Returns the tyre stubs/analyses linked to this vehicle.",
)
async def list_vehicle_tyres(vehicle_id: str) -> list[TyreRecordResponse]:
    _require_vehicle(vehicle_id)
    tyres = _tyre_repo.list_by_vehicle(vehicle_id)
    return [
        tyre_to_record_response(tyre, missing_fields(tyre.analysis)) for tyre in tyres
    ]


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    summary="Analyze tyre sidewall",
    description=(
        "Analyze a sidewall photo for an existing `tyreId` belonging to this vehicle "
        "(from `POST /api/vehicles` → `vehicle.tires[]`). "
        "Send the same `tyreId` again to merge more photos."
    ),
    responses={
        200: {"description": "Size fields complete."},
        202: {"description": "Partial — send another photo with the same tyreId."},
        400: {"description": "Invalid image."},
        404: {"description": "Unknown vehicle or tyreId."},
        503: {"description": "Vision backend unavailable."},
    },
)
async def analyze_tyre(
    vehicle_id: str,
    response: Response,
    file: UploadFile = File(..., description="Sidewall JPEG/PNG"),
    tyre_id: str = Form(
        ...,
        alias="tyreId",
        description="Tyre stub id from this vehicle’s `tires[].tyreId`.",
    ),
) -> AnalyzeResponse:
    _require_tyre_for_vehicle(vehicle_id, tyre_id)
    image = await load_image(file)
    try:
        vision = resolve_vision_provider()
        result = AnalyzeTyre(tyres=_tyre_repo, vision=vision).execute(
            tyre_id=tyre_id, image=image
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    if result.tyre.vehicle_id != vehicle_id:
        raise HTTPException(status_code=404, detail="Tyre not found for this vehicle")

    missing = missing_fields(result.tyre.analysis)
    response.status_code = 200 if result.complete else 202
    return tyre_to_analyze_response(result.tyre, missing)


@router.get(
    "/{tyre_id}",
    response_model=TyreRecordResponse,
    summary="Get tyre by id for a vehicle",
)
async def get_tyre(vehicle_id: str, tyre_id: str) -> TyreRecordResponse:
    tyre = _require_tyre_for_vehicle(vehicle_id, tyre_id)
    return tyre_to_record_response(tyre, missing_fields(tyre.analysis))
