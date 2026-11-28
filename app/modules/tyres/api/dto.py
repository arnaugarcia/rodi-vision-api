from __future__ import annotations

from typing import Annotated

from fastapi import File, Form, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.modules.tyres.domain.analysis import MissingField
from app.modules.tyres.domain.tyre import Tyre, TyrePosition


class AnalyzeTyreRequest(BaseModel):
    """Multipart body for sidewall analysis."""

    model_config = ConfigDict(populate_by_name=True)

    file: Annotated[
        UploadFile,
        File(description="Sidewall JPEG/PNG"),
    ]
    tyre_id: Annotated[
        str,
        Form(
            alias="tyreId",
            description="Tyre stub id from this vehicle’s `tires[].tyreId`.",
        ),
    ]


class DotCodeDto(BaseModel):
    week: int | None = None
    year: int | None = None


class TreadDepthDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    inner: float | None = None
    center: float | None = None
    outer: float | None = None


class TyreAnalysisDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    brand: str | None = None
    model: str | None = None
    width: int | None = None
    aspect_ratio: int | None = Field(default=None, alias="aspectRatio")
    construction: str | None = None
    rim_diameter: int | None = Field(default=None, alias="rimDiameter")
    load_index: int | None = Field(default=None, alias="loadIndex")
    speed_index: str | None = Field(default=None, alias="speedIndex")
    dot: DotCodeDto | None = None
    tread_depth: TreadDepthDto = Field(default_factory=TreadDepthDto, alias="treadDepth")
    recommendations: list[str] = Field(default_factory=list)


class AnalyzeResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    tyre_id: str = Field(..., alias="tyreId")
    position: TyrePosition
    vehicle_id: str = Field(..., alias="vehicleId")
    data: TyreAnalysisDto
    missing: list[MissingField]


class TyreRecordResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    tyre_id: str = Field(..., alias="tyreId")
    position: TyrePosition
    vehicle_id: str = Field(..., alias="vehicleId")
    data: TyreAnalysisDto
    missing: list[MissingField]
    created_at: str = Field(..., alias="createdAt")
    updated_at: str = Field(..., alias="updatedAt")


def analysis_to_dto(tyre: Tyre) -> TyreAnalysisDto:
    raw = tyre.analysis.to_dict()
    return TyreAnalysisDto.model_validate(raw)


def tyre_to_analyze_response(tyre: Tyre, missing: list[MissingField]) -> AnalyzeResponse:
    return AnalyzeResponse(
        tyreId=tyre.id,
        position=tyre.position,
        vehicleId=tyre.vehicle_id,
        data=analysis_to_dto(tyre),
        missing=missing,
    )


def tyre_to_record_response(tyre: Tyre, missing: list[MissingField]) -> TyreRecordResponse:
    return TyreRecordResponse(
        tyreId=tyre.id,
        position=tyre.position,
        vehicleId=tyre.vehicle_id,
        data=analysis_to_dto(tyre),
        missing=missing,
        createdAt=tyre.created_at,
        updatedAt=tyre.updated_at,
    )
