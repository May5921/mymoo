# MIO 信息源部署交接

部署分支：integration/mymoo-unified（feat/mio-live-sources 已合并；合并到 main 后以 main 为准）。保留已有数据库、模型、HTTPS、私有访问配置。禁止为了部署而清空数据库或暴露免登录服务。Muse 不需要重写业务逻辑。

## 配置
在原有 .env 增加 MAY_MIO_PUBLIC_SOURCES=1，保留原来的 MAY_MIO_URL（旧服务作为回退）。若 MAY_MIO_RSS 未配置，将使用内置 RSS；自定义 RSS 仍有效。原 NewsNow、DailyHotApi 自建地址仍优先于公共聚合器。MAY_MIO_WORKER=1。
不需要新增 API Key。MAY_MIO_FULLTEXT_FEEDS 仅填写已获授权的 RSS，MAY_MIO_READER_HOSTS 仅填写已获授权的公开服务正文域名。

## 部署
1. 备份数据库（SQLite backup API 或 .backup），记录当前部署 commit。
2. 拉取部署分支，确认工作树干净并切换至该分支（未合并 main 时不得仅 pull main）。
3. .venv/bin/pip install -r requirements.txt
4. .venv/bin/python -m unittest discover -s tests -v
5. cd frontend && npm install --no-audit --no-fund && npm run build && cd ..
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

## 性能与部署拓扑（2026-12-14）

实际服务为 mymoo.cc → 北京 ECS 的 HTTPS Nginx → Tailscale → 新加坡 Altare Ubuntu 24.04 容器（1.46 vCPU / 4 GB / 15 GB），May 监听 8765；模型保持当前 OpenCode Go 上的 DeepSeek V4.1 Flash 与已有推理配置，搜索 Tavily。不要改 DNS、证书、Tailscale、模型或数据库路径。无需额外 Redis/Docker 作为这版的前置条件。单用户免登录模式必须由网关认证或私有访问控制保护，确认未公开暴露聊天、记录和付费 API。

本版 今日/发现/精选 HTTP 接口先返回 SQLite 缓存；缺少缓存则返回 updating 状态。榜单各源完成即提交，前端每 2 秒轻量轮询直至完成；切换标签优先使用当前会话内存快照，刷新保留旧内容。发现按账户及偏好 revision 缓存；新数据生成由限并发后台线程完成。今日改为两列各组前三条；保留 sharedMotion、返回位置及完整榜单横向切换。

性能验收：
- Altare 本机对已登录或受控的 /api/mio/today/1、/api/mio/discover/1、/api/mio/featured/1 测试冷、热缓存；北京 ECS 再走现有 Tailscale 上游，客户端再测 HTTPS 域名。分别记录 TTFB、总耗时，不将缓存命中误称为实时采集完成。
- Nginx 的聊天 NDJSON 路由确认 proxy_buffering off、proxy_cache off、gzip off、proxy_http_version 1.1，连接复用与超时按实际代理配置；不要随意关闭现有认证、TLS 或全站缓存策略。静态带 hash 的资产允许 immutable 缓存，API/HTML 不做公共缓存。
- 从服务日志提取 chat_timing：prepare_ms、search_ms、before_model_ms、model_first_text_ms、first_text_ms、total_ms、rounds、search_mode。仅记录耗时，不记录问题、正文或密钥。前端体感首字还包括 HTTPS/Tailscale/浏览器渲染。普通聊天、自动联网、显式联网分别采样，比较 p50/p95。现阶段不承诺实测延时数值。
- 观察 Altare 的 RSS、CPU、磁盘和 SQLite WAL，至少分别测试聊天与 MIO 刷新并行时的响应。若考虑自建 RSSHub，另测资源与容器支持，不能假定 Altare 允许 Docker。

## MIO 内容入口、历史推荐与 PWA（2026-12-14）

在 Altare 保留 MAY_MIO_PUBLIC_SOURCES=1、MAY_MIO_WORKER=1、已有 Tavily 密钥及 MAY_MIO_TAVILY=1，启用 MAY_MIO_MARKET=1；MAY_MIO_MANUAL_SEARCH_DAILY=30。市场模式的发现和推荐完全不调用 May 模型。先从随代码发布的 mio_seed_recent.json 和 mio_seed_older.json 导入 264 条真实去重链接（22 份 website-hot-hub 公开归档样本，2026-06-15 至 2026-12-13；不是完整半年逐日数据）。历史热门入选不是精确点击量，归档日不是发表日期。后续六小时分批补近30天公开归档、B站每周必看与中文维基月度阅读排行；周榜、维基源仍需要实网验收。每次后台采集记录实际热度/排名，跨日从上一日观察记录中去重沉淀最多12条。发现优先公共热度、新鲜度、平台多样性；兴趣仅做小幅调整，避免极客主题垄断。源数据允许的情况才显示播放量等，来源无数字时不捏造。

MIO 页面内搜索直接使用 Tavily（不经模型），也接纳安全公开网址并复用既有阅读器。未获授权的正文保留标题、可用摘要及原文入口，不保证所有平台可站内阅读。推荐页先有历史内容，不必等待网络。旧数据库和旧归档均保留，不改 DNS/Tailscale/Nginx/模型配置。新开关关闭时回到旧版信息流。

PWA：构建后确认 HTTPS 的 /manifest.webmanifest、/sw.js 和两枚图标正常返回；Android Chrome 安装（已有旧版本安装可能需要重新安装才能注册新分享目标）。在 X、B站、小红书实际分享链接/文字到 May，验证进入已有 Memo 笔记编辑器、用户确认保存、取消不会写入数据库。分享正文由 service worker 接收并暂存在本地 IndexedDB，不进入 URL 查询参数或代理日志，不由 AI 处理。iOS、不同浏览器及第三方 App 分享支持有差异；不承诺均可用。未安装也能使用普通网页。严禁为 PWA 缓存私人 API 响应。

部署验收：/api/mio/featured/1 冷启动应至少有20条；总数初始456（v2 三份种子；后台采集后可变）。检查每条 sourceArchive；测试市场发现分页、站内搜索、点击阅读、收藏到 Memo；测试跨日归档及分享目标。GitHub CI 无真实 Tavily Key，不能用 mock 宣称线上搜索通过。推广前确认账号隔离、入口认证和额度，不得直接暴露单用户数据。

## MIO 内容质量升级 v2

随包新增 mio_seed_broad.json，读取 13 份额外的 website-hot-hub 真实历史归档，共增加 192 个与原种子不重复的链接，其中 B站 108、微信读书 84。三份种子原始 URL 共 456（少数派108、36氪108、B站156、微信读书84）；运行时对标准化 URL 与长标题去重，实际显示数量可能略少，不能等同于已验证正文数或实际播放量。v2 导入幂等、保留原数据库。来源归档日期不等同内容发布日期。继续分批回补近30天历史归档，新增微信读书。

mio_quality.py 不调用模型：真实数值/榜单排名/历史入选/平台选编/普通来源分别作为不同证据；按来源排名归一化，不直接横比播放数和阅读数；旧快讯降权、实用与常青内容保留；按主题、平台、专业程度和证据多样性分配每20条（可满足时每平台与主题最多5条、极客最多3条、无热度证据最多4条，候选不足时补齐）。普通搜索/RSS只标新发现，不虚构点击数。用户明确喜欢的内容轻量加权，隐藏内容先过滤。实时采集标记真实上游获取时间，过期缓存不重新标作当日热门。跨日归档恢复未处理的观察日。所有历史来源继续需站内阅读/外链实际验收。

## 产品迭代：阅读与个人记录
- MIO 的「我的阅读」包含稍后阅读（最多200条）、浏览历史（最近30天、最多100条，可停用和清空）、关注来源（最多30个）。全部按账户隔离。关注只读取已有共享市场内容库，不新增对外爬取、AI 请求或通知任务；尚不支持任意 RSS 地址或创作者账户订阅。
- Memo 笔记支持置顶、最多8个可选标签、搜索标签、Markdown/TXT 导入（先编辑确认，再保存）、单篇 Markdown 导出和全量记录 JSON 下载备份。备份不包含聊天、附件或 MIO 阅读记录，当前不支持一键 JSON 恢复。保留旧记录 schema，新增独立 metadata 表，原有记录版本冲突检查不变。
- May 仍通过用户明确操作引用或分析内容；收藏、关注、笔记整理不调用模型。保留「记录 / 助手 / 探索」原顺序、图标、共享元素和现有主题。未修改服务器、DNS、Nginx、Tailscale、模型配置或部署方式。
- 验收：关注已缓存的来源并取消关注；稍后阅读独立于 Memo；清空历史不删除稍后阅读；旧链接脱离 feed 缓存后仍可打开；笔记置顶、标签筛选、导入保存、导出；在两账户下验证隔离。GitHub 单测和前端构建不替代生产/移动端实机验收。此前移动端主题切换测试失败仍需复核。
