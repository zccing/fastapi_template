# Contributing

开发环境和启动步骤见 [README.md](README.md)，代码约定见 [AGENTS.md](AGENTS.md)。

## 质量检查

在仓库根目录运行：

```shell
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -q
```

测试会隔离应用配置，无需修改本机 `.env`。SQLite 使用临时文件；PostgreSQL 用例需要
显式指定可丢弃测试库，会创建和删除测试表：

```shell
TEST_POSTGRES_URL=postgresql+asyncpg://app:app@localhost:5432/app_test uv run pytest -q
```

未设置 `TEST_POSTGRES_URL` 时跳过 PostgreSQL 用例。CI 会提供 PostgreSQL，并检查两个
数据库后端的迁移。不要将测试指向共享或生产数据库。

## 数据库迁移

以下命令会连接 `DATABASE_ASYNC_URL`，先确认环境、主机和数据库，默认使用可丢弃本地库。
连接共享、STAGING 或 PRODUCTION 数据库前，须取得对精确目标的明确授权。

模型继承 `src.models.Base`，在 `alembic/env.py` 显式导入领域模型模块后生成迁移：

```shell
uv run alembic revision --autogenerate -m "create item table"
```

审查生成的 upgrade/downgrade、可空性、外键、索引、默认值和重命名；保留文件名中的
revision ID，不修改已执行的 revision。确认目标为可丢弃数据库后，分别在 PostgreSQL
和 SQLite 上执行：

```shell
uv run alembic upgrade head
uv run alembic check
```

有回退风险时验证 downgrade/upgrade；不可逆数据迁移需说明影响范围、前置条件和恢复方案。

## 提交改动

- 只包含当前需求所需的改动，沿用已有模式，避免无关重构和预建抽象。
- 修复问题时先复现并补回归测试；改变校验时覆盖有效和无效输入。
- 修改配置、外部接口、依赖或部署行为时，同步更新文档、配置示例、测试及 CI。
- 涉及认证、数据库结构、事务语义或其他高风险边界时，先创建 Issue 说明失败语义和兼容性影响。
- Pull Request 说明动机、改动范围、实际执行的检查和未验证的内容。

提交信息使用 Conventional Commits，例如 `fix(config): reject invalid origin`。
安全问题按 [SECURITY.md](SECURITY.md) 私密报告。
