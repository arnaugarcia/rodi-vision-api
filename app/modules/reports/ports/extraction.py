from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.modules.reports.domain.report import Finding, TranscriptSegment


@dataclass(frozen=True)
class ExtractionResult:
    findings: list[Finding]
    kilometers: int | None
    extras: dict


class ExtractionPort(Protocol):
    def extract(
        self,
        *,
        transcript: str,
        segments: list[TranscriptSegment],
    ) -> ExtractionResult: ...
