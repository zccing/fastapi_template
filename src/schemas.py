"""Pydantic 模型基础类和显式 UTC 时间类型。"""

from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict

from src.utils import to_utc

UTCDateTime = Annotated[AwareDatetime, AfterValidator(to_utc)]
"""校验时转为 UTC 并检查范围，JSON 使用 Pydantic 原生的 Z 格式。"""


class CustomModel(BaseModel):
    """允许字段名和别名输入的应用共享 Pydantic 模型。"""

    model_config = ConfigDict(
        validate_by_name=True,
        validate_by_alias=True,
    )


class ErrorDetail(CustomModel):
    code: str
    message: str


class ErrorResponse(CustomModel):
    """业务异常的公共响应结构。"""

    detail: ErrorDetail
