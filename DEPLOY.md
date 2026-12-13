# Muse 部署交接（v0.6）

Muse 仅负责部署与验收，不负责实现产品功能。使用新服务器，不覆盖 Memo。

## 当前模式：仅本人使用，无登录

- MAY_SINGLE_USER=1（默认）；已有 may 账号历史继续保留，新数据库自动创建内部所有者，无需 MAY_PASSWORD。禁止删除或重建已有数据库。
- 后端始终监听 127.0.0.1。**禁止将个人模式通过公网 Nginx、公开端口、Tailscale Funnel 或共享网络开放。** 优先使用本人 Tailscale 私有网络中的 HTTPS Serve，例如在服务器执行 `tailscale serve --bg http://127.0.0.1:8765`（先检查现有 Serve 配置，不覆盖其他服务）。限制 tailnet ACL/grants 到本人授权设备。HTTPS 用于浏览器安全上下文。确认未授权设备及公网均无法访问。若不能满足私有访问条件，不得上线个人模式。
- 此段覆盖下面历史版本中的公开反代、登录、注册验收说明。Muse 只做部署，不擅自恢复登录或开放公网。
- 验收：本人设备直接进入聊天；刷新后历史和记忆仍在；登录、注册、退出接口返回 403；无模型切换；外部设备不可访问。未来若需恢复账号模式，应先设置 MAY_SINGLE_USER=0 并处理内部所有者密码，再考虑公开部署。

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

- 访问首页可见登录表单；未登录请求 /api/config、/api/threads、/api/chat 得到 401（POST 需 X-May-Request: 1）；登录后顶部只显示 May 品牌，不出现模型列表。
- 发送真实消息，确认真实增量输出；重新生成、停止、手机页面。
- 刷新/新设备登录同一账号读取历史，退出后历史不可访问；测试账号之间数据隔离、过期会话、两个设备写入冲突。确认注册默认关闭，邀请码错误不允许注册。
- 配置搜索后检查真实来源；缺密钥报错且不暴露密钥。确认没有影响 Memo。
- 报告实际域名、commit SHA、构建和测试输出、真实模型验收结果及失败项，不使用假数据冒充成功。

## v0.3 专项（当前个人模型管理已关闭）

- 仅配置服务端 MAY_MODELS 和 MAY_DEFAULT_MODEL。配置真实上游模型及密钥，用户无模型选择入口；旧 MAY_CUSTOM_ENDPOINTS / MAY_MODEL_SECRET 无需新增配置，已有密钥可安全保留以备恢复旧数据。
- 验收 /api/config 仅返回 available、vision、search；模型修改接口返回 403；即使旧客户端传入 model 字段，也只能使用内置模型。确认历史编辑、分支、全文搜索、图片隔离均有效。仅真实视觉模型可标记 vision:true。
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

## v0.6 验收

- 更新虚拟环境依赖（pypdf）；数据库自动创建 documents 表。Nginx client_max_body_size 至少 6m，上传超时足以处理 20 秒 PDF 提取。
- 真实文本 PDF、TXT、MD、CSV 上传、文件预览、文本模型问答、历史恢复及账号隔离。测试无字扫描 PDF、过大文件、无权限 ID 均得到清晰错误。确认文件摘录不会直接进入搜索规划。
- 测试手机/桌面设置页返回、消息操作面板、引用到输入框、编辑分支、滚动、键盘遮挡及 May 品牌动画。不要改变原始 May 图标，不添加模型选择器。
