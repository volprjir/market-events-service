from fastapi import FastAPI

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.limiter import setup_rate_limiting
from app.core.middleware import setup_middleware
from app.api.router import router

settings = get_settings()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_title,
        version=settings.app_version,
        docs_url="/api/v1/docs",
        redoc_url="/api/v1/redoc",
        openapi_url="/api/v1/openapi.json",
    )

    setup_middleware(app)
    setup_rate_limiting(app)
    register_exception_handlers(app)
    app.include_router(router)
    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.env == "development",
        workers=settings.workers,
        log_level=settings.log_level.lower(),
    )
