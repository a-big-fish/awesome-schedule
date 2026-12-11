# Windows 时间线、拖动、账号页与详情居中

本轮处理用户反馈 1–4 与追加两条：当前时间线层级与粗细、长按拖动改时间/优先级、账号页去服务地址并补校验、账号合并进设置与版本、日程详情上下左右居中。

## 环境

- Windows 11、1920×1080 主屏（100% 缩放）、Release 构建、真实账号只读浏览（未新建/修改/删除日程）。
- 构建：`dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release` 通过。
- 检查：`dotnet run --project windows/AwesomeInterview.NativeChecks/... -c Release` 278 项通过。

## 改动与验证

### 当前时间线

- 红线加 `Panel.SetZIndex(..., 5)`，不再被日程卡片覆盖；线宽 1 → 2、透明度 .75 → .9。
- 截图：[current-line-thick.png](current-line-thick.png)。

### 长按拖动

- 日视图按住即拖：移动超过 3px 进入拖动，卡片抬起、跟随指针，纵向改时间（5 分钟对齐）、横向改优先级（1–20），松手提交；Esc 取消。
- 重复日程与跨天日程也可拖动：时间按拖动增量平移，payload 保留 `RepeatWeekdays` 与时长。
- 已完成/已废除日程给出明确提示。
- 周视图支持纵向拖动改时间。
- 截图：[01-day-drag-time-preview.png](01-day-drag-time-preview.png)、[03-day-drag-priority-preview.png](03-day-drag-priority-preview.png)、[final-time-done.png](final-time-done.png)、[final-priority-done.png](final-priority-done.png)。

### 账号页

- 移除「服务地址」输入框，固定默认地址，界面不再暴露；已保存账号回显去掉 `· {Server}`。
- 登录补邮箱格式与密码 6–20 字符校验（与注册要求一致），错误就地提示。
- 密码框旁新增显示/隐藏按钮。
- 保留「在此电脑记住密码」（DPAPI）。

### 账号合并进设置与版本

- 去掉侧栏独立「账号」入口；「设置与版本」第一个分类为「账号」，负责登录、未登录状态切换、退出登录。
- 未登录时该分类直接渲染登录表单（邮箱/用户名、密码、显示/隐藏、记住密码、登录按钮），不再跳转独立页面。
- 底部账号头像保留，点击跳转「设置与版本 → 账号」。
- 登录后同样不暴露服务地址。
- 截图：[settings-account.png](settings-account.png)（已登录态；未登录表单未在真实账号上登出验证）。

### 日程详情居中

- `ScheduleDialogLayout` 的 Viewbox 改为 `VerticalAlignment=Center`、`HorizontalAlignment=Center`，详情卡片在固定高度窗口中上下左右居中。
- 截图：[detail-centered.png](detail-centered.png)。

## 未验证

- 混合 DPI、多显示器拖动、真实鼠标拖动改时间/优先级未逐一复验（自动化点击受窗口焦点影响）。
- 账号页与设置页合并后的键盘 Tab 走查、读屏朗读未验证。
