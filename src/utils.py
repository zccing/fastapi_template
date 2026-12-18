"""无领域依赖的通用辅助函数。"""

import secrets
import string
from datetime import UTC, datetime
from typing import Final

ALPHA_NUM: Final = string.ascii_letters + string.digits


def generate_random_alphanum(length: int = 20) -> str:
    """生成指定长度的密码学安全字母数字字符串。"""
    if length <= 0:
        raise ValueError("length must be positive")

    return "".join(secrets.choice(ALPHA_NUM) for _ in range(length))


def to_utc(value: datetime) -> datetime:
    """拒绝无时区时间，避免 astimezone 按服务器本地时区推断。"""
    if value.utcoffset() is None:
        raise ValueError("datetime must be timezone-aware")
    return value.astimezone(UTC)
