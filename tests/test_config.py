import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config import Config, settings
from src.constants import Environment


def test_env_example_documents_every_setting() -> None:
    example_path = Path(__file__).parents[1] / ".env.example"
    example = example_path.read_text(encoding="utf-8")
    documented = set(re.findall(r"^\s*#?\s*([A-Z][A-Z0-9_]*)=", example, re.MULTILINE))

    assert documented == set(Config.model_fields)


def test_tests_ignore_invalid_local_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text("CORS_ORIGINS=invalid-json\n", encoding="utf-8")

    config = Config.model_validate({})
    assert config.CORS_ORIGINS == settings.CORS_ORIGINS
    assert config.DATABASE_ASYNC_URL.startswith("sqlite+aiosqlite:///")


@pytest.mark.parametrize(
    ("environment", "origins", "allow_credentials", "origin_regex", "message"),
    [
        (Environment.TESTING, ("*",), True, None, "Wildcard CORS"),
        (Environment.PRODUCTION, ("*",), False, None, "Wildcard CORS"),
        (Environment.PRODUCTION, (), False, "https://.*", "CORS_ORIGINS_REGEX"),
    ],
    ids=("credentials", "deployed-wildcard", "deployed-regex"),
)
def test_config_rejects_invalid_cors(
    environment: Environment,
    origins: tuple[str, ...],
    allow_credentials: bool,
    origin_regex: str | None,
    message: str,
) -> None:
    with pytest.raises(ValueError, match=message):
        Config.model_validate(
            {
                "ENVIRONMENT": environment,
                "CORS_ORIGINS": origins,
                "CORS_ALLOW_CREDENTIALS": allow_credentials,
                "CORS_ORIGINS_REGEX": origin_regex,
            }
        )


def test_sentry_dsn_is_optional_and_validated() -> None:
    assert settings.SENTRY_DSN is None

    dsn = "https://public@example.ingest.sentry.io/1"
    assert str(Config.model_validate({"SENTRY_DSN": dsn}).SENTRY_DSN) == dsn


@pytest.mark.parametrize(
    "dsn",
    ("https://example.invalid/1", "https://example-key@example.invalid/project-id"),
)
def test_invalid_sentry_dsn_fails_before_sdk_initialization(dsn: str) -> None:
    with pytest.raises(ValidationError, match="SENTRY_DSN") as exc:
        Config.model_validate({"SENTRY_DSN": dsn})
    assert "example-key" not in str(exc.value)


@pytest.mark.parametrize(
    "root_path", ("v1", "/v1/", "/v1//items", "/v 1", "/gateway?x", "/a#b", "/a\\b", "/a/..")
)
def test_config_rejects_invalid_root_path(root_path: str) -> None:
    with pytest.raises(ValidationError, match="ROOT_PATH"):
        Config.model_validate({"ROOT_PATH": root_path})


def test_environment_must_be_selected_explicitly(monkeypatch: pytest.MonkeyPatch) -> None:
    assert settings.ENVIRONMENT is Environment.TESTING
    monkeypatch.delenv("ENVIRONMENT")

    with pytest.raises(ValidationError, match="ENVIRONMENT"):
        Config.model_validate({})


@pytest.mark.parametrize(
    "database_url",
    (
        "sqlite:///./db.sqlite3",
        "sqlite+aiosqlite:///:memory:",
        "sqlite+aiosqlite://localhost/db.sqlite3",
        "sqlite+aiosqlite:///./db.sqlite3?",
        "sqlite+aiosqlite:///./db.sqlite3#fragment",
        "sqlite+aiosqlite://user:password@/db.sqlite3",
        "sqlite+aiosqlite:///",
        "postgresql+asyncpg:///app",
        "postgresql+asyncpg://localhost",
        "postgresql+asyncpg://localhost:not-a-port/app",
        "postgresql+asyncpg://localhost:65536/app",
        "postgresql+asyncpg://localhost/app?host=other.invalid",
        "postgresql+asyncpg://localhost/app?port=70000",
        "postgresql+asyncpg://localhost/app?database=other",
        "postgresql+asyncpg://localhost/app?dsn=other",
        "postgresql+asyncpg://localhost/app?sslmode=require",
        "postgresql+asyncpg://localhost/app?ssl=unknown",
        "postgresql+asyncpg://localhost/app?ssl=disable&ssl=require",
        "postgresql+asyncpg://localhost/app?command_timeout=0",
        "postgresql+asyncpg://localhost/app?target_session_attrs=unknown",
        "postgresql+asyncpg://localhost/app?prepared_statement_cache_size=-1",
        "not-a-url",
    ),
)
def test_config_rejects_unsupported_database_url(database_url: str) -> None:
    with pytest.raises(ValidationError, match="DATABASE_ASYNC_URL"):
        Config.model_validate({"DATABASE_ASYNC_URL": database_url})


def test_config_errors_hide_database_credentials() -> None:
    unsafe_url = "postgresql://u:pw123@x/d"

    with pytest.raises(ValidationError, match="DATABASE_ASYNC_URL") as exc_info:
        Config.model_validate({"DATABASE_ASYNC_URL": unsafe_url})

    assert "pw123" not in str(exc_info.value)


def test_config_repr_hides_connection_secrets() -> None:
    config = Config.model_validate(
        {
            "DATABASE_ASYNC_URL": "postgresql+asyncpg://user:example-only@localhost/app",
            "SENTRY_DSN": "https://example-key@example.invalid/1",
        }
    )

    assert "example-only" not in repr(config)
    assert "example-key" not in repr(config)


def test_database_pool_ttl_must_be_positive() -> None:
    with pytest.raises(ValidationError, match="DATABASE_POOL_TTL"):
        Config.model_validate({"DATABASE_POOL_TTL": 0})


def test_config_normalizes_cors_origins() -> None:
    config = Config.model_validate(
        {
            "CORS_ORIGINS": (
                "HTTPS://EXAMPLE.COM/",
                "https://example.com:443",
                "http://[::1]:8000/",
            )
        }
    )

    assert config.CORS_ORIGINS == ("https://example.com", "http://[::1]:8000")


@pytest.mark.parametrize(
    "origin",
    (
        "ftp://example.com",
        "https://user:password@example.com",
        "https://example.com/path",
        "https://example.com/path/..",
        "https://example.com/%2e",
        "https:example.com",
        "https://*.example.com",
        "https://example.com?query=value",
        "https://example.com#fragment",
    ),
)
def test_config_rejects_invalid_cors_origin(origin: str) -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        Config.model_validate({"CORS_ORIGINS": (origin,)})


@pytest.mark.parametrize("header", ("", "X-中文", "X Bad", "X:Bad", "X\nBad"))
def test_config_checks_cors_header_names(header: str) -> None:
    with pytest.raises(ValidationError, match="CORS_HEADERS"):
        Config.model_validate({"CORS_HEADERS": (header,)})


def test_config_accepts_custom_headers_and_proxy_prefix() -> None:
    headers = ("X-Trace_ID", "X-Client.Version")
    config = Config.model_validate({"CORS_HEADERS": headers, "ROOT_PATH": "/gateway/api-v1"})
    assert config.CORS_HEADERS == headers
    assert config.ROOT_PATH == "/gateway/api-v1"


@pytest.mark.parametrize(
    "database_url",
    (
        "sqlite+aiosqlite:///../data/数据库 with spaces.db",
        "sqlite+aiosqlite:////tmp/link/../app.db",
        "postgresql+asyncpg://app:sample%40value@localhost/app",
        "postgresql+asyncpg://localhost:5432/app?ssl=require&prepared_statement_cache_size=0",
        "postgresql+asyncpg://localhost/app?command_timeout=2.5&target_session_attrs=primary",
    ),
)
def test_database_url_preserves_driver_path(database_url: str) -> None:
    config = Config.model_validate({"DATABASE_ASYNC_URL": database_url})

    assert config.DATABASE_ASYNC_URL == database_url


def test_empty_environment_values_override_dotenv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / ".env").write_text(
        "SENTRY_DSN=https://public@example.invalid/1\n"
        "ROOT_PATH=/local-only\n"
        "CORS_ORIGINS_REGEX=^https://local.invalid$\n",
        encoding="utf-8",
    )
    for field in ("SENTRY_DSN", "ROOT_PATH", "CORS_ORIGINS_REGEX"):
        monkeypatch.setenv(field, "")

    config = Config(_env_file=tmp_path / ".env")  # pyright: ignore[reportCallIssue]

    assert config.SENTRY_DSN is None
    assert config.ROOT_PATH == ""
    assert config.CORS_ORIGINS_REGEX is None


@pytest.mark.parametrize("field", ("ENVIRONMENT", "DATABASE_ASYNC_URL", "DATABASE_POOL_SIZE"))
def test_empty_required_or_numeric_setting_does_not_fall_back(
    field: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / ".env").write_text(
        "ENVIRONMENT=LOCAL\n"
        "DATABASE_ASYNC_URL=sqlite+aiosqlite:///local.db\n"
        "DATABASE_POOL_SIZE=16\n",
        encoding="utf-8",
    )
    monkeypatch.setenv(field, "")

    with pytest.raises(ValidationError, match=field):
        Config(_env_file=tmp_path / ".env")  # pyright: ignore[reportCallIssue]
