from fastapi import FastAPI

from app.config import get_settings


def create_app() -> FastAPI:
    get_settings()
    app = FastAPI(title="Wafindor API", version="0.1.0")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()
