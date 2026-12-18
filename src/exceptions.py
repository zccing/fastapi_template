"""各领域共享的业务异常。HTTP 状态码由应用入口统一映射。"""

from collections.abc import Mapping
from typing import ClassVar


class DomainError(Exception):
    """子类定义稳定的错误码和可公开的消息。底层异常用 raise ... from ... 保留。"""

    CODE: ClassVar[str] = "server_error"
    DETAIL: ClassVar[str] = "Server error"

    def __init__(
        self,
        *,
        detail: str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self.detail = self.DETAIL if detail is None else detail
        self.headers = None if headers is None else dict(headers)
        super().__init__(self.detail)


class PermissionDenied(DomainError):
    """请求者已识别，但没有执行当前操作的权限。"""

    CODE = "permission_denied"
    DETAIL = "Permission denied"


class NotFound(DomainError):
    """请求的资源不存在。"""

    CODE = "not_found"
    DETAIL = "Resource not found"


class BadRequest(DomainError):
    """请求参数或请求状态不符合接口要求。"""

    CODE = "bad_request"
    DETAIL = "Bad request"
