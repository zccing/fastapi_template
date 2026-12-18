import sqlite3
from contextlib import closing
from importlib import import_module
from pathlib import Path
from shutil import copyfile

import pytest
from alembic.config import Config
from sqlalchemy import Column, Table

from alembic import command
from src.config import settings
from src.models import Base, UTCDateTimeType


def test_migrations_cover_application_models(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """从空库升级后，检查迁移是否覆盖应用加载的所有模型。"""
    # 导入路由引用的模型，避免漏写 alembic/env.py 中的导入时检查仍然通过。
    import_module("src.main")
    config = Config()
    config.set_main_option("script_location", "alembic")
    monkeypatch.setattr(
        settings, "DATABASE_ASYNC_URL", f"sqlite+aiosqlite:///{tmp_path / 'app.db'}"
    )
    command.upgrade(config, "head")
    command.check(config)


def test_sqlite_migration_rolls_back_invalid_foreign_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    versions = tmp_path / "versions"
    versions.mkdir()
    copyfile("alembic/env.py", tmp_path / "env.py")
    (versions / "invalid.py").write_text(
        """from alembic import op
revision = "invalid"
down_revision = None

def upgrade():
    op.execute("CREATE TABLE parent (id INTEGER PRIMARY KEY)")
    op.execute("CREATE TABLE child (parent_id INTEGER REFERENCES parent(id))")
    op.execute("INSERT INTO child VALUES (1)")
""",
        encoding="utf-8",
    )
    config = Config()
    config.set_main_option("script_location", str(tmp_path))
    database = tmp_path / "invalid.db"
    monkeypatch.setattr(settings, "DATABASE_ASYNC_URL", f"sqlite+aiosqlite:///{database}")
    with pytest.raises(RuntimeError, match="foreign key"):
        command.upgrade(config, "head")

    with closing(sqlite3.connect(database)) as connection:
        tables = connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
        assert tables.fetchall() == []


def test_generated_utc_column_uses_standalone_sqlalchemy_type(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """用真实迁移环境生成脚本，防止以后把应用类型路径写进历史 revision。"""
    (tmp_path / "versions").mkdir()
    for filename in ("env.py", "script.py.mako"):
        copyfile(Path("alembic") / filename, tmp_path / filename)
    config = Config()
    config.set_main_option("script_location", str(tmp_path))
    monkeypatch.setattr(
        settings, "DATABASE_ASYNC_URL", f"sqlite+aiosqlite:///{tmp_path / 'test.db'}"
    )

    table = Table("template_test_time", Base.metadata, Column("created_at", UTCDateTimeType()))
    try:
        command.revision(config, message="create time table", autogenerate=True)
        (revision,) = (tmp_path / "versions").glob("*.py")
        script = revision.read_text(encoding="utf-8")
        assert "sa.DateTime()" in script
        assert "UTCDateTimeType" not in script
        command.upgrade(config, "head")
    finally:
        Base.metadata.remove(table)


def test_revisions_with_the_same_message_have_unique_filenames(tmp_path: Path) -> None:
    """生成不访问数据库的空 revision，避免同日同名迁移互相覆盖。"""

    migrations = tmp_path / "alembic"
    (migrations / "versions").mkdir(parents=True)
    copyfile("alembic/script.py.mako", migrations / "script.py.mako")
    config = Config("alembic.ini")
    config.set_main_option("script_location", str(migrations))

    for rev_id in ("first", "second"):
        command.revision(config, message="update item", rev_id=rev_id)

    names = [path.stem for path in (migrations / "versions").glob("*.py")]
    assert len(names) == 2
    assert any("first" in name for name in names)
    assert any("second" in name for name in names)
