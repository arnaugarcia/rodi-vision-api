"""Backward-compatible export — prefer `app.modules.vehicles.api.router`. """

from app.modules.vehicles.api.router import router

__all__ = ["router"]
