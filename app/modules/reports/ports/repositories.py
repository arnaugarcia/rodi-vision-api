from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.modules.reports.domain.report import InspectionReport


class ReportRepository(Protocol):
    def save(self, report: InspectionReport) -> None: ...

    def get(self, report_id: str) -> InspectionReport | None: ...

    def store_video(self, report_id: str, data: bytes, suffix: str) -> Path: ...

    def report_dir(self, report_id: str) -> Path: ...

    def delete_heavy_media(self, report_id: str) -> int: ...

    def prune_old_media(self) -> dict[str, int]: ...
