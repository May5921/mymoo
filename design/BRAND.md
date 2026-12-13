# May 品牌与交互来源

## 品牌资产（必须原样继承）

- MIO: [frontend/index.html](https://github.com/May5921/MIO/blob/b2c6b1573a927e1aee50a1c2c219be44292561fc/frontend/index.html)，原始 mayLogo 路径、72×64 viewBox、0.48 秒一笔画、1.4 秒呼吸。
- Memo: [notes.html](https://github.com/May5921/self-reader/blob/2f35a850da9b5ec656dc487fd8469a31faf5651e/notes.html)，同一条路径，5px 笔触、原始 mayDrawIn / mayBreathe / feedReveal、降低动态效果偏好。
- May Design: [设计原则](https://github.com/May5921/May-Design/blob/ee747fe400bb0804a68fe5a2a667428388998522/skills/may-design/references/library/PRINCIPLES.md)。

新项目统一使用 Memo 的 5px 笔触和 MIO/Memo 共用路径。不再用字母 M 替代。品牌组件集中在 frontend/src/brand.tsx 和 brand.css。导航/新会话入场一笔画；模型等待呼吸；新消息淡入，不在每个增量 token 上重启动画。尊重 prefers-reduced-motion。

## RikkaHub 交互参考

审阅 [rikkahub/rikkahub](https://github.com/rikkahub/rikkahub/tree/526cc33d97ae9c514157c20ebac0ade4d3f5e071) 的 ChatInput、ChatPage、ChatDrawer、ChatMessageActions、ChatScrollAnchor、SettingPage、ConversationConfig、ConversationSession。AGPL-3.0；仅参考交互组织，不复制 Kotlin 实现。

- 聊天主线优先；附加工具渐进披露。此次使用 Memo 原有的加号 + 单行输入框结构，附件与联网模式进加号面板。
- 阅读长回复时保留滚动位置，可主动跳到最新消息（已实现）。
- 后续独立设置页面、模型选择面板、每对话独立配置、消息操作底部面板、工具过程折叠和多会话生成状态，按实际场景设计；不照抄 RikkaHub 外观。
- 不将 MIO 的信息流、Memo 的笔记/待办/日程导航迁入独立 May 聊天应用。

## 当前产品约束

顶部展示原版 May 图标和名称，不显示模型名称、下拉箭头或模型选择器。用户设置不包含供应商及 API Key；服务端统一指定内置模型。RikkaHub 的模型管理交互暂作为后续扩展参考，不纳入当前发布范围。
