from __future__ import annotations

from typing import Annotated

from fastapi import File, Form, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.modules.vehicles.domain.vehicle import Vehicle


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


class VehicleTireSlotDto(BaseModel):
    """Recognition stub / fitted size for one wheel position."""

    model_config = ConfigDict(populate_by_name=True)

    tyre_id: str = Field(alias="tyreId")
    position: str = Field(
        description="FRONT_LEFT | FRONT_RIGHT | REAR_LEFT | REAR_RIGHT | SPARE"
    )
    name: str | None = Field(
        default=None, description="Size string when known, e.g. 225/45R17"
    )
    width: int | None = None
    height: int | None = Field(
        default=None, description="Aspect ratio (e.g. 45 in 225/45R17)"
    )
    diameter: int | None = Field(default=None, description="Rim diameter in inches")
    load_index: int | None = Field(default=None, alias="loadIndex")
    speed_index: str | None = Field(default=None, alias="speedIndex")


class VehicleDto(BaseModel):
    """
    Public vehicle payload (APIVehiculo-shaped tech data + recognition tyre stubs).

    Homologated plate-API tire catalogs are never included; `tires` are our stubs.
    """

    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    plate: str
    country: str | None = None
    brand: str | None = None
    model: str | None = None
    model_en: str | None = Field(default=None, alias="modelEn")
    version: str | None = None
    model_start_date: str | None = Field(default=None, alias="modelStartDate")
    model_end_date: str | None = Field(default=None, alias="modelEndDate")
    first_registration_date: str | None = Field(
        default=None, alias="firstRegistrationDate"
    )
    first_registration_date_es: str | None = Field(
        default=None, alias="firstRegistrationDateEs"
    )
    co2: str | None = None
    fuel_code: int | None = Field(default=None, alias="fuelCode")
    fuel_type: str | None = Field(default=None, alias="fuelType")
    vehicle_type_code: int | None = Field(default=None, alias="vehicleTypeCode")
    vehicle_type: str | None = Field(default=None, alias="vehicleType")
    fiscal_power: str | None = Field(default=None, alias="fiscalPower")
    body_type_code: int | None = Field(default=None, alias="bodyTypeCode")
    body_type: str | None = Field(default=None, alias="bodyType")
    transmission_type_code: str | None = Field(
        default=None, alias="transmissionTypeCode"
    )
    transmission_type: str | None = Field(default=None, alias="transmissionType")
    engine_capacity_liters: str | None = Field(
        default=None, alias="engineCapacityLiters"
    )
    fuel_system_code: str | None = Field(default=None, alias="fuelSystemCode")
    fuel_system: str | None = Field(default=None, alias="fuelSystem")
    valves: str | None = None
    power_kw: str | None = Field(default=None, alias="powerKW")
    power_hp: str | None = Field(default=None, alias="powerHP")
    vin: str | None = None
    gearbox_type: str | None = Field(default=None, alias="gearboxType")
    passenger_count: str | None = Field(default=None, alias="passengerCount")
    door_count: str | None = Field(default=None, alias="doorCount")
    weight: str | None = None
    gross_vehicle_weight: str | None = Field(default=None, alias="grossVehicleWeight")
    displacement_ccm: str | None = Field(default=None, alias="displacementCcm")
    cylinders: str | None = None
    engine_code: str | None = Field(default=None, alias="engineCode")
    platform_codes: str | None = Field(default=None, alias="platformCodes")
    environment_label: str | None = Field(default=None, alias="environmentLabel")
    brand_logo: str | None = Field(default=None, alias="brandLogo")
    tires: list[VehicleTireSlotDto] = Field(default_factory=list)


class RegisterVehicleResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    vehicle: VehicleDto


class VehicleRecordResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    vehicle: VehicleDto
    created_at: str = Field(..., alias="createdAt")


def vehicle_to_dto(vehicle: Vehicle) -> VehicleDto:
    """Map domain vehicle (+ tyre stubs) into the typed public DTO."""
    return VehicleDto.model_validate(vehicle.to_public_dict())


def vehicle_to_record(vehicle: Vehicle) -> VehicleRecordResponse:
    return VehicleRecordResponse(
        id=vehicle.id,
        vehicle=vehicle_to_dto(vehicle),
        createdAt=vehicle.created_at,
    )
