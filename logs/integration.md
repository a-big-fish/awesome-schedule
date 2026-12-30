# 集成与治理同步日志

集成记录包含源分支、提交、冲突处理、回归结果和主线同步状态。历史治理版本 1 的记录见 [GOV-001](../governance/GOV-001.md)。

## 2026-12-30 · Web 精确输入分钟网格与 1 分钟粒度

- 源码提交 `018c54c`（main，基线 `60ee0b8`），未发布、未改版本号。
- Web 精确输入小时/分钟两列改为 4:6，分钟网格撑满右侧列；时间带边缘拖动、带体平移、背景点选与精确输入分钟按钮均改为 1 分钟粒度，最小间隔仍为 15 分钟；键盘方向键 1 分钟、Shift 5 分钟。
- 验证：Web JS 312 passed、全量 pytest 748 passed / 8 skipped；Edge headless 时间带验收 24 项通过；新增分钟 21 可选与 1 分钟吸附测试。

## 2026-12-30 · Android 周视图默认三日与双指缩放

- 源码提交 `59f92d0`（main，基线 `cdd71ba`），未发布、未改版本号。
- 模式名称保持「周视图」；默认显示以选中日期为第一天的 3 天；两指缩小切回原来的 7 天周视图（周日首列），两指放大回到 3 天；双指期间不触发日期翻页或卡片长按。
- 验证：`CalendarLayoutTest` 通过；`assembleDebug -PusbFixture=true` 通过；Android 15 模拟器注入真实双指序列验证 3 天 → 7 天 → 3 天，文案始终为「周视图」。

## 2026-12-30 · Android 三日视图/拖拽选区与 Web 浏览器提醒

- 源码提交：Web `0f06331`、Android `42f4bad`（main，基线 `6e2c3fb`），未发布、未改版本号。
- Android：周视图改为以选中日期为第一天的三日视图（按 3 天翻页）；日视图第一次点按空白时间线出现可拖拽选区框（15 分钟吸附、默认 1 小时、最小 30 分钟），拖上下手柄调整起止，第二次点按框内打开新建表单并带入起止时间。
- Web：日历工具栏新增「浏览器提醒」开关；点击后请求 Notification 权限，使用 service worker 显示系统通知，点击通知打开对应事件详情页；48 小时内提醒、重复日程展开、localStorage 去重；浏览器提醒独立于手机/WinApp 渠道开关。
- 验证：Web JS 311 passed、全量 pytest 747 passed / 8 skipped；Android 主机测试通过、`assembleDebug lintDebug -PusbFixture=true` 通过；Android 15 模拟器实测三日视图与拖拽选区新建；Edge headless 验证权限/开关/service worker/通知 payload。
- 未验证：真机 Xiaomi `23124RN87C` 本轮安装确认被用户取消；真实 OS 通知弹窗与点击；浏览器关闭后的后台推送；真实账号/生产。

## 2026-12-30 · 时间带整体拖动、提醒渠道开关与 Android 日视图多任务

- 源码提交：Web `6187cf9`、Windows `2febc01`、Android `972d733`（main，基线 `a8318cb`），未发布、未改版本号。
- 时间带：WinApp 与 Web 的蓝色时间带均可拖动带体整体移动并保持时长；带体右上/右下显示实时起止时间；上下边缘手柄仍优先。WinApp `MoveBand` 与 Web `moveBand` 语义对齐（5 分钟吸附、范围钳制）。
- 提醒：三端事件模型/同步 payload 新增 `reminder_phone_enabled`/`reminder_windows_enabled`（默认 true）；Android 仅按手机渠道安排本机提醒，Windows 仅按 WinApp 渠道提醒；Web 存储两字段。日程编辑器新增「手机提醒」「WinApp 提醒」滑动开关，提醒时间、重复任务、星期、仅上班时间显示、任务跳过周末改为滑动开关，保存时持久化。
- Android 日视图：时间线横向溢出时，时间线区域内的横向滑动改为滚动时间线，不再触发日期翻页；显示横向滚动条与「左右滑动查看全部任务」提示。
- 验证：Web JS 289 passed、全量 pytest 746 passed / 8 skipped；Windows NativeChecks 786 passed、WPF 合成验收 88 passed；Android 主机测试通过、`assembleDebug lintDebug -PusbFixture=true` 通过；Android 15 模拟器 12 条重叠任务横向滚动全部可达，提醒渠道与星期开关可见。
- 未验证：真机 Xiaomi `23124RN87C` 本轮安装确认被用户取消；真实鼠标带体拖动、真实 WPF 开关截图、真实浏览器点击保存、真实闹钟端到端。

## 2026-12-29 · Web 时间带、三端重叠提示与 Windows 1.7.3 / Android 1.4.10 发布

- 源码提交 `546d0ee`（main，Web `b2915e7`、Windows `841c8aa`、Android `546d0ee`），已推送 `origin/main`。Tag：`windows-v1.7.3-20261229-01`、`android-v1.4.10-20261229-01`。
- Web：`uv run awesome-schedule --reload` 服务已重启并验证公网 `https://schedule.hunaochufang.xyz/download/windows` 200、显示 Windows 1.7.3；公网 `personal_time_band.js` / `personal_time_picker.js` 200 且包含时间线/时间带实现。发布过程中服务曾被外部任务停止，已恢复。
- Windows 1.7.3：Velopack 打包成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release `windows-v1.7.3-20261229-01` 上传 EXE/ZIP；下载页显示 1.7.3，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。清理 1.7.0/1.7.1 安装资产，保留 1.7.2/1.7.3。
- Android 1.4.10：`assembleRelease` 成功，zipalign + apksigner（渠道 debug 证书 `f31fe672…50e9`）；R2 上传 APK 与 `latest-arm64-v8a.json`，公网清单显示 1.4.10 / 1340，APK SHA-256 `dbd98b76…68180` 与签名指纹核对通过；清理 1338 APK，保留 1339/1340。
- 验证：Web `node --test tests/js/*.test.cjs` 281 passed、`uv run pytest -q tests` 739 passed / 8 skipped；Windows NativeChecks 763 passed、WPF 合成验收 68 passed；Android 主机测试通过、真机新建冲突自动保存与 Toast 验收通过。
- 校验值：Windows EXE `8A25B7CC…A1B5D`、MSI `8A6EAC2A…32B68`、完整包 `E056754D…52E1C`；Android APK `dbd98b76…68180`。

## 2026-12-24 · Windows 1.7.1 发布

- 源码提交 `d1da09c`（main），Tag `windows-v1.7.1-20261224-02`。包含液态玻璃“玻璃色调”横排三按钮、液态玻璃保持默认关闭文字自适应（回退 `fd02e8e`）、日视图重叠日程按优先级排列列。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **683 项通过**；Velopack 1.7.1 构建成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release `windows-v1.7.1-20261224-02` 上传 EXE/ZIP；下载页显示 1.7.1，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.6.13 安装资产，保留 1.7.0/1.7.1；Tag 与版本记录保留。
- 校验值：EXE `3EFED03C…5B3B`、MSI `9E033A8D…5DCE`、完整包 `ABC101CA…3015`。

## 2026-12-24 · Windows 1.7.0 发布

- 源码提交 `0614938`（main），Tag `windows-v1.7.0-20261224-01`。包含液态玻璃外观、文字自适应拆分、我的面试默认页/列表整理、时间选择器交互/缩放、重复任务只选时间/软删除、设置页分类切换/圆形滑块/快捷详情图片等。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **682 项通过**；Velopack 1.7.0 构建成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release `windows-v1.7.0-20261224-01` 上传 EXE/ZIP；下载页显示 1.7.0，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.6.12 安装资产，保留 1.6.13/1.7.0；Tag 与版本记录保留。
- 校验值：EXE `C23F0167…3668`、MSI `6C15A6BF…0A77`、完整包 `D2D1BFEB…B6E2`。

## 2026-12-23 · 关闭性能 issue #10/#17/#18

- 本轮补充：Android SSE 401/403 停止重连（`16793e6`）、Web GZip 压缩（`71cfc9a`，尊重 `gzip;q=0`，跳过 SSE）。
- 验证：`uv run pytest -q tests` 711 passed / 8 skipped；`node --test tests/js/*.test.cjs` 220 passed；Android `assembleDebug`/`lintDebug` 通过。
- 已评论并关闭 #17（12-18 报告，由 #18 覆盖）、#18（12-22 报告，应用层修复完成）、#10（应用层修复完成；`503=0` 未满足，外部 DB 网络抖动需基础设施侧排查）。

## 2026-12-23 · Windows 1.6.13 发布

- 源码提交 `1212b53`（main），Tag `windows-v1.6.13-20261223-03`。包含重复任务只选时间、时间选择器重做（右侧日程与空闲预览/冲突筛选）、编辑器底部操作栏、设置页恢复左侧分类切换、圆形滑块、重复任务软删除保留完成记录。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **609 项通过**；真实 WPF 控件离屏合成验收 29 项通过；Velopack 1.6.13 构建成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release `windows-v1.6.13-20261223-03` 上传 EXE/ZIP；下载页显示 1.6.13，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.6.11 安装资产，保留 1.6.12/1.6.13；Tag 与版本记录保留。
- 校验值：EXE `840E9BB1…4793`、MSI `433AD2A9…5F27`、完整包 `87312B2E…BF5D`。

## 2026-12-23 · Windows 1.6.12 发布

- 源码提交 `949e090`（main），Tag `windows-v1.6.12-20261223-02`。包含随身日程自适应前景色、无底片风格时间网格/当前时间线避让文字墨迹、当前时间等文本接入自适应前景色。
- 验证：Release 构建 0 错误（3 个既有警告）；NativeChecks **587 项通过**；Velopack 1.6.12 构建成功；R2 上传 EXE/MSI/完整包/清单/签名并校验；GitHub Release `windows-v1.6.12-20261223-02` 上传 EXE/ZIP；下载页显示 1.6.12，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- 清理：R2/GitHub/本地移除 1.6.10 安装资产，保留 1.6.11/1.6.12；Tag 与版本记录保留。
- 校验值：EXE `A8EB5C52…ECA3`、MSI `FB4AC186…0B3E`、完整包 `17565771…5C34`。

## 2026-12-23 · Windows 1.6.11 与 Android 1.4.9 发布

- 源码提交 `ef7ce48`（main），Tag `windows-v1.6.11-20261223-01`、`android-v1.4.9-20261223-01`。Windows 1.6.11 包含 12-18 离线模式/设置页改版与 12-21/22 期限色、期限图例、自动优先级 21–30；Android 1.4.9 包含重复系列编辑、期限色/默认提醒、期限图例、自动优先级 21–30 与桌面组件同步。
- Windows：Velopack 1.6.11 构建成功，R2 上传 EXE/MSI/完整包/清单/签名并逐项校验；GitHub Release `windows-v1.6.11-20261223-01` 上传 EXE/ZIP；下载页显示 1.6.11，`/download/windows/installer` 302 指向 R2；更新清单 RSA 验签通过，安装程序未做 Authenticode 签名（`signing.status=pending`）。
- Android：`assembleRelease`（versionCode 1339 / versionName 1.4.9）+ zipalign + apksigner（渠道 debug 证书 `f31fe672…50e9`）；R2 上传 APK 与 `latest-arm64-v8a.json`，公网清单显示 1.4.9 / 1339，APK SHA-256 与签名指纹核对通过。
- 清理：R2/GitHub/本地移除 Windows 1.6.9 与 Android 1337 安装资产，保留最近两个版本（Windows 1.6.10/1.6.11、Android 1338/1339）；Tag 与版本记录保留。
- 校验值：Windows EXE `B87B07A7…EF35`、MSI `D23E98F2…FD77`、完整包 `152B2E3B…F532`；Android APK `997AA7B9…F08F`。

## 2026-12-18 · 性能监控锚点补齐与巡检报告（本地提交）

- 本地提交 `2bb5044`：补齐服务端/Web/Android/Windows 性能节点映射与测试；`a25588a`：提交 `governance/performance-review-2026-12-18.md` 与日志。未推送 `main`。
- 验证：`uv run pytest -q tests` 681 passed / 8 skipped；`node --test tests/js/*.test.cjs` 169 passed；Windows Release + NativeChecks 511；Android `assembleDebug` + `lintDebug` 通过。
- 性能巡检与本地压测结论见报告；GitHub issue [#17](https://github.com/a-big-fish/awesome-schedule/issues/17) 已提交，并在 #10 留下复测评论。

## 2026-12-18 · Windows 1.6.10 发布

- codex/detail18 快进至 54e5d08，Tag windows-v1.6.10-20261218-03。北京时间 17:11 构建，日程侧栏、提醒、密码框及托盘菜单关闭重入修复。409 项检查通过，另见 Windows 日志的原生交互验证。
- [下载页](https://schedule.hunaochufang.xyz/download/windows) 返回 200 并显示 1.6.10。[GitHub 镜像](https://github.com/a-big-fish/awesome-schedule/releases/tag/windows-v1.6.10-20261218-03) EXE 摘要一致。R2、GitHub 已移除 1.6.8 安装资产，保留版本记录。
- 使用客户端 User-Agent 下载，EXE、MSI、更新包及清单签名逐一比对通过。更新清单 RSA 验签通过，安装程序未做 Authenticode 签名。
- EXE SHA-256 6E99910FCB5D69412D86C0D8D045BC0C428AE492DF9244A7D9A1E92A5012DE31
- MSI SHA-256 875ADD2BB01496CE758F8A05261AE850A2F44A06C15E979C2BB4789242DD35B3
- 完整包 SHA-256 6A9C5D594B140450F31D3187A5107FBBB56EAE61C63ADB05B8AB355D4295856C

## 2026-12-18 · Windows 1.6.9 发布

- 源码提交 `c4bfde0`，Tag `windows-v1.6.9-20261218-01`，版本 `1.6.9`。随身日程重叠日程改为按可用宽度自适应缩放：先等分列宽并缩放文字/内边距，缩到 48px 仍放不下才折叠到「另有 N 项重叠」。
- Release 构建 0 错误，NativeChecks 395 项通过；R2 清单、下载页与 GitHub Release 已更新。按治理只保留最近两个版本安装包（1.6.8/1.6.9）。

## 2026-12-18 · Windows 1.6.8 与 Android 1.4.8 发布

- Windows：源码提交 `789745c`，Tag `windows-v1.6.8-20261218-01`，版本 `1.6.8`。托盘右键菜单改为圆角 WPF 菜单；提醒改用 Windows 原生 Toast（带延后 1/5/15 分钟按钮），不可用时回退托盘气泡；设置新增「发送测试提醒」。R2 清单、下载页与 GitHub Release 已更新。
- Android：源码提交 `789745c`，Tag `android-v1.4.8-20261218-01`，版本 `1.4.8`、`versionCode 1338`。日程详情新增「设为系统闹钟」，调用系统时钟 App 的 `AlarmClock.ACTION_SET_ALARM`，补 `SET_ALARM` 权限。正式包用 `assembleRelease` + zipalign + apksigner 签名（沿用渠道 debug 证书），公网清单已更新，真机安装后验证系统时钟出现对应闹钟。
- 两端按治理只保留最近两个版本安装包（Android 1337/1338，Windows 1.6.7/1.6.8），旧产物已从 R2 清理。

## 2026-12-15 · GitHub #10–#16 修复与验收

- 基线 `1a60368`（本地与 `origin/main` 一致）。在独立工作树按端修复并重放到整合分支 `codex/github-issues-20261215`：Web 提交 `62fe527`（#11）、Windows 提交 `5ba578b`（#12）、服务端性能提交 `84ba982`/`324480d`/`9351fb2`/`4274e97`（#10）、Android 提交 `7dd6f91`/`13c943d`/`60d2da3`/`c9e4601`（#13–#16）；日志与性能报告作为后续文档提交。主工作区原有 iOS 未提交改动未触碰。
- #11：模型配置页与简历助手弹窗改为准确披露密钥会提交服务器、获取时转发 API URL、保存后按账号加密持久化；默认模型提示依据接口实际 `default` 项，不再误称 `.env` 默认。
- #12：Windows 队列保存提示区分断网与会话过期；恢复网络未重登不发送、同账号重登立即补传且每个 operation id 只提交一次；修复本地 `RequireOnline` 401 被误判会话失效。
- #13–#16：Android 直连 ASR 仅对真实 HTTP 错误/超时/空结果写入 30 分钟冷却；同步面板按日程/待办与八股收藏分别统计并覆盖无快照/无待提交/待同步/失败/已确认，收藏列表给出 50 条上限；会话过期只读、保存明确未保存、取消/同账号登录保留草稿且不自动入队、跨账号丢弃；登录后先校验账号再同步，校验期间禁止保存/入队，未验证/跨账号/cookie 变更均 fail-closed 丢弃草稿；语音原文默认不写入备注，勾选才附带并在预览提示，手动填写保留校对文本。独立复核发现的预热异常、SSE 观测口径与上述登录竞态均已在合并前修正。
- #10：只读复算 7 天 22,472 条性能样本并逐条 trace/日志对齐，确认长尾集中于应用→数据库网络瞬断与重启窗口，Windows `mobile` 19–35 秒主要是 SSE/版本通知而非快照；19–45 秒由借出连接检查阻塞、GET 只读 COMMIT 未计入阶段、启动期 admin/schema 锁竞争叠加。已合入主动数据库健康探测与快速失败、恢复重建池、GET 共享连接 autocommit 与 `db_release`、普通池 statement/lock 超时、SSE 单列 `mobile_stream`（错误/慢样本仍计入全局）、认证 schema 预热与 15 秒优雅停机；剩余外部 DB 网络风险与复测口径见 [性能排查记录](../governance/performance-review-2026-12-15.md)。#10 暂保留跟踪一个复测周期。
- 验证：整合工作树全量 Python 657 通过、8 跳过；Node 168 通过；Windows Release 构建 0 错误、NativeChecks 391 项通过；Android 主机测试 48/21/45/35 + 既有 `NativeOutboxTest` 通过，`assembleDebug`/`assembleDebug -PusbFixture=true`/`lintDebug`（含 fixture）通过（0 error / 51 warning / 1 hint，无新增告警类型），Redmi 13C 干净构建 D（`60d2da3`）合成夹具 52 条断言/47 张截图；详见各端日志与 [Android 验收记录](../app/acceptance/2026-12-15/android-issues-13-16/README.md)。
- 本次只做源码修复与主线整合；按既有 issue 修复先例，未构建/发布 Windows、Android 正式安装包，也未改版本号与 Tag。Web/服务端随现有部署进程热重载的实际状态与公网结果在交付记录中注明。
- 部署状态：`main` 推送 `ed14c41` 后，本机 8291 生产进程自动热重载。旧 worker 于 23:28:14 进入 graceful shutdown，因旧代码尚无 15 秒上限被 SSE 连接拖住；为避免长时间 503，人工停止旧 worker，23:29:03 新 worker 启动，Calendar listener 与健康探测正常。公网 `/my-schedule`、`/auth/login` 返回 200；性能库已出现 `mobile_stream` 请求/鉴权/`db_release` 样本，后续热重载将由 15 秒上限约束。Windows/Android 安装包未发布。

## 2026-12-15 · 三端工作时间外自动取消仅上班时段显示

- 基线 `b01d806`（任务期间 `main` 并发合入 README 效果图提交；任务分支已重放到该基线）。Web 提交 `bd867f7`、Windows 提交 `9e63733`、Android 提交 `ebe2936`，在任务分支 `codex/calendar-workday-only-auto-uncheck` 上依次提交并快进 `main`。
- 规则：事件编辑器主动修改开始或结束时间后，任一端早于上班或晚于下班（含跨午夜两端）即自动取消本端“仅上班/工作时间显示”勾选；边界保留；邀请解析、快捷时间、快速记录草稿同规则；既有日程/离线草稿不自动变更，手动重新勾选保持不变，时间回到工作时段不自动回勾。日历时间轴拖动改期和延期不经过编辑表单，未纳入本次。
- 验证：Web 浏览器脚本 164 项、页面/工作时段 Python 32 项、隔离 Chromium 合成流程；Windows 便携 SDK Release 构建 + NativeChecks 311 项；Android `assembleDebug`/`lintDebug`、主机 `WorkdayWindowTest` 30 项、Redmi 合成验收 32 条断言 + 21 张截图。详见 [Web 日志](web.md)、[Windows 日志](windows.md)、[Android 日志](android.md) 与[验收记录](../app/acceptance/2026-12-15/android-workday-only/README.md)。
- 本机 8291 生产进程从当前工作树自动重载；公网带版本号的静态脚本已含新规则，`/my-schedule` 返回 200。本次未升级/发布 Windows 与 Android 安装包（需另行确认渠道发布与签名材料；本机常用路径未发现 Velopack CLI 与正式 Android 签名密钥）。

## 2026-12-14 · iOS 适配准备

基线 5e392a8。将 iOS 纳入主 Agent 分工和模块索引，新增目录、开发规范与验收入口。首版范围和工程配置等待 PRD 校准。仅文档和目录调整，未更改已发布端的运行逻辑或分发流程。Windows 1.6.7 独立复验见 [Windows 日志](windows.md)。

## 2026-12-12 · Windows 1.6.4 发布

- 源码 `3c92e25`，Tag `windows-v1.6.4-20261212-01`。发布原生八股广场、半屏日历单卡限宽、随身日程解锁后新增。
- Windows Release 和 284 项 NativeChecks 通过，隔离 PostgreSQL 上 626 项 Python 测试通过。真实 WPF 窗口使用合成数据复验分页、复习、收藏、离线缓存、半屏布局与浮窗入口。 [验收记录](../windows/acceptance/2026-12-12/windows-bagu-and-calendar/README.md)
- Windows 下载页、R2 更新清单与 GitHub EXE/ZIP 镜像已发布。公开 RSA 更新清单及签名与本机匹配，Setup EXE、MSI、完整包全量字节校验通过。Setup EXE SHA-256 为 `BB275D0F0B0940256483AD205D3D49ED3DF5800FEC7528DD0DB46A4D6DC82D95`。 [下载页](https://schedule.hunaochufang.xyz/download/windows)

## 2026-12-14 · Windows 1.6.7 更新下载修复发布

- 源码提交 `dbb7700`，Tag `windows-v1.6.7-20261214-01`，版本 `1.6.7`。应用内更新改为断点续传 + 本站镜像回退 + 45 秒停滞判定，去掉固定 10 分钟总超时；日程详情把「完成」改为醒目的「标记完成 / 恢复未完成」。
- 诊断日志确认旧版失败原因为 `update_download` 在 600000ms 处 `TaskCanceledException`（85MB 包在慢速网络下被总超时取消）。公网清单签名、nupkg SHA-256 与大小均核对一致；NativeChecks 303 项通过。
- 清理了 32 个已合并或已过期的任务工作树（`~/.codex/worktrees`），仅剩 `remarks-android` 目录被其他进程占用暂未删除；分支历史保留。

## 2026-12-12 · Android 1.4.5 竖屏与闪退修复发布

- 源码提交 `2146554`，Tag `android-v1.4.5-20261212-01`，版本 `1.4.5`、`versionCode 1335`。锁定竖屏（`MainActivity` 与组件配置页 `screenOrientation="portrait"`），并修复偶发闪退：销毁后线程池提交、后台回调弹窗、PDF 翻页 OOM、拖动状态残留、保存资料失败按钮禁用、JobScheduler 与 launcher pin 异常兜底。
- 公网清单已更新为 1.4.5 / 1335，真机安装后强制旋转到横屏仍保持竖屏；模拟器两轮启动/返回无 FATAL。按治理只保留最近两个版本安装包（1334/1335）。

## 2026-12-11 · Android 1.4.4 八股广场发布

- 将移动分页、分类兼容层和 Android 改动重放到 `main`。发布源码 `b5cf500`，Tag `android-v1.4.4-20261211-03`。已有题卡按需投影分类，保留已细化的人工标签。
- 625 项 Python 测试通过。用隔离 PostgreSQL 和 47 张合成卡片核对稳定随机分页、有效标签、跨账号隔离与保留笔记。Android Debug 构建和 lint 通过。模拟器验证了第 20 张后连点、断网收藏、冷启动读缓存、后台补传、取消收藏，以及首屏响应较慢时保留答案面。 [验收记录](../app/acceptance/2026-12-11/android-bagu-mobile/README.md)
- 已通过现有部署进程上线移动接口，公网登录配置返回 200，未登录调用两个八股接口均返回 401。Android 正式 ARM64 包版本 `1.4.4`、`versionCode 1334`。已核对公开更新清单、下载页和 APK 的大小与 SHA-256 `5b9b0ad960dde7f00b897b6f79b8a52cd7c292c6f31f9b16e22d65157742f5af`。 渠道与正式暂存保留 1333、1334。 [下载页](https://schedule.hunaochufang.xyz/download/android)

## 2026-12-11 · Android 1.4.3 与 Windows 1.6.3 发布

- Android：源码提交 `cf895cd`，Tag `android-v1.4.3-20261211-01`，版本 `1.4.3`、`versionCode 1333`。我的页整理、详情固定编辑栏、长按拖动、风格统一、退出登录红色、去服务地址，以及原生八股广场记忆卡片（服务端 JSON API 见 `c45a1a5`）。
- Windows：源码提交 `543b55f`，Tag `windows-v1.6.3-20261211-01`，版本 `1.6.3`。时间红线加粗置顶、详情居中、按住拖动改时间/优先级（含重复/跨天）、账号合并进设置与版本并去掉服务地址。
- 两端公网清单、下载页与 GitHub Release 均已更新；Android 真机安装 1.4.3，Windows EXE 匿名 HEAD 200。按治理只保留最近两个版本安装包（Android 1332/1333，Windows 1.6.2/1.6.3）。

## 2026-12-11 · Android 1.4.2 与 Windows 1.6.2 发布

- Android：源码提交 `ee930a4`，Tag `android-v1.4.2-20261211-01`，版本 `1.4.2`、`versionCode 1332`。全屏登录页与记住账号密码、去掉顶部标题栏、面经/我的浮动语音按钮、「我的」行式开关。公网清单已更新，真机安装后「关于」显示 1.4.2。
- Windows：源码提交 `df40aa4`，Tag `windows-v1.6.2-20261211-01`，版本 `1.6.2`。日程卡片文字排版与「新点子」面板定位。R2 清单、下载页与 GitHub Release 均已更新，EXE 匿名 HEAD 200。
- 两端均按治理只保留最近两个已发布版本的安装包：Android 保留 1331/1332，Windows 保留 1.6.1/1.6.2，旧 preview 资产已从 R2 清理。

## 2026-12-10 · Android 1.4.1 发布

- 源码提交 `68c91f7`（离线优先与闪退加固），Tag `android-v1.4.1-20261210-01`。版本 `1.4.1`、`versionCode 1331`，ARM64，沿用渠道现有 debug 证书 `f31fe672…50e9`。
- 公网清单 `https://cfr2.hunaochufang.xyz/android/latest-arm64-v8a.json` 已更新为 1331，APK 大小 90011802、SHA-256 `1b2bed21…2cad68`，匿名读取与 HEAD 均 200。
- 真机 Redmi 13C 5G 安装 1.4.1 后，「我的 → 关于」显示版本 1.4.1 / 版本号 1331 / 当前已是最新版本，证明更新源可读且比较逻辑生效。发布前渠道为 `1.4.0-alpha7.1330`（2026-12-09），此后无 Android 发布。
- 生产服务 `https://schedule.hunaochufang.xyz` 当前返回 503「系统升级维护中」，登录与真实同步待维护结束后复验。

## 2026-12-10 · 日程编辑修复联验

- 将 Web 分支 `7a35175` 重放到同步主线。合成数据验收重叠提示、备注区光标、跨段选区、异步图片乱序和窄屏。最终全量检查为 Python 597 项、Node 141 项通过。
- Android 现装旧版本与当前源码做过 USB 比对。通过隔离服务上传和同步的 PNG 已在 Android 预览和详情验收。 [图片验收](../app/acceptance/2026-12-10/android-note-image-real-backend/README.md)

## 2026-12-10 · 三端日程实时同步

- 按服务端、Web、Windows、Android 顺序，将 `c01b589`、`4206027`、`2b16387` 和 `f308d2a` 整合到基线 `b5f7be9`。旧同步端点、出站队列和写入回执继续使用。 [契约与上线回退](../governance/sync-notifications.md)
- 隔离 PostgreSQL 上全量 Python 测试 596 通过，Node 139 通过。Windows .NET Release 构建通过，原生检查 272 项通过。Android Debug 构建、lint 和模拟器验收通过。 [Android 模拟器记录](../app/acceptance/2026-12-10/android-live-sync/README.md)
- 合成 Android 出站命令通过真实 HTTP 和隔离 PostgreSQL 写入。Windows 主窗隐藏、随身日程打开时，新日程于 HTTP 200 后约 318 毫秒出现在随身日程。另用真实 Edge 验证无手动刷新更新日程表，约 404 毫秒。

## 2026-12-09 · 面试工作区与三端备注图片

- 服务端、Web、Windows 和 Android 的任务提交已重放到当时的本地主线 `9c47996`，沿用既有平台 API。面试历史和来源诊断字段保持兼容旧会话。已完成 Web 和 Android 合成数据现场验收。
- Python 588 通过，5 例独立 PostgreSQL 测试因配置跳过。JavaScript 132 通过。Windows x64 Release 及 262 项原生检查通过。Android 两轮 Debug 构建、lint 和模拟器验证通过。 [Android 截图与版本](../app/acceptance/2026-12-09/android-note-images/README.md)
- 现有日程的一张不可见 PNG 已逐项修复并回读，题库 6 张草稿补答已复查。配套的部署和正式安装包按交付授权处理；同步通知仍为 [设计提案](../governance/sync-notifications.md)。

## 2026-12-09 · 迭代发布与产物保留规则

- 发布节奏改为每项已验收的具体改动完成即发布该端，不再累计三个改动；Windows、Android 版本号按端独立递增，去掉 `preview`、`alpha` 等预发布后缀。
- Tag 统一为 `<端>-v<版本>-<YYYYMMDD>-<NN>`；每端只保留最近两个已发布版本的安装包，清理更早版本的本地产物、R2 更新对象和 GitHub Release 安装包资产。
- 本次只更新根治理与 Android 规范，未执行构建、发布、打 Tag 或远端同步。

## 2026-12-09 · 三端整合与单一主线

- 源分支按检查顺序为 Web `3e093ee`、Windows `7984106`、Android `39c7179`。三个分支在同一条提交链上，共享本地 `main` 的 `ae7f39f`，整合前远端 `main` 为 `a4996a6`。
- Web 和 Windows 修正 rebase 到 Android 分支头，得到 `f0f3181` 和 `e38b223`；Android 验收脚本修正为 `e574d5b`。治理版本 1 的 `cb28b68` 在该整合结果上重放为 `4171b08`。以上 rebase 无冲突。
- 根规范升级为治理版本 2，确立唯一长期开发主线 `main`。旧平台分支保留历史引用，新开发从主线建立临时分支。
- 整合回归为 Python 585 通过、5 个 PostgreSQL 集成用例按配置跳过；JavaScript 132 通过。Windows x64 Release 构建与 260 项原生检查通过；Android Debug 构建、lint、主机日历检查和独立包名模拟器验收通过。 [Android 验收证据](../app/acceptance/2026-12-09/android-mainline/README.md)
- 主线按用户授权快进并正常推送。具体远端交付 SHA 以 `git ls-remote --heads origin main` 为准。此次整合未开启线上部署或客户端发版。

## 2026-12-12 · GitHub #9 离线与跨端日程修复

基线 059ceaf。服务端 2cc4f7e，Web 0100ebb，Windows b54692b，Android 9cf0329。使用同一账号的原始表单字段作三方合并，时间重叠 409 与同字段修改 412 分开。服务端必须先支持 base_event，新版三端再启用。未携带基线的历史操作保持旧语义。

- 独立 PostgreSQL 测试库 pytest -q 631 通过，node --test tests/js/*.test.cjs 147 通过。uv build --wheel --python 3.12，独立目录安装后从源码外导入 personal_event 与共享时间模块通过，未包含 app/acceptance。
- Windows Release、289 项 NativeChecks 和合成 WPF 表单检查通过。Android Debug、lint 和 NativeOutbox 主机回归通过。Redmi 系统多次拒绝验收包，模拟器缺少系统镜像，未验证真机。此次为 GitHub 源码修复，未发布原生安装包。
- 主问题六项及部分附加建议已处理。后台进程恢复、提醒差量重排、增量协议和模拟面试体验建议不在本次修复范围。

## 2026-12-14 · 图文完成注释与口语跨天解析

- 基线 ae7df1a，服务端 4eddf8c，Web ec234e6，Windows a1af4fc，Android 938dc93。三端共用 completion_note、重复实例日期映射及私有图片 URL。恢复后清除当次注释，原任务备注不变。新增图片需要联网。
- 隔离 PostgreSQL 下 pytest -q 636 项通过。增强图片与移动端规则请求断言后 31 项相关测试复验通过。node --test tests/js/*.test.cjs 149 项通过。合成浏览器弹窗、服务端模拟对象存储、移动快照及 291 项 Windows 原生检查通过。Android 编译、lint 和 JVM 回归通过，Redmi 拒绝 USB 安装，未真机验收。本次记录为代码整合，未分发原生包。
- 明后天、明天后天按明天至后天，这两天按今天到明天，这周从今天到周日。未指定时间使用账号工作时段。性能仅统计与提单 https://github.com/a-big-fish/awesome-schedule/issues/10 ，未调整性能实现。

## 2026-12-14 · 日历交互和重叠提醒

- 基线 dda838e，分支 codex/dec14cal-main。整合 Android 手势、详情、横屏及桌面图标，Web 当前时间定位，三端新建首次确认重叠、编辑改为非阻塞提示。Node 151 项、Windows 295 项、Android lint 和 JVM 测试通过，Redmi 使用独立包和合成数据，未执行真实账号跨端写入。

## 2026-12-14 · 客户端发布与复核

- 发布源码 46d2cdc，Web 公网 app.js 返回 200 并含 resumeWhenIdle。Windows 1.6.5，Tag windows-v1.6.5-20261214-01，公开 EXE SHA-256 BC0B868A0B69C7193081C88EB377F4F80161EA8EFF2624AF36DB3FD48EB72364。R2 清单、签名、完整包、MSI 和 EXE 逐字节核对，GitHub EXE 和 ZIP 验证通过。更新清单有 RSA 签名，安装程序无 Authenticode 签名。
- Android 1.4.6 / 1336 误用占位服务地址，已回退清单并撤下安装包。修正版 1.4.7 / 1337，Tag android-v1.4.7-20261214-02，明确指定 https://schedule.hunaochufang.xyz，正式 Release 构建，沿用原渠道证书。公开清单与 APK 逐字节验证，SHA-256 f55dd2a84e8edcf577eb55c35494e3b544e0964c1ebd78188d33dbdf899bbd04。保留 1335、1337。增加发布前调试标志和默认地址检查。未覆盖用户设备正式版。

## 2026-12-21 · 三端期限强调色与默认开始提醒

- 基线 84284fa，Web/Server 7e472ce、Android 13f0e30、Windows e2f062e（控件验收 d04cc7c）。四档低彩度高明度 OKLCH 暖色映射为固定 sRGB 背景 #FFF7E7、#FFF0D5、#FCE4DC、#FBE1E5，分别在剩余 72、24、6、1 小时以内使用，逾期保持最后一档。重复、完成及废除排除，按实际结束时间重算，不改变存储优先级及同步协议。
- Web/Windows 在载入、恢复前台及每小时刷新，Android 按可见日程期限档位切换或恢复前台更新，桌面小组件沿用既有刷新频率。新建默认开始时提醒 [0]，已有设置和显式关闭不变，解析端支持明确提前提醒及不提醒。
- 联合复验 pytest 684 通过、8 跳过；退出阶段 pytest 临时目录清理有权限警告，进程退出 0。Node 170 通过；Windows Release 构建成功，NativeChecks 528 通过，真实 WPF 离屏控件验收 10 通过；Android Debug、lint、JVM 检查及 Redmi 独立验收包真机测试通过，颜色取样确认阈值自动过渡。Web 本地合成数据浏览器验证通过。
- 尚未验证真实通知投递、Android 桌面小组件真机显示、Windows 多屏实际交互。此次为本地源码交付，未推送或发布。

## 2026-12-21 · 三端期限紧迫度图例

- 基线 32cbd8b。三端添加统一色标，Web 与 Windows 常驻、Android 弹窗。Web 定向 4 项 pytest 通过，Windows Release 构建通过，Android Debug/lint 和 Redmi 合成验收通过。本地源码修改未发布。

## 2026-12-21 · 三端配色平衡与重复任务布局

- 基线 27932f9。背景专用于期限、优先级通过细边线和数字表达。日时间轴常规从左、重复从右，独立占用横向空间。周/月日期列维持日期语义。
- 并行执行器额度不足，主 Agent 串行完成三端改动。Web 定向测试及 Chrome 合成实测、Windows 构建及 529 项检查、Android 构建 lint 与 JVM、Redmi 真实夹具验收通过。未发布。

## 2026-12-21 · 三端期限自动优先级 21–30 与 Web 配色

- 基线 `b0c66cf`。Web/Server、Android、Windows 三端实现期限自动优先级 21–30（仅显示排序，不写入 API/数据库）；手动优先级 1–20 继续持久化/同步；72/48/36/24/18/12/6/3/2/1h → 21–30，逾期 30；>72h/重复/完成/废除沿用手动。Web 常态底色改为 `#EAF2FF`，四档期限色不变；临期卡片横向拖动不改自动优先级。
- 验证：Web `node` 180 通过、Python 690 passed / 8 skipped；Android `assembleDebug lintDebug` 成功、主机 `CalendarLayoutTest` 通过；Windows Release 构建成功、NativeChecks 556 通过；Web Edge headless 验收 4 张截图、Windows WPF 离屏验收 4 张截图。未推送/发布。
- 关联提交：`ebf757b`。

## 2026-12-22 · 近两日性能巡检与长尾修复

- 只读复算最近两天 4,666 条；服务端 >10s=0、>5s 1 条（6.11s 重启后 DB 预热/抖动）；请求级 503 24 条（外部 DB 网络抖动）；客户端 >10s 4 条（Web 11.1/11.4s、load 10.0s、longtask 70.8s 伪影）。
- 修复：`app/main.py` 启动窗口 `startup_ready` 门禁 + `performance_collector.js` longtask 采集忽略后台/>30s；测试通过。报告 [performance-review-2026-12-22.md](../governance/performance-review-2026-12-22.md)；GitHub issue #18 已提交，并在 #10 留下复测评论。
- 关联提交：`bcbb28b`。
