# AGENTS

- 修改或审查 FastAPI 代码、测试前，先读并遵循 [fastapi-best-practices](.agents/fastapi-best-practices/SKILL.md)。新增业务模块参考[接入示例](docs/development.md)。
- 修复问题先复现并补回归测试。改校验要测有效和无效输入。同步更新受影响的配置示例、文档、测试和 CI，仓库特有约定写回本文。
- 完成改动后运行[全部质量检查](CONTRIBUTING.md#质量检查)，报告实际结果和未验证项。

## 应用与配置

- 在 [`create_app(config)`](src/main.py) 注册路由。参数只影响 HTTP 层，Engine 和 Sentry 由进程共享。模型和迁移独立于应用入口。只保留 `/ready` 探针。
- 领域异常继承[公共分类](src/exceptions.py)，定义稳定的 `CODE` 和可公开的 `DETAIL`。Service 直接抛出，`create_app()` 映射状态码，路由用 `ErrorResponse` 声明错误响应。
- 配置继承 [`CustomBaseSettings`](src/config.py)，验证错误隐藏输入，`repr` 隐藏敏感字段。`model_dump()` 和 `ValidationError.errors()` 的结果脱敏后才能记录。
- 新增 `Config` 字段时同步更新 [`.env.example`](.env.example) 和 [`TEST_ENVIRONMENT`](tests/conftest.py)，保留字段集合检查。
- 遵循[配置测试](tests/test_config.py)。显式空值不回退，DSN 保留原始路径。PostgreSQL 查询参数按白名单校验，不能覆盖连接目标。
- API 版本放在领域 Router，`ROOT_PATH` 只用于代理剥离的前缀。

## 数据库与迁移

- 连接前核对环境、主机和库名，不输出凭据。默认只用可丢弃的本地库或测试库。共享、STAGING、PRODUCTION 必须取得用户对精确目标的明确授权。
- 独立引擎用 [`create_database_engine()`](src/database.py) 创建，由调用方释放。共享引擎由 lifespan 释放。路由用 `DBSession`（`scope="function"`），流式响应和并发操作各自管理 Session。
- 只读 Service 不提交，写入 helper 只做 `flush()`。使用保存点、多次提交或跨资源写入前，先明确失败时的行为并测试。
- 接口显式用 [`UTCDateTime`](src/schemas.py)，校验时转为 UTC。[时间测试](tests/test_core.py)要覆盖容器、微秒和 JSON 的 `Z` 后缀。仅对存储无时区 UTC 的列使用 [`UTCDateTimeType()`](src/models.py)。
- 修改模型或迁移按[迁移流程](CONTRIBUTING.md#数据库迁移)注册模型、核对命名并验证两个后端。
- 写测试时按[测试数据库](CONTRIBUTING.md#测试数据库)选择 fixture 和后端。测配置来源时显式传入临时 `_env_file`。
