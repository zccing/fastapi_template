"""从环境变量和工作目录的 .env 加载应用配置。"""

import re
from typing import Annotated, Literal, Self

from pydantic import AnyHttpUrl, BaseModel, Field, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sentry_sdk.utils import Dsn
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from src.constants import Environment

# HTTP 字段名只能使用 ASCII token 字符。
HeaderName = Annotated[str, Field(pattern=r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")]


class _PostgresOptions(BaseModel, extra="forbid", hide_input_in_errors=True):
    """只允许驱动能从 URL 读取且不会覆盖连接目标的参数。"""

    ssl: Literal["disable", "allow", "prefer", "require", "verify-ca", "verify-full"] | None = None
    command_timeout: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    prepared_statement_cache_size: str | None = Field(default=None, pattern=r"^[0-9]+$")
    target_session_attrs: (
        Literal["any", "primary", "standby", "prefer-standby", "read-write", "read-only"] | None
    ) = None


class CustomBaseSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_ignore_empty=False,
        extra="ignore",
        hide_input_in_errors=True,
    )


class Config(CustomBaseSettings):
    """应用配置。字段说明和示例见 .env.example。"""

    # SQLAlchemy 地址不是 HTTP URL；保留原始路径，尤其是 SQLite 的相对路径和文件名。
    DATABASE_ASYNC_URL: str = Field(repr=False)
    DATABASE_POOL_SIZE: int = Field(default=16, ge=1, le=256)
    DATABASE_POOL_TTL: int = Field(default=60 * 20, ge=1)  # 连接池回收时间（20 分钟）。
    DATABASE_POOL_PRE_PING: bool = True

    ENVIRONMENT: Environment
    SENTRY_DSN: AnyHttpUrl | None = Field(default=None, repr=False)

    CORS_ORIGINS: tuple[str, ...] = ()
    CORS_ORIGINS_REGEX: str | None = None
    CORS_HEADERS: tuple[HeaderName, ...] = ("Content-Type", "Authorization", "X-API-Key")
    CORS_ALLOW_CREDENTIALS: bool = False

    APP_VERSION: str = Field(default="0.1.0", min_length=1)
    ROOT_PATH: str = ""

    @field_validator("ROOT_PATH")
    @classmethod
    def validate_root_path(cls, value: str) -> str:
        if not value:
            return value
        if not value.startswith("/") or any(
            part in ("", ".", "..") or re.search(r"[\s?#\\]", part) for part in value[1:].split("/")
        ):
            raise ValueError("ROOT_PATH must be a path prefix without a trailing slash")
        return value

    @field_validator("DATABASE_ASYNC_URL")
    @classmethod
    def validate_database_url(cls, database_url: str) -> str:
        """按实际驱动的语法校验地址，不规范化或编码数据库路径。"""

        try:
            url = make_url(database_url)
        except ArgumentError, ValueError:
            raise ValueError("Invalid database URL") from None

        if url.drivername == "postgresql+asyncpg":
            if not url.host or any(char.isspace() for char in url.host):
                raise ValueError("PostgreSQL URL must include a host")
            if url.port is not None and not 0 < url.port <= 65535:
                raise ValueError("PostgreSQL port must be between 1 and 65535")
            if not url.database:
                raise ValueError("PostgreSQL URL must include a database")
            # SQLAlchemy 会用查询参数覆盖主机、端口等信息，并转发给 asyncpg。
            try:
                _PostgresOptions.model_validate(url.query)
            except ValidationError:
                raise ValueError("Invalid or unsupported PostgreSQL URL options") from None
        elif url.drivername == "sqlite+aiosqlite":
            authority = (url.username, url.password, url.host, url.port)
            if (
                any(part is not None for part in authority)
                or url.database in (None, "", ":memory:")
                or "?" in database_url
                or "#" in database_url
            ):
                raise ValueError(
                    "SQLite URL must reference a file without authority, query, or fragment"
                )
        else:
            raise ValueError("Database driver must be postgresql+asyncpg or sqlite+aiosqlite")

        return database_url

    @field_validator("SENTRY_DSN", "CORS_ORIGINS_REGEX", mode="before")
    @classmethod
    def empty_optional_setting(cls, value: object) -> object:
        """显式空值关闭可选能力，不能回退到 .env 中的旧值。"""

        return None if value == "" else value

    @field_validator("SENTRY_DSN")
    @classmethod
    def validate_sentry_dsn(cls, value: AnyHttpUrl | None) -> AnyHttpUrl | None:
        """按 SDK 的规则解析公钥和项目编号，不初始化客户端或暴露原始值。"""

        if value is not None:
            try:
                Dsn(str(value))
            except ValueError:
                raise ValueError("Invalid Sentry DSN") from None
        return value

    @field_validator("CORS_ORIGINS")
    @classmethod
    def normalize_cors_origins(cls, origins: tuple[str, ...]) -> tuple[str, ...]:
        """校验并规范化浏览器 Origin 白名单。"""

        normalized: list[str] = []
        for origin in origins:
            if origin == "*":
                normalized.append(origin)
                continue

            # AnyHttpUrl 会先消解 /.. 等路径，必须先检查原始输入。
            if not re.fullmatch(r"https?://[^/\\?#@*\s]+/?", origin, re.IGNORECASE):
                raise ValueError("CORS origin must contain only scheme, host, and optional port")
            url = AnyHttpUrl(origin)
            normalized.append(str(url).removesuffix("/"))

        return tuple(dict.fromkeys(normalized))

    @model_validator(mode="after")
    def validate_runtime_config(self) -> Self:
        if "*" in self.CORS_ORIGINS:
            if self.CORS_ALLOW_CREDENTIALS:
                raise ValueError("Wildcard CORS cannot be used with credentials")
            if self.ENVIRONMENT.is_deployed:
                raise ValueError("Wildcard CORS is not allowed in deployed environments")

        if self.CORS_ORIGINS_REGEX:
            try:
                re.compile(self.CORS_ORIGINS_REGEX)
            except re.error as exc:
                raise ValueError("CORS_ORIGINS_REGEX is invalid") from exc

            if self.ENVIRONMENT.is_deployed:
                raise ValueError("CORS_ORIGINS_REGEX is not allowed in deployed environments")

        return self


# BaseSettings 会从环境变量或 .env 提供必填值，静态分析器无法识别该运行时行为。
settings = Config()  # pyright: ignore[reportCallIssue]
