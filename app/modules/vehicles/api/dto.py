from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class RegisterVehicleResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    vehicle: dict[str, Any]


class VehicleRecordResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    vehicle: dict[str, Any]
    created_at: str = Field(..., alias="createdAt")
