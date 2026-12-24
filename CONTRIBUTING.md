# 贡献指南（Contributing）

欢迎提交 Issue 和 Pull Request。

## 开发环境

- Python 3.10+（推荐 3.12）
- Node.js 22+
- 依赖安装：
  ```bash
  python3 -m venv .venv && source .venv/bin/activate
  pip install -r requirements.txt
  cd frontend && npm install && cd ..
  ```

## 提交前检查

```bash
# 1. 发布自检（配置一致性、SQLite 迁移与增量同步、双语检索冒烟）
python3 scripts/accept_release.py

# 2. 后端单元测试
python3 -m unittest discover -s tests

# 3. 前端类型检查与生产构建
cd frontend && npm run build

# 4. 浏览器端到端与生产包冒烟测试（可选）
npm run test:e2e && npm run test:production
```

## 约定

- **保持克制与零多余依赖**：后端优先使用 Python 标准库（HTTP、SQLite、urllib）。
- **守住安全与授权边界**：新增写操作工具必须走 `AgentRuntime` 与 `confirmations` 审批边界；不得将私人数据或密钥发给外部检索服务。
- **代码格式**：遵循 `.editorconfig`（Python 4 空格缩进，前端 2 空格缩进，LF 换行）。新增或大幅修改的模块尽量保持清晰换行与可读函数拆分，避免单行压缩写法。
- **不要提交敏感信息**：禁止提交 `.env`、`data/`、`*.sqlite3`、真实 API Key 或用户数据。
