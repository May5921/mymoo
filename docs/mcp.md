# Memo MCP 接口（外部 Agent 接入）

MyMoo 提供一个极简、纯标准库实现的 MCP（JSON-RPC 2.0 over HTTP）端点，方便 **Muse** 等外部个人 Agent 每天自动写日记或随手记普通笔记。

## 安全边界

- 使用独立 `Authorization: Bearer mymoo_mcp_...` 令牌鉴权（服务端仅保存 SHA-256 摘要，不接受浏览器 Cookie）。
- **权限隔离**：新令牌默认只开放 `diary.write` 与 `note.capture`，只有明确勾选读取权限才开放 `diary.read`，外部 Agent **无法访问**聊天历史、图片/文件、账号设置或本机加密私密便签。
- **防密钥泄漏**：`diary.write` 与 `note.capture` 均拒绝疑似密钥、密码、私钥等敏感文本。
- **不覆盖手写日记**：`diary.write` 会自动打上令牌对应的 Agent 名称（如 `Muse`），默认追加到该 Agent 当日条目，绝不覆盖你自己写的日记。

## 获取令牌

在 MyMoo 中打开 **设置 → 外部 Agent（MCP）**，输入 Agent 名称（如 `Muse`）创建令牌。如果需要读取自己及其他 Agent 写的日记正文，必须明确勾选读取权限。升级前创建的旧令牌保留原有读权限，设置页清楚显示且可取消读取而无需更换令牌。创建后复制生成的 MCP 配置（令牌仅显示一次，可随时撤销）。

## 客户端配置示例

```json
{
  "mcpServers": {
    "mymoo-memo": {
      "url": "https://your-domain.example/api/mcp",
      "headers": {
        "Authorization": "Bearer mymoo_mcp_..."
      }
    }
  }
}
```

## 工具列表

| 工具名 | 参数 | 说明 |
| --- | --- | --- |
| `diary.write` | `title`（必填）、`body`（必填）、`date`（`YYYY-MM-DD`，默认今天）、`mode`（`append`/`create`，默认 `append`） | 写入或追加当日日记，标记 `author` 为令牌名称 |
| `diary.read` | `date`、`query`、`limit`（1–30，默认 10） | 仅限已明确授予读取权限的令牌，读取最近日记（包含手写与外部 Agent 写的） |
| `note.capture` | `body`（必填）、`title`、`tags`（最多 8 个） | 保存非敏感普通 Keep 记事 |

## curl 快速自测

```bash
curl -sS -X POST https://your-domain.example/api/mcp \
  -H "Authorization: Bearer mymoo_mcp_..." \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```
