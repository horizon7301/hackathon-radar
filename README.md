# Hackathon Radar

轻量、零封号风险的多平台黑客松追踪与推送机器人。  
直接轮询 **Devpost**、**DoraHacks** 和 **MLH** 官网公开结构化数据，内置地区/线上线下过滤与跨平台去重，支持推送至 **个人微信（PushPlus / WxPusher / Server酱 / 企业微信）** 与 **Discord**。

## 核心特性

- **三平台纯 HTTP 结构化抓取（零无头浏览器依赖）**
  - **Devpost**：直接轮询 `/api/hackathons` JSON 列表接口
  - **DoraHacks**：直接轮询 `/api/v1/hub/hackathons` Hub JSON 接口（带精确地区编码 `venue_country_id`）
  - **MLH**：直接解析赛季页内嵌的 Inertia JSON 数据，不依赖脆弱的 CSS 选择器
- **精准形式与地区过滤**
  - 默认保留**全部线上（Online）与混合（Hybrid）**比赛
  - 线下（In-Person）比赛默认**仅保留中国大陆**（精确排除港澳台与海外），支持在 `config.yaml` 自定义地区与关键词
- **增量 + 跨平台去重**
  - 基于 SQLite 持久化已推送记录，自动对同时出现在多个平台（如 MLH 与 Devpost）的同一赛事去重
  - 内置 `seed_on_first_run` 首次冷启动静默入库，避免初次部署刷屏
- **零封号风险的多通道推送**
  - 个人微信：**PushPlus**、**WxPusher**、**Server酱**（官方服务号直达个人微信）
  - 群聊通知：**企业微信群机器人**、**Discord Webhook（富文本 Embed 卡片）**
- **异常自检告警**：任意平台接口异常时自动推送告警消息，避免静默失效
- **可扩展过滤管线**：内置 `FilterPipeline` 接口，方便后续接入 LLM 进行个性化筛选与中文摘要

## 快速开始

### 1. 本地安装与试运行（Dry Run）

需要 Python 3.11+，推荐使用 `uv` 或 `pip`：

```bash
git clone https://github.com/<your-username>/hackathon-radar.git
cd hackathon-radar

# 使用 uv
uv venv && uv pip install -e ".[dev]"

# 或使用 pip
pip install -e .
```

先执行一次 **Dry Run**（只抓取和过滤并打印推送预览，不写数据库、不发消息）：

```bash
hackathon-radar --dry-run
```

### 2. 配置推送渠道

复制配置模板：

```bash
cp config.example.yaml config.yaml
cp .env.example .env
```

在 `.env` 中填入你选用的渠道凭据（填了即自动启用）：

- **微信（推荐 PushPlus）**：前往 [pushplus.plus](https://www.pushplus.plus/) 微信扫码获取 Token，填入 `PUSHPLUS_TOKEN=...`
- **微信（备选 WxPusher）**：填入 `WXPUSHER_APP_TOKEN` 和 `WXPUSHER_UIDS`
- **微信（备选 Server酱）**：填入 `SERVERCHAN_SENDKEY`
- **Discord（备选）**：在频道设置创建 Webhook，填入 `DISCORD_WEBHOOK_URL=...`

> 注意：`config.yaml`、`.env` 和 `data/` 已加入 `.gitignore`，不会误提交到你的 GitHub 仓库。

### 3. VPS 部署（推荐）

#### 方式 A：Docker Compose

```bash
# 首次静默初始化数据库，避免把历史存量比赛一次性全推出来
docker compose run --rm hackathon-radar --config /app/config.yaml --seed

# 启动后台定时轮询（默认每 60 分钟检查一次）
docker compose up -d
```

#### 方式 B：Linux Cron

```bash
# 首次静默初始化
hackathon-radar --config /path/to/config.yaml --seed

# 添加 crontab（每小时执行一次）
0 * * * * cd /path/to/hackathon-radar && /path/to/.venv/bin/hackathon-radar --config config.yaml --once >> data/cron.log 2>&1
```

### 4. GitHub Actions 零服务器部署（可选）

仓库已内置 [`.github/workflows/tracker.yml`](.github/workflows/tracker.yml)：

1. Fork 本仓库
2. 在仓库 `Settings -> Secrets and variables -> Actions` 中添加推送凭据（如 `PUSHPLUS_TOKEN` 或 `DISCORD_WEBHOOK_URL`）
3. 手动触发一次 `Hackathon Radar` workflow 完成首次冷启动，之后每 2 小时自动运行

## 常用 CLI 参数

| 参数              | 说明                                               |
| :---------------- | :------------------------------------------------- |
| `--dry-run`       | 仅抓取、过滤并在终端预览推送内容，不写库不推送     |
| `--seed`          | 将当前所有符合条件的比赛写入 SQLite 但不发送通知   |
| `--once`          | 执行单次轮询后退出（适合 Cron / GitHub Actions）   |
| `--interval 3600` | 常驻循环模式，每 N 秒轮询一次（适合 Docker / VPS） |
| `--force-notify`  | 即使首次空库也强制推送（覆盖 `seed_on_first_run`） |
| `--config PATH`   | 指定配置文件路径                                   |

## 架构概览

```text
src/hackathon_radar/
├── models.py        # 统一 Hackathon 数据模型与跨平台指纹
├── config.py        # YAML + .env 配置加载
├── sources/         # 平台抓取器 (devpost.py / dorahacks.py / mlh.py)
├── filters.py       # 形式与地区过滤管线 (预留 LLM Filter 扩展点)
├── storage.py       # SQLite 增量与跨平台去重存储
├── notifiers/       # 微信 (PushPlus/WxPusher/Server酱/企微) & Discord 推送
└── cli.py           # CLI 与定时调度入口
```

## 开发与测试

```bash
pytest
```

## License

[MIT](LICENSE)
