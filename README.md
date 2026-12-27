# MyMoo

[![License: MIT](https://img.shields.io/badge/License-MIT-black.svg)](LICENSE)

面向移动端的个人智能信息与知识系统。由三个贯通的模块组成，共享账号隔离的 SQLite、工具运行时与研究快照：

- **May**：统一 AI 智能体。聊天、联网搜索、研究、记忆、记录与持续关注共用同一 Agent Runtime（工具注册表、显式确认弹窗、检查点恢复与流式事件），在授权范围内协同调用 Memo 与 MIO。
  - 搜索是 May 的原生能力：普通消息不需要打开联网开关；模型仅在确需时效、事实核验或明确搜索时调用一批公开搜索（最多两个当前问题关键词）及一次正文读取（最多三个明确提供或实际返回的公开网址）。普通聊天只有原本的模型请求。显式不联网、个人资料/附件/引用和审批续接会禁用公网工具。联网失败不伪造来源，返回真实进度与证据。旧客户端 search 字段仍接受，off 保留禁用。

- **Memo**：个人知识与记录。日记、笔记、计划、回顾与长期记忆；支持接收 MIO 资料并供 May 检索；**私密便签**采用浏览器端 Web Crypto 加密，不上传服务端、不进入模型上下文。
- **MIO**：信息发现与趋势。多平台榜单与个性化发现共享采集层；研究底座支持 **Last30days** 多主题共享快照与 **Tavily** 补充检索/网页提取；站内阅读明确区分原文提取、摘要与外部链接。

## 架构概览

```mermaid
flowchart LR
    UI["React 19 + Vite (PWA)<br/>Memo / May / MIO"]
    HTTP["Python HTTP Server<br/>(backend/server.py)"]
    RT["Agent Runtime<br/>(agent_runtime.py / generation.py)"]
    ST["SQLite (WAL)<br/>账号隔离 · 按对话增量同步"]
    RS["Shared Research Service<br/>Last30days 多主题快照 + 双语评分"]
    WK["Background Workers<br/>MIO 采集 · 持续关注 · 提醒"]

    UI <-->|"NDJSON 流式 / 增量同步"| HTTP
    HTTP --> RT
    RT -->|"READ / AUTO / 审批提案"| ST
    RT --> RS
    WK --> RS
    WK --> ST
    HTTP --> ST
```

## Personal Agent 执行边界

- 普通聊天仍只调用一次模型；需要工具时按真实回执继续，每轮最多 2 个、最多 6 轮。重复调用不再次执行。
- 每次续接均计入已有模型额度；工具调度具有 180 秒协作式预算，检查超时与连接中断后不再启动后续动作（已在进行的网络请求仍受自身超时约束）。未完成以明确的状态和提示返回，并保留已收到的正文。
- 除已授权的可撤销近期关注外，修改记录等操作仍需账户绑定的一次性确认。同一任务支持持久审批回执与显式恢复；已处理动作不会重放，新的写入必须重新审批。旧版只读续接接口继续兼容。
- 外部 Agent 的新 MCP 令牌默认只写日记/普通笔记，读取全部日记正文须显式授予；旧令牌可在设置页取消读取而保留写入权限。

- 执行任务与既有提醒/持续关注共用任务中心。跨模块数据流与边界见 [Personal Agent 闭环](docs/personal-agent-flows.md)。

## 快速启动

环境要求：**Python 3.10+**（推荐 3.12）、**Node.js 22+**。

```bash
# 1. 复制并配置环境变量（切勿提交 .env）
cp .env.example .env

# 2. 安装后端依赖
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. 构建前端
cd frontend && npm install && npm run build && cd ..

# 4. 启动服务（本地 HTTP 调试可在 .env 中设置 MAY_COOKIE_SECURE=0）
set -a && source .env && set +a
python3 -m backend.server
```

打开 `http://127.0.0.1:8765` 登录使用。仅在完全隔离的本机/内网环境中，可显式设置 `MAY_SINGLE_USER=1` 启用免登录个人模式。

> 首次创建新库时需配置强 `MAY_PASSWORD`；迁移已有数据库请先备份，再运行 `python3 -m scripts.reset_owner_password`。

## 关键环境变量

完整说明见 [.env.example](.env.example)：

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `MAY_SINGLE_USER` | `0` | 默认统一账号登录；`1` 为单用户免登录模式（仅限隔离网络） |
| `MAY_REGISTRATION` | `invite` | `invite`（需 `MAY_INVITE_CODE`）或 `open` |
| `MAY_MODELS` | — | OpenAI 兼容模型 JSON 数组（服务端统一配置，前端不可见密钥） |
| `MAY_DEFAULT_MODEL` | — | 默认模型 ID（需与 `MAY_MODELS` 中某项 `id` 一致） |
| `MAY_COOKIE_SECURE` | `1` | 线上必须为 `1`（HTTPS）；本地 HTTP 调试设为 `0` |
| `MAY_DB` | `data/may.sqlite3` | SQLite 数据库路径（自动迁移旧 `history` 快照为按对话存储） |
| `MAY_LAST30DAYS_DOMAINS` | `AI agents` | 逗号分隔的公开研究主题列表（最多 6 个；兼容 `MAY_LAST30DAYS_DOMAIN`） |
| `TAVILY_KEY` / `SERPER_KEY` | — | 联网搜索与研究网页提取密钥 |

## 验证与验收

```bash
# 发布自检（配置一致性、SQLite 迁移与增量同步、双语检索冒烟）
python3 scripts/accept_release.py

# 连接真实模型与真实研究快照做验收（需先加载 .env）
python3 scripts/accept_release.py --strict-env --live-model --check-research

# 单元测试与前端构建
python3 -m unittest discover -s tests
cd frontend && npm run build

# 浏览器测试
cd frontend && npm run test:e2e && npm run test:production

# 检查运行中的部署
python3 scripts/check_deployment.py --port 8765
```

## 文档导航

- [DEPLOY.md](DEPLOY.md) — 生产部署、HTTPS 反代与子路径 `/may-ai/` 配置
- [MIO_DEPLOY.md](MIO_DEPLOY.md) / [MIO_SOURCES_DEPLOY.md](MIO_SOURCES_DEPLOY.md) — MIO 信息源、市场归档与 Tavily 配置
- [docs/mio-last30days.md](docs/mio-last30days.md) — Last30days 共享研究快照集成
- [PRIVATE_NOTES.md](PRIVATE_NOTES.md) — 本机加密私密便签说明
- [docs/mcp.md](docs/mcp.md) — Memo MCP 接口（连接 Muse 等外部 Agent 写日记）
- [design/BRAND.md](design/BRAND.md) — 品牌资产、导航规范与设计约束
- [CHANGELOG.md](CHANGELOG.md) — 完整历史版本记录
- [CONTRIBUTING.md](CONTRIBUTING.md) / [SECURITY.md](SECURITY.md) — 贡献指南与安全策略

## 许可

基于 [MIT License](LICENSE) 开源。
