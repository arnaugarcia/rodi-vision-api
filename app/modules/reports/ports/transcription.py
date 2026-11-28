from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from app.modules.reports.domain.report import TranscriptSegment


@dataclass(frozen=True)
class TranscriptionResult:
    text: str
    segments: list[TranscriptSegment]
    language: str | None = None


class TranscriptionPort(Protocol):
    def transcribe(self, audio_or_video: Path) -> TranscriptionResult: ...
