# API

## 本地运行

需要 Python 3.14+ 和 [uv](https://docs.astral.sh/uv/)。在仓库根目录执行：

```shell
cp .env.example .env
uv sync
```

编辑 `.env`，保留 `ENVIRONMENT=LOCAL`，设置 `DATABASE_ASYNC_URL`：

| Database | DATABASE_ASYNC_URL |
|---|---|
| PostgreSQL | `postgresql+asyncpg://app:app@localhost:5432/app` |
| SQLite | `sqlite+aiosqlite:///./db.sqlite3` |

PostgreSQL 需先创建对应用户和数据库，示例凭据仅用于本地开发。
SQLite 会自动创建文件，父目录必须存在且可写；相对路径基于工作目录。

确认数据库目标后启动：

```shell
uv run alembic upgrade head
uv run uvicorn src.main:app --reload
```

访问 `http://127.0.0.1:8000/docs` 查看接口文档。
`GET /healthcheck` 返回 `{"status":"ok"}`，只检查进程存活，不检查数据库。

## 项目设置

默认名称不影响运行，需要项目标识时再修改：

| File | Setting | Default |
|---|---|---|
| `pyproject.toml` | `project.name` / `project.version` | `app` / `0.1.0` |
| `src/main.py` | `FastAPI(title=...)` | `API` |
| `.env` | `APP_VERSION` | `0.1.0` |
| `README.md` | Title | `API` |

当前项目不构建或发布 Python 包，`project.name` 可以保持 `app`；
保留 `[project]` 时，名称[必须静态声明](https://packaging.python.org/en/latest/specifications/pyproject-toml/#name)，不能省略。
`APP_VERSION` 独立控制 OpenAPI 展示版本。

配置说明见 [`.env.example`](.env.example)。环境变量覆盖 `.env`，显式空值不会回退；
数组使用 JSON，清空用 `[]`。按实际客户端设置 `CORS_ORIGINS`；仅当代理剥离路径前缀时
设置 `ROOT_PATH`；需要错误追踪时设置 `SENTRY_DSN`。

在当前仓库启用私密漏洞报告，或在 [SECURITY.md](SECURITY.md) 中提供维护者的私密联系渠道。

## 部署

固定依赖版本：从 `.gitignore` 移除 `uv.lock`，运行 `uv lock`，将锁文件纳入版本控制，
并把 `.github/workflows/ci.yml` 中的依赖同步命令改为 `uv sync --locked`。
目前锁文件被忽略，CI 会重新解析依赖；升级依赖使用 `uv lock --upgrade` 并运行完整检查。

通过部署环境变量或 Secret Manager 设置 `ENVIRONMENT=PRODUCTION`、数据库地址、
CORS 白名单及可选 Sentry。STAGING/PRODUCTION 不允许 wildcard Origin 或 Origin 正则，
PRODUCTION 关闭接口文档；凭据不进入源码或镜像。

```shell
uv sync --locked --no-dev
uv run --locked --no-dev alembic upgrade head
uv run --locked --no-dev uvicorn src.main:app --host 0.0.0.0 --port 8000
```

迁移由部署流程单独执行，应用启动不会自动迁移。每个 worker 有独立连接池，连接预算按
`实例数 * worker 数 * (DATABASE_POOL_SIZE + 10)` 估算。SQLite 使用持久化可写卷，
适合单实例、低写并发；多副本或高写并发使用 PostgreSQL。

开发、迁移和检查步骤见 [CONTRIBUTING.md](CONTRIBUTING.md)，代理工作约定见
[AGENTS.md](AGENTS.md)。许可证：[MIT](LICENSE)。
