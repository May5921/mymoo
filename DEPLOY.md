# Muse 部署交接（v0.2）

Muse 仅负责部署与验收，不负责实现产品功能。使用新服务器，不覆盖 Memo。

## 安装或升级

- Clone/Pull May main 到独立目录（如 /opt/may），确认 Python 3.10+ 和 Node 22+。
- 保留现有 .env，参照 .env.example 补齐 MAY_DB、MAY_COOKIE_SECURE=1、MAY_DAILY_LIMIT；首次启动必须设置 8–128 位强 MAY_PASSWORD。默认关闭注册，只有明确需要时才设置强 MAY_INVITE_CODE。
- 使用部署者提供的合法 API 密钥及模型 ID 配置 .env，chmod 600。不得将密钥写入 Git 或日志。
- cd frontend && npm install && npm run build；返回仓库根目录执行 python3 -m unittest discover -s tests -v。
- 创建非 root 专用服务账号，systemd ExecStart=/usr/bin/python3 -m backend.server，WorkingDirectory=/opt/may，EnvironmentFile=/opt/may/.env，Restart=on-failure。数据库目录需专用账号可写，建议持久目录 /var/lib/may/may.sqlite3，权限 0700。服务代码和 .env 应只允许授权读取。
- 监听 127.0.0.1:8765。Nginx 独立域名，proxy_pass http://127.0.0.1:8765; proxy_buffering off; proxy_request_buffering off; proxy_read_timeout 180s; client_max_body_size 6m; gzip off; HTTPS 证书有效。不得暴露后端端口。
- 数据库首次启动创建 may 用户，之后不要通过删除数据库重置密码。升级时保留数据库及备份；使用 SQLite backup API 或 sqlite3 .backup 做一致性备份，不直接复制运行中的 WAL 数据库主文件。
- 如果之前部署 v0.1，首次登录后可从设置手动导入当前浏览器的旧对话。不自动迁移其他用户的本地记录。

## 验收

- 访问首页可见登录表单；未登录请求 /api/config、/api/threads、/api/chat 得到 401（POST 需 X-May-Request: 1）；登录后可见模型列表。
- 发送真实消息，确认真实增量输出；重新生成、停止、模型切换、手机页面。
- 刷新/新设备登录同一账号读取历史，退出后历史不可访问；测试账号之间数据隔离、过期会话、两个设备写入冲突。确认注册默认关闭，邀请码错误不允许注册。
- 配置搜索后检查真实来源；缺密钥报错且不暴露密钥。确认没有影响 Memo。
- 报告实际域名、commit SHA、构建和测试输出、真实模型验收结果及失败项，不使用假数据冒充成功。
