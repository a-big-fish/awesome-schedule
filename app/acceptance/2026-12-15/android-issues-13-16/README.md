# Android GitHub #13–#16 验收 · 2026-12-15

本轮修复并真机复验四个 Android issue：

- **#13** 个人直连 ASR：HTTP 非 200、超时、空结果写入 30 分钟冷却；取消、无效/超长输入、未配置或无效 Key 不触发；到期或更新 Key 恢复；设置页说明与行为一致。
- **#14** 同步面板：按「日程/待办 outbox」与「八股收藏队列」分别统计，区分无快照、无待提交、待同步、失败、已确认；「待同步修改」包含收藏队列与 50 条溢出提示；后台调度文案不再承诺每分钟必达。
- **#15** 离线/会话过期：有会话可入队等待同步；无会话只读缓存并显示只读提示；保存入口明确「登录已过期，当前修改尚未保存」；取消登录与登录后草稿保留；同账号登录后不自动入队、再次确认才保存；跨账号登录丢弃旧草稿且不写入。
- **#16** 语音备注：原文默认不写入备注；快速记录提供显式勾选项与说明；预览明确提示是否附带；本机与云端解析都保留解析备注，仅勾选时追加原文；备注中可删除；手动填写带入校对文本（可再附带原文）；取消不写入；保留 `[语音识别结果]：` 标记。

## 设备、构建与合成数据

- 设备：Redmi 23124RN87C（`HIKVYTYLX84PBMIV`），Android 13（API 33），720×1600 / 320dpi。
- 最终验收包（构建 D）：`xyz.hunaochufang.awesomeinterview.acceptance`，`-PusbFixture=true -PmockPersonalAsr=true -PmockPersonalGlm=true`，从干净工作树 `60d2da3` 构建；`versionCode 1501`，`versionName 1.4.0-alpha4.501-60d2da3.20261215231755`，APK SHA-256 `A8608E10C65DDF0F153472F2688FE584ABFD0F37A2F70052F35C73F84AC52EDD`。
- 构建与截图对应：`01–18` 来自 22:21 构建（versionCode 1493，基于未提交工作树 `1a60368`；versionName/SHA 未单独留存）；`19–23、25–38` 来自 `1.4.0-alpha4.493-1a60368.20261215223451`（22:34:51，1493，旧 24 可见）；`39–41` 来自 `1.4.0-alpha4.493-1a60368.20261215224729`（22:47:29，1493，SHA `B504E4EE…`）；**`24` 与 `42–48` 来自构建 D**。`24` 已用构建 D 重拍，底部显示 `1.4.0-alpha4.501-60d2da3.20261215231755 / 1501`；其余旧截图画面不显示版本号，B3 相关流程以 `42–48` 与构建 D 为准。旧构建基于未提交工作树且 APK 未保留，特此更正早先“全部截图均来自 1493 / B504”的记录。
- 数据全部合成：两个合成账号（`fixture@example.com` 账号 A / `fixture-b@example.com` 账号 B）、合成会话 Cookie 与 CSRF、合成测试 Key、合成日程/收藏题卡/转写文本。语音直连使用 1 秒 440Hz 合成 PCM，未采集真人录音；个人 ASR 与个人 GLM 地址均指向本机 `127.0.0.1:8879`，没有向真实智谱/百度或真实账号发请求。
- 夹具：`android/tests/issues_13_16_fixture.py`（api `8878` + asr/glm `8879`，`adb reverse` 连接）。支持 `/__control` 切换 `asr`（ok/empty/503/timeout/slow）、`snapshot`（ok/down）、`calendar_sync`（ok/reject/down）、`bagu_sync`（ok/ignore/fail）、`session`（ok/fail/slow，slow 为下一次 `/session` 延迟 6 秒），`/__state` 记录请求次数与模式。`/chat/completions` 固定返回 503，仅用于确认客户端未走真实个人 GLM。
- 正式包 `xyz.hunaochufang.awesomeinterview`（1.4.5 / 1335）未安装、未改动；验收结束后已卸载 `.acceptance` 包、移除 `adb reverse`、清理 `/sdcard` 临时文件，设备旋转/字体保持验收前状态（`accelerometer_rotation=0`、`user_rotation=0`、`font_scale=1.0`）。

## 主机测试与构建

| 检查 | 结果 |
| --- | --- |
| `PersonalAsrPolicyTest`（#13 结果分类、冷却窗口、路由拦截/恢复） | 48 条通过 |
| `VoiceNoteTest`（#16 标记、默认不附带、手动填写、幂等、保留解析备注） | 21 条通过 |
| `SyncStatusTest`（#14 分类状态、汇总、无快照优先、key 隔离） | 45 条通过 |
| `OfflineSavePolicyTest`（#15 文案、草稿归属、按钮标签、B3 门闩与 fail-closed） | 35 条通过 |
| `NativeOutboxTest`（既有回归） | 通过 |
| `gradlew.bat --offline assembleDebug` | BUILD SUCCESSFUL |
| `gradlew.bat --offline assembleDebug -PusbFixture=true` | BUILD SUCCESSFUL |
| `gradlew.bat --offline lintDebug` 与 `lintDebug -PusbFixture=true` | BUILD SUCCESSFUL；均 0 error / 51 warning / 1 hint（52 项，与基线记录的 0 error / 52 warning / 1 note 相比无新增告警类型；新增 6 个纯 Java helper 无 lint 项） |

主机测试命令（JDK 21 + android-json 0.0.20131108.vaadin1，`android/tests` 源码编译）：

```powershell
javac -encoding UTF-8 -cp <android-json.jar> -d <out> PersonalKey.java PersonalAsrPolicy.java VoiceNote.java SyncStatus.java OfflineSavePolicy.java NativeOutbox.java CalendarProjection.java <tests>
java -cp "<out>;<android-json.jar>" xyz.hunaochufang.awesomeinterview.PersonalAsrPolicyTest
# 同法运行 VoiceNoteTest / SyncStatusTest / OfflineSavePolicyTest / NativeOutboxTest
```

## 设备验收步骤与证据

调试夹具入口（仅调试包）：`am start -S -n xyz.hunaochufang.awesomeinterview.acceptance/xyz.hunaochufang.awesomeinterview.MainActivity --es acceptance_screen <fixture>`。夹具只驱动真实路由、存储、同步和备注路径；账号/文本/PCM 均为合成。

### #13 个人直连冷却

1. `issues-seed-session` → `issues-voice-reset`：合成会话 A + 测试 Key，`app/asr` 设置开启个人直连，冷却清零。
2. 模拟 ASR `503`，`issues-voice-capture`：`route=PERSONAL` → 请求 503 → `outcome=FAILURE status=503 cooldown=true`，ASR 请求计数 1；本机回退到「没有听清」 ([01](01-voice-503-local-fallback.png))。
3. 切回 `ok`，再次 `issues-voice-capture`：`route=COOLING`，未发出第二个直连请求（计数仍为 1），本机回退 ([02](02-voice-cooldown-blocks-next.png))。
4. 我的页显示「个人 GLM Key 冷却中」([03](03-account-key-cooling.png))；打开设置对话框，uiautomator 读到新说明：「直连请求失败（HTTP 错误、超时或空结果）后 30 分钟内改用本机 Zipformer；取消、无效或超长录音不会触发冷却，更新或移除 Key 可立即重试。」该对话框设置 `FLAG_SECURE`，系统截图返回空文件，因此不保留截图（`04-key-settings-disclosure.png` 已删除），以文本断言为准。
5. 在设置里粘贴新测试 Key 保存：冷却清除；`issues-voice-capture` 回到 `route=PERSONAL`，`outcome=SUCCESS status=200`，转写「明天上午九点讨论香蕉」，请求计数 2 ([05](05-voice-direct-success-after-key-update.png))。
6. ASR `empty`：`outcome=FAILURE status=422 cooldown=true`；下一次 `COOLING`，无新请求。
7. ASR `timeout`（服务端延迟 6 秒）：约 4.5 秒后 `outcome=FAILURE status=408 cooldown=true`；下一次 `COOLING`，无新请求。
8. `issues-voice-cancel`（ASR `slow`，服务端延迟 1 秒，250ms 后取消）：`cancelled; cooldown=false`；随后 `issues-voice-capture` 直接 `route=PERSONAL` 且成功（计数 +1）。
9. 超长 PCM（>30 秒）与无效/未配置 Key 的「不触发冷却」由主机测试覆盖；设备未单独重放超长录音。

关键 logcat（实测摘录）：

```
VoiceCooldown: route=PERSONAL signedIn=true cooling=false personal=true
VoiceCooldown: outcome=FAILURE status=503 cooldown=true
VoiceCooldown: route=COOLING signedIn=true cooling=true personal=true
VoiceCooldown: route=PERSONAL signedIn=true cooling=false personal=true
VoiceCooldown: outcome=SUCCESS status=200 cooldown=false
VoiceCooldown: outcome=FAILURE status=422 cooldown=true
VoiceCooldown: outcome=FAILURE status=408 cooldown=true
VoiceCooldown: cancelled; cooldown=false
```

### #14 同步面板与收藏队列

1. `issues-seed-session`（清空 outbox/收藏队列/确认标记）→ `issues-bagu-pending`（`NativeBaguStore.setFavorite` 写入 1 条合成收藏，`bagu_sync=ignore` 保持未确认）：面板显示「待同步修改 1 条」「日程与待办 无待提交」「八股收藏 待同步 1 条」，不再出现「全部已同步」([32](32-bagu-pending-panel.png))；「待同步修改」列表包含「八股收藏 · 合成收藏题 1：用于验收待同步队列 · 待同步」([33](33-bagu-pending-dialog.png))。
2. 收藏同步置 `fail` 并点「立即同步」：面板变为「八股收藏 失败 1 条」([34](34-bagu-failed-panel.png))；切回 `ok` 再同步：「八股收藏 已确认」([35](35-bagu-confirmed-panel.png))。
3. 日程失败：`calendar_sync=reject`，用 `issues-quick-record` 解析并保存「明天上午十点合成保存验证」→ 服务端 422 → 面板「日程与待办 失败 1 条」「待同步修改 1 条」([36](36-calendar-failed-panel.png))；待同步列表显示「合成保存验证 · 失败：合成拒绝：用于验收失败状态」([37](37-calendar-failed-dialog.png))；点开失败项 → 重试 → 422 后 200，面板「已确认」([38](38-calendar-failed-retried.png))。
4. 无快照：`issues-sync-no-snapshot`（合成账户已确认过收藏，`currentSnapshot=null`）→ 面板「待同步修改 无快照」「日程与待办 无快照」「八股收藏 已确认」([39](39-no-snapshot-panel.png))。该夹具在调试包内暂停后台同步（`acceptanceHoldSync` + 取消 JobScheduler），否则真实后台任务会把缓存重新填回 `currentSnapshot`，导致页面回到「无待提交」；暂停后等待 5 秒复查仍为「无快照」。
5. 溢出：`issues-bagu-overflow` 写入 51 条合成收藏，`bagu_sync=ignore`；面板「待同步修改 51 条」「八股收藏 待同步 51 条」([40](40-bagu-overflow-panel.png))；待同步列表最多列出 50 条，末尾显示「八股收藏 · 还有 1 条待同步（最多列出 50 条）」([41](41-bagu-overflow-dialog.png))。
6. 「立即同步」文案为「后台任务由系统调度，可能延迟或合并；打开应用或点此可立即同步补传。」，不再承诺「约每 1 分钟」。

### #15 离线入队 vs 会话过期保存

1. **网络中断（有会话，可入队）**：`issues-seed-session` 后把 `snapshot/calendar_sync` 置为不可达，强停后正常启动。logcat：`queueable: 已打开本机缓存；当前会话有效，修改会先保存在本机，联网后自动同步 (cached view)`；缓存日历正常显示 ([19](19-offline-queueable-cached.png))。
2. `issues-quick-record`（合成文本「明天上午十点合成保存验证」）→ 解析预览 → 确认并保存：未跳登录；服务端同步 503，操作留在本机。面板「待同步修改 1 条」「日程与待办 待同步 1 条」([20](20-offline-queued-panel.png))；待同步列表显示「合成保存验证 · 待同步」([21](21-offline-pending-dialog.png))。
3. 恢复服务端后，后台重试第 7 次成功（`503×6 → 200`），面板「待同步修改 已确认」「日程与待办 已确认」「八股收藏 无待提交」([22](22-offline-queued-recovered.png))。
4. **会话过期（只读缓存）**：`issues-session-expire` 调用真实 `expireSession()`；logcat `read-only: 登录已过期，当前为本机只读缓存；保存修改前需要重新登录`；日历顶部出现「只读缓存 · 登录后可保存修改」横幅 ([23](23-offline-readonly-banner.png))；我的页说明「登录已过期，当前为本机只读缓存。保存修改前需要重新登录；重新登录后未保存的表单草稿仍会保留，可再次确认保存。」([24](24-account-readonly.png))。
5. `issues-quick-record` → 解析预览 → 确认并保存：弹出「需要重新登录 / 登录已过期，当前修改尚未保存。请重新登录后回到此表单，再次点击「确认并保存」。」([25](25-expired-save-dialog.png))；logcat `save blocked: session expired, formOpen=true, label=确认并保存, queued=false`，夹具 `calendar_sync` 计数保持 0（未入队、未同步）。
6. 点「去登录」后在登录页点返回：表单仍在（标题「合成保存验证」），提示未登录 ([26](26-login-cancelled-form-kept.png))。
7. 再次保存 → 去登录 → 用账号 A 登录：弹出「登录成功 / 当前修改尚未保存。请核对表单后，再次点击「确认并保存」。」([27](27-login-success-draft-kept.png))；logcat `post-login owner match: draft kept unsaved, not auto-queued`；关闭提示后表单仍在 ([28](28-login-success-form-kept.png))；此时夹具 `calendar_sync` 仍为 0（没有自动入队/自动提交）。
8. 再次点「确认并保存」：服务端收到 `create title=合成保存验证, note="", status=200`，保存完成。
9. **跨账号**：过期保存 → 去登录 → 用账号 B 登录：logcat `post-login owner mismatch: draft dropped, not queued`；表单被丢弃并回到日历，`calendar_sync=0` ([29](29-cross-account-draft-dropped.png))；我的页显示 `fixture-b@example.com / 合成用户B`，未继承账号 A 草稿 ([30](30-account-B-after-switch.png))。
10. **手建入口**：`issues-session-expire` → `issues-new-event`，输入合成标题并点「保存日程」：弹窗「登录已过期，当前修改尚未保存。请重新登录后回到此表单，再次点击「保存日程」。」([31](31-manual-save-expired-dialog.png))；logcat `label=保存日程`。

### #15 B3：登录后跨账号保存竞态（`60d2da3` 修复，构建 D 验收）

复核发现的竞态：旧实现登录成功后先 `syncSnapshot`、后校验 `/session`；窗口内点「确认并保存」会按已替换成账号 B 的 `currentSnapshot` 把账号 A 的草稿入队，且 `verified=false` 时 fail-open。修复后：

- 登录成功且存在 `PendingSave` 时，先置 `pendingSaveChecking=true`、清空内存快照，并用 `/session` 校验账号；校验完成前不启动 `syncSnapshot`，`writeEventRequest` 与 `enqueueNative` 均拒绝保存/入队并提示「正在确认登录账号，请稍候再保存」。
- 校验失败（`verified=false`）、账号不匹配、校验期间 cookie 被替换或草稿被取消时一律 fail-closed：清除表单/操作与 latch、切回日历、不写队列；表单场景提示无法确认账号或已放弃草稿，非表单场景提示操作未保存。
- 同账号校验通过后才提示再次确认保存并启动同步；取消登录、切页、返回日历等清除 `pendingSave` 的路径同步清除 checking 标志，避免永久阻塞。

构建 D（干净工作树 `60d2da3`，1501 / `1.4.0-alpha4.501-60d2da3.20261215231755`）实测：

1. **校验未完成时立即保存（跨账号 B，`session=slow`）**：过期保存 → 去登录 → 账号 B → 登录后约 1.3 秒内点「确认并保存」。表单仍在，弹出 Toast「正在确认登录账号，请稍候再保存」([42](42-login-checking-save-blocked.png))；logcat `save blocked: pending owner check in progress, queued=false`；夹具 `calendar_sync=0`（没有按 B 快照入队）。
2. 校验返回账号 B 后：logcat `post-login owner mismatch: draft dropped, not queued`；表单被丢弃并回到日历 ([43](43-login-mismatch-check-draft-dropped.png))；`calendar_sync` 仍为 0；我的页显示账号 B ([44](44-account-B-after-b3.png))。
3. **校验失败（`session=fail`）**：过期保存 → 去登录 → 账号 A 登录，但 `/session` 返回 503。弹出「无法确认登录账号 / 无法确认登录账号，当前草稿已放弃，不会写入本机或同步。请重新登录后再编辑。」([45](45-login-verify-failed-draft-dropped.png))；logcat `post-login owner unverified: draft dropped, not queued`；`calendar_sync=0`，表单不保留。
4. **同账号校验窗口**：账号 A 登录（`session=slow`）后立即点保存，同样被拦截并提示 ([46](46-login-checking-same-owner-blocked.png))；校验返回后弹「登录成功 / 当前修改尚未保存…」且表单保留 ([47](47-login-same-owner-checked-form-kept.png))；此时 `calendar_sync=0`，再次点「确认并保存」才发送并收到 200（`create 合成保存验证, note=""`）([48](48-login-same-owner-save-after-check.png))。
5. 构建与版本一致性：`24-account-readonly.png` 已用构建 D 重拍，底部显示 `1.4.0-alpha4.501-60d2da3.20261215231755 / 1501`；此前旧 24 显示的 `…223451` 来自 B3 修复前的构建 B，早先文档误记为 `…224729 / B504`，已在本 README 与 `manifest.json` 更正。

说明：早先的 `25–30` 截图拍摄于 B3 修复前构建（文案与表单保留行为仍有效），登录后的顺序与竞态行为以构建 D 的 `42–48` 为准。`verified=false` 的非表单场景与「校验期间 cookie 被替换」分支未在设备上精确注入：前者由 `OfflineSavePolicyTest`（`ownerConfirmed` fail-closed、未验证文案）与代码路径覆盖，后者由 `onPendingSaveLogin` 的 cookie 不一致分支（日志 `post-login session changed mid-check: draft dropped, not queued` + 清空草稿/回日历）覆盖，二者均复用了与表单场景相同的丢弃与不写入路径。

### #16 语音备注

1. `issues-voice-quick-record`：快速记录显示校对后的输入「明天上午九点讨论香蕉」，原始转写为「明天上午九点讨论苹果」；勾选项默认未勾选，说明「原文会随备注一起保存并同步；默认不附带，可在备注中修改或删除。」([06](06-voice-quick-record-default-off.png))。
2. 未勾选 → 解析预览：标题「讨论香蕉」，提示「语音原文：未附到备注，仅用于解析；如需保留请在快速记录中勾选附带。」([07](07-voice-preview-attach-off.png))；展开备注为空 ([08](08-voice-preview-note-empty.png))；保存请求 `note=""`。
3. 勾选后重新快速记录 ([09](09-voice-quick-record-attach-on.png)) → 预览提示「语音原文：已附到备注，随日程保存并同步；可在备注中修改或删除。」([11](11-voice-preview-attach-on-hint.png))；备注为 `[语音识别结果]：明天上午九点讨论苹果` ([10](10-voice-preview-note-attached.png))；保存请求 `note="[语音识别结果]：明天上午九点讨论苹果"`、标题仍为校对后的「讨论香蕉」。
4. 在备注中删除标记文本并保存：备注输入框清空 ([12](12-voice-note-deleted.png))，保存请求 `note=""`。
5. 手动填写：原始「明天上午九点讨论苹果」改为「校对内容」→ 本机解析失败 ([13](13-voice-manual-parse-failed.png)) → 手动填写；未勾选时备注为「校对内容」（不含原转写）([14](14-voice-manual-corrected-note.png))；勾选后备注为「校对内容\n\n[语音识别结果]：明天上午九点讨论苹果」([15](15-voice-manual-attach-on-note.png))。
6. 云端解析：我的页开启「云端 GLM 解析」后快速记录；夹具收到 `/events/interpret` 1 次，个人 GLM 模拟端点收到 1 次 503（证明未走真实个人 GLM）。未勾选预览保留解析备注「合成解析备注：带项目复盘」，提示未附到备注 ([16](16-cloud-preview-attach-off.png)、[17](17-cloud-preview-parsed-note.png))，保存请求 `note="合成解析备注：带项目复盘"`；勾选后备注为「合成解析备注：带项目复盘\n\n[语音识别结果]：明天上午九点讨论苹果」([18](18-cloud-preview-parsed-and-attached.png))，保存请求一致。验收后已关闭云端解析，恢复本机规则。
7. 取消：在手动填写预览页点返回，夹具 `calendar_sync` 计数 3 → 3，确认未写入。

## 截图

共 47 张，文件与对应场景/构建归属见上表、`manifest.json` 的 `builds` / `screenshots_by_build`；`04` 因设置对话框 `FLAG_SECURE` 无法截图而留空（该说明已由 uiautomator 文本断言覆盖）。构建 D 对应 `24` 与 `42–48`；`01–18`、`19–23/25–38`、`39–41` 分别来自 22:21、22:34:51、22:47:29 的旧 1493 构建（详见「设备、构建与合成数据」）。

## 未验证 / 边界说明

- 30 分钟冷却的自然到期未在设备上等待 30 分钟；到期恢复由 `PersonalAsrPolicyTest` 的边界断言覆盖，设备验证了「更新 Key 清除冷却」与取消/空结果/超时/503 的分支。
- 超长录音（>30 秒）与无效/未配置 Key 的「不触发冷却」仅主机测试覆盖；设备验证了取消与正常直连/回退。
- 系统 `JobScheduler` 的 60 秒调度延迟、重启/Doze 补偿未在设备上等待验证；设备验证了应用前台重试自动补传（503×6 → 200）与在账号页手动「立即同步」路径。后台频率文案已按尽力而为修正。
- #14 的「无快照」状态由调试夹具在暂停后台同步后渲染；真实运行中后台同步会先恢复缓存快照，因此该状态只在无缓存或同步尚未恢复时短暂存在。
- 未使用真实账号/真实服务端/真实付费 ASR 或 GLM；所有面板、同步、转写与备注结果均基于本机合成夹具，未验证生产服务端最终保存语义。
- 账号 A/B 的登录、过期、草稿归属和跨账号隔离均使用合成账号与合成会话 Cookie；真实登录页的记住密码、找回密码等未在本轮回归。
- B3：设备覆盖了「校验期间立即保存」「校验返回跨账号」「校验失败」「同账号校验后再次保存」；校验期间 cookie 被替换与非表单场景未在设备精确注入，由 `OfflineSavePolicyTest` 与对应 fail-closed 代码路径覆盖（见 B3 节说明）。
- 除构建 D 的 `24` 与 `42–48` 外，`01–41` 截图拍摄于 B3 修复前的三个基于未提交工作树 `1a60368` 的构建（1493）；旧构建 APK 未保留。旧截图中仅原 `24` 显示过版本号，现已用构建 D 重拍；其余画面不显示版本号，行为与当前实现一致，B3 相关流程以 `42–48` 为准。
