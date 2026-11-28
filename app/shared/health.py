from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get(
    "/api/health",
    summary="Health check",
    response_description="Service is up",
    responses={200: {"description": "API process is running."}},
)
def health() -> dict[str, str]:
    """Liveness probe for load balancers and demos.

    Returns `{\"status\": \"ok\"}` when the API process is running. Does not check
    Gemini availability or scan-store state.
    """
    return {"status": "ok"}
