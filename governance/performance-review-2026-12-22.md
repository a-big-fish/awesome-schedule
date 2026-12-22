# 性能巡检与长尾样本排查报告（2026-12-22）

日期：2026-12-22。关联 issue：[#10](https://github.com/a-big-fish/awesome-schedule/issues/10)、[#17](https://github.com/a-big-fish/awesome-schedule/issues/17)。
上一份报告：[performance-review-2026-12-18.md](performance-review-2026-12-18.md)。
本文件记录只读复算、根因判断与建议；脚本、原始 JSON 与完整分组表保留在本地任务目录 `docs/tasks/2026-12-22-performance/`（`docs/` 被 Git 忽略，不提交）。

## 1. 结论摘要

1. **12-15 修复仍有效**。修复后窗口（12-15 14:44:02–12-22 12:10:50，20,259 条，即库内全部样本）中，`source=server` 的 `>10s` 样本为 **0**；`>5s` 共 2 条（12-15 18:11 5.07s、12-22 10:42:50 6.11s）；`503` 全部为快速失败（服务端 1.7–13.8ms）；`db_release` 可见（P95 0.2ms）；`mobile_stream` 已单列；优雅停机在 12-22 10:42:17→10:42:33 触发 15 秒上限（约 16 秒），不再出现 79–241 秒。
2. **最近两天（12-21 00:00–12-22 12:10:50，4,666 条）服务端 `>10s=0`**，`>5s` 仅 1 条（6.11s，`mobile_stream` 鉴权，重启后数据库抖动）；请求级 `503` 共 24 条（12-21 11:17 6 条、12-22 10:43 1 条、12-22 11:42–11:43 17 条），均为外部数据库网络抖动导致的快速失败；无 13–23 秒挂起。
3. **最近两天 `>10s` 样本 4 条，全部在客户端侧**：12-21 11:39:05 Web `ideas`/`calendar` 请求 11.1s/11.4s（服务端 321/522ms）；12-21 17:39:23 Web 日历 `load` 10.0s（服务端 3.13s，数据库往返 + 网络）；12-22 10:37:22 Web 日历 `longtask` 70.8s（测量伪影，疑似后台标签页节流）。
4. **新发现**：
   - 12-22 10:42:50 `mobile_stream` Windows 6.11s（`auth` 6.10s、`db_query` 4.54s、`db_pool_wait` 1.56s），发生在 10:42:40 重启后 10 秒；日志 10:42:49 记录 `Metadata schema warm-up failed: OperationalError`。属于重启后数据库连接/schema 预热与外部数据库抖动叠加，不是 13–23 秒挂起。
   - 12-22 11:42–11:43 503 窗口：11:42:08 重启，11:42:37–11:42:52 服务端 503（`PoolTimeout`，2.3–12.3ms），11:42:55 数据库恢复，11:43:03 恢复 200；客户端 503 批量在 11:43:39–40 入库（Windows `mobile_snapshot`/`windows_sync`/`windows_update` 约 49 条），是同一窗口的客户端视图（`received` 是批次入库时间）。
   - 12-21 11:17 503 窗口：11:17:00–11:17:16 服务端 503（`PoolTimeout`，1.7–5.7ms），11:17:18 数据库恢复。
   - 12-22 10:37:22 `calendar/browser/longtask/web` 70.8s（n=2，另一条 12-21 11:45:23 989ms）；疑似后台标签页节流/测量伪影，不是服务端问题。
   - 12-19/12-20 样本仅 18/6 条，日志显示只有爬虫与少量页面访问，是周末低流量，不是遥测中断。
5. **外部数据库网络抖动继续**：12-21 11:17、12-22 10:42–10:43、11:42–11:43 三个窗口；7 天请求级 503 共 75 条（12-15 1、12-16 14、12-17 36、12-21 6、12-22 17）。**“503=0”验收条件仍未满足**。
6. **12-18 报告中的客户端长尾仍在**：Windows 后台同步 P95 3.09s（2d，n=105）、`update_check` P95 2.27s（n=40，25 条 503）、Web 日历 `load` P95 10.0s（n=12）、`ttfb` P95 7.75s（n=12）、`lcp` P95 6.37s（n=11）；服务端 P95 最高为 `event_write` Web 1.35s、`calendar` Web 1.27s、`calendar` Windows 1.23s，仍是远程数据库往返。

## 2. 数据快照与统计口径

- 只读快照：**2026-12-22 12:10:54（北京时间）**，`data/performance.sqlite3`，以 `mode=ro` 打开，未修改。
- 样本量：库内 **20,259** 条（12-15 14:44:02–12-22 12:10:50，跨度 165.45 小时）；最近 7 天 20,259 条；最近 48 小时 4,672 条；最近两天（12-21 00:00–12-22 12:10:50）**4,666** 条（12-21 3,809、12-22 857）。
- `writer_health`：累计写入 92,616 条，`dropped=0`，`write_failures=0`。
- 分位数口径与 `app/service/performance_service.py` 一致：nearest-rank，`round(sorted[ceil(n*ratio)-1], 1)`。错误 = `status=0` 或 `status>=400`；`>10s` 为 `duration>10000ms`。
- 窗口定义：7 天 = `[max(received)-7d, max(received)]`；48 小时 = `[max(received)-48h, max(received)]`；最近两天 = `[2026-12-21 00:00:00, max(received)]`；修复后窗口 = `received >= 2026-12-15 11:51:00`（实际首条 12-15 14:44:02，即库内全部 20,259 条）。
- 限制：
  - 保留策略为 7 天滚动，12-15 14:44 之前的样本已裁剪，无法复算更早窗口。
  - `received` 是遥测批次入库时间，不是客户端事件时间；Web 无 trace；客户端与服务端样本不是同一总体，分位数不能相减归因。
  - 小样本组（n<30）置信度有限：`windows_startup` n=2、Web `load`/`lcp`/`ttfb` n=11–12、`note_image` n=3、`mobile_session` n=2、`longtask` n=2、`mobile_version` n=3 等。
  - 12-19/12-20 样本极少（18/6），是周末低流量；最近两天窗口从 12-21 开始，不受影响。
  - 日志包含本地测试/探针实例的请求（如 `/test/db`、`/my-schedule/telemetry` 等），这些请求不在生产性能库中；本报告的生产结论以性能库为准，日志仅用于根因时间线。

### 2.1 每日样本量

| 日期 | 样本数 |
| --- | ---: |
| 12-15 | 2,949 |
| 12-16 | 3,864 |
| 12-17 | 3,866 |
| 12-18 | 4,890 |
| 12-19 | 18 |
| 12-20 | 6 |
| 12-21 | 3,809 |
| 12-22 | 857 |

### 2.2 状态码分布

最近两天（全部指标）：200 3,981、304 595、503 71、303 14、0 4、405 1。
最近 7 天（全部指标）：200 13,385、304 6,211、401 351、503 174、409 55、303 45、422 27、0 8、405 3。

按 `metric=request` 去重后：

| 窗口 | 503 | 401 | 409 | 422 | 405 | status 0 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 最近两天 | 24 | 0 | 0 | 0 | 1 | 4 |
| 最近 7 天 | 75 | 71 | 22 | 8 | 3 | 8 |

说明：401/409/422/503 的“全部指标”计数包含同一请求的 `auth`/`db_query`/`db_pool_wait`/`db_release` 阶段样本；下文错误数如无特别说明均指 `metric=request`。

## 3. 最近两天 P95/P99

### 3.1 最近两天（4,666 条，n>=10 且 P95>500ms 或含错误）

| 组（node/source/metric/channel） | n | P50 ms | P95 ms | P99 ms | max ms | >5s | >10s | 错误 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `calendar/browser/load/web` | 12 | 3383.3 | 10026.1 | 10026.1 | 10026.1 | 3 | 1 | 0 |
| `calendar/browser/ttfb/web` | 12 | 1369.4 | 7746.9 | 7746.9 | 7746.9 | 1 | 0 | 0 |
| `calendar/browser/lcp/web` | 11 | 2776.0 | 6372.0 | 6372.0 | 6372.0 | 1 | 0 | 0 |
| `event_write/browser/request/web` | 18 | 1479.4 | 4042.0 | 4042.0 | 4042.0 | 0 | 0 | 1 |
| `calendar/browser/request/web` | 46 | 1051.0 | 3444.9 | 11359.1 | 11359.1 | 1 | 1 | 4 |
| `windows_sync/browser/sync_background/windows` | 105 | 816.9 | 3086.4 | 3740.0 | 5212.6 | 1 | 0 | 13 |
| `mobile_snapshot/browser/request/windows` | 106 | 815.4 | 3085.9 | 3738.7 | 5212.3 | 1 | 0 | 13 |
| `experiences/browser/request/web` | 14 | 814.8 | 3050.9 | 3050.9 | 3050.9 | 0 | 0 | 0 |
| `ideas/browser/request/web` | 67 | 888.6 | 2904.3 | 11133.1 | 11133.1 | 1 | 1 | 1 |
| `windows_update/browser/update_check/windows` | 40 | 947.1 | 2266.9 | 3211.2 | 3211.2 | 0 | 0 | 25 |
| `windows_sync/browser/sync_calendar/windows` | 14 | 1194.5 | 2006.2 | 2006.2 | 2006.2 | 0 | 0 | 0 |
| `calendar/browser/request/windows` | 14 | 1188.1 | 2000.7 | 2000.7 | 2000.7 | 0 | 0 | 0 |
| `schedule_new/browser/request/web` | 18 | 704.2 | 1941.8 | 1941.8 | 1941.8 | 0 | 0 | 0 |
| `event_write/server/request/web` | 17 | 572.7 | 1352.4 | 1352.4 | 1352.4 | 0 | 0 | 0 |
| `calendar/server/request/web` | 71 | 368.3 | 1269.4 | 3126.6 | 3126.6 | 0 | 0 | 0 |
| `calendar/server/db_query/web` | 62 | 290.3 | 1231.7 | 1893.9 | 1893.9 | 0 | 0 | 0 |
| `calendar/server/request/windows` | 14 | 317.8 | 1231.3 | 1231.3 | 1231.3 | 0 | 0 | 0 |
| `calendar/server/db_query/windows` | 14 | 225.6 | 1188.8 | 1188.8 | 1188.8 | 0 | 0 | 0 |
| `event_write/server/db_query/web` | 17 | 529.2 | 1051.7 | 1051.7 | 1051.7 | 0 | 0 | 0 |
| `mobile_snapshot/server/request/windows` | 94 | 179.4 | 799.9 | 1862.2 | 1862.2 | 0 | 0 | 1 |
| `ideas/server/request/web` | 67 | 262.4 | 725.3 | 1362.0 | 1362.0 | 0 | 0 | 0 |
| `event_write/server/auth/web` | 17 | 149.3 | 660.8 | 660.8 | 660.8 | 0 | 0 | 0 |
| `experiences/server/request/web` | 14 | 237.4 | 612.9 | 612.9 | 612.9 | 0 | 0 | 0 |
| `schedule_new/server/request/web` | 18 | 123.8 | 573.7 | 573.7 | 573.7 | 0 | 0 | 0 |
| `calendar/server/auth/web` | 71 | 99.5 | 570.4 | 1661.8 | 1661.8 | 0 | 0 | 0 |
| `schedule_new/server/auth/web` | 18 | 97.9 | 553.2 | 553.2 | 553.2 | 0 | 0 | 0 |
| `mobile_stream/server/request/windows` | 105 | 57.7 | 490.2 | 2264.2 | 6107.6 | 1 | 0 | 5 |
| `mobile_stream/server/auth/windows` | 105 | 50.8 | 486.0 | 2261.0 | 6102.0 | 1 | 0 | 5 |
| `mobile_stream/server/request/web` | 51 | 105.0 | 369.5 | 433.3 | 433.3 | 0 | 0 | 1 |
| `mobile_stream/server/auth/web` | 51 | 99.9 | 363.7 | 428.4 | 428.4 | 0 | 0 | 1 |
| `mobile_snapshot/server/auth/windows` | 94 | 52.2 | 356.4 | 965.8 | 965.8 | 0 | 0 | 1 |

### 3.2 最近两天小样本组（n<10 且 P95>500ms 或含错误）

| 组（node/source/metric/channel） | n | P50 ms | P95 ms | P99 ms | max ms | >5s | >10s | 错误 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `calendar/browser/longtask/web` | 2 | 989.0 | 70785.0 | 70785.0 | 70785.0 | 1 | 1 | 0 |
| `windows_sync/browser/sync_manual/windows` | 1 | 3033.2 | 3033.2 | 3033.2 | 3033.2 | 0 | 0 | 0 |
| `windows_startup/browser/startup_render/windows` | 2 | 2342.9 | 2872.1 | 2872.1 | 2872.1 | 0 | 0 | 0 |
| `interviews/browser/request/web` | 8 | 1096.4 | 2289.3 | 2289.3 | 2289.3 | 0 | 0 | 0 |
| `note_image/server/request/web` | 3 | 750.3 | 1895.0 | 1895.0 | 1895.0 | 0 | 0 | 0 |
| `interviews/server/request/web` | 8 | 305.0 | 1506.2 | 1506.2 | 1506.2 | 0 | 0 | 0 |
| `interviews/server/db_query/web` | 8 | 239.7 | 1437.0 | 1437.0 | 1437.0 | 0 | 0 | 0 |
| `profile/browser/request/web` | 4 | 747.4 | 1141.2 | 1141.2 | 1141.2 | 0 | 0 | 0 |
| `plaza/browser/request/web` | 5 | 1041.8 | 1050.6 | 1050.6 | 1050.6 | 0 | 0 | 0 |
| `note_image/server/note_image_storage/web` | 3 | 535.8 | 639.5 | 639.5 | 639.5 | 0 | 0 | 0 |
| `plaza/server/request/web` | 9 | 369.3 | 527.6 | 527.6 | 527.6 | 0 | 0 | 1 |
| `event/browser/dialog_render/windows` | 2 | 220.4 | 509.0 | 509.0 | 509.0 | 0 | 0 | 0 |
| `mobile_version/server/request/windows` | 3 | 4.9 | 415.6 | 415.6 | 415.6 | 0 | 0 | 2 |
| `mobile_version/server/auth/windows` | 3 | 1.1 | 342.3 | 342.3 | 342.3 | 0 | 0 | 2 |

### 3.3 关键组（7 天与最近两天）

| 组 | 7d n | 7d P50 | 7d P95 | 7d P99 | 7d max | 7d >10s | 7d 错误 | 2d n | 2d P50 | 2d P95 | 2d P99 | 2d max | 2d >5s | 2d >10s | 2d 错误 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `calendar/server/request/android` | 52 | 165.3 | 838.7 | 1322.8 | 1322.8 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `calendar/server/request/windows` | 55 | 263.0 | 1956.4 | 3906.0 | 3906.0 | 0 | 0 | 14 | 317.8 | 1231.3 | 1231.3 | 1231.3 | 0 | 0 | 0 |
| `calendar/server/request/web` | 162 | 315.7 | 1943.6 | 3126.6 | 3448.5 | 0 | 1 | 71 | 368.3 | 1269.4 | 3126.6 | 3126.6 | 0 | 0 | 0 |
| `calendar/browser/request/android` | 50 | 934.0 | 2958.0 | 3952.0 | 3952.0 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `calendar/browser/request/windows` | 48 | 1266.5 | 3015.2 | 4860.5 | 4860.5 | 0 | 0 | 14 | 1188.1 | 2000.7 | 2000.7 | 2000.7 | 0 | 0 | 0 |
| `calendar/browser/request/web` | 90 | 1118.0 | 3062.6 | 11359.1 | 11359.1 | 1 | 8 | 46 | 1051.0 | 3444.9 | 11359.1 | 11359.1 | 1 | 1 | 4 |
| `calendar/browser/load/web` | 29 | 3238.2 | 8112.6 | 10026.1 | 10026.1 | 1 | 0 | 12 | 3383.3 | 10026.1 | 10026.1 | 10026.1 | 3 | 1 | 0 |
| `calendar/browser/lcp/web` | 27 | 2768.0 | 6372.0 | 7284.0 | 7284.0 | 0 | 0 | 11 | 2776.0 | 6372.0 | 6372.0 | 6372.0 | 1 | 0 | 0 |
| `calendar/browser/ttfb/web` | 29 | 1567.4 | 6978.4 | 7746.9 | 7746.9 | 0 | 0 | 12 | 1369.4 | 7746.9 | 7746.9 | 7746.9 | 1 | 0 | 0 |
| `calendar/browser/cache_render/web` | 153 | 25.3 | 142.1 | 979.8 | 27351.6 | 1 | 0 | 74 | 20.3 | 113.9 | 194.7 | 194.7 | 0 | 0 | 0 |
| `mobile/server/request/android` | 4 | 173.7 | 672.7 | 672.7 | 672.7 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `mobile/server/request/windows` | 94 | 76.1 | 643.7 | 5073.8 | 5073.8 | 0 | 12 | 0 | — | — | — | — | — | — | — |
| `mobile/server/request/web` | 42 | 110.1 | 580.3 | 1411.8 | 1411.8 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `mobile/browser/request/android` | 13 | 873.0 | 3483.0 | 3483.0 | 3483.0 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `mobile/browser/request/windows` | 3 | 2046.3 | 2896.4 | 2896.4 | 2896.4 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `mobile_snapshot/server/request/windows` | 921 | 139.3 | 469.4 | 940.0 | 1862.2 | 0 | 4 | 94 | 179.4 | 799.9 | 1862.2 | 1862.2 | 0 | 0 | 1 |
| `mobile_snapshot/browser/request/windows` | 933 | 1001.1 | 2510.9 | 6219.9 | 8783.0 | 0 | 15 | 106 | 815.4 | 3085.9 | 3738.7 | 5212.3 | 1 | 0 | 13 |
| `mobile_stream/server/request/windows` | 916 | 46.2 | 328.6 | 673.9 | 6107.6 | 0 | 46 | 105 | 57.7 | 490.2 | 2264.2 | 6107.6 | 1 | 0 | 5 |
| `mobile_stream/server/request/android` | 81 | 50.0 | 183.7 | 1361.6 | 1361.6 | 0 | 57 | 0 | — | — | — | — | — | — | — |
| `mobile_stream/server/request/web` | 69 | 104.1 | 369.5 | 433.3 | 433.3 | 0 | 1 | 51 | 105.0 | 369.5 | 433.3 | 433.3 | 0 | 0 | 1 |
| `mobile_session/server/request/windows` | 23 | 82.7 | 343.5 | 447.4 | 447.4 | 0 | 4 | 2 | 83.1 | 190.0 | 190.0 | 190.0 | 0 | 0 | 0 |
| `mobile_session/server/request/android` | 13 | 88.3 | 363.9 | 363.9 | 363.9 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `windows_startup/browser/startup_render/windows` | 15 | 3754.2 | 14158.1 | 14158.1 | 14158.1 | 3 | 0 | 2 | 2342.9 | 2872.1 | 2872.1 | 2872.1 | 0 | 0 | 0 |
| `windows_sync/browser/sync_background/windows` | 930 | 999.2 | 2511.3 | 6220.6 | 8784.1 | 0 | 15 | 105 | 816.9 | 3086.4 | 3740.0 | 5212.6 | 1 | 0 | 13 |
| `windows_sync/browser/sync_manual/windows` | 2 | 3033.2 | 4042.9 | 4042.9 | 4042.9 | 0 | 0 | 1 | 3033.2 | 3033.2 | 3033.2 | 3033.2 | 0 | 0 | 0 |
| `windows_sync/browser/sync_calendar/windows` | 48 | 1268.8 | 3016.8 | 4892.4 | 4892.4 | 0 | 0 | 14 | 1194.5 | 2006.2 | 2006.2 | 2006.2 | 0 | 0 | 0 |
| `windows_outbox/browser/sync_outbox/windows` | 15 | 1485.2 | 2852.0 | 2852.0 | 2852.0 | 0 | 3 | 0 | — | — | — | — | — | — | — |
| `windows_update/browser/update_check/windows` | 175 | 824.2 | 2717.2 | 6341.6 | 6537.8 | 0 | 25 | 40 | 947.1 | 2266.9 | 3211.2 | 3211.2 | 0 | 0 | 25 |
| `windows_cache/browser/local_write/windows` | 103 | 18.1 | 86.2 | 154.1 | 292.7 | 0 | 0 | 22 | 14.7 | 87.7 | 292.7 | 292.7 | 0 | 0 | 0 |
| `windows_portable/browser/contrast_sample/windows` | 2269 | 76.8 | 307.2 | 429.5 | 1551.8 | 0 | 0 | 1542 | 65.8 | 236.8 | 253.9 | 593.2 | 0 | 0 | 0 |
| `ideas/browser/request/web` | 141 | 998.0 | 2706.2 | 4584.3 | 11133.1 | 1 | 1 | 67 | 888.6 | 2904.3 | 11133.1 | 11133.1 | 1 | 1 | 1 |
| `ideas/server/request/web` | 145 | 262.4 | 1424.1 | 2110.3 | 2186.7 | 0 | 0 | 67 | 262.4 | 725.3 | 1362.0 | 1362.0 | 0 | 0 | 0 |
| `event_write/browser/request/web` | 31 | 1513.0 | 4042.0 | 4769.2 | 4769.2 | 0 | 1 | 18 | 1479.4 | 4042.0 | 4042.0 | 4042.0 | 0 | 0 | 1 |
| `event_write/server/request/web` | 30 | 771.0 | 2734.9 | 3812.0 | 3812.0 | 0 | 0 | 17 | 572.7 | 1352.4 | 1352.4 | 1352.4 | 0 | 0 | 0 |
| `event_write/browser/request/android` | 22 | 1389.0 | 1620.0 | 2263.0 | 2263.0 | 0 | 5 | 0 | — | — | — | — | — | — | — |
| `event_write/server/request/android` | 22 | 703.9 | 1002.7 | 1740.3 | 1740.3 | 0 | 5 | 0 | — | — | — | — | — | — | — |
| `event_write/browser/request/windows` | 21 | 1250.8 | 1568.7 | 1582.3 | 1582.3 | 0 | 9 | 0 | — | — | — | — | — | — | — |
| `event_write/server/request/windows` | 23 | 525.0 | 972.3 | 1087.4 | 1087.4 | 0 | 9 | 0 | — | — | — | — | — | — | — |
| `note_image/server/request/web` | 13 | 1806.8 | 3325.4 | 3325.4 | 3325.4 | 0 | 0 | 3 | 750.3 | 1895.0 | 1895.0 | 1895.0 | 0 | 0 | 0 |
| `note_image/server/note_image_storage/web` | 13 | 380.4 | 3212.3 | 3212.3 | 3212.3 | 0 | 0 | 3 | 535.8 | 639.5 | 639.5 | 639.5 | 0 | 0 | 0 |
| `voice_interpret/server/request/android` | 1 | 826.1 | 826.1 | 826.1 | 826.1 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `speech/browser/asr_audio_capture/android` | 3 | 4345.0 | 5482.0 | 5482.0 | 5482.0 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `plaza/server/request/web` | 25 | 364.9 | 587.7 | 883.4 | 883.4 | 0 | 1 | 9 | 369.3 | 527.6 | 527.6 | 527.6 | 0 | 0 | 1 |
| `plaza/browser/request/web` | 7 | 1041.8 | 1653.1 | 1653.1 | 1653.1 | 0 | 0 | 5 | 1041.8 | 1050.6 | 1050.6 | 1050.6 | 0 | 0 | 0 |
| `experiences/server/request/web` | 38 | 237.4 | 1685.1 | 1737.3 | 1737.3 | 0 | 0 | 14 | 237.4 | 612.9 | 612.9 | 612.9 | 0 | 0 | 0 |
| `login/server/request/web` | 10 | 23.1 | 481.8 | 481.8 | 481.8 | 0 | 0 | 0 | — | — | — | — | — | — | — |
| `home/server/request/web` | 15 | 2.1 | 36.8 | 36.8 | 36.8 | 0 | 2 | 2 | 1.4 | 2.0 | 2.0 | 2.0 | 0 | 0 | 0 |
| `mobile_version/server/request/windows` | 3 | 4.9 | 415.6 | 415.6 | 415.6 | 0 | 2 | 3 | 4.9 | 415.6 | 415.6 | 415.6 | 0 | 0 | 2 |
| `android_download/server/request/web` | 2 | 4.0 | 2433.9 | 2433.9 | 2433.9 | 0 | 0 | 0 | — | — | — | — | — | — | — |

## 4. 异常长尾样本与根因

### 4.1 服务端 >5s / >10s

修复后窗口（20,259 条）服务端 `>10s` 为 **0**，`>5s` 共 2 条：

| 时间（北京时间） | 组 | 耗时 | 状态 | 根因 |
| --- | --- | ---: | ---: | --- |
| 12-15 18:11:26 | `mobile/server/request/windows` | 5,073.8ms | 200 | 12-18 报告已记录；单次数据库/网络抖动，无伴随阶段长样本 |
| 12-22 10:42:50 | `mobile_stream/server/request/windows` | 6,107.6ms | 200 | 重启后数据库连接/schema 预热 + 外部数据库抖动（见下） |

12-22 10:42:50 明细：`auth` 6,102.0ms、`db_query` 4,537.2ms、`db_pool_wait` 1,560.6ms、`db_release` 0.2ms。时间线：10:42:17 `Shutting down` → 10:42:33 `Cancel 1 running task(s), timeout graceful shutdown exceeded`（15 秒优雅停机上限生效）→ 10:42:40 `Application startup complete` → 10:42:49 `Metadata schema warm-up failed: OperationalError` → 10:42:50 该请求完成（6,104.9ms）。判断：重启后数据库连接/schema 预热与外部数据库抖动叠加；不是 13–23 秒挂起，但说明重启后立即放量时仍可能出现 5–6 秒级服务端样本。

最近两天服务端最高请求（均 <5s）：

| 时间 | 组 | 耗时 | 状态 | 阶段 |
| --- | --- | ---: | ---: | --- |
| 12-21 17:39:16 | `calendar/server/request/web` | 3,126.6ms | 200 | `db_pool_wait` 1,470.0ms、`db_query` 1,281.6ms、`auth` 1,661.8ms |
| 12-21 18:04:26 | `calendar/server/request/web` | 2,114.5ms | 200 | `db_query` 1,570.1ms、`auth` 1,456.9ms |
| 12-22 11:44:15 | `calendar/server/request/windows` | 1,231.3ms | 200 | `db_query` 1,188.8ms |
| 12-21 17:39:22 | `calendar/server/request/web` | 1,210.6ms | 200 | `db_query` 1,047.7ms |

判断：服务端尾部仍是远程 PostgreSQL 往返（`auth` + `db_query` + `db_pool_wait`），不是应用 CPU 或模板渲染；12-21 17:39 与 18:04 的样本发生在 17:38:22 重启后不久，叠加了重启后连接预热。

### 4.2 503 窗口与快速失败

最近两天请求级 503 共 24 条，集中在三个窗口：

| 窗口 | 服务端 503（请求级） | 服务端耗时 | 客户端 503（请求级） | 恢复 |
| --- | ---: | ---: | ---: | --- |
| 12-21 11:17:00–11:17:16 | 6（`mobile_stream` Windows 4、`mobile_version` Windows 1、`mobile_stream` Web 1） | 1.7–5.7ms | 0 | 11:17:18 `Calendar revision listener connected`；11:17:32 `sync/version` 200 414ms |
| 12-22 10:43:38 | 0（无服务端 trace 样本） | — | 1（`mobile_snapshot` Windows 942.1ms，trace `13902d71`） | 10:42:49 `Metadata schema warm-up failed: OperationalError`；10:43:49 页面 200 |
| 12-22 11:42:37–11:42:52 | 3（`mobile_snapshot` 3.8ms、`mobile_stream` 13.8ms、`mobile_version` 3.5ms） | 2.3–12.3ms | 14（`mobile_snapshot` Windows 12、`event_write` Web 1、`ideas` Web 1） | 11:42:55 `Calendar revision listener connected`；11:43:03 `mobile_stream` 200 438.2ms |

补充：

- 12-22 11:43:39–40 还有一批客户端 503 入库：`mobile_snapshot/browser/request/windows` 12 条（445.6–775.9ms）、`windows_sync/browser/sync_background/windows` 12 条（446.1–776.6ms）、`windows_update/browser/update_check/windows` 25 条（737.0–1858.9ms）。这些是同一 11:42:37–52 数据库不可用窗口的客户端视图，因 `received` 是遥测批次入库时间而晚约 1 分钟出现；服务端 503 本身是 2.3–12.3ms 快速失败。
- 最近两天全部 503 样本共 71 条：请求级 24 条（`mobile_snapshot` Windows 14、`mobile_stream` Windows 5、`mobile_version` Windows 2、`mobile_stream` Web 1、`event_write` Web 1、`ideas` Web 1），另有 `windows_update/update_check` 25 条、`windows_sync/sync_background` 13 条、`mobile_stream`/`mobile_version`/`mobile_snapshot` 的 `auth` 阶段 9 条。
- 12-22 11:43:04 `event_write/browser/request/web` 503 865.9ms、`ideas/browser/request/web` 503 1,425.4ms，同属该窗口。
- 7 天请求级 503 按天：12-15 1（`calendar` Web）、12-16 14（`mobile` 4、`mobile_stream` 10）、12-17 36（`mobile` 5、`mobile_snapshot` 4、`mobile_stream` 27）、12-21 6、12-22 17，合计 75。
- 所有服务端 503 均为 1.7–13.8ms 快速失败，没有 13–23 秒挂起；`PoolTimeout` 是数据库健康探测判定不可用后的快速失败，不是连接池长时间阻塞。

判断：外部应用→数据库网络抖动仍在（12-21 11:17、12-22 10:42–10:43、11:42–11:43）；应用层已做到快速失败并缩短恢复窗口，但不能根治网络。12-22 11:42 窗口紧邻 11:42:08 重启，重启后数据库连接/schema 预热与网络抖动叠加，放大了客户端 503 批量。

### 4.3 客户端 >10s / >5s

最近两天 `>10s` 样本 4 条，全部在客户端侧：

| 时间 | 组 | 耗时 | 状态 | 根因 |
| --- | --- | ---: | ---: | --- |
| 12-21 11:39:05 | `ideas/browser/request/web` | 11,133.1ms | 200 | 客户端↔边缘网络/客户端侧；服务端 11:38:03 `ideas` 321.6ms、`calendar` 522.3ms |
| 12-21 11:39:05 | `calendar/browser/request/web` | 11,359.1ms | 200 | 同上；两条请求同一秒，约 11 秒，服务端无对应慢样本 |
| 12-21 17:39:23 | `calendar/browser/load/web` | 10,026.1ms | 200 | 服务端 17:39:16 `calendar` 3,126.6ms（DB 往返）+ 网络；`ttfb` 7,746.9ms |
| 12-22 10:37:22 | `calendar/browser/longtask/web` | 70,785.0ms | 200 | 测量伪影（疑似后台标签页节流）；服务端 10:37:23 `mobile_stream` 121.6ms、`ideas` 228.7ms |

其余 `>5s` 客户端样本：

| 时间 | 组 | 耗时 | 状态 | 根因 |
| --- | --- | ---: | ---: | --- |
| 12-21 09:59:53 | `calendar/browser/load/web` | 7,180.8ms | 200 | 网络/客户端侧；服务端 09:59:34–09:59:53 `calendar` 532–981ms |
| 12-21 15:06:12 | `mobile_snapshot/browser/request/windows` | 5,212.3ms | 304 | 客户端↔边缘网络；同 trace `4fbd38e7` 服务端 15:05:13 仅 158.5ms |
| 12-21 15:06:12 | `windows_sync/browser/sync_background/windows` | 5,212.6ms | 304 | 同上（快照 HTTP 请求本身） |
| 12-21 17:39:23 | `calendar/browser/ttfb/web` | 7,746.9ms | 200 | 服务端 3.13s + 网络 |
| 12-21 18:05:06 | `calendar/browser/load/web` | 5,657.8ms | 200 | 服务端 18:04:26 `calendar` 2,114.5ms（DB 往返）+ 网络 |
| 12-21 18:05:06 | `calendar/browser/lcp/web` | 6,372.0ms | 200 | 同上 |

判断：

- Web 日历 `load`/`ttfb`/`lcp` 的 5–10 秒由远程数据库往返（服务端 1.2–3.1s）与客户端↔边缘网络共同造成；12-18 报告已指出首屏资源 1.57MB 与未压缩问题，本次 2d 样本量小（n=11–12），无法确认 logo 优化（`84284fa`，17KB）的收益。
- 12-21 11:39:05 两条 Web 请求同一秒约 11 秒，服务端无对应慢样本，判断为客户端↔边缘网络或客户端侧（如连接重建、后台标签页、请求排队）；Web 无 trace，无法进一步归因。
- 12-21 15:06:12 Windows 后台同步 5.2s，同 trace 服务端 158.5ms，属于客户端↔边缘网络路径，与 12-18 报告结论一致。
- 12-22 10:37:22 `longtask` 70.8s 是 `PerformanceObserver` 记录的单个主线程长任务；70 秒级长任务不符合真实主线程阻塞特征，判断为后台标签页节流/测量伪影（与 12-18 报告 `cache_render` 27.4s 伪影同类）。n=2（另一条 12-21 11:45:23 989ms），置信度有限。

### 4.4 非性能错误

- 最近两天：`plaza/server/request/web` 405 1 条（12-21 10:08:01，1.2ms）；`calendar/browser/request/web` status 0 4 条（12-21 11:45:23 987.2/257.4ms、12-21 16:00:44 347.1ms、12-22 10:33:36 211.8ms），为客户端主动中止。
- 最近 7 天：409 `event_write` Windows 12 / Android 10；422 `event_write` Windows 6 / `event_parse` Web 2；405 `home` Web 2 / `plaza` Web 1；401 `mobile_stream` Android 57（12-18 14:26–15:20 重试风暴）+ Windows 14；status 0 `calendar` Web 8。这些是功能/交互结果，不是延迟回归。
- Android 401 风暴在最近两天未复现（2d 0 条），但 7 天仍 57 条；12-18 报告的 P2 建议（Android SSE 401/403 停止重连或提高退避上限）尚未实施/验证。

## 5. 与 12-18 报告 / issue #10 验收条件对比

| 验收条件 | 12-18 报告 | 12-22 本次（最近两天 / 修复后） | 结论 |
| --- | --- | --- | --- |
| 服务端 `>10s=0` | 修复后 0 | 2d 0；修复后 0 | **满足** |
| `503=0` | 未满足（12-16/17 100 条） | 2d 请求级 24；7d 请求级 75 | **未满足**（外部 DB 网络抖动继续） |
| 首次 DB 故障无 13–23s 挂起 | 已消除 | 2d 无 13–23s；服务端最大 6.11s（重启后） | **满足**（但 6.11s >5s 需关注） |
| `mobile_stream` 单列 | 已单列 | 2d 105 Windows + 51 Web；7d 916 Windows + 81 Android + 69 Web | **满足** |
| `db_release` 可见 | P95 0.2ms | 2d `mobile_stream` P95 0.2ms、`mobile_snapshot` P95 0.2ms | **满足** |
| 优雅停机有界 | 未直接测量 | 12-22 10:42:17→10:42:33 触发 15s 上限（约 16s） | **满足**（不再 79–241s） |
| 503 快速失败 | 1.6–4.4ms | 2d 服务端 1.7–13.8ms | **满足** |
| 客户端长尾 | Windows 启动 14.1s、Web load 8.1s、Android 3.0–3.5s、Windows 同步 2.4s | 2d Windows 启动 n=2 2.87s、Web load P95 10.0s、Windows 同步 P95 3.09s、`update_check` P95 2.27s | **仍存在**（客户端/网络侧） |
| Android 401 风暴 | 12-18 新发现 57 条 | 2d 0 条；7d 仍 57 条 | 2d 未复现；客户端修复未验证 |
| Web 首屏 logo 优化 | P1 已实施（`84284fa`，17KB，未推送 main） | 2d Web load P95 10.0s（n=12） | 样本量小，收益未确认 |
| Windows 启动 >10s | 12-18 3 条（11:07–11:21） | 2d n=2（2.34s/2.87s），无 >5s | 样本量小，无法判断 |

结论：

- 12-15 报告提出的“`mobile_stream` 单列、`db_release` 可见、首次数据库故障无 13–23 秒挂起、服务端 `>10s=0`”均已达成；优雅停机已从 79–241 秒收敛到约 16 秒。
- “`503=0`”仍未达成：12-21 11:17、12-22 10:42–10:43、11:42–11:43 仍有外部数据库网络抖动；失败模式保持为 1.7–13.8ms 快速失败，符合“快速失败并缩短恢复窗口”的设计目标。
- 12-18 报告中的客户端长尾（Web 首屏、Windows 后台同步/更新检查、Windows 启动）仍在；本次 2d 样本量小，无法判断趋势。
- 12-18 报告中的 Android 401 风暴在 2d 未复现，但 7d 仍 57 条；客户端修复未实施/验证。

## 6. 建议修复项与优先级

| 优先级 | 建议 | 证据 | 预期收益 | 风险 | 验证方式 |
| --- | --- | --- | --- | --- | --- |
| P1 | 排查部署网络/代理到远程 PostgreSQL 的抖动（12-21 11:17、12-22 10:42–10:43、11:42–11:43；7d 请求级 503 75 条） | 服务端 503 均为 `PoolTimeout`/`ConnectionTimeout`/`OperationalError` 快速失败；`Calendar revision listener unavailable` | 根治 503 窗口；减少客户端批量 503 | 外部网络/机房，应用层无法根治 | DB 健康探测日志、网络事件时间线、503 窗口 |
| P1（已实施） | 重启后等待数据库健康探测通过再放量（或对启动窗口的请求快速 503 并让客户端退避） | 12-22 10:42:50 6.11s（重启后 10s）；11:42:37–52 503（重启后 29–44s） | 消除重启后 5–6 秒服务端样本与客户端批量 503 | 启动延迟（最多数秒）；需确认健康探测语义 | 重启窗口的 503/长尾样本、启动耗时；已加 `startup_ready` 门禁与测试 |
| P2（已实施） | 修正 `longtask` 采集：记录 `visibilityState`，忽略后台标签页或 >30s 的 longtask | 12-22 10:37:22 70.8s（n=2）；12-18 `cache_render` 27.4s 伪影同类 | 消除伪影，避免误判 | 低（仅观测） | 前后台对比、`longtask` P95；已加采集器测试 |
| P2 | Android SSE 401/403 停止重连或提高退避上限（12-18 报告 P2，未实施） | 7d 57 条 401（12-18 14:26–15:20）；2d 0 条 | 消除 401 风暴与错误样本 | 低（客户端行为） | 401 样本数、会话过期流程、Android 真机/模拟器 |
| P2 | Web 首屏资源压缩/延迟加载（logo 已优化 `84284fa` 未推送；GZip/Brotli 未实施） | 2d Web `load` P95 10.0s（n=12）、`ttfb` 7.75s、`lcp` 6.37s；服务端 `calendar` Web P95 1.27s | 首屏传输量下降，`load`/`lcp` 改善 | 低–中（视觉回归、缓存） | `load`/`lcp`/`ttfb` P95、资源字节、浏览器实测 |
| P3 | Windows 后台同步/更新检查增加连接阶段埋点（DNS/TCP/TLS/首字节） | 2d `sync_background` P95 3.09s（n=105）、`update_check` P95 2.27s（n=40，25 条 503） | 确认 1–5 秒来自连接建立还是网络 RTT | 低（仅观测） | 客户端阶段指标、与网络事件时间线对齐 |
| P3 | `event_write` 写事务减少 1–2 次数据库往返（12-18 报告 P2） | 2d `event_write` server P95 1.35s（n=17），`db_query` P95 1.05s | P95 预计下降 0.2–0.6s（取决于远程 DB RTT） | 中（事务、幂等回执、冲突检测） | `db_query` P95、同步契约测试、409/412 回归 |
| P3 | 客户端 503 退避/重试策略（Windows 11:43:39–40 批量 503） | 约 49 条客户端 503 在同一秒入库 | 减少数据库不可用窗口的客户端重试放大 | 低–中（客户端行为） | 503 窗口的客户端重试行为、错误样本数 |
| 暂不建议 | 会话鉴权内存缓存 | `auth` P95 0.6–1.7s，但涉及撤销/禁用一致性 | 减少一次 DB 往返 | 高（会话撤销、禁用、多实例） | 需要单独设计与安全评审 |

## 7. 未验证项与风险

- **未对生产 8291 或远程数据库做任何压测/写入**；生产结论全部来自只读 `data/performance.sqlite3` 与日志/代码分析。
- 未在本地浏览器实测 `load`/`lcp`/`ttfb`；Web 首屏 logo 优化（`84284fa`）未推送 `main`，收益未验证；GZip/Brotli 未实施。
- 未运行 Windows/Android 客户端；Windows 启动 2d 仅 n=2、Android 2d 无样本，无法判断客户端版本回归。
- 12-22 10:42:50 6.11s 的根因（重启后 DB 预热 vs 外部 DB 抖动）无法完全区分；日志显示 10:42:49 `Metadata schema warm-up failed: OperationalError`，两者可能叠加。
- 12-22 10:37:22 `longtask` 70.8s 未取得浏览器 `visibilityState`/设备信息，判断为测量伪影的置信度有限。
- 12-21 11:39:05 Web 11s 无 trace，无法区分客户端↔边缘网络与客户端 JS 阻塞。
- 12-22 11:43:39–40 客户端 503 批量入库，`received` 是批次入库时间，无法精确还原客户端事件时间；服务端 503 窗口为 11:42:37–52。
- 日志包含本地测试/探针实例请求（`/test/db` 等），未计入生产性能库；本报告未将其作为生产证据。
- 7 天窗口包含 12-15 修复前样本（12-15 14:44 之前已裁剪，实际库内全部为修复后样本）；7 天 P99 仍受 12-18 客户端长尾影响。
- 小样本：`windows_startup` n=2、Web `load`/`lcp`/`ttfb` n=11–12、`note_image` n=3、`mobile_session` n=2、`longtask` n=2、`mobile_version` n=3；P95/P99 置信度有限。
- 外部数据库网络抖动无法在应用层根治；需要部署网络/代理侧排查。
- 分析阶段未修改业务源码；主 Agent 随后实施了 P1 启动门禁与 P2 `longtask` 采集修复（见第 9 节），并提交报告与 issue。未推送 `main`；GitHub issue 由主 Agent 提交，草稿见 `docs/tasks/2026-12-22-performance/issue-body.md`。

## 8. 复测建议

- 继续保留 #10 跟踪一个复测周期；若外部数据库网络继续抖动，应同时排查部署网络/代理并记录事件时间线。
- 部署任何 P1/P2 改动后，按同一口径观察 24–48 小时：服务端 `>10s`、`>5s`、503 快速失败时长、`db_release`、`mobile_stream`、Web `load`/`lcp`/`ttfb`、Windows 同步/更新检查、`longtask`。
- 建议在遥测样本中增加客户端版本（至少启动、更新检查、同步样本），以便区分旧版本残留与新版本回归。
- 建议在 Web 遥测中记录 `visibilityState`（`longtask`/`cache_render`），避免后台标签页伪影。

## 9. 已实施修复（2026-12-22）

1. **启动窗口快速 503（P1）**：`app/main.py` 在持久化存储启动时设置 `application.state.startup_ready = False`，元数据 schema 预热任务完成后置回 `True`；`measure_personal_requests` 中间件在预热期间对需要数据库的节点返回 503（`Retry-After: 1`），下载节点不拦截。这样重启后立即到达的请求不会在 schema 预热/数据库抖动期间等待 5–6 秒，而是快速失败并由客户端退避重试。新增 `test_startup_gate_fails_fast_while_metadata_warmup_runs`。
2. **`longtask` 采集修正（P2）**：`app/static/js/performance_collector.js` 在 `document.visibilityState !== 'visible'` 时忽略 longtask，并丢弃 >30s 的异常长任务；新增 `background and implausibly long longtasks are ignored` 测试。12-22 10:37:22 的 70.8s 样本属于后台标签页/测量伪影，不再进入指标。
3. **验证**：`uv run pytest -q tests/test_server_entrypoint.py` 8 passed；`node --test tests/js/performance_collector.test.cjs` 10 passed；全量测试见交付记录。
4. **未实施/外部项**：部署网络/代理到远程 PostgreSQL 的抖动（P1）需基础设施侧排查；Android SSE 401/403 停止重连（P2，最近两天未复现，7 天仍 57 条）与 Web GZip/Brotli（P2）留待后续；Web logo 优化 `84284fa` 已在本地提交但未推送。
