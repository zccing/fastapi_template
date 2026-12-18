"""无领域依赖的通用辅助函数。"""

from datetime import UTC, datetime


def to_utc(value: datetime) -> datetime:
    """拒绝无时区时间，避免 astimezone 按服务器本地时区推断。"""
    if value.utcoffset() is None:
        raise ValueError("datetime must be timezone-aware")
    try:
        return value.astimezone(UTC)
    except OverflowError:
        raise ValueError("datetime is outside the supported UTC range") from None
