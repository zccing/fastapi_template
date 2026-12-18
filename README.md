# FastAPI Template

异步 API 模板，支持 SQLite 和 PostgreSQL，内置 Pydantic Settings、SQLAlchemy、Alembic、测试和 CI。
业务模块按领域组织，参考 [FastAPI Best Practices](https://github.com/zhanymkanov/fastapi-best-practices)。

[添加业务模块](docs/development.md) · [测试与迁移](CONTRIBUTING.md) · [生产部署](docs/deployment.md) · [开发约定](AGENTS.md)

## 本地启动

用 Python 3.14+ 和 [uv](https://docs.astral.sh/uv/) 在仓库根目录启动。

```shell
test -f .env || cp .env.example .env
uv sync --locked
```

默认配置为 `LOCAL` 和 SQLite（`./db.sqlite3`）。切换 PostgreSQL 见 [`.env.example`](.env.example)。
环境变量优先于 `.env`，迁移前确认 `DATABASE_ASYNC_URL` 指向本地开发库。

```shell
uv run alembic upgrade head
uv run uvicorn src.main:app --reload
```

另开终端运行 `curl -i http://127.0.0.1:8000/ready`。数据库可用时返回 `200` 和
`{"status":"ok"}`，否则返回 `503`。[Swagger UI](http://127.0.0.1:8000/docs) 只列出业务接口，初始为空。

## 创建新项目

- 更新 README 标题、`src/main.py` 的 API 标题和 `.env` 的 `APP_VERSION`。
- 若修改 `pyproject.toml` 中的项目名或版本，运行 `uv lock`。
- 核对 [MIT 许可证](LICENSE)，启用私密漏洞报告或在 [SECURITY.md](SECURITY.md) 提供联系渠道。
