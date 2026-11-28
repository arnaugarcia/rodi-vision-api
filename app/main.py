from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.modules.reports.api.router import router as reports_router
from app.modules.tyres.api.router import router as tyres_router
from app.modules.vehicles.api.router import router as vehicles_router
from app.shared.health import router as health_router
from app.shared.logging_config import configure_logging
from app.shared.prune_scheduler import start_prune_scheduler, stop_prune_scheduler

STATIC_DIR = Path(__file__).resolve().parent / "static"
ROOT_DIR = Path(__file__).resolve().parents[1]


def _load_dotenv() -> None:
    """Load repo-root .env into the process (file wins for local testing)."""
    import os

    env_path = ROOT_DIR / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ[key.strip()] = value.strip().strip("'").strip('"')


_load_dotenv()
configure_logging()


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    start_prune_scheduler()
    try:
        yield
    finally:
        stop_prune_scheduler()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Rodi Vision API",
        version="0.7.5",
        lifespan=_lifespan,
        description=(
            "HackEPS 2026 — Rodi Motor Services vision API.\n\n"
            "Docs: https://github.com/arnaugarcia/rodi-vision-docs\n\n"
            "## Vehicles\n"
            "- `POST /api/vehicles` — plate photo → lookup → SQLite + 4 tyre stubs\n"
            "- `GET /api/vehicles` — list (+ `hasReport` / `reportGenerated` / `reportStatus`)\n"
            "- `GET /api/vehicles/{id}` — includes latest report summary\n"
            "- `DELETE /api/vehicles/{id}` — remove vehicle + tyres + reports\n\n"
            "## Tyres\n"
            "- `GET /api/vehicles/{id}/tyres`\n"
            "- `POST /api/vehicles/{id}/tyres/analyze` — form `tyreId` + sidewall photo\n"
            "- `GET /api/vehicles/{id}/tyres/{tyreId}`\n\n"
            "## Reports\n"
            "- `POST /api/vehicles/{id}/reports/video` — upload (+ optional full generate)\n"
            "- `GET /api/vehicles/{id}/reports` — list reports for vehicle\n"
            "- `POST /api/vehicles/{id}/reports/{reportId}` — PDF + email later\n"
            "- `GET /api/vehicles/{id}/reports/{reportId}` — status / `canGenerateReport`\n"
            "- `GET .../pdf` · `GET .../video`\n"
        ),
        openapi_tags=[
            {
                "name": "vehicles",
                "description": "Vehicle registration from plate photo / lookup.",
            },
            {
                "name": "tyres",
                "description": "Tyre sidewall recognition.",
            },
            {
                "name": "reports",
                "description": "Vehicle walk-around video → Whisper → PDF + email.",
            },
            {"name": "health", "description": "Liveness checks."},
        ],
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(vehicles_router)
    app.include_router(tyres_router)
    app.include_router(reports_router)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def flow_ui() -> FileResponse:
        return FileResponse(STATIC_DIR / "flow.html")

    @app.get("/tyres", include_in_schema=False)
    def test_ui() -> FileResponse:
        return FileResponse(STATIC_DIR / "test.html")

    @app.get("/vehicles", include_in_schema=False)
    def vehicles_ui() -> FileResponse:
        return FileResponse(STATIC_DIR / "vehicles.html")

    return app


app = create_app()
