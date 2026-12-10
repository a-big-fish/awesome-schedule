# Android 开发日志

记录 Android 端每次功能、修复和验收所解决的问题、采用的方法和验证方式。按时间倒序维护，新记录追加在最上方。

主线整合前的发布记录：Android 1.4.0 原生客户端；最近安装验收版本 `1.4.0-alpha7.1330`。构建/测试：`assembleDebug`、`lintDebug` 通过，服务端全量测试 588 passed / 1 skipped。

## 2026-12-10 · USB 真机备注图片

- USB 读取的 Redmi 13C 5G 现装包为 `1.4.0-alpha7.1330`，其中没有备注图片渲染组件。另行安装从 `2aa6d24` 构建、带独立包名的验收版。
- 使用隔离 FastAPI、PostgreSQL 和合成账号上传图片并保存日程。真机和模拟器的预览及详情均显示图片。真机构建 `assembleDebug` 和 `lintDebug` 通过。 [验收记录](../app/acceptance/2026-12-10/android-note-image-real-backend/README.md)

## 2026-12-10 · 前台日历变更通知

- 前台登录后订阅同源日历通知，用现有快照接口补齐变更。成功保存后记下版本，重连时跳过已应用的版本。退出前台时关闭连接，后台继续由 JobScheduler 补偿。连接健康时，Job 跳过重复读取并保留待提交操作的重试。
- 语音确认继续走本机持久化后立即上行的共用流程。失败命令保留在「待同步修改」，同账号可继续接收其他端的日历更新。
- JDK 21 下 `assembleDebug lintDebug -PemulatorFixture=true` 通过。Android 10 模拟器配合合成服务验证了前台变更、重连去重、健康连接下跳过定时补偿读取、503 重试、409 后失败记录保留、切到后台断流及恢复前台自动补齐。构建为验收 APK。

## 2026-12-09 · 显示跨端同步的备注图片

- 日历预览和日程详情显示备注文字间的同源授权图片，加载失败时可重试。编辑继续保留同一图片标记，账号切换和页面退出会丢弃旧请求结果。
- 独立包名 Debug 构建、lint、模拟器登录与失败重试、预览和详情回归通过。 [验收记录](../app/acceptance/2026-12-09/android-note-images/README.md)

## 2026-12-09 · 主线整合前 Android 验收

- 截图脚本按实际 APK 的应用 ID 启动调试页面，按包内元数据记录版本；可选用独立包名的模拟器验收包。
- assembleDebug、lintDebug、主机日历布局检查及模拟器共享日历契约通过。Android 相关服务端用例 104 项通过。已核对五张合成数据截图。 [模拟器验收](../app/acceptance/2026-12-09/android-mainline/README.md)

## 2026-12-09 — 远端分支自查与 Android 分支整理

- 关联提交：`3e093ee` 分支整理
- 解决的问题：远端保留了旧 Android 开发分支 `codex/android-native-pages`，Android 没有固定开发分支。
- 方法：
  - 确认 `codex/android-native-pages` 相对当前 Android 头没有独有提交后，删除远端分支。
  - 创建并推送 `feat/Android` 作为 Android 固定开发分支；旧的本地开发分支只保留在本地。
  - 不动 `feat/Web`、`main` 和 Windows 分支；Windows 分支由 Windows 维护者创建。
- 验证：`git ls-remote --heads origin` 只剩 `main`、`feat/Android`、`feat/Web`；Android 端继续只维护本日志和 Android 文档。

## 2026-12-09 — 拆分 ASR 与文字解析设置

- 关联提交：`fc16755`
- 解决的问题：设置里用「日程解析 GLM」统称语音和文字两步，用户无法判断 ASR 是否走云端，也容易把文字解析的共享 GLM 与 `api.do.top` 简历模型混淆。
- 方法：
  - 「模型与解析」拆成「语音转文字 ASR」和「文字转日程」两个独立区块。
  - 新增 `glm-options/asr-cloud`（默认开启）：关闭后语音直接走本机 Zipformer；开启时才尝试共享百度 ASR 或个人 Key 直连智谱。
  - ASR 失败/冷却仍回退本机；文字解析仍默认本机 JioNLP 规则，云端 GLM 是单独开关。
  - 个人 GLM Key 说明改为“语音和文字解析共用”，不再暗示它只服务日程解析。
- 验证：模拟器截图确认文案与两个开关；Android build/lint。

## 2026-12-09 — Android 文档、开发日志与三端日志规则

- 关联提交：`8247dc2`
- 解决的问题：Android 最近功能散落在提交和验收目录里，缺少可追溯的开发记录；仓库没有三端分治的日志约定。
- 方法：
  - 在 `AGENTS.md` 增加“重要规则：三端开发日志”，固定 `logs/android.md`、`logs/web.md`、`logs/windows.md`，要求每次修改记录功能点、方法、验证。
  - 新建本日志，补齐 12 月 2 日以来的 Android 功能、修复、验收和已知限制。
  - 更新 `android/README.md`：解析模式、个人 GLM Key、语音直连与回退、缓存清理、JobScheduler 同步。
  - 更新 `android/DESIGN.md`：详情页卡片、快速记录、解析模式、圆角弹窗规范。
- 验证：文档链接检查；Android README/DESIGN 与当前源码一致；本次仅提交 Android 文档和共享规则。

## 2026-12-09 — “这周每天”改为普通多日任务

- 关联提交：`b36b1ac`
- 解决的问题：用户说“这周每天都使用 claude 润色开题报告”，旧解析把它当重复日程直接拒绝；实际需求是一个跨本周的长期任务。
- 方法：
  - `app/service/schedule_nlp/parser.py` 增加 `_LONG_RANGE`，只对“这周/本周/这个月每天”放行，不再触发 `recurring_event`。
  - `temporal.py` 直接生成多日区间：本周按周一到下周一，本月按当月 1 日到下月 1 日。
  - 无具体时刻时建全天任务；有“19 点到 20 点”时建“本周一 19:00 → 本周日 20:00”的单条多日任务。
  - 清理标题里的“这周每天都”，写入 `long_task` warning，方便客户端提示这是长期任务。
- 验证：新增 3 条 `schedule_nlp` 用例；解析器测试 54 passed，全量 588 passed。

## 2026-12-09 — 解析模式、详情页与快速记录 UI

- 关联提交：`430c3f4`、`162f5ec`
- 用户问题：
  - 共享 GLM 每次都回退，仍要等云端；
  - 快速记录/详情页视觉生硬，用户不知道当前走哪种解析；
  - 缺少“本机或云端”的选择。
- 方法：
  - `NativeGlmSettings.usesCloudParser()` / `setUsesCloudParser()` 保存 `glm-options/parser-cloud`，默认关闭。
  - `MainActivity.interpretText()` 本机模式跳过个人 GLM，并发送 `X-Awesome-Parser: rules`；只有云端模式才请求共享 GLM、才显示回退提示。
  - 「我的 → 模型与解析」增加开关，明确“共享 Key 可能 10 秒以上”；快速记录显示当前模式。
  - `NativeEventScreen.renderDetail()` 改为时间卡、状态卡、备注/地点卡和小标签，完成按钮改为圆角 Tonal。
  - 日视图翻页动画从 180/240ms 缩到 90/120ms。
- 验证：Android `assembleDebug`、`lintDebug`；真机/模拟器截图；`app/acceptance/2026-12-02/android-ui-polish/`。

## 2026-12-04 — 共享 GLM 恢复与语音直连冷却

- 关联提交：`6a11e9e`
- 用户问题：共享 GLM 一直回退；个人语音 Key 失败后仍反复尝试直连。
- 方法：
  - `GLM-4.7-Flash` 在当前账号返回 500/超时，改为 `glm-4.5-flash`。
  - `glm_fast_timeout_seconds` 默认从 1.5 秒提高到 8 秒。
  - 个人语音直连失败一次后写入 30 分钟冷却；冷却期内直接走本机 Zipformer，不请求智谱。更新 Key 清除冷却。
  - 共享 Key 的语音仍经应用服务器转发；只有个人 Key 才从手机直连。
- 验证：本机共享解析从 `fallback=timeout` 变为 `engine=llm`；服务端测试通过；真机验证直连失败回退（模拟接口）。

## 2026-12-04 — 本地缓存清理与更快的日视图翻页

- 关联提交：`c507ebf`
- 用户问题：需要清理本地过期数据；日视图翻页动画卡顿。
- 方法：
  - 「我的 → 同步」新增「清空本机缓存」：确认后取消提醒、清 `OfflineStore`、清 `cacheDir`、清性能样本，保留登录态和个人 GLM Key；有待同步修改时明确提示会丢弃。
  - 清空后重拉快照并回到主页。
  - 翻页整页滑动动画时长减半。
- 验证：Android build/lint；真机/模拟器 UI；缓存清理后自动同步。

## 2026-12-02 — 无通知后台同步

- 关联提交：`3aebdfe`
- 用户问题：状态栏一直显示每分钟更新的前台服务通知。
- 方法：删除 `SyncService` 前台服务，改 `SyncJobService`（`JobScheduler`，约 60 秒最小延迟、无通知）；登录后调度、退出/过期取消。系统可能合并/延迟任务；Activity 退到后台立即同步兜底。
- 验证：真机确认无持续通知；build/lint；文档同步更新。

## 2026-12-02 — 个人 GLM Key 与回退提示

- 关联提交：`ab12974`、`f07b39c`，验收 `app/acceptance/2026-12-02/android-glm-personal-key/`
- 用户问题：共享 GLM 并发有限；希望用自己的 Key 提升解析质量，且 Key 不上传服务端。
- 方法：
  - 「我的」独立页新增个人 GLM Key：教程、加密保存到 `noBackupFilesDir`、按账号隔离、可删除。
  - 服务端回退时短提示，引导配置个人 Key。
  - 个人 GLM 只合并 `event_type/position/note`，时间仍由服务端规则校验；关闭 thinking。
- 验证：真机 Xiaomi 23124RN87C 验收 5 张截图；服务端解析测试。

## 2026-12-04 — 个人 Key 语音直连

- 关联提交：`e6663ce`
- 用户问题：希望语音也走个人 Key，减少共享 Key 排队。
- 方法：新增 `NativeGlmVoice`，手机将录音直接发智谱 ASR；失败回退本机 Zipformer；默认关闭，需在个人 Key 设置中主动开启。
- 验证：真机模拟接口验证直传与回退；未接入服务端短期凭证。

## 2026-12-07–08 — 日历与桌面组件近期改进

- 关联提交：`5bc3763`、`76a0446`、`0cdd092`、`dc32036`、`0cd590c`、`c31c6e7`、`318f342`
- 内容：周视图更紧凑、全天事项移到日期下方、重叠日程显示标题、日视图当前时间线/自动滚动、三种高度的日程组件、应用内更新说明展示。
- 验证：USB/模拟器截图，验收目录 `app/acceptance/2026-12-08/`。

## 维护约定

- 每个 Android 功能/修复/验收完成后，在本文件顶部追加记录。
- 记录至少包含：日期、关联提交或版本、用户问题、关键方法、验证方式和截图/验收目录。
- 只改 Android 相关文档和本日志；Web、Windows 日志由各自维护者负责。
- 构建和验收命令见 [android/README.md](../android/README.md)；页面截图放在 `app/acceptance/YYYY-MM-DD/`。
