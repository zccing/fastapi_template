"""组装 FastAPI 应用、探针和业务路由。"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import sentry_sdk
from fastapi import APIRouter, FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.cors import CORSMiddleware

from src.config import Config, settings
from src.database import DBSession, close_database, database_is_ready
from src.exceptions import BadRequest, DomainError, NotFound, PermissionDenied
from src.schemas import ErrorDetail, ErrorResponse

probes = APIRouter(include_in_schema=False)


@asynccontextmanager
async def lifespan(_application: FastAPI) -> AsyncGenerator[None]:
    try:
        yield
    finally:
        await close_database()


@probes.get("/ready")
async def readiness(session: DBSession, response: Response) -> dict[str, str]:
    if await database_is_ready(session):
        return {"status": "ok"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "unavailable"}


def _register_error(app: FastAPI, error: type[DomainError], status_code: int) -> None:
    """领域子类沿用父类的状态码，只向客户端返回公开字段。"""

    async def handle_error(_request: Request, exc: DomainError) -> JSONResponse:
        body = ErrorResponse(detail=ErrorDetail(code=exc.CODE, message=exc.detail))
        return JSONResponse(
            body.model_dump(mode="json"), status_code=status_code, headers=exc.headers
        )

    app.exception_handler(error)(handle_error)


def create_app(config: Config) -> FastAPI:
    """按配置组装 HTTP 层。数据库引擎和 Sentry 仍由进程共享。"""
    app = FastAPI(
        title="API",
        version=config.APP_VERSION,
        root_path=config.ROOT_PATH,
        openapi_url="/openapi.json" if config.ENVIRONMENT.is_debug else None,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_origin_regex=config.CORS_ORIGINS_REGEX,
        allow_credentials=config.CORS_ALLOW_CREDENTIALS,
        allow_methods=("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"),
        allow_headers=config.CORS_HEADERS,
    )
    _register_error(app, DomainError, status.HTTP_500_INTERNAL_SERVER_ERROR)
    _register_error(app, BadRequest, status.HTTP_400_BAD_REQUEST)
    _register_error(app, PermissionDenied, status.HTTP_403_FORBIDDEN)
    _register_error(app, NotFound, status.HTTP_404_NOT_FOUND)
    app.include_router(probes)
    return app


if settings.SENTRY_DSN:
    sentry_sdk.init(dsn=str(settings.SENTRY_DSN), environment=settings.ENVIRONMENT.value)

app = create_app(settings)
