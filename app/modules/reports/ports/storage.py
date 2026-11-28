from __future__ import annotations

from pathlib import Path
from typing import Protocol


class VideoStoragePort(Protocol):
    name: str

    def upload_video(
        self,
        *,
        local_path: Path,
        key: str,
        content_type: str,
    ) -> str:
        """Upload and return a publicly playable URL."""
        ...
