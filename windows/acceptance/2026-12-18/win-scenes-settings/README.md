# Windows 随身日程场景、纯离线模式与设置页验收

基线 `ebc439e`（Windows 1.6.10）。本验收覆盖：随身日程三场景与极简深色外观、纯离线模式与待办离线队列、设置页左侧平滑导航、用户名编辑态、退出登录、空闲穿透下拉显示修复。

## 环境与方式

- Windows 10 19045、1920×1080 主屏（100% 缩放）、Release 构建。
- 构建：`windows\.tools\dotnet\dotnet.exe build windows\AwesomeInterview.NativeDemo\AwesomeInterview.NativeDemo.csproj -c Release`，0 错误，3 个既有警告。
- 检查：`windows\.tools\dotnet\dotnet.exe run --project windows\AwesomeInterview.NativeChecks\AwesomeInterview.NativeChecks.csproj -c Release -p:NuGetAudit=false`，**511 项通过**。
- 截图方式：当前 Windows 会话处于锁屏，无法用真实屏幕抓取透明浮窗；本组图使用临时 harness 对真实 WPF 控件做 `RenderTargetBitmap` 离屏渲染，再在 Pillow 中合成自绘背景。深色浮窗的对比度采样通过 harness 的 `readBackdrop` 注入合成底色，避免锁屏背景下字色失真；不是屏幕像素截图。
- 所有日程、待办、打卡、邮箱和用户名均为合成示例；未登录真实账号、未请求真实服务、未写入真实数据目录。

## 截图与结论

### 随身日程场景（合成背景）

壁纸、工作窗口、420 窄布局为 900×650 / 420×339；今日清单、本周打卡、外观面板为 1800×1300 的离屏渲染图（同一套真实控件，按 2 倍像素输出）。

| 文件 | 场景与验证点 |
| --- | --- |
| [portable-wallpaper.png](portable-wallpaper.png) | 壁纸场景：清透描边时间表，顶部新增「时间表 / 今日清单 / 本周打卡」切换，当前时间线与重叠卡片可见。 |
| [portable-over-work.png](portable-over-work.png) | 工作窗口场景：极简深色时间表叠在合成「产品周报」文档上，窗口标题栏、时间表、当前时间线正常。 |
| [portable-today.png](portable-today.png) | 今日清单：3 条未完成日程、2 条未完成待办、已完成分组（2 项）；勾选圆点、删除线、内联添加待办与右侧时间/「待办」标签均可见。 |
| [portable-week.png](portable-week.png) | 本周打卡：周一 12/14 至周日 12/20，4 个重复事项；已完成实心、过去/今天待完成描边、未来淡显、非计划日小点；本周完成 11/22；今天 12/18 高亮。 |
| [portable-today-420.png](portable-today-420.png) | 420×339 最小宽度：三个场景页签、日期、新增日程与列表不横向溢出；列表可滚动。 |
| [portable-week-420.png](portable-week-420.png) | 420×339 最小宽度：周网格 4 行 7 列完整显示，无横向溢出。 |

极简深色预设为 `PortableStyles/minimal-dark.json`（深色卡片 `#15181E`、暖色强调 `#F08A5D`）。预设测试覆盖 5 个内置样式与深色参数。场景选择写入 `DesktopPreferences.PortableScene`；今日/本周场景不会被失焦 2.5 秒定时器强制切回时间表。

### 设置页与账号

| 文件 | 验证点 |
| --- | --- |
| [settings-account.png](settings-account.png) | 左侧仅作导航；右侧单页滚动。用户名默认只读，右侧有「编辑」按钮；下方提供「退出登录」按钮与清除缓存提示。 |
| [settings-account-edit.png](settings-account-edit.png) | 点击「编辑」进入编辑态，显示「保存 / 取消」。 |
| [settings-nav.png](settings-nav.png) | 从「账号」点击左侧「桌面行为」，右侧平滑滚动到桌面分区，左侧高亮同步更新（截图为滚动完成后）。 |
| [settings-scroll-mid.png](settings-scroll-mid.png) | 点击「桌面行为」后约 60ms 的滚动中间态：右侧仍在「日程偏好 / 离线与同步」之间，左侧已高亮目标分区；独立 harness 日志记录滚动偏移 0 → 477.74 → 1028（约 535ms 停稳），验证是平滑滚动而不是切换页面。 |
| [settings-desktop.jpg](settings-desktop.jpg) | 「桌面行为」分区：极简深色外观、边框 70%，「空闲后自动鼠标穿透」下拉只显示描述「10 秒」，不再出现 `{ Seconds = 10, Label = 10 秒 }` 记录字符串；未露出临时安装路径。 |
| [settings-offline.png](settings-offline.png) | 「离线与同步」分区（在线态）：纯离线模式开关、多端同步与联网功能提醒；文案为「当前：在线，多端同步可用。开启纯离线模式后不会发起网络请求。」。 |
| [settings-offline-on.jpg](settings-offline-on.jpg) | 开启后：复选框选中、状态文案变为橙色、侧栏显示「纯离线模式 · 本机缓存」、底部状态显示纯离线提示。 |
| [appearance-panel.png](appearance-panel.png) | 浮窗「外观」面板：实色、清透描边、清透淡影、磨砂玻璃、极简深色五个预设，极简深色选中；浮窗在今日清单场景下仍可打开外观面板。 |

### 纯离线模式行为

- 仓库层与网络门禁由 NativeChecks 覆盖（503 项离线相关全量用例 + 本分支新增场景用例，合计 511 项通过）：离线冷启动不验证会话/不拉快照/不补传；`SyncNow`、`Refresh`、SSE、登录、直连 API、上传、遥测、更新检查与下载均不发请求；待办 create/completion/delete 走 `todo-sync` 队列并乐观投影；关闭离线后重新握手、全量同步并按顺序补传；401/403 保留缓存并提示重登。
- 备注图片冷启动读取缓存已放开 Session 断言；未命中时离线返回 503 且不发网络。
- 关闭离线后由 `DesktopIntegration` 调用 `Updates.Start()` 恢复自动更新检查；离线期间更新检查静默停用。
- 待办队列、事件、待安排与打卡均可离线保存；退出登录在离线模式下不发网络请求并清理本机缓存。

## 未验证 / 限制

- 未在真实桌面会话抓屏，透明/磨砂的实际桌面观感、多显示器与混合 DPI 未复核；需解锁会话后补真机截图。
- 当前 harness 只验证了开启离线模式的界面状态；关闭离线模式、退出登录的完整点击链路由仓库测试和代码审查覆盖，未在真实账号上走查。
- 待办 `todo-sync` 的幂等、确定性 ID 与回执字段按服务端 DTO 与 Android 实现对齐，并有服务端夹具向量测试；未连接真实服务端联调。
- 420 宽截图验证了今日清单与本周打卡；时间表窄布局沿用既有 420 验收逻辑与 NativeChecks 列宽策略。
- 设置页平滑滚动只保留滚动完成态截图；动画中间帧未逐帧验证。
- 本分支同时移除了 5 张含真实桌面/聊天/邮箱/终端目录的验收截图，并更新 2026-12-11/2026-12-15/2026-12-18 验收说明；Git 历史及 GitHub 旧提交中的图片仍存在，需单独授权后做历史清理。2026-12-11 其余真实账号截图尚未逐张复核。
