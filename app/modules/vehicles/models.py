from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

_VEHICLE_EXAMPLE = {
    "plate": "1234ABC",
    "make": "SEAT",
    "model": "Leon",
    "version": "1.5 TSI FR",
    "year": 2019,
    "fuel": "Petrol",
    "powerCv": 150,
    "vin": "VSSZZZ5FZKR123456",
    "tyreSize": "225/45R17",
}

_REGISTER_EXAMPLE = {
    "id": "7dd0f7b2-2b81-4865-a754-e7be8863e405",
    "vehicle": _VEHICLE_EXAMPLE,
}


class VehicleInfo(BaseModel):
    """Technical vehicle data resolved from a plate lookup."""

    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={"examples": [_VEHICLE_EXAMPLE]},
    )

    plate: str = Field(..., description="Normalized Spanish plate.", examples=["1234ABC"])
    make: str | None = Field(default=None, description="Manufacturer.", examples=["SEAT"])
    model: str | None = Field(default=None, description="Commercial model.", examples=["Leon"])
    version: str | None = Field(
        default=None, description="Trim / version if available.", examples=["1.5 TSI FR"]
    )
    year: int | None = Field(
        default=None, description="First-registration year when known.", examples=[2019]
    )
    fuel: str | None = Field(
        default=None, description="Fuel type.", examples=["Petrol"]
    )
    power_cv: int | None = Field(
        default=None,
        alias="powerCv",
        description="Power in CV when available.",
        examples=[150],
    )
    vin: str | None = Field(
        default=None, description="VIN / chassis number when available."
    )
    tyre_size: str | None = Field(
        default=None,
        alias="tyreSize",
        description="Homologated tyre size if returned by the lookup API.",
        examples=["225/45R17"],
    )


class RegisterVehicleResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={"examples": [_REGISTER_EXAMPLE]},
    )

    id: str = Field(
        ...,
        description="Local DB id of the registered vehicle.",
        examples=["7dd0f7b2-2b81-4865-a754-e7be8863e405"],
    )
    vehicle: VehicleInfo


class VehicleRecordResponse(BaseModel):
    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "7dd0f7b2-2b81-4865-a754-e7be8863e405",
                    "vehicle": _VEHICLE_EXAMPLE,
                    "createdAt": "2026-11-28T16:22:45.541760+00:00",
                }
            ]
        },
    )

    id: str
    vehicle: VehicleInfo
    created_at: str = Field(..., alias="createdAt")
