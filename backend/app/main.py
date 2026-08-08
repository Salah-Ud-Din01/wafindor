import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.errors import register_error_handlers
from app.logging_setup import request_id_var, setup_logging
from app.metrics import HTTP_LATENCY, HTTP_REQUESTS
from app.routers import data, devices, live, sessions, stats, system

log = logging.getLogger("wafindor.http")


def create_app() -> FastAPI:
    settings = get_settings()
    setup_logging(settings.log_level)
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

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        token = request_id_var.set(rid)
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["x-request-id"] = rid
            return response
        finally:
            elapsed = time.perf_counter() - start
            # route template (/sessions/{session_id}) instead of the real path,
            # otherwise every id becomes its own prometheus series
            route = request.scope.get("route")
            path = getattr(route, "path", "unmatched")
            if path != "/metrics":
                HTTP_REQUESTS.labels(request.method, path, str(status)).inc()
                HTTP_LATENCY.labels(request.method, path).observe(elapsed)
                log.info(
                    "request",
                    extra={
                        "method": request.method,
                        "path": request.url.path,
                        "status": status,
                        "duration_ms": round(elapsed * 1000, 1),
                    },
                )
            request_id_var.reset(token)

    register_error_handlers(app)
    for r in (system.router, devices.router, sessions.router, data.router, stats.router):
        app.include_router(r)
    app.include_router(live.router)
    return app


app = create_app()
