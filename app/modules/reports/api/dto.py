from __future__ import annotations

from datetime import datetime
from typing import Annotated

from fastapi import File, Form, UploadFile
from pydantic import BaseModel, ConfigDict, Field

from app.modules.reports.application.process_video_report import can_generate_report
from app.modules.reports.domain.report import InspectionReport, ReportStatus


class FindingDto(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    kind: str
    text: str
    timestamp_sec: float = Field(alias="timestampSec")
    severity: str | None = None
    frame_path: str | None = Field(default=None, alias="framePath")


class CreateVideoReportRequest(BaseModel):
    """Multipart body for uploading an inspection / 360 video."""

    model_config = ConfigDict(populate_by_name=True)

    file: Annotated[
        UploadFile,
        File(description="Inspection video (mp4/mov/webm/…)"),
    ]
    email_to: Annotated[
        str | None,
        Form(
            alias="emailTo",
            description="Override recipient (default REPORT_EMAIL_TO)",
        ),
    ] = None
    generate_report: Annotated[
        bool,
        Form(
            alias="generateReport",
            description=(
                "true (default): analyze + PDF + email. "
                "false: analyze only; PDF later via POST .../reports/{reportId}"
            ),
        ),
    ] = True


class GenerateReportRequest(BaseModel):
    """Optional form body when requesting PDF + email for an analyzed report."""

    model_config = ConfigDict(populate_by_name=True)

    email_to: Annotated[
        str | None,
        Form(
            alias="emailTo",
            description="Optional recipient override before generating",
        ),
    ] = None


class ReportAcceptedResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    report_id: str = Field(alias="reportId")
    status: str
    email_to: str = Field(alias="emailTo")
    message: str
    generate_report: bool = Field(alias="generateReport")


class ReportStatusResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    report_id: str = Field(alias="reportId")
    status: str
    vehicle_id: str | None = Field(default=None, alias="vehicleId")
    kilometers: int | None = None
    findings: list[FindingDto]
    transcript: str
    email_to: str | None = Field(default=None, alias="emailTo")
    email_sent: bool = Field(alias="emailSent")
    pdf_ready: bool = Field(alias="pdfReady")
    video_url: str | None = Field(default=None, alias="videoUrl")
    video_uploaded: bool = Field(alias="videoUploaded")
    can_generate_report: bool = Field(
        alias="canGenerateReport",
        description="True when POST .../reports/{reportId} can be called",
    )
    error: str | None = None
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
    extras: dict = Field(default_factory=dict)


def report_to_status(
    report: InspectionReport, *, has_video_file: bool = False
) -> ReportStatusResponse:
    extras = report.extras or {}
    video_uploaded = has_video_file or bool(
        extras.get("videoUrl") or report.video_path
    )
    return ReportStatusResponse(
        reportId=report.id,
        status=report.status.value,
        vehicleId=report.vehicle_id,
        kilometers=report.kilometers,
        findings=[
            FindingDto(
                kind=f.kind,
                text=f.text,
                timestampSec=f.timestamp_sec,
                severity=f.severity,
                framePath=f.frame_path,
            )
            for f in report.findings
        ],
        transcript=report.transcript,
        emailTo=report.email_to,
        emailSent=report.email_sent,
        pdfReady=bool(report.pdf_path) and report.status == ReportStatus.READY,
        videoUrl=extras.get("videoUrl"),
        videoUploaded=video_uploaded,
        canGenerateReport=can_generate_report(
            report, has_video_file=has_video_file or video_uploaded
        ),
        error=report.error,
        createdAt=report.created_at,
        updatedAt=report.updated_at,
        extras=extras,
    )
