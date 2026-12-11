# Android 界面刷新二：我的页、详情页、长按拖动与风格统一

本轮处理用户反馈 5–8：我的页入口整理、桌面组件可配置、日历选项改行式开关、面试独立入口、风格统一、退出登录红色、去掉服务端地址、详情页固定编辑栏、长按拖动改时间/优先级。

## 设备与构建

- 设备：Redmi 13C 5G（`HIKVYTYLX84PBMIV`），Android 13，USB。
- 包名：`xyz.hunaochufang.awesomeinterview.acceptance`（`-PusbFixture=true`）。
- 版本：`versionCode 1441`，`versionName 1.4.0-alpha4.441-c45a1a5.20261211170824`。
- 服务端：`http://127.0.0.1:8878` 合成夹具，账号 `fixture@example.com`，数据为合成数据。
- 构建：`assembleDebug -PusbFixture=true`、`lintDebug -PusbFixture=true` 通过。

## 改动与验证

### 我的页

- 删除「日历与入口 → 快速记录」。
- 「面试」独立成分组，内含「我的面试」。
- 「日历选项」改为底部 sheet + 行式 Switch（显示/隐藏已完成日程），状态持久化，行右侧显示当前值。
- 「桌面组件」新增应用内配置入口（`AgendaWidgetConfig`），可设置日程/待办模式与标题可见性；pin 失败时给出可操作指引，行右侧显示「已添加/未添加」。
- 截图：[01-account-top.png](01-account-top.png)、[02-account-entries.png](02-account-entries.png)、[03-calendar-options-sheet.png](03-calendar-options-sheet.png)、[04-widget-sheet.png](04-widget-sheet.png)、[05-widget-pin.png](05-widget-pin.png)、[10-interviews.png](10-interviews.png)。

### 风格统一

- 圆角收敛为卡片 16、按钮 12、sheet 16；可开关项统一用 Switch。
- 退出登录改为红色底纹（`NativeButtons.Role.DANGER`）。
- 「关于」不再显示服务端地址。
- 截图：[11-account-bottom.png](11-account-bottom.png)。

### 日程详情

- 编辑/更多改为固定 header，不随内容滚动；标题在最上；时间卡、状态卡、备注卡层级与留白调整。
- 截图：[06-event-detail.png](06-event-detail.png)、[14-event-detail-scrolled-font-1.3.png](14-event-detail-scrolled-font-1.3.png)。

### 长按拖动

- 日视图长按日程卡片进入拖动：纵向改时间（5 分钟对齐）、横向改优先级（1–20），松手写入本机 outbox 并提示「已保存到本机，等待同步」。
- 截图：[07-drag-active.png](07-drag-active.png)、[08-drag-committed.png](08-drag-committed.png)、[09-drag-synced.png](09-drag-synced.png)。

## 未验证

- 只连合成夹具，未接真实服务端。
- 桌面组件在真实 launcher 上的 pin 与配置页跳转未逐一验证（国产 ROM 行为差异大）。
- 平板/横屏未复验。
