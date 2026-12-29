from contextlib import asynccontextmanager

import sqlalchemy as sa
from blueprint import READABLE_VERSIONS
from fastapi import FastAPI, Request

from instance_api.db import make_engine
from instance_api.identity import ensure_identity
from instance_api.migrate import database_known
from instance_api.release import router as release_router
from instance_api.settings import Settings


BEAT_SECONDS = 45  # worker ghi nhịp mỗi 10 giây


def engine_state(engine: sa.Engine, bundle_version: str) -> str:
    """ok: worker đúng phiên bản này còn sống và còn nối được Temporal."""
    try:
        with engine.connect() as c:
            alive = c.execute(sa.text("SELECT at > now() - make_interval(secs => :s) FROM runtime.worker_beat WHERE bundle_version = :v"),
                              {"s": BEAT_SECONDS, "v": bundle_version}).scalar_one_or_none()
    except sa.exc.ProgrammingError:  # vừa khôi phục bản sao lưu lấy từ trước khi có bộ máy
        return "down"
    return "ok" if alive else "down"


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings.database_url)
        try:
            ensure_identity(engine, settings)
            app.state.engine = engine
            app.state.settings = settings
            app.state.database_known = database_known(engine, settings.database_url)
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
            "deploy_id": settings.deploy_id,
            "database_known": request.app.state.database_known,
            "release_version": version,
            "blueprint_versions": READABLE_VERSIONS,
            "engine": engine_state(request.app.state.engine, settings.bundle_version),
            "sources": "fake",  # phần mềm nguồn thật vào ở lát 2
        }

    app.include_router(release_router)
    return app


def app() -> FastAPI:
    """Điểm vào cho uvicorn --factory: đọc Settings từ môi trường."""
    return create_app(Settings())
