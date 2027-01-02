from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

import sqlalchemy as sa
from adapters.outbound import open_client, private_allowed
from blueprint import READABLE_VERSIONS
from engine.ai import Ai
from engine.chat import Chat
from engine.connections import Connections
from engine.rekey import settle
from engine.vault import open_box
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from login import Attempts, Busy
from login.oidc import Oidc

from instance_api.ai_api import router as ai_router
from instance_api.commands import router as command_router
from instance_api.connections_api import router as connections_router
from instance_api.db import make_engine
from instance_api.identity import engine_state, ensure_identity
from instance_api.login_api import router as login_router
from instance_api.migrate import database_known
from instance_api.people_api import router as people_router
from instance_api.release import router as release_router
from instance_api.settings import Settings
from instance_api.sso_api import router as sso_router
from instance_api.uploads import router as upload_router
from instance_api.views_api import router as views_router
from instance_api.work_api import router as work_router

AI_TURNS = 4  # số lượt AI cùng lúc; người hỏi sau thì xếp hàng


def create_app(settings: Settings) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        engine = make_engine(settings.database_url)
        try:
            ensure_identity(engine, settings)
            app.state.engine = engine
            app.state.settings = settings
            app.state.box = open_box(settings.secrets_dir)
            settle(engine, app.state.box)
            app.state.connections = Connections(engine, app.state.box)
            app.state.attempts = Attempts()
            app.state.oidc, app.state.sso_problem = Oidc(open_client(), plain_http=private_allowed()), None
            app.state.chat = Chat(Ai(engine), app.state.box)
            app.state.chat.restarted()
            app.state.ai_threads = ThreadPoolExecutor(AI_TURNS, thread_name_prefix="ai")
            app.state.database_known = database_known(engine, settings.database_url)
            yield
        finally:
            if threads := getattr(app.state, "ai_threads", None):
                threads.shutdown(wait=False, cancel_futures=True)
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
            "sources": "fake",  # nút Chạy thử của Studio ghi vào phần mềm giả
        }

    @app.exception_handler(Busy)
    def busy(request: Request, exc: Busy) -> JSONResponse:
        return JSONResponse({"detail": "Đang có quá nhiều người đăng nhập cùng lúc, hãy thử lại sau vài giây"}, 503, headers={"Retry-After": "5"})

    app.include_router(login_router)
    app.include_router(sso_router)
    app.include_router(people_router)
    app.include_router(connections_router)
    app.include_router(work_router)
    app.include_router(views_router)
    app.include_router(ai_router)
    app.include_router(release_router)
    app.include_router(command_router)
    app.include_router(upload_router)
    return app


def app() -> FastAPI:
    """Điểm vào cho uvicorn --factory: đọc Settings từ môi trường."""
    return create_app(Settings())
