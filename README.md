# May

独立的移动端优先 AI 聊天客户端。复用 Memo 的搜索和流式传输经验，保留 Memo 原仓库。

## 开发启动

要求 Python 3.10+、Node.js 22+。

1. 将 .env.example 复制为 .env，配置真实模型 ID、完整 chat/completions 地址、API 密钥及访问密码。不要提交 .env。
2. cd frontend && npm install && npm run build && cd ..
3. set -a; . ./.env; set +a; python3 -m backend.server
4. 浏览器打开 http://127.0.0.1:8765，用户名 may，密码为 MAY_PASSWORD。

测试：python3 -m unittest discover -s tests -v。

目前为个人单用户版本。对话保存在当前浏览器 localStorage，清除浏览器数据会删除历史；服务器不保存对话。多模型通过服务端 MAY_MODELS 配置，支持 OpenAI-compatible API；原生 Gemini/Anthropic API 尚未适配。联网搜索需要 Serper 或 Tavily 密钥。没有模拟回答。

部署必须通过 HTTPS，后端监听回环地址，不能在无访问密码时直接暴露。代理关闭响应缓冲。详见 DEPLOY.md。
