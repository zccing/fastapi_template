"""Pydantic 模型基础类和显式 UTC 时间类型。"""

from datetime import datetime
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, PlainSerializer, WithJsonSchema

from src.utils import to_utc


def datetime_to_utc_str(value: datetime) -> str:
    """按 ISO 8601 输出 UTC 时间，保留微秒。"""
    return to_utc(value).isoformat().replace("+00:00", "Z")


UTCDateTime = Annotated[
    AwareDatetime,
    PlainSerializer(datetime_to_utc_str, return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "format": "date-time"}, mode="serialization"),
]
"""必须携带时区，并在 JSON 中序列化为 UTC ``Z`` 格式的时间类型。"""


class CustomModel(BaseModel):
    """允许字段名和别名输入的应用共享 Pydantic 模型。"""

    model_config = ConfigDict(
        validate_by_name=True,
        validate_by_alias=True,
    )
