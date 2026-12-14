# MIO 信息源部署交接

部署分支：feat/mio-live-sources（基于 May main）。保留已有数据库、模型、HTTPS、私有访问配置。禁止为了部署而清空数据库或暴露免登录服务。Muse 不需要重写业务逻辑。

## 配置
在原有 .env 增加 MAY_MIO_PUBLIC_SOURCES=1，保留原来的 MAY_MIO_URL（旧服务作为回退）。若 MAY_MIO_RSS 未配置，将使用内置 RSS；自定义 RSS 仍有效。原 NewsNow、DailyHotApi 自建地址仍优先于公共聚合器。MAY_MIO_WORKER=1。
不需要新增 API Key。MAY_MIO_FULLTEXT_FEEDS 仅填写已获授权的 RSS，MAY_MIO_READER_HOSTS 仅填写已获授权的公开服务正文域名。

## 部署
1. 备份数据库（SQLite backup API 或 .backup），记录当前部署 commit。
2. 拉取功能分支，确认工作树干净，切换至该分支（未合并 main 时不得仅 pull main）。
3. .venv/bin/pip install -r requirements.txt
4. .venv/bin/python -m unittest discover -s tests -v
5. cd frontend && npm ci && npm run build && cd ..
6. 按原 systemd 服务配置重启。检查日志和本机 /api/mio/today/1、/api/mio/discover/1、/api/mio/featured/1（使用现有认证方式）。
7. 从实际手机页面点击 B站热门视频、V2EX帖子、Bluesky帖子、NASA资讯，验证播放、正文、原文返回与收藏；X 用已知的合法公开帖子测试官方嵌入。不可将 iframe HTTP 200 当作播放成功。

## 验收
今日：多个榜单、有原始更新日期、来源失败独立降级；公共聚合数据超过3小时拒绝，过期缓存明确 stale。发现：真实社交/视频/RSS/开源资讯混合，不能由模型编造。精选：沿用原每日归档逻辑，候选池增加真实信息源。站内阅读：官方嵌入或来源正文；未授权、提取失败保留摘要和原文。个人模式可读公开帖子文本，不默认向多用户转载正文。

限制：X 自动发现仍需合法搜索/官方 API 或已配置桥接源；Reddit 公共 JSON 返回403未启用；小红书缓存过期未启用；百度、虎扑、36氪未可靠验证。Steam 当前固定验证的是 TF2 游戏公告，不是全站。Bluesky 当前固定账号信息流，并非全站热榜。第三方源及图片、嵌入的真实部署稳定性必须继续实测。无需调整前端设计。

## Tavily 主动搜索与阅读补充

沿用服务器已有 TAVILY_KEY（也兼容 TAVILY_API_KEY），不向 GitHub 提交密钥。MIO 独立开关 MAY_MIO_TAVILY=1；不需要修改聊天 MAY_SEARCH_PROVIDER。缺少密钥时自动关闭 Tavily 采集，其余信息源不受影响。

配置 MAY_MIO_TAVILY_SEARCH_DAILY=12、MAY_MIO_TAVILY_EXTRACT_DAILY=10（按北京时间计数，数据库持久化；这是请求次数，不保证等同 Tavily credits）。后台每六小时轮换两项公开主题，个人发现可按兴趣匹配公开主题查询；不会把私人偏好原文、聊天或账户 ID 发给第三方。查询缓存 6 小时，旧结果最多保留 48 小时。未获可信发布时间的结果只进入发现，绝不标成今日发布。

X 搜索只接纳实际 status 链接并走已有官方嵌入逻辑，搜索覆盖和实际渲染仍需验收。正文提取仅在现有合法阅读器成功下载并通过 robots/访问限制检查、但正文解析失败时尝试 Tavily Extract；未授权或受限来源不绕过，搜索摘要不冒充正文。

真实验收：在服务端使用原有 Tavily 凭据运行 MIO，确认 /api/mio/discover/1 中出现 searchProvider=Tavily 的真实数据，查看数据库 mio_tavily_cache/mio_tavily_budget，检查日志是否存在鉴权或额度错误；精选只接受有可靠日期的数据。GitHub Actions 无 Tavily 凭据，单元测试为模拟，不代表真实 API 通过。Muse 不得打印密钥。
