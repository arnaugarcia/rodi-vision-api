from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import File, Form, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.modules.reports.application.process_video_report import can_generate_report
from app.modules.reports.domain.report import InspectionReport, ReportStatus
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


class VehicleReportSummaryDto(BaseModel):
    """Latest inspection-report snapshot attached to a vehicle list/get row."""

    model_config = ConfigDict(populate_by_name=True)

    report_id: str = Field(alias="reportId")
    status: str
    report_generated: bool = Field(
        alias="reportGenerated",
        description="True when the PDF pipeline finished (status=ready).",
    )
    pdf_ready: bool = Field(alias="pdfReady")
    email_sent: bool = Field(alias="emailSent")
    can_generate_report: bool = Field(alias="canGenerateReport")
    video_uploaded: bool = Field(alias="videoUploaded")
    video_url: str | None = Field(default=None, alias="videoUrl")
    kilometers: int | None = None
    findings_count: int = Field(alias="findingsCount")
    email_to: str | None = Field(default=None, alias="emailTo")
    error: str | None = None
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")


class VehicleRecordResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: str
    vehicle: VehicleDto
    created_at: str = Field(..., alias="createdAt")
    has_report: bool = Field(
        alias="hasReport",
        description="True when at least one walk-around report exists.",
    )
    report_generated: bool = Field(
        alias="reportGenerated",
        description="True when the latest report has status=ready (PDF generated).",
    )
    report_count: int = Field(alias="reportCount")
    latest_report: VehicleReportSummaryDto | None = Field(
        default=None,
        alias="latestReport",
    )


def vehicle_to_dto(vehicle: Vehicle) -> VehicleDto:
    """Map domain vehicle (+ tyre stubs) into the typed public DTO."""
    return VehicleDto.model_validate(vehicle.to_public_dict())


def report_to_vehicle_summary(
    report: InspectionReport, *, has_video_file: bool = False
) -> VehicleReportSummaryDto:
    extras = report.extras or {}
    video_uploaded = has_video_file or bool(extras.get("videoUrl") or report.video_path)
    pdf_ready = bool(report.pdf_path) and report.status == ReportStatus.READY
    return VehicleReportSummaryDto(
        reportId=report.id,
        status=report.status.value,
        reportGenerated=report.status == ReportStatus.READY,
        pdfReady=pdf_ready,
        emailSent=report.email_sent,
        canGenerateReport=can_generate_report(
            report, has_video_file=has_video_file or video_uploaded
        ),
        videoUploaded=video_uploaded,
        videoUrl=extras.get("videoUrl"),
        kilometers=report.kilometers,
        findingsCount=len(report.findings or []),
        emailTo=report.email_to,
        error=report.error,
        createdAt=report.created_at,
        updatedAt=report.updated_at,
    )


def vehicle_to_record(
    vehicle: Vehicle,
    *,
    latest_report: InspectionReport | None = None,
    report_count: int = 0,
    has_video_file: bool = False,
) -> VehicleRecordResponse:
    summary = (
        report_to_vehicle_summary(latest_report, has_video_file=has_video_file)
        if latest_report
        else None
    )
    return VehicleRecordResponse(
        id=vehicle.id,
        vehicle=vehicle_to_dto(vehicle),
        createdAt=vehicle.created_at,
        hasReport=report_count > 0 or latest_report is not None,
        reportGenerated=bool(summary and summary.report_generated),
        reportCount=report_count if report_count else (1 if latest_report else 0),
        latestReport=summary,
    )


def report_has_local_video(report: InspectionReport | None) -> bool:
    if report is None or not report.video_path:
        return False
    return Path(report.video_path).is_file()
