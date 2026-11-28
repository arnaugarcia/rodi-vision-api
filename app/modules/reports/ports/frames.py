from __future__ import annotations

from pathlib import Path
from typing import Protocol


class FrameExtractorPort(Protocol):
    def extract_frame(
        self,
        *,
        video: Path,
        timestamp_sec: float,
        output: Path,
    ) -> Path: ...
