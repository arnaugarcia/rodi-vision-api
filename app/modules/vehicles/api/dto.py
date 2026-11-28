from __future__ import annotations

from typing import Annotated, Any

from fastapi import File, Form, UploadFile
from pydantic import BaseModel, ConfigDict, Field


class RegisterVehicleRequest(BaseModel):
    """Multipart body for vehicle registration from a plate photo."""

    model_config = ConfigDict(populate_by_name=True)

    file: Annotated[
        UploadFile,
        File(description="Plate / vehicle JPEG or PNG"),
    ]
    plate: Annotated[
        str | None,
        Form(
            description="Optional plate (e.g. 1234ABC). OCR used when omitted.",
            examples=["1234ABC"],
        ),
    ] = None


class RegisterVehicleResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    vehicle: dict[str, Any]


class VehicleRecordResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    vehicle: dict[str, Any]
    created_at: str = Field(..., alias="createdAt")
