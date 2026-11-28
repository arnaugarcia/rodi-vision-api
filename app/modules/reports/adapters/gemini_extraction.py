from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

from app.modules.reports.domain.report import Finding, TranscriptSegment
from app.modules.reports.ports.extraction import ExtractionResult

logger = logging.getLogger("rodi.reports.extraction")

_PROMPT = """You analyze a spoken vehicle-inspection transcript (Spanish or English).
Return ONLY valid JSON (no markdown) with this shape:
{{
  "kilometers": <integer or null>,
  "findings": [
    {{
      "kind": "defect" | "odometer" | "note",
      "text": "short description of what the operator said",
      "timestamp_sec": <float closest to when they said it>,
      "severity": "low" | "medium" | "high" | null
    }}
  ],
  "extras": {{
    "fuelLevel": <string or null>,
    "plateMention": <string or null>,
    "other": <string or null>
  }}
}}

Rules:
- kind=defect for anything wrong / damaged / worn / leak / noise / scratch / dent / tyre issue.
- kind=odometer when they state mileage / kilómetros / km.
- Include a finding for every defect they mention; timestamp_sec must match a nearby segment start.
- If nothing wrong, findings may be empty (still extract kilometers if present).

Transcript:
{transcript}

Segments (start→end: text):
{segments}
"""


class GeminiExtraction:
    def extract(
        self,
        *,
        transcript: str,
        segments: list[TranscriptSegment],
    ) -> ExtractionResult:
        if not transcript.strip():
            logger.warning("Empty transcript — skipping extraction")
            return ExtractionResult(findings=[], kilometers=None, extras={})

        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            logger.warning("GEMINI_API_KEY missing — falling back to heuristic extraction")
            return _heuristic_extract(transcript, segments)

        try:
            from google import genai
        except ImportError as exc:
            raise RuntimeError("google-genai is not installed") from exc

        model = os.getenv("GEMINI_VISION_MODEL", "gemini-3.5-flash-lite").strip()
        seg_lines = "\n".join(
            f"{s.start:.2f}→{s.end:.2f}: {s.text}" for s in segments[:80]
        )
        prompt = _PROMPT.format(transcript=transcript[:8000], segments=seg_lines)
        logger.info("Gemini extraction model=%s segments=%d", model, len(segments))

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(model=model, contents=prompt)
        raw = (getattr(response, "text", None) or "").strip()
        logger.info("Gemini extraction raw chars=%d", len(raw))
        data = _parse_json(raw)
        return _from_dict(data, segments)


class HeuristicExtraction:
    def extract(
        self,
        *,
        transcript: str,
        segments: list[TranscriptSegment],
    ) -> ExtractionResult:
        return _heuristic_extract(transcript, segments)


def resolve_extraction() -> GeminiExtraction | HeuristicExtraction:
    provider = os.getenv("REPORT_EXTRACTION_PROVIDER", "gemini").strip().lower()
    if provider == "heuristic":
        return HeuristicExtraction()
    return GeminiExtraction()


_DEFECT_RE = re.compile(
    r"(roto|rota|dañad|rayadur|golpe|abolladur|fuga|ruido|desgast|malo|mala|"
    r"problema|incorrect|wrong|damage|scratch|dent|leak|worn|crack|pinchazo|"
    r"grieta|oxido|óxido|no funciona|falla)",
    re.IGNORECASE,
)
_KM_RE = re.compile(
    r"(?:km|kil[oó]metros?|od[oó]metro|mileage)\D{0,12}(\d{2,7})",
    re.IGNORECASE,
)
_KM_RE2 = re.compile(r"(\d{2,7})\s*(?:km|kil[oó]metros?)\b", re.IGNORECASE)


def _heuristic_extract(
    transcript: str, segments: list[TranscriptSegment]
) -> ExtractionResult:
    findings: list[Finding] = []
    for seg in segments:
        if _DEFECT_RE.search(seg.text):
            findings.append(
                Finding(
                    kind="defect",
                    text=seg.text.strip(),
                    timestamp_sec=seg.start,
                    severity="medium",
                )
            )
            logger.info("Heuristic defect @%.2fs: %s", seg.start, seg.text[:120])

    kilometers = None
    for pattern in (_KM_RE, _KM_RE2):
        m = pattern.search(transcript)
        if m:
            try:
                kilometers = int(m.group(1))
            except ValueError:
                kilometers = None
            break
    if kilometers is not None:
        findings.append(
            Finding(
                kind="odometer",
                text=f"{kilometers} km",
                timestamp_sec=_nearest_timestamp(segments, transcript),
                severity=None,
            )
        )
        logger.info("Heuristic kilometers=%s", kilometers)

    return ExtractionResult(findings=findings, kilometers=kilometers, extras={})


def _nearest_timestamp(segments: list[TranscriptSegment], _transcript: str) -> float:
    for seg in segments:
        if _KM_RE.search(seg.text) or _KM_RE2.search(seg.text):
            return seg.start
    return segments[0].start if segments else 0.0


def _parse_json(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", text, re.DOTALL)
    if m:
        return json.loads(m.group(0))
    logger.error("Could not parse extraction JSON: %s", text[:300])
    return {}


def _from_dict(data: dict[str, Any], segments: list[TranscriptSegment]) -> ExtractionResult:
    findings: list[Finding] = []
    for item in data.get("findings") or []:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        try:
            ts = float(item.get("timestamp_sec") or 0.0)
        except (TypeError, ValueError):
            ts = 0.0
        if segments and (ts <= 0 or ts > segments[-1].end + 5):
            ts = _best_segment_ts(segments, text)
        findings.append(
            Finding(
                kind=str(item.get("kind") or "note"),
                text=text,
                timestamp_sec=ts,
                severity=(str(item["severity"]) if item.get("severity") else None),
            )
        )

    kilometers = data.get("kilometers")
    try:
        kilometers = int(kilometers) if kilometers is not None else None
    except (TypeError, ValueError):
        kilometers = None

    extras = data.get("extras") if isinstance(data.get("extras"), dict) else {}
    logger.info(
        "Extraction result findings=%d kilometers=%s",
        len(findings),
        kilometers,
    )
    return ExtractionResult(findings=findings, kilometers=kilometers, extras=extras)


def _best_segment_ts(segments: list[TranscriptSegment], text: str) -> float:
    needle = text.lower()[:40]
    for seg in segments:
        if needle and needle in seg.text.lower():
            return seg.start
    return segments[0].start
