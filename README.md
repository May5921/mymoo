# May

独立的移动端优先 AI 聊天客户端。复用 Memo 的搜索和流式传输经验，保留 Memo 原仓库。

## 开发启动

要求 Python 3.10+、Node.js 22+。

1. 将 .env.example 复制为 .env，配置真实模型 ID、完整 chat/completions 地址、API 密钥及首次管理员密码。不要提交 .env。
2. 本地 HTTP 调试可设 MAY_COOKIE_SECURE=0，线上必须为 1。
3. cd frontend && npm install && npm run build && cd ..
4. set -a; . ./.env; set +a; python3 -m backend.server
5. 浏览器打开 http://127.0.0.1:8765，用户名 may，密码为首次启动时的 MAY_PASSWORD。

测试：python3 -m unittest discover -s tests -v。

## v0.2

- 账号、登录、退出、可选邀请码注册；默认关闭注册。
- PBKDF2 密码哈希、30 天 HttpOnly 会话、SQLite 账号隔离与每日模型调用上限。
- 历史记录服务端持久化，登录同一账号可在其他设备重新加载。对话结束后自动同步，冲突显式提示，不覆盖其他设备数据。设置中可导入 v0.1 浏览器历史、导出 JSON。
- 当前以账号级历史快照进行版本控制，最多 200 个对话、4 MB。网络故障时尚未同步的数据只存在当前页面，关闭前先导出。尚不支持跨设备实时推送或自动冲突合并。
- 模型由服务端 MAY_MODELS 配置，支持 OpenAI-compatible API；原生 Gemini/Anthropic API 及用户自定义供应商尚未接入。联网搜索需要 Serper 或 Tavily 密钥。

部署必须通过 HTTPS，后端仅监听回环地址。不要删除数据库；MAY_PASSWORD 仅在首次初始化时生效。代理关闭响应缓冲。详见 DEPLOY.md。
