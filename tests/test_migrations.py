from pathlib import Path
from shutil import copyfile

import pytest
from alembic.config import Config
from sqlalchemy import Column, Table

from alembic import command
from src.config import settings
from src.models import Base, UTCDateTimeType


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
