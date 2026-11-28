from __future__ import annotations

from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile, status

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
from app.shared.imaging import load_image

router = APIRouter(prefix="/api/tyres", tags=["tyres"])
_tyre_repo = SqliteTyreRepository()


@router.post(
    "/analyze",
    response_model=AnalyzeResponse,
    summary="Analyze tyre sidewall",
    description=(
        "Analyze a sidewall photo for an existing `tyreId` "
        "(from `POST /api/vehicles` → `vehicle.tires[]`). "
        "Send the same `tyreId` again to merge more photos."
    ),
    responses={
        200: {"description": "Size fields complete."},
        202: {"description": "Partial — send another photo with the same tyreId."},
        400: {"description": "Invalid image."},
        404: {"description": "Unknown tyreId."},
        503: {"description": "Vision backend unavailable."},
    },
)
async def analyze_tyre(
    response: Response,
    file: UploadFile = File(..., description="Sidewall JPEG/PNG"),
    tyre_id: str = Form(
        ...,
        alias="tyreId",
        description="Tyre stub id from vehicle registration `tires[].tyreId`.",
    ),
) -> AnalyzeResponse:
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

    missing = missing_fields(result.tyre.analysis)
    response.status_code = 200 if result.complete else 202
    return tyre_to_analyze_response(result.tyre, missing)


@router.get(
    "/{tyre_id}",
    response_model=TyreRecordResponse,
    summary="Get tyre by id",
)
async def get_tyre(tyre_id: str) -> TyreRecordResponse:
    tyre = GetTyre(_tyre_repo).execute(tyre_id)
    if tyre is None:
        raise HTTPException(status_code=404, detail="Tyre not found")
    return tyre_to_record_response(tyre, missing_fields(tyre.analysis))
