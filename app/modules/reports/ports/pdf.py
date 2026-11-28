from __future__ import annotations

from pathlib import Path
from typing import Any, Protocol

from app.modules.reports.domain.report import InspectionReport
from app.modules.tyres.domain.tyre import Tyre


class PdfBuilderPort(Protocol):
    def build(
        self,
        report: InspectionReport,
        output: Path,
        *,
        vehicle: dict[str, Any] | None = None,
        tyres: list[Tyre] | None = None,
    ) -> Path: ...
