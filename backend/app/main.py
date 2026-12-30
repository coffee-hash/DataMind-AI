from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings
from app.core.http import configure_http
from app.db.engine import build_engine
from app.health import router
from app.storage.layout import prepare_storage


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        prepare_storage(settings.storage_root)
        app.state.engine = build_engine(settings)
        try:
            yield
        finally:
            app.state.engine.dispose()

    app = FastAPI(title="DataMind AI", version="0.1.0", lifespan=lifespan)
    configure_http(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        expose_headers=["X-Request-ID"],
    )
    app.include_router(router, prefix="/api/v1")
    return app
