from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.modules.tyres.router import SCAN_ID_HEADER, router as tyres_router
from app.modules.vehicles.router import router as vehicles_router
from app.shared.health import router as health_router

STATIC_DIR = Path(__file__).resolve().parent / "static"

def create_app() -> FastAPI:
    app = FastAPI(
        title="Rodi Vision API",
        description="HackEPS modular vehicle inspection API (tyres first).",
        version="0.1.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[SCAN_ID_HEADER],
    )

    app.include_router(health_router)
    app.include_router(tyres_router)
    app.include_router(vehicles_router)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def test_ui() -> FileResponse:
        return FileResponse(STATIC_DIR / "test.html")

    return app


app = create_app()
