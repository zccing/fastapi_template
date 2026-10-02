# AGENTS

## 开发流程

修改或审查 FastAPI 代码（Router、Schema、依赖、Service、流式端点和测试）前，阅读并遵循
[fastapi-best-practices](.agents/fastapi-best-practices/SKILL.md)。通用架构、编码和异步约定
以该 Skill 为准；本文补充仓库特有契约、检查和数据库授权边界。

- 安装、配置和部署见 [README.md](README.md)；完成改动后运行
  [CONTRIBUTING.md](CONTRIBUTING.md) 中的全部质量检查，报告实际结果、跳过项和未验证行为。
- 先检查工作区和受影响调用链，保留无关改动；只为当前需求添加模块和依赖。
- 修复问题时先复现并补回归测试；改变校验时覆盖有效和无效输入。
- 同步更新受影响的配置示例、文档、测试和 CI；新的仓库特有约定写回本文。

## 共享基础设施

- 配置和 Engine 当前在模块导入时构造，连接在首次使用时建立，退出由 lifespan 释放。
  Sentry 在应用入口按配置初始化；模型和迁移代码不导入应用入口。
- 配置类继承 `src.config.CustomBaseSettings`，保留错误输入隐藏和敏感字段 repr 保护。
  `model_dump()`、`ValidationError.errors()` 仍可能含原始值，不能直接记录。
- UTC 字段显式使用 `src.schemas.UTCDateTime`：必须带时区，JSON 输出 UTC `Z`，保留微秒。
  `CustomModel` 不隐式转换普通 datetime；测试覆盖容器中的时间字段。

## 配置契约

- 环境变量优先于 `.env`，显式空值不回退：`SENTRY_DSN`、`CORS_ORIGINS_REGEX` 空值关闭，
  `ROOT_PATH` 空值清除挂载前缀；数组使用 JSON，清空用 `[]`。必填、数值和布尔字段空值报错。
- 新增 Config 字段时同步补 `.env.example` 和 `tests/conftest.py` 的 `TEST_ENVIRONMENT`；
  保留字段集合检查，避免测试读入本机配置或启用外部集成。
- 保留 CORS 与部署校验：明确 Origin 只含 HTTP(S) 协议、主机和端口；凭据模式禁止
  wildcard；STAGING/PRODUCTION 禁止 wildcard 和 Origin 正则。PRODUCTION 关闭 OpenAPI。
  `ROOT_PATH` 是代理剥离前缀，API 版本放领域 Router。
- 数据库 DSN 按 SQLAlchemy 语义解析，保留原始路径，不使用 HTTP URL 规范化。
  仅支持 `postgresql+asyncpg` 与文件型 `sqlite+aiosqlite`；SQLite 拒绝内存库、authority、
  查询和片段，相对路径基于工作目录。

## 数据库与迁移

- 通过 `create_database_engine()` 复用池配置和 SQLite 外键设置；调用方释放自建 Engine。
  `DATABASE_POOL_TTL` 必须大于零。
- 路由使用 `DBSession`，其 `scope="function"` 在响应发送前关闭 Session；需要在流式响应
  期间访问数据库时单独设计资源生命周期。并发和后台任务各自创建并关闭 Session。
- 只读 Service 不提交；顶层写 Service 成功后提交一次，helper 只做 `flush()`。
  Savepoint、多提交点和跨资源一致性先定义失败语义并测试。
- 模型统一继承 `src.models.Base`，沿用 `DB_NAMING_CONVENTION`，并在 `alembic/env.py`
  显式导入；保留 Alembic batch migration 和迁移文件名中的 revision ID。
- 连接数据库前确认环境、主机和数据库，不输出凭据。默认只用可丢弃的本地或测试库；
  共享、STAGING、PRODUCTION 必须取得用户对精确目标的明确授权。
- 修改模型或迁移后，按 CONTRIBUTING 的迁移流程在可丢弃 PostgreSQL 和 SQLite 上运行
  `upgrade head`、`alembic check`；有回退风险时再验证 downgrade/upgrade。

## 测试边界

- 涉及启动或退出资源时显式进入 lifespan。
- 外部服务通过 `app.dependency_overrides` 替换；fixture 只恢复自己修改的键，保留其他覆盖；
  不 monkeypatch 路由内部逻辑。
- 数据库测试复用应用引擎配置，SQLite 用临时文件；PostgreSQL 通过 `TEST_POSTGRES_URL`
  显式提供可丢弃测试库，缺失时跳过对应用例。CI 必须提供该变量。
  PostgreSQL 类型、JSON、锁和并发语义使用真实 PostgreSQL，模拟测试不能称集成测试。
