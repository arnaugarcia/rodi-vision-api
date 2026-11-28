from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path

logger = logging.getLogger("rodi.reports.frames")


class FfmpegFrameExtractor:
    def extract_frame(
        self,
        *,
        video: Path,
        timestamp_sec: float,
        output: Path,
    ) -> Path:
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg not found on PATH — required for frame extraction")

        output.parent.mkdir(parents=True, exist_ok=True)
        # Seek a touch before the mark; clamp at 0.
        ts = max(0.0, float(timestamp_sec))
        logger.info("Extracting frame t=%.2fs → %s", ts, output.name)
        cmd = [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-ss",
            f"{ts:.3f}",
            "-i",
            str(video),
            "-frames:v",
            "1",
            "-q:v",
            "2",
            str(output),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
        if proc.returncode != 0 or not output.is_file():
            logger.error("ffmpeg failed rc=%s stderr=%s", proc.returncode, proc.stderr[-500:])
            raise RuntimeError(f"ffmpeg frame extract failed at t={ts:.2f}s")
        logger.info("Frame saved %s (%s bytes)", output, output.stat().st_size)
        return output
