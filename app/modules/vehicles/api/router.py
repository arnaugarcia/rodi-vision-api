from __future__ import annotations

from io import BytesIO
from typing import Annotated, Literal

from fastapi import APIRouter, Form, HTTPException, Query, status
from PIL import Image, UnidentifiedImageError

from app.modules.reports.adapters.sqlite_report_repository import SqliteReportRepository
from app.modules.tyres.adapters.sqlite_tyre_repository import SqliteTyreRepository
from app.modules.vehicles.adapters.plate_ocr import resolve_plate_ocr
from app.modules.vehicles.adapters.sqlite_vehicle_repository import SqliteVehicleRepository
from app.modules.vehicles.adapters.vehicle_lookup import resolve_lookup_provider
from app.modules.vehicles.api.dto import (
    RegisterVehicleRequest,
    RegisterVehicleResponse,
    VehicleRecordResponse,
    report_has_local_video,
    vehicle_to_dto,
    vehicle_to_record,
)
from app.modules.vehicles.application.delete_vehicle import DeleteVehicle
from app.modules.vehicles.application.get_vehicle import GetVehicle
from app.modules.vehicles.application.list_vehicles import ListVehicles
from app.modules.vehicles.application.register_vehicle import RegisterVehicle
from app.shared.imaging import normalize_image

router = APIRouter(prefix="/api/vehicles", tags=["vehicles"])

_tyre_repo = SqliteTyreRepository()
_vehicle_repo = SqliteVehicleRepository(tyre_repo=_tyre_repo)
_report_repo = SqliteReportRepository()
_MultipartForm = Form(media_type="multipart/form-data")

ReportStatusFilter = Literal[
    "none",
    "pending",
    "processing",
    "analyzed",
    "ready",
    "failed",
]


def _register_uc() -> RegisterVehicle:
    return RegisterVehicle(
        vehicles=_vehicle_repo,
        tyres=_tyre_repo,
        lookup=resolve_lookup_provider(),
        ocr=resolve_plate_ocr(),
    )


def _records_for_vehicles(vehicles) -> list[VehicleRecordResponse]:
    ids = [v.id for v in vehicles]
    latest_map = _report_repo.latest_by_vehicles(ids)
    counts = _report_repo.count_by_vehicles(ids)
    out: list[VehicleRecordResponse] = []
    for vehicle in vehicles:
        latest = latest_map.get(vehicle.id)
        out.append(
            vehicle_to_record(
                vehicle,
                latest_report=latest,
                report_count=counts.get(vehicle.id, 0),
                has_video_file=report_has_local_video(latest),
            )
        )
    return out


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
    body: Annotated[RegisterVehicleRequest, _MultipartForm],
) -> RegisterVehicleResponse:
    raw = await body.file.read()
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
            filename=body.file.filename,
            plate=body.plate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    vehicle = result.vehicle
    return RegisterVehicleResponse(id=vehicle.id, vehicle=vehicle_to_dto(vehicle))


@router.get(
    "",
    response_model=list[VehicleRecordResponse],
    summary="List registered vehicles",
    description=(
        "Returns vehicles stored in SQLite, newest first, with tyre stubs and "
        "latest inspection-report summary. Filter with query params:\n\n"
        "- `hasReport` — only vehicles with / without any report\n"
        "- `reportGenerated` — latest report ready (PDF) or not\n"
        "- `reportStatus` — latest status, or `none` for vehicles with no report"
    ),
)
async def list_vehicles(
    has_report: bool | None = Query(
        default=None,
        alias="hasReport",
        description="If set, keep only vehicles that have (true) or lack (false) reports.",
    ),
    report_generated: bool | None = Query(
        default=None,
        alias="reportGenerated",
        description="If set, filter by whether the latest report is ready (PDF generated).",
    ),
    report_status: ReportStatusFilter | None = Query(
        default=None,
        alias="reportStatus",
        description=(
            "Filter by latest report status "
            "(pending|processing|analyzed|ready|failed), or `none` for no report."
        ),
    ),
) -> list[VehicleRecordResponse]:
    records = _records_for_vehicles(ListVehicles(_vehicle_repo).execute())

    if has_report is not None:
        records = [r for r in records if r.has_report is has_report]
    if report_generated is not None:
        records = [r for r in records if r.report_generated is report_generated]
    if report_status is not None:
        if report_status == "none":
            records = [r for r in records if not r.has_report]
        else:
            records = [
                r
                for r in records
                if r.latest_report is not None
                and r.latest_report.status == report_status
            ]
    return records


@router.get(
    "/{vehicle_id}",
    response_model=VehicleRecordResponse,
    summary="Get registered vehicle",
    description="Includes latest report summary (`hasReport`, `reportGenerated`, `latestReport`).",
)
async def get_vehicle(vehicle_id: str) -> VehicleRecordResponse:
    vehicle = GetVehicle(_vehicle_repo).execute(vehicle_id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    latest = _report_repo.latest_by_vehicle(vehicle_id)
    counts = _report_repo.count_by_vehicles([vehicle_id])
    return vehicle_to_record(
        vehicle,
        latest_report=latest,
        report_count=counts.get(vehicle_id, 0),
        has_video_file=report_has_local_video(latest),
    )


@router.delete(
    "/{vehicle_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete registered vehicle",
    description=(
        "Removes the vehicle from SQLite together with its tyre stubs and reports. "
        "Also deletes local plate image / report media when present. "
        "Cloud R2 objects are left in place."
    ),
    responses={404: {"description": "Vehicle not found"}},
)
async def delete_vehicle(vehicle_id: str) -> None:
    deleted = DeleteVehicle(_vehicle_repo).execute(vehicle_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Vehicle not found")
