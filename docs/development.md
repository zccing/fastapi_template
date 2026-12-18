# 添加业务模块

以 `POST /items` 和 `GET /items/{item_id}` 为例。按[本地启动](../README.md#本地启动)准备环境，创建 `src/items/` 包和 `tests/items/` 目录。

## 实现接口

| `src/items/` 下的文件 | 要做的事 |
|---|---|
| `models.py` | 定义 [`Item(Base)`](../src/models.py)，映射到 `item` 表。字段为整数主键 `id`、`name`（`String(100)`）和 `created_at`。 |
| `schemas.py` | 请求和响应分别继承 [CustomModel](../src/schemas.py)。`ItemCreate` 只接受 `name`，去首尾空白后限 1 到 100 字符。`ItemResponse` 返回三列，时间用 `UTCDateTime`。 |
| `service.py` | 创建时写入 `datetime.now(UTC)` 并提交。查询用 `await session.get(Item, item_id)`，查不到就 `raise ItemNotFound`。 |
| `dependencies.py` | 用 [DBSession](../src/database.py) 调用查询服务。用 `Annotated[int, Path(gt=0)]` 限制 ID 为正整数。 |
| `router.py` | 用 `APIRouter(prefix="/items", tags=["items"])`。POST 接收 `ItemCreate` 和 `DBSession`，设 `status_code=201`。GET 使用查询依赖。两者都设 `response_model=ItemResponse`。 |

`created_at` 用 `UTCDateTimeType()`，数据库存无时区的 UTC 时间。接入旧表先核对时区，直接写 SQL 和设置列默认值时也要用 UTC。

## 处理查询错误

在 `service.py` 定义 `ItemNotFound(Exception)`。在 `dependencies.py` 的查询依赖里把它转成 404。

```python
async def existing_item(item_id: Annotated[int, Path(gt=0)], session: DBSession) -> Item:
    try:
        return await service.get_item(session, item_id)
    except service.ItemNotFound as exc:
        raise HTTPException(status_code=404, detail=ItemError().model_dump()) from exc
```

在 `schemas.py` 定义 `ItemError`，默认值为 `code="item_not_found"` 和 `message="Item not found"`。
用 `ItemErrorResponse` 包装 `detail: ItemError`，GET 路由声明 `responses={404: {"model": ItemErrorResponse}}`。
客户端按 `detail.code` 判断错误。

## 注册和验收

1. 在 [src/main.py](../src/main.py) 添加 `from src.items.router import router as items_router`，在 `create_app()` 中调用 `app.include_router(items_router)`。
2. 在 [alembic/env.py](../alembic/env.py) 注册 `Item`，按[迁移流程](../CONTRIBUTING.md#数据库迁移)生成并验证迁移。升级应创建 `item` 表，回退会删表。
3. 在 `tests/items/test_router.py` 用 [`client` fixture](../CONTRIBUTING.md#测试数据库) 覆盖以下场景，运行 `uv run pytest -q tests/items`。

| 请求 | 预期 |
|---|---|
| `POST /items`，正文 `{"name":"Notebook"}` | 201，返回 `id`、`name` 和以 `Z` 结尾的 `created_at` |
| `GET /items/{item_id}`，使用刚返回的 ID | 200，响应与创建时一致 |
| 查询范围内不存在的 ID | 404，`detail.code` 为 `item_not_found` |
| 创建时名称全为空格，或查询 ID 为 `0` | 422 |
