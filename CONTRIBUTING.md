# 贡献指南

[本地启动](README.md#本地启动) · [开发约定](AGENTS.md)

## 质量检查

```shell
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -q
```

依赖变更时更新 `uv.lock`。升级用 `uv lock --upgrade`，核对差异后运行上述检查。
CI 默认使用锁定版本，每周另测最新兼容版本。

## 测试数据库

pytest 忽略 `.env`，默认用临时 SQLite。设置 `TEST_POSTGRES_URL` 后才跑 PostgreSQL 用例（CI 必填）。
**测试会建表和删表，只能用可丢弃的测试库。**

```shell
TEST_POSTGRES_URL=postgresql+asyncpg://app:app@localhost:5432/app_test uv run pytest -q
```

| fixture | 适用场景 | 隔离方式 |
|---|---|---|
| `client` | 串行 HTTP 测试 | 进入 lifespan，每次请求使用独立 Session |
| `db_session` | 准备数据、串行 Service 测试 | 与请求共享外层事务，提交只释放保存点 |
| `database_engine` | 并发、锁、跨连接提交 | 自建连接和事务，自行清理测试数据 |

- `client` 和 `db_session` 自动建表，结束后回滚外层事务。[迁移测试](tests/test_migrations.py)要独立从空库升级，对照应用加载的模型验表。
- 复用应用的引擎配置。跨事务测试遇到同名表就失败，只清理本次创建的表。PostgreSQL 类型、JSON、锁和并发语义用真实 PostgreSQL 验证。
- 测启动或退出资源时显式进入 lifespan。fixture 只恢复自己修改的依赖覆盖。

## 数据库迁移

先按[授权约定](AGENTS.md#数据库与迁移)确认 `DATABASE_ASYNC_URL` 指向可丢弃的本地库，并应用已有迁移。
模型继承 [Base](src/models.py)，沿用 `DB_NAMING_CONVENTION` 和 Alembic 批量迁移。
生成前在 [alembic/env.py](alembic/env.py) 注册新模型，如 `from src.items.models import Item as Item`。

```shell
uv run alembic revision --autogenerate -m "create item table"
```

- 核对 `upgrade()` 和 `downgrade()` 中的表、列、索引、约束和默认值。
- 复合索引和约束按列顺序命名。为同列的多个索引和 `CheckConstraint` 显式命名。升级旧模板时核对原名。
- `UTCDateTimeType()` 应生成 `sa.DateTime()`，迁移脚本不导入应用自定义类型。
- 保留文件名中的 revision ID，不修改已执行的迁移。

模型或迁移有改动时，在 SQLite 和 PostgreSQL 临时库各执行一次。

```shell
uv run alembic upgrade head
uv run alembic check
```

SQLite 在线迁移在同一事务内检查外键，失败时整批回滚。禁止在迁移脚本中手动提交。
有回退风险时验证回退和重新升级。不可逆迁移需说明影响、前提和恢复方案。

## 提交改动

- 认证、表结构、事务等高风险改动先开 Issue，说明失败时的行为和兼容性影响。
- 漏洞按[安全策略](SECURITY.md)私密报告。
- 提交遵循 Conventional Commits，如 `fix(config): reject invalid origin`。
- PR 写明动机、范围、检查结果和未验证项。
