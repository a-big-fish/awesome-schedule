# Android 界面刷新验收（登录页 / 去顶栏 / 浮动语音 / 设置开关）

本轮处理四条界面反馈：全屏登录页与「记住账号密码」、去掉顶部「Awesome Schedule」标题栏并把「更多」入口并入「我的」、面经与我的页新增可拖动浮动语音按钮、把「我的」设置改成行式开关。

## 设备与构建

- 设备：Redmi 13C 5G（`HIKVYTYLX84PBMIV`），Android 13，USB 连接，720×1600 / 320dpi（360dp 宽）。
- 包名：`xyz.hunaochufang.awesomeinterview.acceptance`（`-PusbFixture=true` 调试验收包）。
- 截图对应版本：`versionCode 1437`，`versionName 1.4.0-alpha4.437-df40aa4.20261211134609`，APK SHA-256 `041dddfd61318c091d873da7265a640363513477b382b6defc8074048cd98a4d`。
- 最终源码构建（当前装机）：`versionCode 1438`，`versionName 1.4.0-alpha4.438-c603a9a.20261211140504`，APK SHA-256 `344f752a6c504659add76cf685ae0145937345f2d25291c77ae6f3e6be3ad693`；相对截图版本只改了 GLM 提示文案（「我的 → 日程解析」改为「我的 → 模型与解析」）并补了浮动按钮取消后的可见性刷新，界面无差异，已装机复验启动与日历。
- 服务端：`http://127.0.0.1:8878` 的合成夹具（`adb reverse tcp:8878 tcp:8878`），账号 `fixture@example.com`，日历与面经均为合成数据。
- 构建：`assembleDebug -PusbFixture=true`、`lintDebug -PusbFixture=true` 均通过（lint 48 条告警，均为既有类型：SetTextI18n、ViewConstructor、ClickableViewAccessibility 等，新增文件无新增告警）。

## 改动与验证

### 1. 全屏登录页与记住账号密码

- 原来的小弹窗换成整页登录：品牌行、30sp 大标题与副标题、带可见标签的账号/密码输入框、大号主按钮、注册与忘记密码次要操作、底部协议说明。
- 登录、注册、找回密码、重置密码四种模式共用同一页，标题、副标题、字段和按钮文案随模式切换。
- 勾选「记住账号密码」后，账号与密码用现有 AndroidKeyStore AES-GCM 加密写入 `noBackupFilesDir/login-<账号摘要>.bin`，`SharedPreferences` 只保存账号名；不勾选登录会删除该文件与记录。切换账号会先清掉上一个账号的文件。
- 验证：登录后 `no_backup/` 出现 91 字节的 `login-cf43....bin`，`shared_prefs/login-remember.xml` 只有账号名；退出登录后重新打开登录页，账号与密码自动填入且勾选框为选中（[02-login-remembered.png](02-login-remembered.png)）；取消勾选再登录，`login-*.bin` 与记录被删除，登录页回到空白（[01-login-empty.png](01-login-empty.png)）。
- 服务端契约未改，仍走 `authForm("/auth/login", ...)` 等原有表单接口。

### 2. 去掉顶部标题栏

- 删除顶部 `Awesome Schedule` 横条与其中的麦克风、「更多」按钮；日历内容直接从状态栏下方开始，状态栏颜色随页面切换（日历白、我的浅灰）。
- 「更多」里的入口并入「我的 → 日历与入口」：日历选项、本周待办、快速记录、我的面试、桌面组件、管理员看板；同步相关入口并入「我的 → 同步」。
- 返回上下文保留：登录页左上角有返回箭头；「日程表」标签在日历页再点一次回到今天（原顶栏品牌按钮的行为）。
- 验证：[03-calendar-no-topbar.png](03-calendar-no-topbar.png) 中日期标题在状态栏下方、无横条；「我的 → 日历选项」能打开原来的日历选项对话框。

### 3. 面经与我的页浮动语音按钮

- 日历主屏保留「按住说话，新建日程」横条；面经与我的页显示 52dp 圆形浮动按钮（默认左下、可拖动、位置按 `calendar-controls` 偏好持久化）。
- 点击打开快速记录面板，按住 320ms 进入录音，上滑取消，与日历横条、添加页麦克风共用同一套 `NativeVoiceCapture` 流程；录音时按钮和底部导航一起隐藏。
- 验证：[06-experience-fab.png](06-experience-fab.png) 默认左下；拖动后位置写入 `voice_fab_x=0.846`、`voice_fab_y=0.615`（[07-fab-dragged.png](07-fab-dragged.png)），切页与重启后保持；按住出现录音浮层（[10-fab-recording.png](10-fab-recording.png)）；点击打开快速记录面板。

### 4. 「我的」行式开关

- 「我的」改为分组卡片：个人资料、提醒、模型与解析、日历与入口、同步、关于、账号。分组标题在卡片外，行内左侧标题+说明，右侧 Switch 或箭头，行间 1dp 细分隔线（左侧 16dp 内缩）。
- 可开关项改为 Switch：日程提醒（新增全局开关，关闭后取消本机提醒且不再排期）、云端语音识别、云端 GLM 解析。纯跳转项用右侧箭头：个人 GLM Key、简历助手模型、日历选项、本周待办、快速记录、我的面试、桌面组件、立即同步、待同步修改、本机与同步、清空本机缓存、退出登录。
- 验证：[04-account-switches-top.png](04-account-switches-top.png)、[05-account-switches-model.png](05-account-switches-model.png)；开关切换后写入 `shared_prefs/reminder-options.xml`（`enabled=false`）并提示「已关闭日程提醒」，再次打开恢复。

### 5. 字体放大与窄屏

- 360dp 宽设备上，系统字体 1.3 倍时登录页与「我的」仍可读、可滚动、开关与按钮不被裁切（[08-login-font-1.3.png](08-login-font-1.3.png)、[09-account-font-1.3.png](09-account-font-1.3.png)）。

## 截图

| 文件 | 内容 |
| --- | --- |
| `00-before-*.png` | 改动前的登录弹窗、顶栏日历、「我的」按钮堆叠、面经无浮动按钮 |
| `01-login-empty.png` | 全屏登录页（无记住的账号） |
| `02-login-remembered.png` | 记住账号密码后自动填入 |
| `03-calendar-no-topbar.png` | 去掉顶栏后的日历 |
| `04-account-switches-top.png` | 「我的」个人资料与提醒开关 |
| `05-account-switches-model.png` | 「我的」模型与解析、日历与入口 |
| `06-experience-fab.png` | 面经页浮动语音按钮（默认左下） |
| `07-fab-dragged.png` | 拖动后的浮动按钮 |
| `08-login-font-1.3.png` | 登录页 1.3 倍字体 |
| `09-account-font-1.3.png` | 「我的」1.3 倍字体 |
| `10-fab-recording.png` | 浮动按钮按住录音浮层 |
| `11-login-register.png` | 登录页的注册模式 |

## 未验证

- 只连合成夹具，未验证真实服务端的注册、找回密码与重置密码邮件流程（页面与请求参数沿用原实现，仅验证了登录成功路径）。
- 未验证多账号交替登录时旧账号密码文件的清理（实现为保存时删除其它 `login-*.bin`，仅代码审查）。
- 未验证关闭「日程提醒」后系统闹钟全部取消的真机行为（只确认偏好写入与 `cancelAll` 调用）。
- 未在平板或横屏下复验新登录页与「我的」。
