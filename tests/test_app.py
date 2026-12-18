from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import AsyncSession

from src import database
from src.config import Config, settings
from src.constants import Environment
from src.exceptions import BadRequest, DomainError, NotFound, PermissionDenied
from src.main import app, create_app


def http_client(application: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url="http://test")


@pytest.mark.parametrize(
    ("error", "status_code", "code", "message"),
    [
        (DomainError(), 500, "server_error", "Server error"),
        (BadRequest(), 400, "bad_request", "Bad request"),
        (BadRequest(detail="Invalid state"), 400, "bad_request", "Invalid state"),
        (PermissionDenied(), 403, "permission_denied", "Permission denied"),
        (NotFound(), 404, "not_found", "Resource not found"),
    ],
)
async def test_shared_errors_have_stable_codes(
    error: DomainError, status_code: int, code: str, message: str
) -> None:
    application = create_app(settings)

    async def example() -> None:
        raise error

    application.add_api_route("/example", example)
    async with http_client(application) as client:
        response = await client.get("/example")
    assert response.status_code == status_code
    assert response.json() == {"detail": {"code": code, "message": message}}


async def test_domain_error_inherits_status_and_hides_cause() -> None:
    class ItemNotFound(NotFound):
        CODE = "item_not_found"
        DETAIL = "Item not found"

    application = create_app(settings)

    async def read_item(item_id: int) -> None:
        raise ItemNotFound(headers={"Cache-Control": "no-store"}) from ValueError("internal")

    application.add_api_route("/items/{item_id}", read_item)
    async with http_client(application) as client:
        missing = await client.get("/items/1")
        invalid = await client.get("/items/invalid")
        unknown = await client.get("/unknown")

    assert missing.status_code == 404
    assert missing.headers["cache-control"] == "no-store"
    assert missing.json() == {"detail": {"code": "item_not_found", "message": "Item not found"}}
    assert invalid.status_code == 422
    assert isinstance(invalid.json()["detail"], list)
    assert unknown.status_code == 404
    assert isinstance(unknown.json()["detail"], str)


async def test_ready_allows_configured_origin_only(client: httpx.AsyncClient) -> None:
    response = await client.get(
        "/ready",
        headers={"Origin": "http://localhost:3000"},
    )
    denied = await client.get(
        "/ready",
        headers={"Origin": "https://evil.example"},
    )

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert "/ready" not in app.openapi()["paths"]
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "access-control-allow-origin" not in denied.headers


async def test_cors_allows_head_preflight() -> None:
    async with http_client(app) as client:
        response = await client.options(
            "/ready",
            headers={
                "Origin": "http://localhost:3000",
                "Access-Control-Request-Method": "HEAD",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert "HEAD" in response.headers["access-control-allow-methods"]


@pytest.mark.parametrize("error", (ConnectionError, TimeoutError))
async def test_readiness_returns_503_on_database_failure(error: type[OSError]) -> None:
    session = AsyncMock(spec=AsyncSession)
    session.scalar.side_effect = error("internal database error")

    async def unavailable() -> AsyncSession:
        return session

    application = create_app(settings)
    application.dependency_overrides[database.get_db_session] = unavailable
    async with http_client(application) as client:
        response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}


async def test_lifespan_disposes_engine_even_on_failure() -> None:
    disposed: list[Engine] = []
    record_disposal = disposed.append
    event.listen(database.engine.sync_engine, "engine_disposed", record_disposal)
    try:
        with pytest.raises(RuntimeError, match="application failure"):
            async with app.router.lifespan_context(app):
                raise RuntimeError("application failure")
    finally:
        event.remove(database.engine.sync_engine, "engine_disposed", record_disposal)

    assert disposed == [database.engine.sync_engine]


@pytest.mark.parametrize("environment", tuple(Environment))
async def test_documentation_follows_environment(environment: Environment) -> None:
    config = Config.model_validate({"ENVIRONMENT": environment, "ROOT_PATH": "/gateway/api"})
    application = create_app(config)
    assert application.root_path == "/gateway/api"
    assert not application.debug

    expected = 404 if environment is Environment.PRODUCTION else 200
    async with http_client(application) as client:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert (await client.get(path)).status_code == expected
