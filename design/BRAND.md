# May 品牌与交互来源

## 品牌资产（必须原样继承）

- MIO: [frontend/index.html](https://github.com/May5921/MIO/blob/b2c6b1573a927e1aee50a1c2c219be44292561fc/frontend/index.html)，原始 mayLogo 路径、72×64 viewBox、0.48 秒一笔画、1.4 秒呼吸。
- Memo: [notes.html](https://github.com/May5921/self-reader/blob/2f35a850da9b5ec656dc487fd8469a31faf5651e/notes.html)，同一条路径，5px 笔触、原始 mayDrawIn / mayBreathe / feedReveal、降低动态效果偏好。
- May Design: [设计原则](https://github.com/May5921/May-Design/blob/ee747fe400bb0804a68fe5a2a667428388998522/skills/may-design/references/library/PRINCIPLES.md)。

新项目统一使用 Memo 的 5px 笔触和 MIO/Memo 共用路径。不再用字母 M 替代。品牌组件集中在 frontend/src/brand.tsx 和 brand.css。导航/新会话入场一笔画；模型等待呼吸；新消息淡入，不在每个增量 token 上重启动画。尊重 prefers-reduced-motion。

## RikkaHub 开源实现参考

审阅 [rikkahub/rikkahub](https://github.com/rikkahub/rikkahub/tree/526cc33d97ae9c514157c20ebac0ade4d3f5e071) 的 ChatInput、ChatPage、ChatDrawer、ChatMessageActions、ChatScrollAnchor、SettingPage、ConversationConfig、ConversationSession。AGPL-3.0；重点研究工程落地与成熟解决方案，不复制 Kotlin 实现。

- 聊天主线优先；附加工具渐进披露。此次使用 Memo 原有的加号 + 单行输入框结构，附件与联网模式进加号面板。
- 阅读长回复时保留滚动位置，可主动跳到最新消息（已实现）。
- 只研究与 ChatGPT 目标功能重合的技术实现；不从 RikkaHub 的功能清单派生需求，不照抄其外观。
- 不将 MIO 的信息流、Memo 的笔记/待办/日程导航迁入独立 May 聊天应用。

## 当前产品约束

顶部展示原版 May 图标和名称，不显示模型名称、下拉箭头或模型选择器。用户设置不包含供应商及 API Key；服务端统一指定内置模型。RikkaHub 的模型管理交互不纳入产品路线。

## 产品参考优先级（当前决策）

1. ChatGPT 是唯一产品功能与体验参考：聊天主线、工具入口、文件与消息组织、交互式输出、个性化及可编辑工作区。
2. MIO / Memo / May Design 决定品牌、图标、动画、视觉原则和产品个性。禁止用通用模板替换原有资产。
3. RikkaHub 的开源源码用于研究工程实现、状态管理、流式处理、附件、工具调用、消息结构与测试；优先复用兼容许可的成熟依赖，避免重复造轮子。RikkaHub 为 AGPL-3.0，直接复制其实现前须确认许可证义务。May 当前使用独立实现，不声称复用了 RikkaHub 源码。
4. 交互决策以实际任务为准，不引入用户模型切换、供应商管理或不必要的复杂功能。

当前默认统一账号登录，启动入口使用 May 标志、简洁表单和主题强调色，不使用装饰卡片；注册默认邀请码，账号设置支持密码修改与退出。

独立工作区采用 ChatGPT 式对话与编辑成果分离，保留 May 黑白灰和细线；编辑/预览为内容切换下划线，保存为实色动作。当前不执行模型生成的代码。

## 产品范围冻结

ChatGPT 是唯一的产品功能与交互对标。RikkaHub 仅作为开源工程参考：只有当已经确定的 ChatGPT 式能力需要落地时，才查阅相应实现、状态管理、测试或兼容许可的依赖。不能因为 RikkaHub 有某项功能就加入 May。

当前优先：真实流式聊天、历史与分支、附件阅读、搜索与来源、记忆、生成式交互、文档/代码工作区、数学公式、代码高亮与移动端体验。后续需求按 ChatGPT 的真实用户任务逐项验证，不以功能数量为目标。当前不新增用户模型选择、供应商管理、助手市场、角色预设库或 RikkaHub 特有配置。May 继续使用自己的图标、动画、May Design；统一账号登录，私有免登录模式只限隔离网络；内置模型由部署者配置。

本轮 ChatGPT 式体验增加有界研究、并行会话、回复版本、历史置顶、文件拖拽、代码成果导出与静态网页预览。无模型配置入口；不引入 RikkaHub 特有功能。复杂功能通过工具入口或消息操作渐进披露，原始品牌动画不改。

### 一级导航（v0.18.1，覆盖旧导航视觉规则）
Memo / May / MIO 采用用户确认的 ChatGPT 式融入导航。三个原始品牌 SVG，May 居中默认进入；仅选中项有 76×48px 浅灰形态，无可见文字但保留可访问名称，不使用独立背景、分割线、蓝色或下划线。顶部主页面标题栏同样取消底部分界。内容切换仍用下划线，真实数据列表分组保留细线。删除聊天输入区固定免责声明，不留占位；错误及具体任务的必要风险提示仍保留。此规则不宣称严格遵循 M3 原生尺寸。
