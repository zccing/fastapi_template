---
name: fastapi-best-practices
description: Use when writing, reviewing, or refactoring FastAPI routes, schemas, dependencies, services, streaming, persistence, migrations, or tests.
---

# FastAPI Best Practices

## Structure

- Group code by domain in `src/{domain}/`. Keep shared infrastructure in `src/`. Import cross-domain modules explicitly, e.g. `from src.auth import service as auth_service`.
- Assemble lifespan, middleware, exception handlers, probes and routers in `main.py`. Keep queries and business logic in services. Use a repository only when it clarifies persistence.
- Use middleware for protocol concerns such as CORS and request IDs. Use dependencies for request guards and resource lookup. Keep domain logic independent of FastAPI.

## HTTP contracts

- Set prefix, tags, shared dependencies and common responses on `APIRouter`. Mount with `include_router()`. Use resource nouns, consistent path parameters, ownership-based nesting, PATCH for partial updates and 204 for empty deletes.
- Keep handlers to HTTP metadata, validated inputs, one service call and the response. Use `Annotated` for parameter metadata and reusable dependencies.
- Separate input, update, internal and response schemas across trust boundaries. Use constrained types or `Field`. Omit defaults for required fields and use `T | None = None` for optional nullable fields. Check mutable state in dependencies or services.
- Declare status, summary, success schema and alternate error responses in OpenAPI. Prefer a return type. Use `response_model` for filtering or a different public type. It takes precedence. Let FastAPI serialize the result.
- Raise domain errors in services or dependencies and map them to HTTP centrally. Keep error codes stable and messages safe to expose, including validation errors.

## Dependencies and work lifetime

- Compose and reuse async dependencies with matching path parameter names. Keep per-request caching unless a fresh result is intentional. Pass ordinary arguments to services.
- Release `yield` resources in `finally` or a context manager. Function scope ends before sending the response. Request scope lasts through delivery. Give streams and background jobs their own sessions and clients.
- Await async I/O. Use `def` for blocking handlers or `run_in_threadpool` for unavoidable sync calls inside async code. Offload CPU-heavy work to a process or worker.
- Stream incrementally with typed generators. Use `EventSourceResponse` for SSE, `AsyncIterable[T]` for JSONL and `StreamingResponse` for bytes. Use sync handlers for blocking file reads.
- Reserve `BackgroundTasks` for work that can be lost on worker exit. Use a queue for retries, scheduling, long jobs or rate limits.

## Persistence

- Use SQLAlchemy 2 async sessions and `select()`. Filter, join, project, paginate, sort and aggregate in SQL. Load response data up front to avoid N+1 queries and lazy I/O during serialization.
- Let the top-level service own commit and rollback for one use case. Separate unrelated mutations. Keep external effects outside the transaction. Use an outbox for reliable handoff.
- Use singular `lower_snake_case` tables, common prefixes for related tables, `<resource>_id`, `<name>_at` for timestamps and `<name>_date` for dates. Name constraints and indexes deterministically.
- Keep Alembic revisions self-contained, descriptive and reversible where practical. Review generated DDL for drops, type conversions, nullability, defaults, indexes, constraints, backfills and lock risks.

## Configuration and security

- Use typed Pydantic settings by owner in `src/config.py` or the domain package. Keep secrets outside source and grant external credentials minimal privileges.
- Authenticate before checking permissions and ownership. Derive identity from verified credentials. Use PyJWT for JWTs. Validate uploads and restrict CORS explicitly. Hiding OpenAPI does not enforce access control.
- Preserve structured logs, request IDs, probes, metrics, tracing and slow-query visibility. Keep secrets, tokens and personal data out of logs and internal errors out of responses.

## Verification

- Mirror domains in `tests/`. Test schema constraints, dependency guards, service invariants, SQL behavior and HTTP contracts at their respective boundaries. Include failure paths and test authentication separately from authorization.
- Use async HTTP clients and real test databases. Override auth or external services through isolated dependency overrides. Restore each changed entry after the test.
- Verify each applicable rule and run the repository's quality checks. Give a project-specific reason for any skipped rule or check. Use existing tools and leave unrelated formatting alone.
