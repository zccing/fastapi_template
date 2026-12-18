"""在线迁移使用临时异步引擎，离线模式只生成 SQL。"""

import asyncio
from logging.config import fileConfig
from typing import Literal

from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context
from src.config import settings
from src.models import Base, UTCDateTimeType

# 在这里显式注册领域模型，例如 from src.items.models import Item as Item。

if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name)


def render_item(kind: str, obj: object, _context: object) -> str | Literal[False]:
    """历史迁移只引用 SQLAlchemy 类型，避免依赖应用代码。"""
    if kind == "type" and isinstance(obj, UTCDateTimeType):
        return "sa.DateTime()"
    return False


def run_migrations(connection: Connection | None = None) -> None:
    offline = connection is None
    context.configure(
        connection=connection,
        url=settings.DATABASE_ASYNC_URL if offline else None,
        target_metadata=Base.metadata,
        compare_type=True,
        compare_server_default=True,
        render_as_batch=True,
        render_item=render_item,
        literal_binds=offline,
        dialect_opts={"paramstyle": "named"} if offline else None,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    engine = create_async_engine(settings.DATABASE_ASYNC_URL, poolclass=pool.NullPool)
    try:
        async with engine.connect() as connection:
            if connection.dialect.name != "sqlite":
                await connection.run_sync(run_migrations)
                return

            # SQLite 批量改表需要临时重建表。显式 BEGIN 让 DDL、数据和版本号一起回滚，
            # 在提交前统一检查外键，避免重建过程中误触发级联删除。
            async with connection.begin():
                await connection.exec_driver_sql("BEGIN")
                await connection.run_sync(run_migrations)
                violation = await connection.exec_driver_sql(
                    "SELECT 1 FROM pragma_foreign_key_check LIMIT 1"
                )
                if violation.first() is not None:
                    raise RuntimeError("SQLite foreign key check failed")
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_migrations()
else:
    asyncio.run(run_online())
