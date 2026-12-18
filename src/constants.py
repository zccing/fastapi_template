"""数据库命名约定和运行环境枚举。"""

from enum import StrEnum
from typing import Final

# 统一数据库索引、约束和外键的名称，便于迁移文件和故障排查保持一致。
DB_NAMING_CONVENTION: Final[dict[str, str]] = {
    "ix": "%(table_name)s_%(column_0_N_name)s_idx",
    "uq": "%(table_name)s_%(column_0_N_name)s_key",
    "ck": "%(table_name)s_%(constraint_name)s_check",
    "fk": "%(table_name)s_%(column_0_N_name)s_fkey",
    "pk": "%(table_name)s_pkey",
}


class Environment(StrEnum):
    """应用支持的运行环境。"""

    LOCAL = "LOCAL"
    TESTING = "TESTING"
    STAGING = "STAGING"
    PRODUCTION = "PRODUCTION"

    @property
    def is_debug(self) -> bool:
        """控制 OpenAPI 可见性，不启用调试页面。"""
        return self in (Environment.LOCAL, Environment.STAGING, Environment.TESTING)

    @property
    def is_testing(self) -> bool:
        return self == Environment.TESTING

    @property
    def is_deployed(self) -> bool:
        return self in (Environment.STAGING, Environment.PRODUCTION)
