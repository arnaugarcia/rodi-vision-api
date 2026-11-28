#!/usr/bin/env python3
"""Run a local Ollama vision model on sample sidewalls (no Gemini tokens).

Prereqs (one-time):
  brew install ollama
  ollama serve          # if not already running
  ollama pull qwen2.5vl:7b

Usage:
  source .venv/bin/activate
  python scripts/try_ollama_samples.py
  python scripts/try_ollama_samples.py samples/public/IMG_0214.jpg
  OLLAMA_VISION_MODEL=qwen2.5vl:7b python scripts/try_ollama_samples.py
"""

from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from PIL import Image

from app.modules.tyres._prompts import TYRE_VISION_SYSTEM, TYRE_VISION_USER
from app.modules.tyres.providers.gemini_provider import _to_jpeg_bytes

HOST = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODEL = os.getenv("OLLAMA_VISION_MODEL", "qwen2.5vl:7b")
MAX_SIDE = int(os.getenv("OLLAMA_IMAGE_MAX_SIDE", "1024"))
QUALITY = int(os.getenv("OLLAMA_JPEG_QUALITY", "70"))


def _post(path: str, payload: dict, timeout: float = 300.0) -> dict:
    data = json.dumps(payload).encode()
    req = urllib.request.Request(
        f"{HOST}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return json.loads(res.read().decode())


def _get(path: str, timeout: float = 10.0) -> dict:
    with urllib.request.urlopen(f"{HOST}{path}", timeout=timeout) as res:
        return json.loads(res.read().decode())


def check_ollama() -> None:
    try:
        tags = _get("/api/tags")
    except Exception as exc:
        raise SystemExit(
            f"Ollama not reachable at {HOST}: {exc}\n"
            "Install: brew install ollama && ollama serve\n"
            f"Then: ollama pull {MODEL}"
        ) from exc
    names = {m.get("name") for m in tags.get("models", [])}
    # tags may be "qwen2.5vl:7b" or with digest suffix
    if not any(MODEL == n or n.startswith(MODEL.split(":")[0]) for n in names):
        print(f"Model {MODEL!r} not found. Pull with:\n  ollama pull {MODEL}")
        print("Available:", ", ".join(sorted(names)) or "(none)")
        raise SystemExit(1)


def extract(path: Path) -> dict:
    image = Image.open(path)
    jpeg = _to_jpeg_bytes(image, max_side=MAX_SIDE, quality=QUALITY)
    b64 = base64.b64encode(jpeg).decode()
    prompt = (
        f"{TYRE_VISION_SYSTEM}\n\n{TYRE_VISION_USER}\n\n"
        "Reply with a single JSON object only, keys: "
        "brand, model, width, aspectRatio, construction, rimDiameter, "
        "loadIndex, speedIndex, dot (object with week/year or null), ocrText. "
        "Use null when unknown."
    )
    t0 = time.perf_counter()
    raw = _post(
        "/api/chat",
        {
            "model": MODEL,
            "stream": False,
            "format": "json",
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                    "images": [b64],
                }
            ],
            "options": {"temperature": 0},
        },
    )
    secs = time.perf_counter() - t0
    content = (raw.get("message") or {}).get("content") or "{}"
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        parsed = {"raw": content}
    return {
        "file": str(path),
        "resizedBytes": len(jpeg),
        "seconds": round(secs, 2),
        "model": MODEL,
        "data": parsed,
    }


def main() -> int:
    args = [Path(a) for a in sys.argv[1:]]
    images = args or sorted((ROOT / "samples" / "public").glob("IMG_*.jpg"))
    if not images:
        print("No images found.")
        return 1

    check_ollama()
    print(f"host={HOST}  model={MODEL}  max_side={MAX_SIDE}  q={QUALITY}\n")

    for path in images:
        if not path.is_file():
            print(f"SKIP {path}")
            continue
        print(f"→ {path.name} …", flush=True)
        try:
            result = extract(path)
            print(json.dumps(result, indent=2, ensure_ascii=False), flush=True)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode() if exc.fp else ""
            print(json.dumps({"file": str(path), "error": f"{exc} {body[:400]}"}, indent=2))
        except Exception as exc:
            print(json.dumps({"file": str(path), "error": str(exc)}, indent=2))
        print("-" * 40, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
