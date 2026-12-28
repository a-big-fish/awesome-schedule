# 共享能力开发日志

记录被多端消费的接口、解析、时间工具、语音和同步契约变更。每条记录写日期及任务、接口或行为变化、受影响消费者、兼容性、实际测试及结果、关联提交和剩余事项。维护规则见 [根治理](../AGENTS.md#任务恢复日志与验收)。

## 2026-12-24 · 个人设置/我的统计看板每日统计契约

- 新增 `PersonalScheduleService.daily_stats(days: int = 30) -> dict`，按 `Asia/Shanghai` 日界聚合最近 `days` 天（1–90，默认 30）的任务统计；Web 页面线直接调用该方法。
- 新增移动 API `GET /api/mobile/v1/stats/daily?days=30`（`days` 1–90，默认 30，越界或非数字返回 422）。响应：`{"timezone":"Asia/Shanghai","range":{"days":N,"start":"YYYY-MM-DD","end":"YYYY-MM-DD"},"days":[{"date","completed","unfinished","expired","created"}],"totals":{"completed","unfinished","expired","created"}}`。`days` 从旧到新、长度等于 `days`，`end` 为北京时间当天，`start = end - (days-1)`；`totals` 为区间内各日之和。
- 统计口径：
  - `completed`：非重复任务按 `completed_at` 的北京时间日期；重复任务按 `repeat_completions` 的 key（occurrence 日期）计数，软删除重复系列保留的完成记录也计入（已废除/已删除系列的既有完成同样按历史事实计入）。
  - `unfinished`：非重复任务按 `end_at` 日期，且 `completed_at`/`cancelled_at`/`expired_unfinished_at`/`deleted_at` 均为空；重复任务按区间内每个 occurrence 日期（`repeat_weekdays` 命中、不早于系列开始日、`day < repeat_closed_on`（如有，沿用 `_repeats_on` 的右开语义）、不在 `repeat_completions`、系列无 `cancelled_at`/`expired_unfinished_at`/`deleted_at`）。
  - `expired`：按 `expired_unfinished_at` 的北京时间日期。
  - `created`：按 `created_at` 的北京时间日期（含软删除重复系列）。
- 鉴权沿用移动 API 现有 `require_current_user` 会话 Cookie（与 `/api/mobile/v1/*` 其他接口一致，不新增 Bearer 头）；响应 `Cache-Control: no-store`。Windows/Android 客户端已按同一契约实现，字段均为增量，旧客户端不受影响。
- 验证：`uv run pytest -q tests/test_personal_schedule_service.py tests/test_mobile_stats_api.py` 17 passed；`uv run pytest -q tests` 730 passed / 8 skipped（共享工作区，含另一条 Web 页面线新增用例；stderr 的 `data/logs/app.log` 轮转 `PermissionError` 为既有 Windows 日志噪声，不影响结果）。
- 影响端：Web、Windows、Android。关联提交：`558f935`。

## 2026-12-24 · 过期未完成状态 `expired_unfinished_at` 契约

- `PersonalEvent` 新增可选 `expired_unfinished_at`（nullable ISO 8601 字符串，JSON 字段名 `expired_unfinished_at`，与 `completed_at`/`cancelled_at` 同风格）。`model_dump(mode="json")` 输出带时区的 ISO 字符串；未设置时为 `null`。
- 服务端 `PersonalScheduleService.resolve_overdue(event_id, "expired")` 仅对已到期且未完成/未废除/未删除的非重复日程生效：写入 `expired_unfinished_at=now`、清空 `reminder_offsets_minutes`、更新 `updated_at`；重复调用幂等（返回原值，不再改 `updated_at`）。已过期未完成日程不能再 `defer`/`cancel`；重复任务不支持该 action。Web 端点 `POST /my-schedule/events/{id}/overdue` 与 `calendar-sync` 的 `action="expired"` 均接受该值。
- 消费者约定：活动日历（日/周/月/议程）与“接下来的安排/未完成日程/upcoming/overdue/next_deadline”忽略 `expired_unfinished_at` 非空的事件；`show_completed`/“全部日程”可显示并标注“过期未完成”；冲突检测忽略该状态。快照（`/my-schedule/calendar-data`、`/api/mobile/v1/snapshot`、`/api/mobile/v1/calendar`）继续返回带该字段的事件，旧客户端忽略未知字段即可。移动端 `POST /api/mobile/v1/events/{id}/overdue` 目前仍只接受 `defer|cancel`，Android/Windows 适配时再扩展。
- 验证：`uv run pytest -q tests/test_personal_schedule_service.py tests/test_personal_schedule_pages.py tests/test_calendar_sync.py` 71 passed；`uv run pytest -q tests` 715 passed / 8 skipped；`node --test tests/js/*.test.cjs` 239 passed（含另一条线新增的备注图片用例）。
- 影响端：Web、Windows、Android（快照/同步读取）。关联提交：`ff23859`。

## 2026-12-23 · 重复任务软删除与 deleted_at 契约

- `PersonalEvent` 新增可选 `deleted_at`（nullable ISO 8601 字符串，JSON 字段名 `deleted_at`）。普通事件删除仍为硬删除；重复事件（`repeat_weekdays` 非空）删除改为软删除：保留事件行、`repeat_completions` 与 `repeat_completion_notes`，写入 `deleted_at` 与 `updated_at`。重复删除幂等。
- 服务端 `list`/`get`/snapshot（`/my-schedule/calendar-data`、`/api/mobile/v1/snapshot`、`/api/mobile/v1/calendar`）继续返回带 `deleted_at` 的事件；`delete` 端点与 `calendar-sync` 的 `delete` 命令仍返回成功，响应保持 `deleted_id` 且 `event: null`。`calendar-sync` 的 `delete` 走 `PersonalScheduleService.delete_event`。
- 消费者约定：活动日历（日/周/月/议程）与“接下来的安排/未完成日程”忽略 `deleted_at` 非空的事件；重复事件的已完成 occurrence（`repeat_completions` 对应日期）仍保留在“今日已完成”/已完成历史。冲突检测忽略 `deleted_at` 事件。旧客户端若忽略 `deleted_at` 会把已删除重复任务继续显示在活动日历，需按本契约适配。
- 验证：`uv run pytest -q tests/test_personal_schedule_service.py tests/test_calendar_sync.py tests/test_calendar_data.py tests/test_calendar_projection_contract.py` 21 passed；`uv run pytest -q tests` 710 passed / 8 skipped；`node --test tests/js/*.test.cjs` 220 passed。
- 影响端：Web、Windows、Android（快照/同步读取）。未提交/未推送。
- 关联提交：`e27796d`。

## 2026-12-22 · 近两日性能巡检与长尾修复

- 只读复算最近两天 4,666 条：服务端 >10s=0、>5s 1 条（6.11s 重启后 DB 预热/抖动）；请求级 503 24 条（外部 DB 网络抖动，快速失败）；客户端 >10s 4 条（Web 11.1/11.4s、load 10.0s、longtask 70.8s 伪影）。
- 修复：启动窗口快速 503 门禁 + longtask 采集忽略后台/>30s；报告 [performance-review-2026-12-22.md](../governance/performance-review-2026-12-22.md)；GitHub issue #18 已提交，并在 #10 留下复测评论。
- 关联提交：`bcbb28b`。

## 2026-12-18 · 性能巡检与本地压测报告

- 只读复算 `data/performance.sqlite3`（快照 2026-12-18 22:33:01，7 天 22,094 条，修复后窗口 15,563 条），确认 12-15 服务端长尾修复生效：服务端 >10s=0、`db_release` 可见、`mobile_stream` 单列；外部数据库网络仍抖动（12-16/12-17 100 条 503，均为快速失败）。
- 当前 24h P95 最高在客户端侧：Windows 启动 14.1s（n=11）、Web 日历 load 8.1s/lcp 7.3s/ttfb 7.0s（n=7–8）、Android 请求 3.0–3.5s、Windows 后台同步 2.4s（n=192）。新发现 Android SSE 401 重试风暴（57 条 401）与 Web 首屏 1.566MB（`logo2.png` 959KB 占 61.2%）。
- 本地隔离压测（本地 PG 17 + 合成数据，未连接生产）：Web 42.95 rps / P95 340.5ms / 0 错误；移动 API 67.11 rps / P95 204.2ms / 0 错误；SSE 5 并发首字节 55–133ms。
- 报告：[performance-review-2026-12-18.md](../governance/performance-review-2026-12-18.md)；GitHub issue [#17](https://github.com/a-big-fish/awesome-schedule/issues/17) 已提交，并在 #10 留下复测评论。
- 关联提交：`2bb5044`（节点映射）、`a25588a`（报告与日志）。未推送 `main`。

## 2026-12-11 · 八股广场随机分页和收藏同步

- `GET /api/mobile/v1/bagu/plaza` 新增可选 `seed`、`marked_only` 和响应 `has_more`。同一随机种子下按稳定顺序分页；列表中的分类先用于搜索和计数，再分页。Android 兼容旧接口响应。
- `POST /api/mobile/v1/bagu/favorites/sync` 每次提交 1–50 张卡片的目标收藏状态，返回 `applied` 与 `missing`。同账号更新只写收藏字段，保留笔记。重复提交同一个目标状态可安全重试。
- 本机按账号保存待同步意图，按卡片 ID 合并，缓存题卡可独立清理。跨端按客户端实际提交的目标状态处理，适用于已有的字符串卡片 ID。

## 2026-12-11 · 八股广场移动端 JSON API 与复习调度

- 新增 `/api/mobile/v1/bagu/*`，供 Android 原生「八股广场」记忆卡片消费；Web HTML 路由 `/my-schedule/bagu/*` 行为不变。复用 `BaguPlazaService` 与 `BaseBaguCardMapper.search_page/facets`，不重复实现查询。
- `GET /api/mobile/v1/bagu/plaza?q=&technology=&topic=&limit=&offset=` → `{"schema_version":1,"cards":[...],"total":N,"marked_count":N}`。`limit` 取 1–50（默认 20），`offset` 从 0 起；卡片字段 `card_id, question, category, technology, topic, difficulty, answer_points, reference_answer, common_mistakes, follow_up_topics, marked, note`。`answer_points` 为对象数组 `{point_id, text, required, status}`，不含证据正文。
- `GET /api/mobile/v1/bagu/plaza/{card_id}` → `{"schema_version":1,"card":{...同上字段, "annotation":{"marked","note","updated_at"}}}`；未知卡片 404。
- `POST /api/mobile/v1/bagu/{card_id}/annotation`，body `{"marked":bool,"note":str}`（`note` ≤ 2000）→ `{"schema_version":1,"annotation":{"marked","note","updated_at"}}`；未知卡片 404。标注与笔记按账号隔离，沿用 `bagu_annotations`。
- `POST /api/mobile/v1/bagu/{card_id}/review`，body `{"rating":"again|hard|good|easy"}` → `{"schema_version":1,"review_count":N,"next_review_at":iso,"ease":float,"interval_days":int}`。简单 SM-2：`again` → 1 天且 `ease-0.2`；`hard` → `interval*1.2`；`good` → `interval*ease`；`easy` → `interval*ease*1.3`；天数向上取整且至少 1 天，`ease` 初始 2.5、区间 [1.3, 3.0]，`next_review_at = now + interval_days`。
- 预留艾宾浩斯持久化：`BaguReviewState`、`BaseBaguReviewMapper` 及内存/PostgreSQL 实现，表 `bagu_review_states` 主键 `(user_id, card_id)`，列 `review_count, last_reviewed_at, next_review_at, ease, interval_days, updated_at`；按 `STORAGE_BACKEND` 切换，PostgreSQL 模式在启动预热时建表。
- 鉴权沿用移动 API 的 `require_current_user`：未登录 401，写操作需 `X-CSRF-Token`，响应 `Cache-Control: no-store`。新增字段均为增量，旧客户端不受影响。
- 合成数据验证：`uv run pytest -q tests/test_bagu_mobile_api.py` 4 项通过；`uv run pytest -q tests` 595 通过、6 跳过。PostgreSQL 实现仅用假连接验证 Python 侧读写，未连真实库（未配置 `AWESOME_SCHEDULE_TEST_POSTGRES_DSN`）。
- 剩余事项：Android 卡片接入与端侧验收；`ease` 上限 3.0 的升档规则（如 `easy` 提升 `ease`）待产品确认后补充。

## 2026-12-10 · 日程提交后通知

- PostgreSQL 在日程、待安排或待办发生变化的事务中推进同账号版本。提交后通知各 FastAPI 进程，已认证设备通过 SSE 接收版本再拉取原有接口。
- 增加独立的轻量版本接口，支持客户端在掉线时检查。通知覆盖原有业务写入路径，幂等回执和离线队列沿用原契约。 [同步契约与部署](../governance/sync-notifications.md)
- 隔离 PostgreSQL 17.12 验证 3 项通过。合成语音保存命令经两个独立 HTTP 会话验证，发送到收到通知耗时 256 毫秒，另一会话可读到新增日程，重连返回最新版本。

## 2026-12-09 · 日程备注图片

服务端在生成内容摘要前恢复剪贴板 PNG 丢失的透明度。备注标记、按账号鉴权、存储分区与现有客户端接口保持兼容。历史个案用新图片地址修复，原对象留存。生产数据的备份仅存本地，验收使用合成图片。
## 2026-12-11 · 八股数据结构和语言标签

- 为红黑树、AVL 树等独立知识点提供 `data_structure`。保留数据库索引和明确语言实现的技术分类，细化 C++ 内存管理、标准库、模板和并发主题以及 Java 已有细分标签。
- 提供用于现有卡片的只读标签修复。保留答案、难度、证据、状态和卡片 ID。只有能确认审阅记录全部来自导入来源时才允许细化被旧导入器标记为手工编辑的通用标签。
- 分类、导入、面经分析及画像相关用例共 52 通过、2 跳过（未配置专用 PostgreSQL 测试库）。只读检查当前 1628 张真实卡片，修复候选 82 张，未执行数据库写入。移动端和列表筛选整体行为留待调用方联验。

## 2026-12-12 · #9 日程并发编辑与笔记保护

- 在账号事务内比较 edit 的可选 base_event、event 和当前日程。只应用表单实际修改的字段，同字段分歧返回 412 edit_conflict。旧队列保留原指纹及写入行为，无法推断旧表单的原值。服务端需先于新客户端上线。
- 以单次日程为窗口匹配重复实例。八股列表只更新标记，分页按页取笔记。内存面试存储隔离副本，wheel 包含共享模块并排除验收材料。
- 059ceaf 基线，pytest 日程同步及八股广场 17 项通过。三端联验见集成日志。

## 2026-12-14 · 跨端完成注释和口语任务范围

- 基线 ae7df1a。completion 新增可选 completion_note，普通日程单独记录，重复日程按日期保存 repeat_completion_notes。恢复时只移除当次注释。保留旧操作指纹，沿用账号私有图片和 JSON 存储。服务端先于客户端部署。
- 共用解析器直接识别明后天、明天后天、这两天和这周。未给钟点用账号工作时段。固定参考日期合成输入已验证，完整回归见集成日志。
