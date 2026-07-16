from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.errors import register_error_handlers
from app.routers import data, devices, live, sessions, stats, system


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.app_env == "production" and settings.admin_api_key == "change-me":
        raise RuntimeError("ADMIN_API_KEY must be set in production")

    app = FastAPI(
        title="Wafindor API",
        version="0.1.0",
        description="Sensor data + pedestrian dead reckoning paths from Android phones",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)
    for r in (system.router, devices.router, sessions.router, data.router, stats.router):
        app.include_router(r)
    app.include_router(live.router)
    return app


app = create_app()
