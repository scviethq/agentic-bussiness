from contextlib import asynccontextmanager

import sqlalchemy as sa
from blueprint import READABLE_VERSIONS
from fastapi import FastAPI, Request

from instance_api.db import make_engine
from instance_api.identity import ensure_identity
from instance_api.release import router as release_router
from instance_api.settings import Settings


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings.database_url)
        try:
            ensure_identity(engine, settings)
            app.state.engine = engine
            app.state.settings = settings
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="Bản chạy", lifespan=lifespan)

    @app.get("/api/health")
    def health(request: Request) -> dict:
        with request.app.state.engine.connect() as c:
            version = c.execute(
                sa.text("SELECT version FROM design.release ORDER BY seq DESC LIMIT 1")
            ).scalar_one_or_none()
        return {
            "status": "ok",
            "instance_id": settings.instance_id,
            "business_name": settings.business_name,
            "bundle_version": settings.bundle_version,
            "release_version": version,
            "blueprint_versions": READABLE_VERSIONS,
        }

    app.include_router(release_router)
    return app


def app() -> FastAPI:
    """Điểm vào cho uvicorn --factory: đọc Settings từ môi trường."""
    return create_app(Settings())
