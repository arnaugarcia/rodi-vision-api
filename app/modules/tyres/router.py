from __future__ import annotations

from fastapi import APIRouter, File, Form, Header, HTTPException, Response, UploadFile

from app.modules.tyres._merge import is_complete, merge_tyre, missing_fields
from app.modules.tyres.models import (
    AnalyzeResponse,
    ProviderInfo,
    ProvidersResponse,
    TyreAnalysis,
)
from app.modules.tyres.providers import list_providers, resolve_provider
from app.shared.imaging import load_image
from app.shared.scan_store import InMemoryScanStore

SCAN_ID_HEADER = "X-Tyre-Scan-Id"

router = APIRouter(prefix="/api/tyres", tags=["tyres"])
_store: InMemoryScanStore[TyreAnalysis] = InMemoryScanStore()


@router.get("/providers", response_model=ProvidersResponse)
def get_providers() -> ProvidersResponse:
    items = list_providers()
    default = next((p["id"] for p in items if p["default"]), "gemini")
    return ProvidersResponse(
        providers=[ProviderInfo(**p) for p in items],
        default=str(default),
    )


@router.post("/analyze", response_model=AnalyzeResponse)
async def analyze_tyre(
    response: Response,
    file: UploadFile = File(...),
    provider: str | None = Form(default=None),
    x_tyre_scan_id: str | None = Header(default=None, alias=SCAN_ID_HEADER),
) -> AnalyzeResponse:
    # load_image already resizes/compresses (768/q60 by default) even if the
    # client sent a full-resolution photo.
    image = await load_image(file)

    try:
        vision = resolve_provider(provider)
        result = vision.extract(image)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    incoming = result.tyre
    ocr_text = result.ocr_text

    if x_tyre_scan_id:
        existing = _store.get(x_tyre_scan_id)
        if existing is None:
            raise HTTPException(
                status_code=404,
                detail="Unknown X-Tyre-Scan-Id. Start a new scan without the header.",
            )
        merged = merge_tyre(existing, incoming)
        scan_id = x_tyre_scan_id
        _store.put(scan_id, merged)
    else:
        merged = incoming
        scan_id = _store.create(merged)

    missing = missing_fields(merged)
    response.headers[SCAN_ID_HEADER] = scan_id
    response.status_code = 200 if is_complete(merged) else 202

    return AnalyzeResponse(
        data=merged,
        missing=missing,
        ocrText=ocr_text,
        provider=result.provider,
    )
