from __future__ import annotations

from pathlib import Path
from typing import Protocol


class EmailPort(Protocol):
    def send_report(
        self,
        *,
        to: str,
        subject: str,
        body: str,
        pdf_path: Path,
        html_body: str | None = None,
    ) -> None: ...
