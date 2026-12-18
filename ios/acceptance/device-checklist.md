# iOS 真机验收清单

> 本清单用于 macOS + Xcode 26 + iPhone 真机联调。Windows 上无法执行，当前仅作为待办清单保存。
> 验收证据按 `ios/acceptance/YYYY-MM-DD/<任务名>/` 归档，写明 PRD 条目、提交、Xcode/系统版本、设备、前置条件、操作、预期与实测。

## 0. 前置条件

- [ ] macOS Sequoia 15.6+，Xcode 26（Swift 6 工具链），`xcodegen` 已安装。
- [ ] `cd ios && xcodegen generate` 成功生成 `AwesomeSchedule.xcodeproj`。
- [ ] `swift test --package-path ios` 通过（核心包 5 个测试文件）。
- [ ] `xcodebuild -project AwesomeSchedule.xcodeproj -scheme AwesomeSchedule -destination 'platform=iOS Simulator,name=iPhone 16' build` 通过。
- [ ] `AWESOME_SCHEDULE_SERVER_ORIGIN` 已改为真实 HTTPS 服务地址（默认 `https://example.invalid` 不可用）。
- [ ] 已打包 sherpa-onnx iOS 运行时与模型文件：`encoder.onnx`、`decoder.onnx`、`joiner.onnx`、`tokens.txt`（来自 `android/scripts/prepare_asr.py` 的资产，按 iOS 包装名重命名）。
- [ ] 测试账号、合成日程、合成音频已准备；不使用真实用户数据。
- [ ] 服务端 §8.6 缺口已确认：iOS 渠道识别、trace 白名单、草稿修正率、trace 关联、语音指标节点、`GET /api/mobile/v1/app/version`、APNs 注册。

## 1. 启动与基础

- [ ] 冷启动到日程页可交互 ≤1.5 秒（iPhone 12 及以上，记录机型、次数、P50/P95）。
- [ ] 启动屏为纯色 + 居中图标，无文本、无广告；启动时不弹权限请求。
- [ ] 底部导航为「日程 / 添加 / 我的」三个标签，无「更多」溢出。
- [ ] 暗色模式跟随系统；增强对比度、降低透明度下可读。
- [ ] Dynamic Type 到 AX5：时间轴切换为按时间排序的可访问列表，信息与操作完整。
- [ ] VoiceOver 可走通：登录、日程 CRUD、语音快记、设置、登出。
- [ ] 减弱动态效果下无回弹/缩放位移；触控目标 ≥44×44pt。

## 2. 账号与认证（PRD §8.1）

- [ ] `GET /auth/form-config` 带 `Accept: application/json`，拿到访客 CSRF 与 `schedule_guest_csrf` Cookie。
- [ ] `POST /auth/login` 表单 `identifier`/`password`/`csrf_token`，成功设置 `schedule_session` Cookie。
- [ ] 登录失败（401/403/429/503）显示中文提示，不显示英文原文。
- [ ] `GET /api/mobile/v1/session` 取 `csrf_token`；业务写入带 `X-CSRF-Token`。
- [ ] `POST /auth/logout` 以表单字段 `csrf_token` 提交会话 CSRF，成功 303；本地清理 Cookie、Keychain 会话、个人 Key、账号分区。
- [ ] 401 视为会话失效：暂停同步、保留数据、非阻塞提示重新登录；同账号恢复后继续队列。
- [ ] 503 不触发重新登录。
- [ ] 登出时有未同步操作：阻止并提示「还有 N 条修改未同步」；二次确认后清理并提示「未同步修改将丢失」。
- [ ] 重新登录不同账号：不自动合并旧队列；旧账号数据不显示、不提交给新账号。
- [ ] 重装/沙盒安装标识缺失时清理 Keychain 残留。

## 3. 日视图与日程 CRUD（PRD §2.1、§8.2）

- [ ] 24 小时时间轴、当前时间线、快速跳日（前一天/后一天/今天/日期选择）。
- [ ] 重叠日程并排泳道；跨天/全天日程在顶部区域展示。
- [ ] 点空白处新建，默认时间正确；点日程打开详情。
- [ ] 创建、编辑、删除、完成、恢复、备注完成、1–20 优先级（Slider 步长 1 + 5 档快捷）。
- [ ] 未改优先级不重写；完成/恢复只影响对应实例（重复实例传 `occurrence_day`）。
- [ ] 重复系列只展示、按日期完成/恢复；不提供系列编辑/删除；检测到新重复意图提示限制。
- [ ] 409（edit）自动带 `confirm_overlap` 重试一次并提示重叠标题（最多 3 个）。
- [ ] 409（create）不自动重试，弹窗列出冲突标题，等用户点「确认重叠并保存」。
- [ ] 412 标记失败、不自动拉快照，提示「草稿已保留，请核对最新日程后再修改」。
- [ ] 400/404/422 标记 outbox 项 failed，停止重试，中文文案。
- [ ] 429 读 `Retry-After` 退避；5xx/IO 异常指数退避；504 回退本机。
- [ ] 保存失败保留草稿与输入；成功定位目标日期并重排提醒。

## 4. 语音速记（PRD §3.2）

- [ ] 麦克风权限拒绝后仍可文字输入/手建；权限提示文案为「用于把您说的话转成日程文字」。
- [ ] 按住横条录音、上滑取消、滑回继续、松手转写；点击开始/停止/取消与键盘输入可用。
- [ ] 录音 16 kHz/16 bit/单声道；<200 ms 提示重录；60 秒自动结束并处理。
- [ ] 来电、切后台、音频路由中断时停止并提示，不自动上传/保存。
- [ ] 随包 sherpa-onnx 模型离线转写（飞行模式、未安装系统听写包）。
- [ ] 百度经服务端 `/api/mobile/v1/speech/transcribe?engine=baidu`，裸 PCM ≤1,920,000 字节，显式百度路径超时 4 秒。
- [ ] 个人 GLM 直连（multipart WAV，独立无 Cookie 会话），Key 只发给智谱；>30 秒直接走本机。
- [ ] 云端失败/限流/空响应/超时：同一段音频本机重试一次；个人直连失败按账号冷却 30 分钟；不擅自改发另一家。
- [ ] 取消、退出、换账号时废弃在途结果；迟到回调不覆盖校对、不触发二次保存。
- [ ] 两个云端开关都关时，抓包确认无音频或解析文字外发。
- [ ] 未登录新装禁网可试转写与解析，保留草稿，提示登录后保存。

## 5. 文本解析（PRD §3.2、§8.5）

- [ ] 本机规则离线可用；40 条 benchmark 逐字段通过；自定义工作时间、时区、自定义地点、模糊输入、用户改字。
- [ ] 「明后天」「明天后天」覆盖 3–4 日，「这两天」覆盖 2–3 日，「这周」覆盖 2–6 日；各接「看一下额度能不能上调一点」生成首日 09:30 至末日 17:00 的非全天任务，标题保留“一点”。
- [ ] 云端解析首次开启前明确同意；未同意走本机。
- [ ] 共享 GLM 经 `/api/mobile/v1/events/interpret`；`X-Awesome-Parser: rules` 仅规则校验；语音来源带 `X-Awesome-Capture: voice`。
- [ ] 解析绝不写日程；draft 的 `workday_only`、`skip_weekends`、`all_day`、提醒显式回填；422 保留原文并显示纠正建议。
- [ ] 语音原文按 `[语音识别结果]` 标记合入普通备注一次，可删除，不覆盖原备注、不写完成注释。
- [ ] 预览前后不写日程；点保存才原子写入本地投影与队列。

## 6. 跨端同步（PRD §8.2–§8.4）

- [ ] `GET /api/mobile/v1/snapshot?conditional=true` + `If-None-Match`：命中 304；200 更新确认层与 ETag。
- [ ] 304 仅在已有完整对应缓存时接受；缓存被清/损坏/切号时丢弃 ETag 并无条件重拉。
- [ ] SSE `GET /api/mobile/v1/sync/events` 只推修订号；300 秒断开后重连先拉 `/sync/version` 对比；不读 `Last-Event-ID`。
- [ ] 只走 `POST /my-schedule/calendar-sync/{operation_id}`；同一操作重试复用原始 ID 与请求体。
- [ ] 创建 `event_id = uuid5(NAMESPACE_URL, "calendar:{owner}:{operation_id}")`；回执核对 `user_id`、`operation_id`、`event`/`deleted_id`、`server_time`。
- [ ] 单账号队列按依赖提交；创建成功前不发送该日程后续修改；队列上限 200，满时提示并保留输入。
- [ ] 断网连续改 10 条，重启后可见，联网无重复、无丢失，其他三端可见。
- [ ] 重放创建返回原回执，不生成重复记录。
- [ ] 账号隔离：旧账号数据不显示、不提交给新账号。

## 7. 提醒（PRD §3.3）

- [ ] 按有效实例、提前量、时区生成稳定标识；排除已完成、已取消、已截止实例。
- [ ] 完成、恢复、删除、时间变更时撤销失效请求并重排。
- [ ] 按触发时刻选最近 N 条（N 为 M0 实测容量扣除预留）；保存、同步完成、前台激活、时区/权限变化时重算并读取 pending 复核。
- [ ] 超出窗口提示覆盖到何时；不承诺触发后自动补排。
- [ ] 权限被拒后引导去系统设置；保留应用内「即将开始」列表与角标降级。
- [ ] 通知 `userInfo` 带 `event_id` + `occurrence_day`，点击路由到日程详情。
- [ ] 专注模式遵循系统设置。

## 8. 设置与隐私（PRD §2.2、§7）

- [ ] 模型与解析开关分别控制云端语音、个人直连转写、云端 GLM 解析、个人 Key；标明音频/文本发给谁与同步范围。
- [ ] 个人 Key 保存/替换/清除；Keychain 存储；不进入快照、日志、导出或应用后端。
- [ ] 工作时段、自定义地点、默认类型/优先级、提醒提前量可改并持久化。
- [ ] 关于：版本、检查更新、隐私说明；`/app/version` 404 时提示不可用且不影响本机路径。
- [ ] 导出脱敏诊断：zip 走 Share Sheet；不含账号、原文、日程、密钥、Cookie、音频。
- [ ] 深链接 `awesome-schedule://event/<id>?day=<YYYY-MM-DD>` 与 `awesome-schedule://day/<YYYY-MM-DD>` 可路由。
- [ ] 本地日志滚动保留 7 天 / 单文件 2MB（如已实现）。

## 9. 性能与稳定性

- [ ] 冷启动 P50/P95 记录；内存峰值记录。
- [ ] 30 条脱敏普通话录音（≤30 秒）离线/联网各跑一轮，记录转写、解析、预览、保存各段成功数与 P50/P95。
- [ ] 取消、越权上传、无确认写入、重复创建零容忍。
- [ ] TestFlight 主路径无阻断、无 P0 崩溃。

## 10. 已知缺口（本轮未实现/未验证）

- [ ] 个人 GLM 文本解析直连（`NativePersonalGlm.merge` 白名单增强）尚未接入；当前文本解析为本机规则 + 已授权共享 GLM。
- [ ] 服务端 §8.6 缺口未处理。
- [ ] APNs、WidgetKit、EventKit 未实现（首版明确不做）。
- [ ] sherpa-onnx 运行时与模型文件未打包。
- [ ] 真机/模拟器构建与测试尚未执行。
