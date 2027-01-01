from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings
from app.core.http import configure_http, error
from app.db.engine import build_engine
from app.health import router
from app.modules.analytics.routes import router as analytics_router
from app.modules.assistant.routes import router as assistant_router
from app.modules.auth.routes import router as auth_router
from app.modules.auth.security import Limiter, decode
from app.modules.cleaning.routes import router as cleaning_router
from app.modules.datasets.routes import router as dataset_router
from app.modules.exploration.routes import router as exploration_router
from app.modules.predictions.routes import router as prediction_router
from app.modules.profiling.routes import router as profile_router
from app.modules.projects.routes import router as projects_router
from app.modules.reports.routes import router as reports_router
from app.modules.training.routes import router as training_router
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
    app.state.settings = settings
    app.state.limiter = Limiter()

    @app.middleware("http")
    async def authentication(request, call_next):
        if (
            request.method not in ("GET", "HEAD", "OPTIONS")
            and request.headers.get("origin") not in settings.cors_origins
        ):
            return error(request, 403, "origin", "Untrusted request origin.")
        request.state.identity = decode(request)
        return await call_next(request)

    configure_http(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_credentials=True,
        allow_headers=["Content-Type", "X-CSRF-Token", "X-File-Name"],
        expose_headers=["X-Request-ID"],
    )
    app.include_router(router, prefix="/api/v1")
    app.include_router(auth_router, prefix="/api/v1")
    app.include_router(projects_router, prefix="/api/v1")
    app.include_router(dataset_router, prefix="/api/v1")
    app.include_router(profile_router, prefix="/api/v1")
    app.include_router(cleaning_router, prefix="/api/v1")
    app.include_router(exploration_router, prefix="/api/v1")
    app.include_router(training_router, prefix="/api/v1")
    app.include_router(prediction_router, prefix="/api/v1")
    app.include_router(analytics_router, prefix="/api/v1")
    app.include_router(assistant_router, prefix="/api/v1")
    app.include_router(reports_router, prefix="/api/v1")
    return app
