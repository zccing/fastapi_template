# 生产部署

## 配置

按 [`.env.example`](../.env.example) 通过环境变量或密钥管理服务设置数据库地址等配置。
下例假设网关会剥离 `/gateway` 前缀。

```dotenv
ENVIRONMENT=PRODUCTION
CORS_ORIGINS=["https://app.example.com"]
CORS_ORIGINS_REGEX=
ROOT_PATH=/gateway
```

不剥离前缀时留空 `ROOT_PATH`。生产环境关闭 OpenAPI 和交互文档，接口仍需鉴权。

## 发布

构建、测试和部署使用同一份 `uv.lock`。镜像排除 `.env`、本地数据库和开发凭据。
按应用的 `DATABASE_ASYNC_URL` 确认迁移目标、备份和[操作授权](../AGENTS.md#数据库与迁移)。

```shell
# 构建时安装依赖
uv sync --locked --no-dev
# 每次发布只迁移一次
uv run --locked --no-dev alembic upgrade head
# 迁移成功后启动各实例，按需调整监听地址
uv run --locked --no-dev uvicorn src.main:app --host 0.0.0.0 --port 8000
```

滚动发布时先扩展表结构，保持旧代码可用。更新应用并回填数据后，再移除旧结构。
迁移失败时暂停发布，按已验证的方案恢复。

## 探针与容量

- **就绪探针**使用 `GET /ready`。返回 `503` 时暂停向该实例转发流量。数据库检查限时 2 秒，
  探针需另留网络和清理时间。业务表和迁移版本单独验证。
- **PostgreSQL** 适合多副本或高写并发。峰值连接数约为
  `实例数 * 每实例 worker 数 * (DATABASE_POOL_SIZE + 10)`，另给发布、迁移和运维留余量。
- **SQLite** 适合单实例、低写并发。将数据库放在持久化可写卷上，如 `sqlite+aiosqlite:////data/app.sqlite3`。
