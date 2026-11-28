from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum
from uuid import uuid4


class ReportStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    ANALYZED = "analyzed"  # video processed; PDF/email not generated yet
    READY = "ready"
    FAILED = "failed"


@dataclass
class TranscriptSegment:
    start: float
    end: float
    text: str


@dataclass
class Finding:
    """Something the operator called out (defect) or a structured fact (km)."""

    kind: str  # defect | odometer | note
    text: str
    timestamp_sec: float
    severity: str | None = None
    frame_path: str | None = None


@dataclass
class InspectionReport:
    id: str
    status: ReportStatus
    video_path: str
    vehicle_id: str | None
    transcript: str
    segments: list[TranscriptSegment]
    findings: list[Finding]
    kilometers: int | None
    pdf_path: str | None
    email_to: str | None
    email_sent: bool
    error: str | None
    created_at: datetime
    updated_at: datetime
    extras: dict = field(default_factory=dict)

    @classmethod
    def create(
        cls,
        *,
        video_path: str,
        vehicle_id: str | None = None,
        email_to: str | None = None,
    ) -> InspectionReport:
        now = datetime.now(timezone.utc)
        return cls(
            id=str(uuid4()),
            status=ReportStatus.PENDING,
            video_path=video_path,
            vehicle_id=vehicle_id,
            transcript="",
            segments=[],
            findings=[],
            kilometers=None,
            pdf_path=None,
            email_to=email_to,
            email_sent=False,
            error=None,
            created_at=now,
            updated_at=now,
        )

    def touch(self) -> None:
        self.updated_at = datetime.now(timezone.utc)

    def mark_processing(self) -> None:
        self.status = ReportStatus.PROCESSING
        self.error = None
        self.touch()

    def mark_analyzed(self) -> None:
        self.status = ReportStatus.ANALYZED
        self.error = None
        self.touch()

    def mark_ready(self) -> None:
        self.status = ReportStatus.READY
        self.error = None
        self.touch()

    def mark_failed(self, message: str) -> None:
        self.status = ReportStatus.FAILED
        self.error = message
        self.touch()
