---
name: fastapi-best-practices
description: FastAPI production conventions — domain-first structure, thin HTTP adapters, Pydantic contracts, Annotated parameters, dependency lifecycles, async I/O boundaries, streaming, SQL-first persistence, Alembic migrations, async testing. Use when creating, reviewing, or refactoring FastAPI endpoints, schemas, dependencies, services, streaming handlers, or tests.
---

# FastAPI Best Practices

## Architecture

**Domain-first**: one package per bounded context.

```text
src/
├── {domain}/           # auth/, posts/, billing/…
│   ├── router.py       # HTTP adapter
│   ├── schemas.py      # Pydantic DTOs
│   ├── models.py       # ORM models
│   ├── service.py      # application service / use cases
│   ├── dependencies.py # request-scoped dependency graph
│   ├── repository.py   # optional persistence boundary
│   ├── config.py       # domain BaseSettings
│   ├── constants.py    # constants / error codes
│   ├── exceptions.py   # domain exceptions
│   └── utils.py        # pure helpers
├── config.py           # global settings
├── models.py           # shared bases / mixins
├── exceptions.py       # global exceptions
├── database.py         # async engine / session factory
└── main.py             # app factory / lifespan / router wiring
```

- Co-locate by domain, never by technical layer — no global layer-first `crud.py`/`schemas.py`/`services.py`.
- Layering: dependencies (guards, resolved pre-handler) → router → service → domain logic → repository. Domain logic stays FastAPI-free; DB access stays out of routers.
- `repository.py` only where it clarifies the persistence boundary.
- Cross-domain imports are explicit:

```python
from src.auth import service as auth_service
from src.posts import constants as post_constants
```

## App Assembly

`main.py` is the **composition root**: `FastAPI(...)`, lifespan, middleware, exception handlers, router registration, health/readiness. No business logic, queries, or startup side effects; app factory when tests or deployments need isolated instances. Protocol-level cross-cutting (CORS, timing, correlation IDs) in middleware; authn/authz and request-scoped guards in dependencies.

## Routers

Routers are **HTTP adapters**: path/method, `status_code`, `response_model`, dependencies, DTO in/out, one service call. Inline SQL, SDK calls, transaction choreography, and large transformations → service (or repository); authz guards → dependencies.

```python
CurrentUserDep = Annotated[User, Depends(get_current_user)]


@router.post("", response_model=PostResponse, status_code=201)
async def create_post(payload: PostCreate, user: CurrentUserDep):
    return await post_service.create(payload, actor=user)
```

Use `Annotated` for FastAPI parameter metadata (`Path`, `Query`, `Header`, `Cookie`, `Body`, `Depends`); define reusable aliases for shared dependencies. Declare `prefix`, `tags`, shared `dependencies`, and default `responses` on `APIRouter`; `include_router()` mounts only.

## Pydantic

Pydantic is the **contract layer**. One schema per boundary — `UserCreate`, `UserUpdate`, `UserResponse`, `UserInternal`, `UserQuery` — never reused across trust boundaries just because fields overlap. Shared `BaseModel` only for global serialization config.

```python
class UserCreate(BaseModel):
    username: str = Field(min_length=1, max_length=128)
    email: EmailStr
    age: int = Field(ge=18)
```

- Constrained types and declarative validation; DB/network/stateful checks live in dependencies, not validators.
- Required = no default; optional = `T | None = None` — never `Field(ge=18, default=None)`; constraints via `Annotated`/`Field`, never `...`.
- Validator messages reach the client as 422 detail; keep them non-sensitive.
- Response schemas are the field-leakage guard.

## Settings

Typed `pydantic-settings` split by ownership — `src/config.py` for infra, `{domain}/config.py` per domain — never a monolithic `Settings`, never `os.getenv`. Environment differences are settings, not module branching. Secrets stay out of source.

## Dependencies

Dependencies are the **request-scoped DI graph**, not just injection: authn/authz, current user, DB session, external clients, query params/pagination, resource lookup, ownership checks, feature flags, idempotency keys.

Compose small units:

```text
token → current_user → active_user → authorized_user
post_id → existing_post → owned_post
```

- Chain dependencies instead of duplicating guards; share them across routes by using the same path-variable name.
- Results are cached per request; `use_cache=False` only deliberately.
- Use `yield` dependencies for lifecycle-managed resources; teardown in `finally`. Default `scope="request"` exits after the response is sent (streaming-safe); `scope="function"` exits before — only when the resource is unused after the handler.
- Prefer `async def` dependencies — sync deps burn threadpool threads.
- `Depends` is not a service locator for ordinary function calls.

## Async Boundary

**Async-first** request paths:

```text
async I/O   → await
sync I/O    → def route; inside async, run_in_threadpool
CPU-bound   → worker process / queue
durable job → queue
```

- No blocking I/O in `async def` — it blocks the event loop for every request.
- Native async clients; wrap unavoidable sync SDKs:

```python
result = await run_in_threadpool(sync_client.call, arg)
```

- Async does not parallelize CPU work.

## Streaming

SSE → `response_class=EventSourceResponse` + `yield`. JSONL → generator endpoint returning `AsyncIterable[T]` (FastAPI streams each item as a JSON line). Bytes → `response_class=StreamingResponse` + `yield`; sync file reads use a sync `def` handler. Declare yielded/return types; never buffer the full payload.

```python
from collections.abc import AsyncIterable

from fastapi.sse import EventSourceResponse, ServerSentEvent


@router.get("/events", response_class=EventSourceResponse)
async def stream_events() -> AsyncIterable[ServerSentEvent]:
    yield ServerSentEvent(data={"status": "started"}, event="status")
```

## Persistence

**SQL-first, Python-second**: push filtering, joins, ordering, pagination, aggregation, projection, and JSON aggregation into the query. No Python-side materialization of large result sets, no N+1, no lazy I/O during serialization.

- SQLAlchemy 2.x async primitives: `AsyncEngine`, `AsyncSession`, `async_sessionmaker`, `select()`.
- Session lifecycle is request-scoped.

## Transactions

The use case owns the transaction: commit/rollback in the service, never in low-level helpers. One use case, one transaction; unrelated mutations separated. External side effects stay outside the DB transaction — outbox/event pattern when they must be reliable.

## DB Naming

`lower_snake_case`, singular tables, `<resource>_id`, `<name>_at` (datetime), `<name>_date` (date); prefix related tables (`payment_account`, `payment_invoice`). Deterministic index/constraint names via `MetaData(naming_convention=...)` — review generated names before migration.

## Migrations

Alembic migrations are deployment artifacts: deterministic, reversible where practical, descriptive revision names, no runtime-dependent logic. Never trust autogenerate — review for table/column drops, nullable changes, type coercions, index/constraint removal, default changes, backfill and lock risk.

## API Design

Resource-oriented REST: nouns, consistent path params, semantic status codes, `PATCH` for partial updates, `204` for empty deletes. Nesting only for ownership/scope; action endpoints only when resource semantics fail.

## Response Contract

Public endpoints declare explicit contracts with a return type annotation or `response_model`, documented error `responses`, and envelope models when pagination/meta require them. Prefer a return type annotation; use `response_model` when the public schema differs from the internal return type or explicit filtering is required. If both are declared, `response_model` takes precedence. Let FastAPI serialize compatible data; avoid redundant manual DTO construction.

## Exceptions

Domain exceptions (`PostNotFound`, `UserNotOwner`, `QuotaExceeded`) raised in services/dependencies, mapped to HTTP at the adapter boundary. No `HTTPException` in domain/application logic. Stable error codes, intentional client messages, no internals leaked.

## Background Work

`BackgroundTasks` = best-effort in-process side effects only (telemetry, fire-and-forget cache refresh, non-critical notification): no retry, dies with the worker. If losing the task would page someone, use a queue/worker — needed for retry, scheduling, long-running, CPU-heavy, rate-limited, observable, or transactionally coupled work. Background jobs create and close their own sessions/clients; never pass request-scoped resources into them.

## OpenAPI

OpenAPI is the public contract: `response_model`, `status_code`, `summary`, `tags`, alternate `responses`. Hide docs by environment (`openapi_url=None`), never as a security measure.

## Security

- Authn before authz; ownership checks in dependencies/services; never trust client-supplied identity.
- JWT via PyJWT, not the unmaintained `python-jose`.
- Secrets in settings/secret manager; least-privilege external credentials.
- Validate file uploads; constrain CORS deliberately; no stack traces to clients.

## Observability

Wire structured logs, request/correlation IDs, health + readiness checks, metrics, tracing, slow-query visibility. Log domain events, not noisy internals; never secrets, tokens, or PII.

## Testing

Async test client from day one:

```python
from httpx import ASGITransport, AsyncClient

transport = ASGITransport(app=app)
async with AsyncClient(transport=transport, base_url="http://test") as client:
    response = await client.get("/posts")
```

Mirror domains (`tests/auth/`, `tests/posts/`, shared `conftest.py`). Boundaries: schemas → validation contract, dependencies → request rules, services → invariants, repositories → SQL behavior, routers → HTTP contract.

- Integration tests hit a real DB; override only auth/external services:

```python
app.dependency_overrides[get_current_user] = fake_current_user
```

- Prefer dependency overrides over monkeypatching; clear them per test.
- Test failure contracts, not only happy paths; authz separately from authn.

## Tooling

Repo config is the source of truth; no new tooling without repo signal, no reformatting unrelated files. Default: `ruff check .`, `ruff format --check .`, `pytest`.

## Completion Gate

Work is done only when every applicable gate passes:

```text
[ ] Domain-first placement
[ ] Thin HTTP adapter
[ ] Explicit request/response DTOs
[ ] No sensitive response leakage
[ ] Stateful validation outside Pydantic
[ ] Composable dependency graph
[ ] Intentional dependency caching
[ ] No blocking I/O on event loop
[ ] CPU-heavy work offloaded
[ ] Clear authn/authz boundary
[ ] SQL-first data access
[ ] Explicit transaction ownership
[ ] No obvious N+1 path
[ ] Reviewed migration behavior
[ ] Stable error contract
[ ] Accurate OpenAPI contract
[ ] Async tests for async paths
[ ] Dependency overrides isolated
[ ] Observability preserved
[ ] Repo lint/test commands pass
```

A skipped gate needs a recorded repository-specific reason.
