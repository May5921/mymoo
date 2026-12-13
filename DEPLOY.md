# Muse 部署交接（v0.5）

Muse 仅负责部署与验收，不负责实现产品功能。使用新服务器，不覆盖 Memo。

## 安装或升级

- Clone/Pull May main 到独立目录（如 /opt/may），确认 Python 3.10+ 和 Node 22+。创建 .venv，使用 .venv/bin/pip install -r requirements.txt 安装依赖。
- 保留现有 .env，参照 .env.example 补齐 MAY_DB、MAY_COOKIE_SECURE=1、MAY_DAILY_LIMIT；首次启动必须设置 8–128 位强 MAY_PASSWORD。默认关闭注册，只有明确需要时才设置强 MAY_INVITE_CODE。
- 使用部署者提供的合法 API 密钥及模型 ID 配置 .env，chmod 600。不得将密钥写入 Git 或日志。
- cd frontend && npm install && npm run build；返回仓库根目录执行  .venv/bin/python -m unittest discover -s tests -v。
- 创建非 root 专用服务账号，systemd ExecStart=/opt/may/.venv/bin/python -m backend.server，WorkingDirectory=/opt/may，EnvironmentFile=/opt/may/.env，Restart=on-failure。数据库目录需专用账号可写，建议持久目录 /var/lib/may/may.sqlite3，权限 0700。服务代码和 .env 应只允许授权读取。
- 监听 127.0.0.1:8765。Nginx 独立域名，proxy_pass http://127.0.0.1:8765; proxy_buffering off; proxy_request_buffering off; proxy_read_timeout 180s; client_max_body_size 6m; gzip off; HTTPS 证书有效。不得暴露后端端口。
- 数据库首次启动创建 may 用户，之后不要通过删除数据库重置密码。升级时保留数据库及备份；使用 SQLite backup API 或 sqlite3 .backup 做一致性备份，不直接复制运行中的 WAL 数据库主文件。
- 如果之前部署 v0.1，首次登录后可从设置手动导入当前浏览器的旧对话。不自动迁移其他用户的本地记录。

## 验收

- 访问首页可见登录表单；未登录请求 /api/config、/api/threads、/api/chat 得到 401（POST 需 X-May-Request: 1）；登录后可见模型列表。
- 发送真实消息，确认真实增量输出；重新生成、停止、模型切换、手机页面。
- 刷新/新设备登录同一账号读取历史，退出后历史不可访问；测试账号之间数据隔离、过期会话、两个设备写入冲突。确认注册默认关闭，邀请码错误不允许注册。
- 配置搜索后检查真实来源；缺密钥报错且不暴露密钥。确认没有影响 Memo。
- 报告实际域名、commit SHA、构建和测试输出、真实模型验收结果及失败项，不使用假数据冒充成功。

## v0.3 专项

- 若需要自定义模型，用虚拟环境的 Python 执行 from cryptography.fernet import Fernet; print(Fernet.generate_key().decode()) 生成 MAY_MODEL_SECRET，仅写入受保护环境文件；以后不要重新生成。安全备份此密钥与 SQLite 数据库。
- MAY_CUSTOM_ENDPOINTS 设为部署者审核的完整 HTTPS 接口数组，不允许任意用户 URL、内网服务、可解析至内网的域名或不受信任的代理；建议服务器防火墙限制出站内网访问。内置视觉模型在 MAY_MODELS 对应配置加 vision:true；不要把纯文本模型标为视觉模型。
- 验收添加/编辑/删除个人模型、错误密钥提示、其他账号无法访问模型、历史编辑和分支不破坏原记录、全文搜索、图片上传和真实视觉模型回答、其他账号读取图片 404、非视觉模型禁用图片入口。测试图片应使用非敏感样本。
- 图片保存在数据库中；JSON 导出不包含图片原始字节。采用一致性数据库备份。

## v0.4 验收

- 联网关闭时无搜索请求；强制联网产生真实来源；自动联网对时效问题进行决策，普通写作可直接回答；显式禁止搜索应覆盖模式。检查自动决策失败或额度不足时的提示。
- 新用户记忆默认关闭，添加记忆后仅在启用且允许使用时进入模型上下文；编辑、删除、清空有效，其他账号无法读取或写入。
- 使用超过 24 条消息的非敏感测试对话验证较早相关摘录、最新消息保留及压缩提示。检查原始历史仍可阅读。
- 无新增环境变量，SQLite 自动创建 memory/preferences 表；升级前备份数据库。自动联网可能增加一次模型调用及响应时间，勿宣称为原生工具调用。

## v0.5 验收

- 使用真实模型分别要求生成单选、多选、需求表单、任务清单、对比图、可编辑文档；确认组件可操作、普通文本仍流式输出、结构化 JSON 不直接出现在回复中。
- 提交操作后确认出现用户新消息和模型回复；图表可展开数据，文档可编辑、复制及下载 Markdown。刷新后原始组件仍可阅读，未提交草稿不承诺保存。
- 在设置中关闭交互组件后普通聊天不受影响。恶意或无效组件不得执行任何代码；检查长文本、特殊字符、负值图表和手机端溢出。
- 无新增依赖或环境变量。上线前备份数据库；若模型无法稳定遵循协议，记录真实失败案例并反馈，不替换为假交互数据。
