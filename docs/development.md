# 添加第一个业务模块

本例实现 `POST /items` 和 `GET /items/{item_id}`。先按[本地启动](../README.md#本地启动)创建 `.env` 并安装依赖。

```shell
mkdir -p src/items tests/items
touch src/items/__init__.py
```

## 1. 定义表和接口字段

**`src/items/models.py`**

```python
from datetime import datetime

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from src.models import Base, UTCDateTimeType


class Item(Base):
    __tablename__ = "item"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(UTCDateTimeType())
```

`UTCDateTimeType()` 存储不带时区的 UTC 时间。旧数据先核对时区，按需转成 UTC。直接执行 SQL 或设置默认值时也要写入 UTC。

**`src/items/schemas.py`**

```python
from typing import Annotated, Literal

from pydantic import StringConstraints

from src.schemas import CustomModel, UTCDateTime


class ItemCreate(CustomModel, extra="forbid"):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ItemResponse(CustomModel):
    id: int
    name: str
    created_at: UTCDateTime


class ItemError(CustomModel):
    code: Literal["item_not_found"] = "item_not_found"
    message: str = "Item not found"


class ItemErrorResponse(CustomModel):
    detail: ItemError
```

## 2. 创建和查询物品

**`src/items/service.py`** 负责提交写事务。

```python
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from src.items.models import Item
from src.items.schemas import ItemCreate


class ItemNotFound(Exception):
    pass


async def create_item(session: AsyncSession, payload: ItemCreate) -> Item:
    item = Item(name=payload.name, created_at=datetime.now(UTC))
    session.add(item)
    await session.commit()
    return item


async def get_item(session: AsyncSession, item_id: int) -> Item:
    item = await session.get(Item, item_id)
    if item is None:
        raise ItemNotFound
    return item
```

**`src/items/dependencies.py`** 将 `ItemNotFound` 转成 404，客户端用 `detail.code` 区分错误。

```python
from typing import Annotated

from fastapi import Depends, HTTPException, Path

from src.database import DBSession
from src.items import service
from src.items.models import Item
from src.items.schemas import ItemError


async def existing_item(item_id: Annotated[int, Path(gt=0)], session: DBSession) -> Item:
    try:
        return await service.get_item(session, item_id)
    except service.ItemNotFound as exc:
        raise HTTPException(status_code=404, detail=ItemError().model_dump()) from exc


ExistingItem = Annotated[Item, Depends(existing_item)]
```

## 3. 注册路由

**`src/items/router.py`**

```python
from fastapi import APIRouter

from src.database import DBSession
from src.items import service
from src.items.dependencies import ExistingItem
from src.items.models import Item
from src.items.schemas import ItemCreate, ItemErrorResponse, ItemResponse

router = APIRouter(prefix="/items", tags=["items"])


@router.post("", response_model=ItemResponse, status_code=201, summary="创建物品")
async def create_item(payload: ItemCreate, session: DBSession) -> Item:
    return await service.create_item(session, payload)


@router.get(
    "/{item_id}",  # noqa: FAST003  # 路径参数由 existing_item 解析。
    response_model=ItemResponse,
    summary="查询物品",
    responses={404: {"model": ItemErrorResponse, "description": "物品不存在"}},
)
async def read_item(item: ExistingItem) -> Item:
    return item
```

在 [src/main.py](../src/main.py) 中注册路由。

- 导入区加上 `from src.items.router import router as items_router`。
- 在 `create_app()` 的 `app.include_router(probes)` 后调用 `app.include_router(items_router)`。

## 4. 迁移和试用

按[迁移流程](../CONTRIBUTING.md#数据库迁移)注册 `Item` 并生成迁移。确认升级会创建 `item` 表，
`created_at` 为 `sa.DateTime()`，回退会删表。应用迁移并[启动服务](../README.md#本地启动)。

另开终端创建物品，用返回的 `id` 查询（下例为 `1`）。

```shell
curl -i http://127.0.0.1:8000/items -H 'Content-Type: application/json' -d '{"name":"Notebook"}'
curl -i http://127.0.0.1:8000/items/1
```

应分别返回 201 和 200，两次响应的 `created_at` 相同。

## 5. 测试接口

**`tests/items/test_router.py`** 使用内置的 [`client` fixture](../CONTRIBUTING.md#测试数据库)。

```python
from httpx import AsyncClient


async def test_create_then_read(client: AsyncClient) -> None:
    created = await client.post("/items", json={"name": "Notebook"})
    assert created.status_code == 201
    item = created.json()
    assert item["name"] == "Notebook"
    assert item["created_at"].endswith("Z")

    fetched = await client.get(f"/items/{item['id']}")
    assert fetched.status_code == 200
    assert fetched.json() == item


async def test_item_errors(client: AsyncClient) -> None:
    invalid = await client.post("/items", json={"name": " "})
    assert invalid.status_code == 422

    missing = await client.get("/items/1")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "item_not_found"
```

```shell
uv run pytest -q tests/items
```
