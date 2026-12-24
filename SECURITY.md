# 安全策略（Security Policy）

MyMoo 是一个以隐私、账号隔离与显式确认边界为核心的个人智能系统。

## 安全模型概览

- **账号与数据隔离**：所有服务端 SQLite 表按账号 `uid` 严格隔离；默认 `MAY_SINGLE_USER=0`，需通过 PBKDF2-SHA256（600,000 次迭代）+ HttpOnly/SameSite=Strict 会话登录。
- **写操作审批边界**：除可撤销的 `mio.focus` 外，所有写入、删除、改偏好、创建持续关注与提醒均需用户在前端确认弹窗中显式授权，服务端校验一次性令牌与对象版本。
- **联网与隐私护栏**：`web.search` 仅接受来自当前用户问题的公开关键词片段，拦截常见敏感模式与个人资料引用；服务端不直接抓取用户提交的任意 URL。
- **本机加密私密便签**：通过 Web Crypto（PBKDF2-SHA256 600,000 次 + AES-256-GCM）仅保存在当前浏览器，不上传服务端、不进入模型上下文。详见 [PRIVATE_NOTES.md](PRIVATE_NOTES.md)。
- **部署边界**：后端强制绑定回环地址（`127.0.0.1` / `localhost`），线上必须通过 HTTPS 反向代理暴露，并保持 `MAY_COOKIE_SECURE=1`。

## 报告漏洞

请勿在公开 Issue 中披露未修复的安全漏洞或真实密钥。请通过 GitHub **Private Vulnerability Reporting**（Security → Advisories → Report a vulnerability）私下提交复现步骤与影响范围。
