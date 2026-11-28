from __future__ import annotations

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.modules.reports.domain.report import TranscriptSegment
from app.modules.reports.ports.transcription import TranscriptionResult

logger = logging.getLogger("rodi.reports.whisper")

_model = None


def _get_model():
    global _model
    if _model is not None:
        return _model
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "faster-whisper is not installed. pip install faster-whisper"
        ) from exc

    model_size = os.getenv("WHISPER_MODEL", "base").strip() or "base"
    device = os.getenv("WHISPER_DEVICE", "cpu").strip() or "cpu"
    compute = os.getenv("WHISPER_COMPUTE_TYPE", "int8").strip() or "int8"
    logger.info(
        "Loading Whisper model size=%s device=%s compute=%s",
        model_size,
        device,
        compute,
    )
    _model = WhisperModel(model_size, device=device, compute_type=compute)
    logger.info("Whisper model ready")
    return _model


def _extract_wav(video: Path, wav: Path) -> Path:
    """Decode via ffmpeg so we avoid PyAV / av.open incompatibilities."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg not found on PATH — required for Whisper decode")
    logger.info("Extracting mono 16kHz WAV from %s", video.name)
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "error",
        "-y",
        "-i",
        str(video),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(wav),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not wav.is_file() or wav.stat().st_size == 0:
        logger.error("ffmpeg audio extract failed: %s", proc.stderr[-500:])
        raise RuntimeError("Could not extract audio track for Whisper")
    logger.info("WAV ready %s (%s bytes)", wav.name, wav.stat().st_size)
    return wav


def _load_wav_f32(wav: Path):
    import wave

    import numpy as np

    with wave.open(str(wav), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        frames = wf.readframes(wf.getnframes())
        rate = wf.getframerate()
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    logger.info("Loaded WAV samples=%d rate=%d", audio.shape[0], rate)
    return audio


class WhisperTranscription:
    def transcribe(self, audio_or_video: Path) -> TranscriptionResult:
        if not audio_or_video.is_file():
            raise FileNotFoundError(f"Video not found: {audio_or_video}")

        logger.info(
            "Transcribing %s (%s bytes)",
            audio_or_video,
            audio_or_video.stat().st_size,
        )
        model = _get_model()
        language = os.getenv("WHISPER_LANGUAGE", "").strip() or None

        with tempfile.TemporaryDirectory(prefix="rodi-whisper-") as tmp:
            wav = Path(tmp) / "audio.wav"
            _extract_wav(audio_or_video, wav)
            audio = _load_wav_f32(wav)
            segments_iter, info = model.transcribe(
                audio,
                language=language,
                vad_filter=True,
                beam_size=int(os.getenv("WHISPER_BEAM_SIZE", "1")),
            )

            segments: list[TranscriptSegment] = []
            parts: list[str] = []
            for seg in segments_iter:
                text = (seg.text or "").strip()
                if not text:
                    continue
                segments.append(
                    TranscriptSegment(
                        start=float(seg.start), end=float(seg.end), text=text
                    )
                )
                parts.append(text)
                logger.info(
                    "Whisper segment [%.2f–%.2f] %s",
                    seg.start,
                    seg.end,
                    text[:160],
                )

        full = " ".join(parts).strip()
        detected = getattr(info, "language", None)
        logger.info(
            "Transcription done language=%s segments=%d chars=%d",
            detected,
            len(segments),
            len(full),
        )
        return TranscriptionResult(text=full, segments=segments, language=detected)
