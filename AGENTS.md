# AGENTS

修改或审查 FastAPI 代码及测试前，阅读并遵循
[fastapi-best-practices](.agents/fastapi-best-practices/SKILL.md)。

- 完成改动后按 [CONTRIBUTING.md](CONTRIBUTING.md) 执行全部质量检查，报告实际结果和未验证内容。
- 修复问题时先复现并补回归测试；改变校验时覆盖有效和无效输入。
- 同步更新受影响的配置示例、文档、测试和 CI。仓库特有约定写回本文。
- 项目文档入口见 [README.md](README.md)。

## 共享基础设施

- 在 `src.main.create_app(config)` 注册路由，参数只影响 HTTP 层。Engine 和 Sentry 由进程共享，
  Engine 导入时构造并惰性连接，Sentry 在入口初始化。模型和迁移独立于应用入口。
- 只保留就绪探针 `/ready`，限时查询数据库，失败返回 503，不进入 OpenAPI。
- 配置类继承 `src.config.CustomBaseSettings`，保留错误输入隐藏和敏感字段 repr 保护。
  `model_dump()` 和 `ValidationError.errors()` 的结果需脱敏后记录。
- UTC 字段显式使用 `src.schemas.UTCDateTime`，要求带时区，JSON 输出 UTC `Z`，保留微秒。
  `CustomModel` 不隐式转换普通 datetime，测试覆盖容器中的时间字段。
- ORM 时间列使用 `src.models.UTCDateTimeType()`，只适用于按 UTC 存储的无时区列。
  Alembic 生成 `sa.DateTime()`，历史迁移不导入应用自定义类型。

## 配置契约

- 配置契约见 [`.env.example`](.env.example) 和 [配置测试](tests/test_config.py)。
  环境变量优先于 `.env`，显式空值不回退。
- 新增 Config 字段时同步更新 `.env.example` 和 `tests/conftest.py` 的 `TEST_ENVIRONMENT`，
  保留字段集合检查。
- STAGING/PRODUCTION 使用明确的 CORS 白名单，PRODUCTION 关闭 OpenAPI。
  `ROOT_PATH` 表示代理剥离前缀，API 版本放在领域 Router。
- 数据库 DSN 按 SQLAlchemy 语义解析、保留原始路径，仅支持 `postgresql+asyncpg` 和文件型
  `sqlite+aiosqlite`。

## 数据库与迁移

- 通过 `create_database_engine()` 复用池配置和 SQLite 外键设置。调用方负责释放自建 Engine，
  应用共享 Engine 由 lifespan 释放。
- 路由使用 `DBSession`（`scope="function"`）。流式响应期间和并发数据库操作各自管理 Session。
- 只读 Service 不提交，写入 helper 只做 `flush()`。Savepoint、多提交点和跨资源一致性先定义失败语义并测试。
- 模型继承 `src.models.Base`，沿用 `DB_NAMING_CONVENTION` 和 Alembic batch migration。
  修改模型或迁移时按[迁移流程](CONTRIBUTING.md#数据库迁移)注册模型、检查命名并验证两个后端。
- 连接数据库前确认环境、主机和数据库，不输出凭据。默认只用可丢弃的本地或测试库；
  共享、STAGING、PRODUCTION 必须取得用户对精确目标的明确授权。

## 测试边界

- 按[测试数据库](CONTRIBUTING.md#测试数据库)选择 fixture 和后端。涉及启动或退出资源时显式进入
  lifespan，配置来源测试显式传入临时 `_env_file`。
- fixture 仅恢复自己修改的 dependency override。
- 数据库测试复用应用引擎配置。PostgreSQL 类型、JSON、锁和并发语义使用真实 PostgreSQL。
