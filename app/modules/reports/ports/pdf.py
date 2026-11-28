from __future__ import annotations

from pathlib import Path
from typing import Protocol

from app.modules.reports.domain.report import InspectionReport


class PdfBuilderPort(Protocol):
    def build(self, report: InspectionReport, output: Path) -> Path: ...
