# Muse 部署交接

Muse 仅负责部署与验收，不负责实现产品功能。使用新服务器，不覆盖 Memo。

- Clone May 仓库到独立目录（如 /opt/may），确认 Python 3.10+ 和 Node 22+。
- 使用部署者提供的合法 API 密钥及模型 ID 配置 .env，chmod 600。设置独立强密码，不输出或提交密钥。
- cd frontend && npm install && npm run build；返回仓库根目录执行 python3 -m unittest discover -s tests -v。
- 创建非 root 专用服务账号，systemd ExecStart=/usr/bin/python3 -m backend.server，WorkingDirectory=/opt/may，EnvironmentFile=/opt/may/.env，Restart=on-failure。环境变量中的引号需符合 systemd EnvironmentFile 语法，核对服务读取到 MAY_MODELS。
- 监听 127.0.0.1:8765。Nginx 独立域名，proxy_pass http://127.0.0.1:8765; proxy_buffering off; proxy_request_buffering off; proxy_read_timeout 180s; gzip off; HTTPS 证书有效。不暴露后端端口。
- 验收：未认证 401；认证后模型列表可见；发送真实消息且收到增量输出；重新生成、停止、模型切换、刷新历史、手机页面；配置搜索后检查真实来源；缺密钥报错且不暴露密钥。确认没有影响 Memo。
- 报告实际域名、commit SHA、构建和测试输出、真实模型验收结果及失败项，不使用假数据冒充成功。
