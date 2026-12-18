"""SQLAlchemy ORM 模型的共享声明式基类。"""

from datetime import UTC, datetime

from sqlalchemy import DateTime, Dialect, MetaData, TypeDecorator
from sqlalchemy.orm import DeclarativeBase

from src.constants import DB_NAMING_CONVENTION
from src.utils import to_utc


class Base(DeclarativeBase):
    """所有领域 ORM 模型共用的声明式基类。"""

    metadata = MetaData(naming_convention=DB_NAMING_CONVENTION)


class UTCDateTimeType(TypeDecorator[datetime]):
    """两种数据库均存无时区的 UTC 时间。只用于保证按 UTC 存储的列。"""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return to_utc(value).replace(tzinfo=None) if value is not None else None

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None else None
