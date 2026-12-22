from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import ai, analytics, auth, datasets, forecast, optimizer, reports, workspaces
from app.core.config import get_settings
from app.core.database import init_db


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="AdWise API",
        version=settings.APP_VERSION,
        description="AI-Powered Marketing Intelligence & Customer Acquisition Platform",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.API_V1_PREFIX
    app.include_router(auth.router, prefix=prefix)
    app.include_router(workspaces.router, prefix=prefix)
    app.include_router(datasets.router, prefix=prefix)
    app.include_router(analytics.router, prefix=prefix)
    app.include_router(forecast.router, prefix=prefix)
    app.include_router(optimizer.router, prefix=prefix)
    app.include_router(ai.router, prefix=prefix)
    app.include_router(reports.router, prefix=prefix)

    @app.get("/health")
    @app.get(f"{prefix}/health")
    def health():
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "llm_configured": settings.llm_configured,
        }

    return app


app = create_app()
