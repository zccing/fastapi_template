"""测试环境的统一配置。

测试进程使用本地虚拟配置，避免依赖开发机上的真实数据库或外部服务环境。
"""

import os
from collections.abc import AsyncIterator
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

_database_dir = TemporaryDirectory(prefix="fastapi-test-")
TEST_ENVIRONMENT: Final[dict[str, str]] = {
    "DATABASE_ASYNC_URL": f"sqlite+aiosqlite:///{Path(_database_dir.name) / 'app.db'}",
    "DATABASE_POOL_SIZE": "16",
    "DATABASE_POOL_TTL": "1200",
    "DATABASE_POOL_PRE_PING": "true",
    "ENVIRONMENT": "TESTING",
    "SENTRY_DSN": "",
    "CORS_ORIGINS": '["http://localhost:3000"]',
    "CORS_ORIGINS_REGEX": "",
    "CORS_HEADERS": '["Content-Type", "Authorization", "X-API-Key"]',
    "CORS_ALLOW_CREDENTIALS": "false",
    "APP_VERSION": "0.1.0-test",
    "ROOT_PATH": "",
}


def pytest_configure(config: pytest.Config) -> None:
    """确保新增应用配置时必须同步提供隔离的测试值。"""

    config.add_cleanup(_database_dir.cleanup)
    # Pydantic 默认忽略大小写，不能让同名的小写变量覆盖测试配置。
    for key in tuple(os.environ):
        if key.upper() in TEST_ENVIRONMENT and key not in TEST_ENVIRONMENT:
            del os.environ[key]
    os.environ.update(TEST_ENVIRONMENT)
    # 首次导入会立即创建 settings，在空目录中完成，避免解析本机 .env。
    with chdir(_database_dir.name):
        from src.config import Config, CustomBaseSettings

    # Pydantic 为子类复制配置，后续实例和新增的领域配置都应禁用默认文件。
    CustomBaseSettings.model_config["env_file"] = Config.model_config["env_file"] = None

    if set(TEST_ENVIRONMENT) != set(Config.model_fields):
        raise pytest.UsageError("TEST_ENVIRONMENT must override every Config field")


@pytest.fixture(params=("sqlite", "postgres"))
async def database_engine(
    request: pytest.FixtureRequest, tmp_path: Path
) -> AsyncIterator[AsyncEngine]:
    """使用应用引擎配置验证两个后端；PostgreSQL 只使用显式指定的测试库。"""

    from src.config import Config
    from src.constants import Environment
    from src.database import create_database_engine

    if request.param == "postgres":
        database_url = os.environ.get("TEST_POSTGRES_URL")
        if not database_url:
            pytest.skip("Set TEST_POSTGRES_URL to a disposable PostgreSQL database")
        if not database_url.startswith("postgresql+asyncpg://"):
            raise pytest.UsageError("TEST_POSTGRES_URL must use postgresql+asyncpg")
    else:
        database_url = f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"

    engine = create_database_engine(
        Config(DATABASE_ASYNC_URL=database_url, ENVIRONMENT=Environment.TESTING)
    )
    try:
        yield engine
    finally:
        await engine.dispose()


@pytest.fixture
async def db_session(
    database_engine: AsyncEngine, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[AsyncSession]:
    """测试与每个串行请求各用独立 Session，共享可回滚的外层事务。"""

    from src.database import get_db_session
    from src.main import app
    from src.models import Base

    async with database_engine.connect() as connection:
        # 外层事务由连接关闭时回滚。不要用 engine.begin()，它在正常退出时提交。
        await connection.begin()
        # SQLite 默认不会为 DDL 或 SAVEPOINT 自动发出 BEGIN。
        if connection.dialect.name == "sqlite":
            await connection.exec_driver_sql("BEGIN")
        await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(
            connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )

        async def request_session() -> AsyncIterator[AsyncSession]:
            async with factory() as session:
                yield session

        monkeypatch.setitem(app.dependency_overrides, get_db_session, request_session)
        async with factory() as session:
            yield session


@pytest.fixture
async def client(db_session: AsyncSession) -> AsyncIterator[httpx.AsyncClient]:
    """使用 db_session 提供的数据库覆盖，显式管理应用生命周期。"""

    from src.main import app

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        yield client
