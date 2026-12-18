from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import get_args

import pytest
from sqlalchemy import Column, Index, Integer, MetaData, Table, insert, select, text
from sqlalchemy.exc import DBAPIError, StatementError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

import src.database as database
from src.config import Config
from src.constants import Environment
from src.models import Base, UTCDateTimeType
from src.schemas import CustomModel, UTCDateTime


@asynccontextmanager
async def temporary_table(engine: AsyncEngine, table: Table) -> AsyncGenerator[None]:
    """同名表存在时直接失败，只有本次建表成功才负责清理。"""
    async with engine.begin() as connection:
        await connection.run_sync(table.create, checkfirst=False)
    try:
        yield
    finally:
        async with engine.begin() as connection:
            await connection.run_sync(table.drop)


async def test_temporary_table_refuses_existing_table(database_engine: AsyncEngine) -> None:
    table = Table("template_test_collision", MetaData(), Column("id", Integer, primary_key=True))
    async with temporary_table(database_engine, table):
        async with database_engine.begin() as connection:
            await connection.execute(insert(table).values(id=1))

        with pytest.raises(DBAPIError):
            async with temporary_table(database_engine, table):
                pytest.fail("Existing table was reused")

        async with database_engine.connect() as connection:
            assert await connection.scalar(select(table.c.id)) == 1


def test_indexes_sharing_first_column_have_distinct_names() -> None:
    table = Table(
        "item",
        MetaData(naming_convention=Base.metadata.naming_convention),
        Column("owner_id", Integer),
        Column("category", Integer),
    )
    assert Index(None, table.c.owner_id).name == "item_owner_id_idx"
    assert Index(None, table.c.owner_id, table.c.category).name == "item_owner_id_category_idx"


async def test_utc_column_round_trip(database_engine: AsyncEngine) -> None:
    class Response(CustomModel):
        created_at: UTCDateTime

    table = Table("template_test_time", MetaData(), Column("created_at", UTCDateTimeType()))
    original = datetime.fromisoformat("2026-01-01T01:00:00.123456+08:00")
    async with temporary_table(database_engine, table):
        async with database_engine.begin() as connection:
            await connection.execute(insert(table).values(created_at=original))

        async with database_engine.connect() as connection:
            value = await connection.scalar(select(table.c.created_at))
            response = Response.model_validate({"created_at": value})
            assert response.model_dump(mode="json") == {"created_at": "2025-12-31T17:00:00.123456Z"}
            with pytest.raises(StatementError, match="timezone"):
                await connection.execute(insert(table).values(created_at=datetime(2026, 1, 1)))


async def test_db_session_commit_is_explicit_and_uncommitted_changes_roll_back(
    database_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert get_args(database.DBSession)[1].scope == "function"

    session_factory = async_sessionmaker(database_engine, expire_on_commit=False)
    monkeypatch.setattr(database, "SessionFactory", session_factory)
    table = Table("template_test_item", MetaData(), Column("id", Integer, primary_key=True))

    async with temporary_table(database_engine, table):
        dependency_context = asynccontextmanager(database.get_db_session)
        async with dependency_context() as session:
            await session.execute(insert(table).values(id=1))
            await session.commit()

        async with dependency_context() as session:
            await session.execute(insert(table).values(id=2))

        with pytest.raises(RuntimeError, match="rollback"):
            async with dependency_context() as session:
                await session.execute(insert(table).values(id=3))
                raise RuntimeError("rollback")

        async with session_factory() as session:
            assert (await session.scalars(select(table.c.id))).all() == [1]


async def test_sqlite_enables_foreign_keys_on_every_connection(tmp_path: Path) -> None:
    engine = database.create_database_engine(
        Config(
            DATABASE_ASYNC_URL=f"sqlite+aiosqlite:///{tmp_path / '数据库 with spaces.db'}",
            ENVIRONMENT=Environment.TESTING,
        )
    )
    try:
        async with engine.connect() as first, engine.connect() as second:
            assert await first.scalar(text("PRAGMA foreign_keys")) == 1
            assert await second.scalar(text("PRAGMA foreign_keys")) == 1
        assert (tmp_path / "数据库 with spaces.db").is_file()
    finally:
        await engine.dispose()
