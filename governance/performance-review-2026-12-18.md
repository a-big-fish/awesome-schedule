# 性能巡检与本地压测报告（2026-12-18）

日期：2026-12-18。关联 issue：[#10](https://github.com/a-big-fish/awesome-schedule/issues/10)。
上一份报告：[performance-review-2026-12-15.md](performance-review-2026-12-15.md)。
本文件记录只读复算、根因判断、隔离环境压测与优化建议；脚本、原始 JSON 与完整分组表保留在本地任务目录 `docs/tasks/2026-12-18-performance/`（`docs/` 被 Git 忽略，不提交）。

## 1. 结论摘要

1. **12-15 的服务端长尾修复已生效**。以 12-15 11:51 为分界，之后 15,563 条样本（实际数据从 12-15 14:44:02 开始）中，`source=server` 的 `>10s` 样本为 **0**，`>5s` 仅 1 条（5.07s）；`503` 全部为 1.6–4.4ms 的快速失败（仅 12-15 14:44 部署窗口 3 条为 3.4s）；`db_release` 可见且 P95 0.2ms；`mobile_stream` 已单列，Windows 811 条 P95 324.6ms、Android 81 条 P95 183.7ms，均无 `>10s`。
2. **当前 24 小时 P95 最高的组都在客户端侧**：`windows_startup/startup_render` 14.1s（n=11）、Web 日历 `load` 8.1s / `lcp` 7.3s / `ttfb` 7.0s（n=7–8）、Android `mobile`/`calendar` 浏览器请求 3.5s/3.0s、Windows `sync_background` 2.4s（n=192）、`update_check` 2.1s（n=30）。服务端 P95 最高为 `calendar` Windows 1.65s、`calendar` Web 1.52s、`event_write` Android 1.0s，且 `db_query`/`auth` 占主导，属于远程 PostgreSQL 往返延迟。
3. **新发现**：
   - Android 实时流 401 重试风暴：12-18 14:26–15:20 共 57 条 `mobile_stream` 401，约每 60 秒一次，持续约 55 分钟；客户端 `NativeCalendarEvents` 对任何非 200 都按退避重连，未在 401 时停止。
   - Web 首屏静态资源 1.566MB / 46 个，其中 `logo2.png` 959KB 占 **61.2%**；HTML 118KB 未压缩，应用未启用 GZip/Brotli。
   - Windows 启动在 12-18 11:07–11:21 出现 3 条 `>10s` 冷启动簇（12.4s/11.9s/14.2s），同窗口另有 5.6s/6.1s；该簇早于 1.6.9（14:42）与 1.6.10（17:11）发布，无法用已发布版本解释。
   - `calendar/browser/cache_render/web` 单条 27.4s（12-18 18:08）是 `requestAnimationFrame` 在后台标签页被节流造成的测量伪影，不是真实渲染耗时。
4. **外部数据库网络仍在抖动**：12-16/12-17 共 100 条 503（快速失败），12-15 14:44 部署窗口 3 条 503（3.4s）。应用层已做到快速失败，但不能根治应用→数据库网络。
5. **本地隔离压测**：Web 42.95 rps / P95 340.5ms / 0 错误；移动 API 67.11 rps / P95 204.2ms / 0 错误；SSE 5 并发首字节 55–133ms。说明应用 CPU、模板渲染和本地数据库不是生产长尾主因；生产服务端 P95 1.5–1.95s 主要是远程数据库往返，客户端 P95 2–14s 主要是网络、启动和首屏资源。

## 2. 数据快照与统计口径

- 只读快照：**2026-12-18 22:33:01（北京时间）**，`data/performance.sqlite3`，以 `mode=ro` 打开，未修改。
- 样本量：最近 7 天 **22,094** 条（即库内全部样本，最早 12-11 23:25:39，最晚 12-18 21:57:39，跨度 166.53 小时）；最近 24 小时 **5,200** 条；最近 48 小时 **9,066** 条。
- `writer_health`：累计写入 87,920 条，`dropped=0`，`write_failures=0`。
- 分位数口径与 `app/service/performance_service.py` 一致：nearest-rank，`round(sorted[ceil(n*ratio)-1], 1)`。错误 = `status=0` 或 `status>=400`；`>10s` 为 `duration>10000ms`。
- 窗口定义：7 天 = `[max(received)-7d, max(received)]`；24 小时 = `[max(received)-24h, max(received)]`；修复后窗口 = `received >= 2026-12-15 11:51:00`（12-15 报告截止时间），实际首条为 12-15 14:44:02。
- 限制：
  - 保留策略为 7 天滚动，12-11 23:25 之前的样本已裁剪，无法复算更早窗口。
  - `received` 是遥测批次入库时间，不是客户端事件时间；Web 无 trace；客户端与服务端样本不是同一总体，分位数不能相减归因。
  - 小样本组（n<30）置信度有限，表中保留 n 并在结论中标注；`windows_startup`（n=11/17）、Web `load`/`lcp`/`ttfb`（n=7–25）、`note_image`（n=10）、`mobile_session`（n=11–36）均属小样本。
  - 7 天窗口仍包含 12-14 修复前的样本，因此 7 天 P99 会被 12-14 事件主导；判断修复是否生效应看修复后窗口。

### 2.1 每日样本量

| 日期 | 样本数 |
| --- | ---: |
| 12-11 | 15 |
| 12-12 | 2,781 |
| 12-13 | 109 |
| 12-14 | 3,566 |
| 12-15 | 3,009 |
| 12-16 | 3,864 |
| 12-17 | 3,866 |
| 12-18 | 4,884 |

### 2.2 7 天状态码分布（全部指标）

| 状态 | 数量 |
| --- | ---: |
| 200 | 15,007 |
| 304 | 6,330 |
| 401 | 353 |
| 503 | 163 |
| 409 | 110 |
| 303 | 48 |
| 422 | 43 |
| 0 | 22 |
| 201 | 14 |
| 405 | 2 |
| 302 | 1 |
| 206 | 1 |

说明：401/409/422/503 的“全部指标”计数包含同一请求的 `auth`/`db_query`/`db_pool_wait`/`db_release` 阶段样本；按 `metric=request` 去重后，7 天 401 约 72 条、409 44 条、422 10 条、503 约 60 条（修复前）+ 103 条（修复后）。下文错误数如无特别说明均指 `metric=request`。

## 3. 当前 P95/P99

### 3.1 最近 7 天（22,094 条，n>=30 且 P95>500ms 或含错误）

| 组（node/source/metric/channel） | n | P50 ms | P95 ms | P99 ms | max ms | >10s | 错误 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `mobile_session/server/request/android` | 36 | 96.9 | 15265.7 | 19193.0 | 19193.0 | 2 | 3 |
| `mobile_session/server/auth/android` | 36 | 90.7 | 15218.8 | 19191.1 | 19191.1 | 2 | 3 |
| `mobile_session/server/db_pool_wait/android` | 36 | 26.1 | 14300.3 | 19190.5 | 19190.5 | 2 | 3 |
| `event_write/browser/request/web` | 32 | 1578.2 | 9383.3 | 15007.8 | 15007.8 | 1 | 1 |
| `mobile/server/request/android` | 33 | 234.5 | 4371.9 | 13853.9 | 13853.9 | 1 | 1 |
| `windows_update/browser/update_check/windows` | 154 | 865.3 | 3927.9 | 6341.6 | 6537.8 | 0 | 0 |
| `ideas/browser/request/web` | 115 | 1176.8 | 3492.2 | 12000.5 | 12000.5 | 2 | 2 |
| `calendar/browser/request/android` | 96 | 1131.0 | 3443.0 | 7077.0 | 7077.0 | 0 | 0 |
| `event_write/server/request/web` | 35 | 736.3 | 3341.6 | 3812.0 | 3812.0 | 0 | 0 |
| `windows_sync/browser/sync_background/windows` | 951 | 1026.3 | 3112.1 | 6316.9 | 8784.1 | 0 | 6 |
| `mobile_snapshot/browser/request/windows` | 955 | 1028.6 | 3111.8 | 6316.5 | 8783.0 | 0 | 6 |
| `mobile/server/auth/android` | 33 | 111.6 | 3025.7 | 13803.7 | 13803.7 | 1 | 1 |
| `mobile/server/db_pool_wait/android` | 33 | 27.7 | 3024.4 | 12938.1 | 12938.1 | 1 | 1 |
| `windows_sync/browser/sync_calendar/windows` | 41 | 1340.8 | 3016.8 | 4892.4 | 4892.4 | 0 | 0 |
| `calendar/browser/request/windows` | 41 | 1339.5 | 3015.2 | 4860.5 | 4860.5 | 0 | 0 |
| `event_write/server/db_query/web` | 35 | 552.2 | 2942.2 | 3683.8 | 3683.8 | 0 | 0 |
| `event_write/browser/request/android` | 46 | 1389.0 | 2811.0 | 3082.0 | 3082.0 | 0 | 16 |
| `calendar/browser/request/web` | 73 | 1425.7 | 2769.1 | 3656.8 | 3656.8 | 0 | 8 |
| `mobile/server/request/windows` | 237 | 81.2 | 2114.0 | 13386.7 | 19239.0 | 3 | 24 |
| `schedule_new/browser/request/web` | 39 | 913.6 | 2004.0 | 25550.3 | 25550.3 | 1 | 0 |
| `calendar/server/request/windows` | 48 | 239.1 | 1956.4 | 3906.0 | 3906.0 | 0 | 0 |
| `mobile/server/db_query/android` | 32 | 76.9 | 1883.4 | 4121.5 | 4121.5 | 0 | 0 |
| `experiences/server/request/web` | 31 | 243.3 | 1685.1 | 1737.3 | 1737.3 | 0 | 0 |
| `calendar/server/request/web` | 133 | 311.4 | 1660.2 | 2239.3 | 3448.5 | 0 | 1 |
| `calendar/server/request/android` | 127 | 221.2 | 1553.1 | 16672.7 | 37441.2 | 2 | 1 |
| `calendar/server/db_query/windows` | 48 | 166.9 | 1520.6 | 1773.4 | 1773.4 | 0 | 0 |
| `ideas/server/request/web` | 121 | 271.8 | 1501.0 | 2186.7 | 2214.3 | 0 | 0 |
| `event_write/server/request/android` | 46 | 711.4 | 1428.8 | 1764.0 | 1764.0 | 0 | 16 |
| `event_write/server/db_query/android` | 46 | 573.4 | 1309.7 | 1605.7 | 1605.7 | 0 | 16 |
| `mobile/server/request/web` | 74 | 120.4 | 1244.9 | 12526.5 | 12526.5 | 1 | 2 |
| `mobile/server/auth/windows` | 237 | 58.0 | 1197.4 | 13379.1 | 19238.1 | 3 | 24 |
| `mobile/server/auth/web` | 74 | 87.3 | 1191.7 | 12298.0 | 12298.0 | 1 | 2 |
| `calendar/server/db_query/web` | 109 | 228.9 | 1174.0 | 1788.0 | 1849.4 | 0 | 0 |
| `calendar/server/db_query/android` | 126 | 141.5 | 1042.1 | 3535.3 | 5064.2 | 0 | 0 |
| `ideas/server/db_query/web` | 121 | 183.0 | 913.7 | 1259.0 | 1371.5 | 0 | 0 |
| `ideas/server/auth/web` | 121 | 117.7 | 893.3 | 1718.8 | 1950.8 | 0 | 0 |
| `experiences/server/db_query/web` | 31 | 130.3 | 883.8 | 1251.8 | 1251.8 | 0 | 0 |
| `calendar/server/auth/web` | 133 | 86.1 | 842.2 | 1619.5 | 3047.3 | 0 | 1 |
| `calendar/server/auth/windows` | 48 | 52.8 | 802.4 | 830.9 | 830.9 | 0 | 0 |
| `event_write/server/auth/web` | 35 | 95.2 | 736.5 | 907.3 | 907.3 | 0 | 0 |
| `experiences/server/auth/web` | 31 | 104.0 | 662.0 | 1053.1 | 1053.1 | 0 | 0 |
| `schedule_new/server/request/web` | 43 | 195.1 | 640.7 | 1002.7 | 1002.7 | 0 | 0 |
| `mobile_session/server/db_query/android` | 33 | 45.8 | 635.5 | 862.5 | 862.5 | 0 | 0 |
| `calendar/server/auth/android` | 127 | 65.0 | 614.5 | 5837.4 | 16669.9 | 1 | 1 |
| `schedule_new/server/auth/web` | 43 | 117.1 | 580.6 | 666.9 | 666.9 | 0 | 0 |
| `mobile/server/db_pool_wait/windows` | 228 | 17.9 | 532.9 | 13375.9 | 19236.2 | 3 | 15 |
| `experiences/server/experience_summaries/web` | 31 | 30.6 | 519.0 | 522.3 | 522.3 | 0 | 0 |
| `calendar/server/db_pool_wait/android` | 127 | 19.3 | 510.2 | 3201.7 | 16668.7 | 1 | 1 |
| `mobile_snapshot/server/request/windows` | 951 | 143.6 | 486.6 | 886.5 | 2838.6 | 0 | 3 |
| `mobile/server/db_query/windows` | 218 | 38.5 | 384.2 | 817.2 | 1596.8 | 0 | 5 |
| `event_write/server/auth/android` | 46 | 93.4 | 372.3 | 1007.6 | 1007.6 | 0 | 16 |
| `calendar/server/db_pool_wait/web` | 110 | 27.0 | 331.3 | 1265.9 | 3001.7 | 0 | 1 |
| `mobile_stream/server/request/windows` | 811 | 45.1 | 324.6 | 509.4 | 1330.2 | 0 | 41 |
| `mobile_snapshot/server/auth/windows` | 951 | 46.9 | 315.0 | 599.0 | 1770.9 | 0 | 3 |
| `mobile_stream/server/auth/windows` | 811 | 41.0 | 304.9 | 505.9 | 1326.3 | 0 | 41 |
| `mobile_snapshot/server/db_query/windows` | 949 | 112.7 | 288.3 | 654.2 | 2435.9 | 0 | 1 |
| `mobile_stream/server/db_pool_wait/windows` | 774 | 17.0 | 260.4 | 436.4 | 729.6 | 0 | 4 |
| `mobile_snapshot/server/db_pool_wait/windows` | 949 | 16.9 | 252.1 | 406.9 | 781.8 | 0 | 1 |
| `mobile/server/db_pool_wait/web` | 73 | 22.7 | 251.9 | 12291.5 | 12291.5 | 1 | 1 |
| `mobile_stream/server/request/android` | 81 | 50.0 | 183.7 | 1361.6 | 1361.6 | 0 | 57 |
| `mobile_stream/server/auth/android` | 81 | 46.8 | 180.0 | 1357.0 | 1357.0 | 0 | 57 |
| `event_write/server/db_pool_wait/android` | 46 | 50.9 | 126.2 | 294.4 | 294.4 | 0 | 16 |
| `mobile_stream/server/db_pool_wait/android` | 81 | 19.8 | 100.0 | 722.5 | 722.5 | 0 | 57 |
| `mobile_stream/server/db_query/android` | 81 | 21.7 | 90.9 | 633.6 | 633.6 | 0 | 57 |
| `mobile_stream/server/db_query/windows` | 774 | 22.1 | 76.8 | 289.0 | 640.8 | 0 | 4 |
| `mobile_stream/server/db_release/windows` | 774 | 0.0 | 0.2 | 0.3 | 1.9 | 0 | 4 |
| `mobile_snapshot/server/db_release/windows` | 750 | 0.0 | 0.2 | 0.3 | 1.9 | 0 | 1 |
| `mobile_stream/server/db_release/android` | 81 | 0.0 | 0.2 | 0.7 | 0.7 | 0 | 57 |

### 3.2 最近 24 小时（5,200 条，n>=10 且 P95>500ms 或含错误）

| 组（node/source/metric/channel） | n | P50 ms | P95 ms | P99 ms | max ms | >10s | 错误 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `windows_startup/browser/startup_render/windows` | 11 | 5602.3 | 14158.1 | 14158.1 | 14158.1 | 3 | 0 |
| `mobile/browser/request/android` | 11 | 873.0 | 3483.0 | 3483.0 | 3483.0 | 0 | 0 |
| `calendar/browser/request/android` | 44 | 912.0 | 2958.0 | 3952.0 | 3952.0 | 0 | 0 |
| `windows_outbox/browser/sync_outbox/windows` | 15 | 1485.2 | 2852.0 | 2852.0 | 2852.0 | 0 | 3 |
| `windows_sync/browser/sync_calendar/windows` | 23 | 1213.2 | 2789.8 | 4892.4 | 4892.4 | 0 | 0 |
| `calendar/browser/request/windows` | 23 | 1199.7 | 2771.0 | 4860.5 | 4860.5 | 0 | 0 |
| `calendar/browser/request/web` | 14 | 1502.6 | 2589.2 | 2589.2 | 2589.2 | 0 | 1 |
| `windows_sync/browser/sync_background/windows` | 192 | 890.0 | 2410.0 | 8033.0 | 8784.1 | 0 | 0 |
| `mobile_snapshot/browser/request/windows` | 193 | 889.7 | 2408.3 | 8032.7 | 8783.0 | 0 | 0 |
| `ideas/browser/request/web` | 21 | 1110.5 | 2243.1 | 2540.0 | 2540.0 | 0 | 0 |
| `windows_update/browser/update_check/windows` | 30 | 616.1 | 2057.9 | 6341.6 | 6341.6 | 0 | 0 |
| `calendar/server/request/windows` | 30 | 237.5 | 1645.9 | 3906.0 | 3906.0 | 0 | 0 |
| `event_write/browser/request/android` | 20 | 1376.0 | 1620.0 | 2263.0 | 2263.0 | 0 | 4 |
| `event_write/browser/request/windows` | 21 | 1250.8 | 1568.7 | 1582.3 | 1582.3 | 0 | 9 |
| `calendar/server/request/web` | 24 | 373.3 | 1516.5 | 2239.3 | 2239.3 | 0 | 0 |
| `event_write/server/request/android` | 20 | 703.9 | 1002.7 | 1740.3 | 1740.3 | 0 | 4 |
| `calendar/browser/cache_render/web` | 28 | 66.0 | 979.8 | 27351.6 | 27351.6 | 1 | 0 |
| `event_write/server/request/windows` | 23 | 525.0 | 972.3 | 1087.4 | 1087.4 | 0 | 9 |
| `calendar/server/db_query/windows` | 30 | 162.4 | 904.2 | 1520.6 | 1520.6 | 0 | 0 |
| `event_write/server/db_query/android` | 20 | 595.0 | 887.8 | 1605.7 | 1605.7 | 0 | 4 |
| `ideas/server/request/web` | 21 | 212.3 | 643.0 | 1030.6 | 1030.6 | 0 | 0 |
| `calendar/server/db_query/web` | 22 | 236.9 | 611.6 | 1711.8 | 1711.8 | 0 | 0 |
| `event_write/server/db_query/windows` | 23 | 460.1 | 545.1 | 637.4 | 637.4 | 0 | 9 |
| `event/browser/dialog_render/windows` | 18 | 153.3 | 521.5 | 521.5 | 521.5 | 0 | 0 |
| `mobile_session/server/request/windows` | 19 | 69.8 | 447.4 | 447.4 | 447.4 | 0 | 4 |
| `mobile_session/server/auth/windows` | 19 | 62.1 | 382.8 | 382.8 | 382.8 | 0 | 4 |
| `mobile_snapshot/server/request/windows` | 194 | 130.2 | 300.0 | 450.2 | 527.2 | 0 | 1 |
| `mobile_session/server/db_pool_wait/windows` | 19 | 23.0 | 289.7 | 289.7 | 289.7 | 0 | 4 |
| `event_write/server/auth/android` | 20 | 105.5 | 244.8 | 1007.6 | 1007.6 | 0 | 4 |
| `event_write/server/auth/windows` | 23 | 76.4 | 208.7 | 229.0 | 229.0 | 0 | 9 |
| `mobile_session/server/db_query/windows` | 19 | 24.3 | 193.6 | 193.6 | 193.6 | 0 | 4 |
| `mobile_stream/server/request/windows` | 208 | 44.0 | 185.9 | 338.0 | 416.7 | 0 | 4 |
| `mobile_stream/server/request/android` | 81 | 50.0 | 183.7 | 1361.6 | 1361.6 | 0 | 57 |
| `mobile_stream/server/auth/android` | 81 | 46.8 | 180.0 | 1357.0 | 1357.0 | 0 | 57 |
| `mobile_stream/server/auth/windows` | 208 | 38.9 | 172.8 | 324.7 | 333.4 | 0 | 4 |
| `mobile_snapshot/server/db_query/windows` | 194 | 106.6 | 171.8 | 288.4 | 326.0 | 0 | 1 |
| `mobile_snapshot/server/auth/windows` | 194 | 39.4 | 149.4 | 301.8 | 433.6 | 0 | 1 |
| `event_write/server/db_pool_wait/android` | 20 | 54.8 | 126.2 | 157.7 | 157.7 | 0 | 4 |
| `mobile_stream/server/db_pool_wait/windows` | 208 | 16.1 | 106.6 | 239.0 | 297.4 | 0 | 4 |
| `mobile_snapshot/server/db_pool_wait/windows` | 194 | 15.7 | 101.2 | 277.6 | 406.9 | 0 | 1 |
| `mobile_stream/server/db_pool_wait/android` | 81 | 19.8 | 100.0 | 722.5 | 722.5 | 0 | 57 |
| `event_write/server/db_pool_wait/windows` | 23 | 32.9 | 96.5 | 104.5 | 104.5 | 0 | 9 |
| `mobile_stream/server/db_query/android` | 81 | 21.7 | 90.9 | 633.6 | 633.6 | 0 | 57 |
| `mobile_stream/server/db_query/windows` | 208 | 21.0 | 74.7 | 105.8 | 239.7 | 0 | 4 |
| `mobile_session/server/db_release/windows` | 19 | 0.1 | 5.5 | 5.5 | 5.5 | 0 | 4 |
| `mobile_stream/server/db_release/windows` | 208 | 0.0 | 0.2 | 1.1 | 1.9 | 0 | 4 |
| `mobile_snapshot/server/db_release/windows` | 194 | 0.0 | 0.2 | 1.2 | 1.9 | 0 | 1 |
| `mobile_stream/server/db_release/android` | 81 | 0.0 | 0.2 | 0.7 | 0.7 | 0 | 57 |

### 3.3 关键组（7 天与 24 小时）

| 组 | 7d n | 7d P50 | 7d P95 | 7d P99 | 7d max | 24h n | 24h P50 | 24h P95 | 24h P99 | 24h max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `calendar/server/request/android` | 127 | 221.2 | 1553.1 | 16672.7 | 37441.2 | 45 | 162.5 | 408.1 | 621.6 | 621.6 |
| `calendar/server/request/windows` | 48 | 239.1 | 1956.4 | 3906.0 | 3906.0 | 30 | 237.5 | 1645.9 | 3906.0 | 3906.0 |
| `calendar/server/request/web` | 133 | 311.4 | 1660.2 | 2239.3 | 3448.5 | 24 | 373.3 | 1516.5 | 2239.3 | 2239.3 |
| `calendar/browser/request/android` | 96 | 1131.0 | 3443.0 | 7077.0 | 7077.0 | 44 | 912.0 | 2958.0 | 3952.0 | 3952.0 |
| `calendar/browser/request/windows` | 41 | 1339.5 | 3015.2 | 4860.5 | 4860.5 | 23 | 1199.7 | 2771.0 | 4860.5 | 4860.5 |
| `calendar/browser/request/web` | 73 | 1425.7 | 2769.1 | 3656.8 | 3656.8 | 14 | 1502.6 | 2589.2 | 2589.2 | 2589.2 |
| `calendar/browser/load/web` | 25 | 4375.6 | 7781.5 | 8112.6 | 8112.6 | 8 | 4375.6 | 8112.6 | 8112.6 | 8112.6 |
| `calendar/browser/lcp/web` | 25 | 3172.0 | 7284.0 | 8152.0 | 8152.0 | 7 | 4056.0 | 7284.0 | 7284.0 | 7284.0 |
| `calendar/browser/ttfb/web` | 25 | 1652.7 | 6325.7 | 6978.4 | 6978.4 | 8 | 1594.9 | 6978.4 | 6978.4 | 6978.4 |
| `calendar/browser/cache_render/web` | 164 | 25.2 | 159.6 | 979.8 | 27351.6 | 28 | 66.0 | 979.8 | 27351.6 | 27351.6 |
| `mobile/server/request/android` | 33 | 234.5 | 4371.9 | 13853.9 | 13853.9 | 0 | — | — | — | — |
| `mobile/server/request/windows` | 237 | 81.2 | 2114.0 | 13386.7 | 19239.0 | 4 | 55.1 | 73.8 | 73.8 | 73.8 |
| `mobile/browser/request/android` | 21 | 1357.0 | 4977.0 | 5603.0 | 5603.0 | 11 | 873.0 | 3483.0 | 3483.0 | 3483.0 |
| `mobile_snapshot/server/request/windows` | 951 | 143.6 | 486.6 | 886.5 | 2838.6 | 194 | 130.2 | 300.0 | 450.2 | 527.2 |
| `mobile_snapshot/browser/request/windows` | 955 | 1028.6 | 3111.8 | 6316.5 | 8783.0 | 193 | 889.7 | 2408.3 | 8032.7 | 8783.0 |
| `mobile_stream/server/request/windows` | 811 | 45.1 | 324.6 | 509.4 | 1330.2 | 208 | 44.0 | 185.9 | 338.0 | 416.7 |
| `mobile_stream/server/request/android` | 81 | 50.0 | 183.7 | 1361.6 | 1361.6 | 81 | 50.0 | 183.7 | 1361.6 | 1361.6 |
| `mobile_session/server/request/windows` | 25 | 69.8 | 343.5 | 447.4 | 447.4 | 19 | 69.8 | 447.4 | 447.4 | 447.4 |
| `mobile_session/server/request/android` | 36 | 96.9 | 15265.7 | 19193.0 | 19193.0 | 11 | 88.3 | 363.9 | 363.9 | 363.9 |
| `windows_startup/browser/startup_render/windows` | 17 | 4607.2 | 14158.1 | 14158.1 | 14158.1 | 11 | 5602.3 | 14158.1 | 14158.1 | 14158.1 |
| `windows_sync/browser/sync_background/windows` | 951 | 1026.3 | 3112.1 | 6316.9 | 8784.1 | 192 | 890.0 | 2410.0 | 8033.0 | 8784.1 |
| `windows_sync/browser/sync_calendar/windows` | 41 | 1340.8 | 3016.8 | 4892.4 | 4892.4 | 23 | 1213.2 | 2789.8 | 4892.4 | 4892.4 |
| `windows_outbox/browser/sync_outbox/windows` | 15 | 1485.2 | 2852.0 | 2852.0 | 2852.0 | 15 | 1485.2 | 2852.0 | 2852.0 | 2852.0 |
| `windows_update/browser/update_check/windows` | 154 | 865.3 | 3927.9 | 6341.6 | 6537.8 | 30 | 616.1 | 2057.9 | 6341.6 | 6341.6 |
| `windows_update/browser/update_download/windows` | 6 | 600000.0 | 600000.0 | 600000.0 | 600000.0 | 0 | — | — | — | — |
| `windows_cache/browser/local_write/windows` | 93 | 18.7 | 73.2 | 154.1 | 154.1 | 65 | 19.3 | 86.2 | 154.1 | 154.1 |
| `windows_portable/browser/contrast_sample/windows` | 3984 | 175.2 | 364.9 | 482.3 | 2161.9 | 364 | 254.3 | 346.4 | 433.5 | 752.1 |
| `ideas/browser/request/web` | 115 | 1176.8 | 3492.2 | 12000.5 | 12000.5 | 21 | 1110.5 | 2243.1 | 2540.0 | 2540.0 |
| `ideas/server/request/web` | 121 | 271.8 | 1501.0 | 2186.7 | 2214.3 | 21 | 212.3 | 643.0 | 1030.6 | 1030.6 |
| `event_write/browser/request/web` | 32 | 1578.2 | 9383.3 | 15007.8 | 15007.8 | 2 | 1419.4 | 1597.5 | 1597.5 | 1597.5 |
| `event_write/server/request/web` | 35 | 736.3 | 3341.6 | 3812.0 | 3812.0 | 2 | 736.3 | 867.3 | 867.3 | 867.3 |
| `note_image/server/request/web` | 17 | 2798.2 | 29818.6 | 29818.6 | 29818.6 | 2 | 2070.7 | 2378.1 | 2378.1 | 2378.1 |
| `note_image/server/note_image_storage/web` | 17 | 902.8 | 8658.1 | 8658.1 | 8658.1 | 2 | 358.1 | 380.4 | 380.4 | 380.4 |
| `voice_interpret/server/request/android` | 4 | 826.1 | 36842.1 | 36842.1 | 36842.1 | 0 | — | — | — | — |
| `speech/browser/asr_audio_capture/android` | 7 | 4345.0 | 10172.0 | 10172.0 | 10172.0 | 1 | 202.0 | 202.0 | 202.0 | 202.0 |
| `plaza/server/request/web` | 26 | 305.8 | 883.4 | 1040.2 | 1040.2 | 1 | 294.2 | 294.2 | 294.2 | 294.2 |
| `experiences/server/request/web` | 31 | 243.3 | 1685.1 | 1737.3 | 1737.3 | 4 | 241.3 | 679.9 | 679.9 | 679.9 |

## 4. 根因分析

### 4.1 12-15 修复验证：服务端长尾已消除

修复后窗口（12-15 14:44:02–12-18 21:57:39，15,563 条）的关键证据：

- `source=server` 的 `>10s` 样本 **0**；`>5s` 仅 1 条：12-15 18:11 `mobile/server/request/windows` 5.07s（200），无伴随 `db_pool_wait`/`db_query` 长样本，判断为单次数据库/网络抖动。
- 全部 `>10s` 样本 4 条：3 条 `windows_startup/startup_render`（12-18 11:12/11:15/11:19，12.4s/11.9s/14.2s）和 1 条 `calendar/browser/cache_render/web`（12-18 18:08，27.4s，测量伪影，见 4.2）。
- `503` 共 103 条：`mobile_stream` 74、`mobile` 18、`mobile_snapshot` 6、`calendar` 3、`windows_sync` 2。除 12-15 14:44 部署窗口 3 条（3.4s）外，其余均为 1.6–4.4ms 的快速失败；P95 871ms 被部署窗口拉高。12-16/12-17 的 100 条 503 集中在 11:03、12:38、12:45、13:03、18:02、09:45、10:02、10:54、11:25、11:39、11:55、14:16、15:21、16:14、16:57 等分钟，符合数据库健康探测判定不可用后的快速失败。
- `db_release` 已可见：`mobile_stream` Windows P95 0.2ms、`mobile_snapshot` Windows P95 0.2ms、`calendar` Web P95 0.2ms，说明只读释放不再发送 `COMMIT`，且归还时间已纳入请求计时。
- `mobile_stream` 已单列：Windows 811 条 P95 324.6ms、Android 81 条 P95 183.7ms、Web 18 条 P95 394ms，均无 `>10s`；`mobile` 分组不再混入 SSE。
- 12-14 的 13–19 秒 `db_pool_wait` 挂起在修复后未再出现；12-14 的 37.4s `calendar`、36.8s `voice_interpret`、29.8s `note_image`、19.2s `mobile_session` 均为修复前样本。

**旧版本残留样本**（均发生在 12-15 11:51 之前，不应计入当前版本问题）：

- 12-14 13:18/18:18/22:21：`mobile`/`mobile_session`/`calendar` 的 503 与 13–19 秒 `db_pool_wait`；12-14 22:21 `calendar` Android 37.4s（200）。
- 12-14 20:41：`note_image` 29.8s（`note_image_storage` 8.7s）。
- 12-14 21:43：`mobile_session` Android 15.3s（200）。
- 12-14 22:22：`voice_interpret` Android 36.8s（`db_query` 34.3s）。
- 12-12/12-14：`windows_update/update_download` 600,000ms（status 0，旧客户端 600 秒超时）。
- 12-14 13:01：`ideas` 12s（status 0）、`event_write` 15s（status 0）、`schedule_new` 25.5s（200），与 12-14 13:00–13:18 的数据库/网络异常窗口相邻。
- 12-13 21:06：`speech/asr_audio_capture` 10.2s，是用户按住录音的时长，不是服务端处理。

### 4.2 仍存在的长尾（修复后窗口）

#### A. Windows 启动渲染（`windows_startup/startup_render`）

- 数据：7 天 17 条，P50 4.6s、P95 14.2s、3 条 `>10s`；修复后 13 条，P50 4.2s、P95 14.2s。12-18 11:07–11:21 出现 5 条（5.6s、12.4s、11.9s、14.2s、6.1s），随后 11:29–17:26 的 6 条为 2.1–5.8s。
- 代码：`App.Main` 在进程入口记录 `startupTimestamp`，`MainWindow.ContentRendered` 时上报，覆盖 Velopack 初始化、Toast 初始化、单实例、诊断启动、`MainWindow` 构造（一次性构造 `SchedulePages`、`ExperienceWorkspace`、`BaguWorkspace`、`InterviewWorkspace`、`SettingsPage`、`AdminPage`、`DesktopIntegration` 等）、`Show()` 与首帧渲染。`MainWindow` 构造期间没有同步网络请求，`RestoreAsync` 与 `Updates.Start()` 都在 `Loaded` 之后异步执行。
- 判断：P50 4.2–4.6s 是稳定的冷启动成本；12-18 11:07–11:21 的 3 条 `>10s` 是冷启动簇，早于 1.6.9（14:42）和 1.6.10（17:11）发布，无法用已发布版本解释，可能是开发构建、首次运行、杀毒扫描或磁盘竞争。当前遥测样本不带客户端版本，无法把启动样本与版本/安装事件关联。
- 建议：先加启动阶段埋点（Velopack 后、单实例后、`MainWindow` 构造后、`Show` 后、`ContentRendered`）并在启动样本中带版本号；再评估懒加载非首屏页面。不要在未定位前直接重构页面构造。

#### B. Web 日历首屏（`calendar/browser/load|lcp|ttfb`）

- 数据：7 天 25 次加载，P50 4.4s、P95 7.8s；修复后 17 次，P50 2.8s、P95 8.1s。24 小时 8 次，P95 8.1s。TTFB P95 7.0s（12-18 10:39 单条 7.0s），LCP P95 7.3s（同一条），`load` 另有 12-18 20:21 7.8s、12-18 14:52 5.2s、12-15 14:44 5.8s。
- 服务端：`calendar/server/request/web` 修复后 P50 285ms、P95 1.95s；`db_query` P95 1.67s、`auth` P95 626ms。服务端不是 7–8 秒的来源。
- 首屏资源：本地隔离实例实测 `/my-schedule` HTML 118KB，初始静态资源 46 个、合计 **1,566,131 字节**；其中 `logo2.png` **958,977 字节（61.2%）**，`style.css` 105KB，`personal_resume_assistant.js` 56KB，`personal_calendar_data.js` 47KB，`interview_experience.js` 45KB。`logo2.png` 实际尺寸 1254×1254 RGBA，页面以 38×38 显示，同时作为 favicon 和登录页 42×42 图标。应用未启用 GZip/Brotli，HTML/CSS/JS 以未压缩形式传输。
- 判断：TTFB 7.0s 属于客户端↔边缘↔服务端网络路径（服务端 P95 1.95s）；`load`/`lcp` 的 5–8 秒由网络与 1.57MB 首屏资源共同造成，959KB 的 logo 是最大的单点。`cache_render` 的 27.4s 是 `requestAnimationFrame` 在后台标签页被节流导致的测量伪影（`personal_page_cache.js` 用双 rAF 计时），不是真实渲染。
- 建议：优先把品牌 logo/favicon 换成 76×76 或 96×96 的小图（预计首屏减少约 0.95MB），并启用 HTML/CSS/JS 压缩；再评估按页面延迟加载非关键 JS/CSS。用 `Server-Timing`（服务端已返回 `app;dur=...`）把 TTFB 拆成应用时间与网络时间，避免继续把网络延迟误判为服务端问题。

#### C. Windows 后台同步（`windows_sync/sync_background` 与 `mobile_snapshot/browser/request`）

- 数据：7 天 951 条，P50 1.03s、P95 3.1s、P99 6.3s、max 8.8s；修复后按天稳定在 P50 0.87–1.26s、P95 2.0–2.4s、P99 6.2–8.0s。`sync_background` 与 `mobile_snapshot/browser/request` 几乎逐条相等（差值约 1ms），说明耗时就是快照 HTTP 请求本身。
- 服务端：`mobile_snapshot/server/request/windows` 修复后 827 条，P50 136ms、P95 450ms、P99 824ms；`auth` P95 314ms、`db_query` P95 226ms、`db_pool_wait` P95 258ms。服务端已把事件/待办/事项/面经/问题合并为一条 SQL（`postgres_workspace_reader.py`），没有 N+1。
- 判断：客户端 P50 1.0s 对 304 响应偏高，P99 6–8s 是客户端↔边缘网络路径（连接建立、TLS、DNS、抖动），不是 FastAPI 处理。`QueuePersist` 是异步落盘，`local_write` P95 73ms，不构成 3–8 秒。
- 建议：在 Windows 客户端记录 DNS/TCP/TLS/首字节阶段（例如 `SocketsHttpHandler.ConnectCallback`），确认 1 秒基线来自连接建立还是网络 RTT；再决定是否调整服务端 keep-alive 或客户端连接复用。当前证据不足以改业务代码。

#### D. Windows 更新检查（`windows_update/update_check`）

- 数据：7 天 154 条，P50 865ms、P95 3.9s、P99 6.3s；修复后 135 条，P50 767ms、P95 4.4s、P99 6.3s。6 秒级样本出现在 12-16 00:47/09:47、12-17 02:18/15:18/21:19/22:19。
- 代码：`UpdateCoordinator.CheckAsync` 在后台线程调用 Velopack `CheckForUpdatesAsync`，`SignedWindowsUpdateSource` 并行读取 `releases.win.json` 与 `.sig`（各 20 秒超时），源为 Cloudflare R2 目录；`HttpClient` 总超时 30 秒。检查每 30 分钟一次，失败 2 分钟重试。
- 判断：6 秒级样本是更新源网络延迟，不是签名校验或 UI 阻塞；检查在后台线程，不阻塞启动。P95 4.4s 对后台检查可接受，但设置页会显示“正在检查更新…”。
- 建议：低优先级。可把单次检查超时收紧到 10 秒并缓存清单几分钟；不要为此改更新协议或签名校验。

#### E. 备注图片（`note_image`）

- 数据：7 天 17 条，P50 2.8s、P95 29.8s（12-14 20:41 修复前）；修复后 10 条，P50 1.8s、P95 3.3s；`note_image_storage` 修复后 P50 358ms、P95 3.2s。
- 代码：`save_note_image` 先用 PIL 校验/修复 PNG，再写对象存储；`note_image_storage` 覆盖对象存储读写。
- 判断：修复后 3.3s 的尾部来自对象存储（生产为 RustFS）延迟，不是 PIL 校验；样本量小（n=10），置信度有限。
- 建议：低优先级。先确认 RustFS 的 P95 与重试策略；如确认是对象存储，考虑上传前压缩或异步化，但不要在没有存储侧证据时改业务逻辑。

#### F. 服务端写事务（`event_write`）

- 数据：修复后 `event_write/server/request/web` 13 条，P50 794ms、P95 3.8s；`db_query` P50 675ms、P95 3.7s；`auth` P95 737ms。7 天 `event_write/server/request/web` 35 条，P95 3.3s。
- 代码：`CalendarSyncService.apply` 在 `execute_sync_once` 的单个事务内做 advisory lock、回执查询、`get_event`、`ideas.get`、`conflicting_events`（`list_all`）、`save`、回执插入与提交，约 5–6 次数据库往返；`db_query` 是这些往返的累计。
- 判断：写路径的尾部是远程 PostgreSQL 往返延迟的累计，不是单条 SQL 慢。修复后 P95 3.8s 的样本量只有 13 条，需继续观察。
- 建议：中优先级。可评估把回执查询与 advisory lock 合并、把存在性/重叠检查合并为一条 CTE，减少 1–2 次往返；风险中等（事务语义、幂等回执、冲突检测），需要同步契约测试覆盖。

#### G. 服务端读路径（`calendar`/`ideas`/`mobile_snapshot`）

- 数据：修复后 `calendar/server/request/web` P95 1.95s（`db_query` 1.67s、`auth` 626ms）；`ideas/server/request/web` P95 1.73s（`db_query` 977ms、`auth` 1.19s）；`mobile_snapshot/server/request/windows` P95 450ms（`auth` 314ms、`db_query` 226ms）。
- 判断：读路径的尾部是远程数据库往返（会话鉴权 + 业务查询），不是模板渲染或 Python 计算。本地隔离压测（本地 PG）Web P95 340ms、移动 API P95 204ms，进一步说明应用 CPU 不是瓶颈。
- 建议：低优先级。会话缓存能减少一次鉴权往返，但会引入会话撤销/禁用的一致性风险，当前不建议；优先保持快速失败与连接池策略。

#### H. Android 实时流 401 重试风暴（新问题）

- 数据：12-18 14:26–15:20，`mobile_stream/server/request/android` 共 81 条，其中 57 条 401（70%），约每 60 秒一次；同一时段 Windows 侧也有 14 条 401（`mobile_stream` 4、`mobile_session` 4、`mobile` 3、`login` 2、`mobile_snapshot` 1），属于会话过期后的正常重新登录流程。
- 代码：`NativeCalendarEvents.read` 对任何非 200 直接返回，`finally` 中按 `retryMs` 重连，`retryMs` 从 1 秒翻倍到 60 秒封顶；401 与网络错误走同一路径，没有停止或触发会话过期处理。Android 的会话过期由其他请求（快照/日历）触发 `expireSession()`，但 SSE 循环在 cookie 被清除前会持续重试。
- 判断：不是服务端性能问题，但会持续产生 401 错误样本、放大 `mobile_stream` 错误率，并让客户端在会话过期后仍每分钟请求一次。
- 建议：中优先级。Android 在 SSE 收到 401/403 时停止重连并交给会话过期流程，或至少把 401 的退避上限提高到 5 分钟；服务端无需改动。验证：401 样本数、会话过期后的重连行为、Android 真机/模拟器。

#### I. 非性能错误（409/422/405/status 0）

- 修复后 `event_write` 409 共 22 条（Android 10、Windows 12），422 共 8 条（`event_write` Windows 6、`event_parse` Web 2），`home` 405 2 条，`calendar` Web status 0 4 条（客户端主动中止，耗时 339–2516ms）。
- 判断：409 是重叠/版本冲突，422 是校验失败，405 是方法不允许，status 0 是客户端中止；这些是功能/交互结果，不是延迟回归。`windows_outbox/sync_outbox` 的 3 条错误（422）也是离线队列重放时的校验失败，不是性能问题。
- 建议：不纳入性能修复；如需处理，按同步/校验缺陷单独跟踪。

### 4.3 与 12-15 报告对比

| 指标 | 12-15 报告（12-08~12-15） | 12-18 本次（7 天） | 12-18 修复后窗口 |
| --- | --- | --- | --- |
| Android 日历服务端 | n=225，P95 3256.5ms，P99 37441.2ms，>10s=4，错误=2 | n=127，P95 1553.1ms，P99 16672.7ms，>10s=2（均 12-14），错误=1 | n=45，P95 408.1ms，P99 621.6ms，>10s=0，错误=0 |
| Windows `mobile` 服务端 | n=210，P95 3016.9ms，P99 19239.0ms，>10s=5，错误=15 | n=237，P95 2114.0ms，P99 13386.7ms，>10s=3（均 12-14），错误=24 | n=94，P95 643.7ms，P99 5073.8ms，>10s=0，错误=12 |
| `mobile_snapshot` 服务端 | n=487，P95 880.5ms，0 条 >10s，max 7.23s | n=951，P95 486.6ms，0 条 >10s，max 2.84s | n=827，P95 450.2ms，0 条 >10s，max 1.30s |
| `mobile_stream` | 报告时 `mobile_stream=0`（补丁未上线） | n=892（Windows 811、Android 81），P95 324.6/183.7ms，0 条 >10s | 同左 |
| `db_release` | 补丁未上线，不可见 | 可见，P95 0.2ms | 可见，P95 0.2ms |
| 服务端 >10s | 12-14 多次 13–45s | 11 条，全部 12-14 | **0** |
| 503 | 12-14 多次 13–19s 挂起 | 163 条（12-14 60、12-15 14:44 3、12-16/17 100） | 103 条，除部署窗口外 1.6–4.4ms 快速失败 |
| 优雅停机 | 79–241s | 本次未直接测量；修复后无 >10s 服务端样本 | 未验证 |

结论：

- 12-15 报告提出的“`mobile_stream` 单列、`db_release` 可见、首次数据库故障无 13–23 秒挂起、服务端 >10s=0”均已达成。
- “503=0”未达成：12-16/12-17 仍有 100 条 503，原因是外部数据库网络继续抖动；但失败模式已从 13–19 秒挂起变为 1.6–4.4ms 快速失败，符合“快速失败并缩短恢复窗口”的设计目标。
- 12-15 报告提到的 Android 节点映射不一致（快照 `mobile` vs `mobile_snapshot`、八股 `plaza` vs `mobile`）在本次数据中未再表现为独立长尾；但修复后 `mobile_snapshot` 只有 Windows 样本（827），Android 没有 `mobile_snapshot` 样本，Android 日历走 `calendar`（52），`mobile` 仅 4 条，无法确认 Android 快照路径是否已对齐。
- 12-15 报告提到的客户端 12/15/10 秒超时、Web/Windows 边缘网络延迟、Windows 5 秒 status 0 来源仍未在本次改动；本次数据中 status 0 仅 22 条（7 天），其中 12-14 的 12s/15s 中止已随修复消失，修复后 `calendar` Web 的 4 条 status 0 为 339–2516ms 的主动中止。

## 5. 本地隔离压测

### 5.1 环境与隔离

- 本地 PostgreSQL 17 集群：`E:\Practice\awesome-sync-validation-tools\pg17-cluster`，使用 `@embedded-postgres/windows-x64` 自带二进制启动（`C:\Program Files\PostgreSQL\17` 安装不完整，缺少 `lib` 目录，无法使用），端口 55429，trust 认证，角色 `sync_tester`，独立数据库 `schedule_loadtest`。未连接生产数据库。
- 本地 uvicorn 两个实例：
  - 8021：`APP_MODE=local`、`STORAGE_BACKEND=memory`，用于无数据库的 Web 页面基线。
  - 8022：`APP_MODE=public_personal`、`STORAGE_BACKEND=postgres`、`PG_HOST=127.0.0.1`、`PG_PORT=55429`、`PG_DBNAME=schedule_loadtest`、`PG_USER=sync_tester`、`PG_PASSWORD=`、`PUBLIC_BASE_URL=https://localhost`、`AUTH_COOKIE_SECURE=false`、`REGISTRATION_MODE=closed`、`CALENDAR_SYNC_NOTIFICATIONS=true`。
  - 两个实例均使用独立的 `PERFORMANCE_DB_PATH`、`LOG_DIR`、`RESUME_MODELS_DB_PATH`（位于 `docs/tasks/2026-12-18-performance/`），`SPEECH_MODE=0`、`EVENT_TEXT_PARSER_ENGINE=rules`、`AI_PROVIDER=static`，未使用生产对象存储或远程 AI。
- 合成数据：本地库创建合成账号（`loadtest@example.test`，仅本地隔离库），写入 80 条日程（含重复日程与已完成项）、30 条待安排、12 条公开面经、60 张八股卡；全部为合成文本。
- 压测工具：`docs/tasks/2026-12-18-performance/loadtest.py`（Python `httpx` + `asyncio`，固定并发、固定时长、预热 5 秒、记录每请求延迟/状态/字节数，nearest-rank 分位数）。SSE 用 `sse_test.py` 单独测量。

### 5.2 结果

| 场景 | 并发 | 时长 | 请求数 | 吞吐 | P50 | P95 | P99 | max | 错误率 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 本地模式 Web（`/my-schedule`、`/ideas`、`/experiences/plaza`、`/bagu/plaza`） | 10 | 60s | 3,288 | 54.73 rps | 178.3ms | 258.0ms | 302.9ms | 371.3ms | 0% |
| 公开模式 Web（同上，本地 PG + 合成账号） | 10 | 60s | 2,587 | 42.95 rps | 233.0ms | 340.5ms | 394.8ms | 488.4ms | 0% |
| 移动 API（`/snapshot`、`/sync/version`、`/calendar`、`/bagu/plaza`、`/session`） | 10 | 60s | 4,032 | 67.11 rps | 142.7ms | 204.2ms | 250.6ms | 312.5ms | 0% |
| SSE `/api/mobile/v1/sync/events` | 5 | 8s 保持 | 5 连接 | — | 首字节 55–133ms | — | — | — | 0% |

分路径（公开模式 Web）：

| 路径 | 请求数 | P50 | P95 | P99 | 平均响应字节 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `/my-schedule` | 647 | 247.8ms | 361.7ms | 421.0ms | 117,915 |
| `/my-schedule/ideas` | 646 | 230.9ms | 335.6ms | 375.3ms | 59,958 |
| `/my-schedule/experiences/plaza` | 647 | 227.8ms | 333.2ms | 381.0ms | 42,398 |
| `/my-schedule/bagu/plaza` | 647 | 231.5ms | 339.7ms | 411.0ms | 62,638 |

分路径（移动 API）：

| 路径 | 请求数 | P50 | P95 | P99 | 平均响应字节 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `/api/mobile/v1/snapshot` | 806 | 151.1ms | 214.3ms | 254.3ms | 88,254 |
| `/api/mobile/v1/sync/version` | 807 | 135.2ms | 182.3ms | 237.8ms | 16 |
| `/api/mobile/v1/calendar` | 808 | 149.4ms | 206.8ms | 250.3ms | 82,118 |
| `/api/mobile/v1/bagu/plaza` | 805 | 144.9ms | 218.0ms | 256.6ms | 6,874 |
| `/api/mobile/v1/session` | 806 | 134.1ms | 179.3ms | 231.2ms | 126 |

首屏资源（公开模式 `/my-schedule`，本地实例）：

- HTML 117,903 字节；初始静态资源 46 个、合计 1,566,131 字节。
- 最大资源：`logo2.png` 958,977 字节（61.2%）、`style.css` 105,027、`personal_resume_assistant.js` 55,898、`personal_calendar_data.js` 46,553、`interview_experience.js` 44,642、`app.js` 27,053。
- 静态资源带 `?v=<mtime>` 时返回 `Cache-Control: public, max-age=31536000, immutable`；无版本参数时 `max-age=3600`。首次访问仍需下载 1.57MB。

### 5.3 解读

- 本地 PG 下 Web P95 340ms、移动 API P95 204ms，而生产服务端 P95 为 1.5–1.95s（Web）和 0.45s（快照）。差异主要来自远程 PostgreSQL 往返与网络，不是应用 CPU 或模板渲染。
- 本地压测没有模拟网络延迟、TLS、边缘和客户端渲染；它验证的是应用在隔离环境下的处理能力与错误率，不能替代生产公网验收。
- 本地压测未覆盖写接口（`event_write`、`note_image`、`voice_interpret`）和 SSE 长连接寿命；这些场景的结论来自生产只读数据与代码分析。

## 6. 优化建议与优先级

| 优先级 | 建议 | 证据 | 预期收益 | 风险 | 验证方式 |
| --- | --- | --- | --- | --- | --- |
| P1（已实施） | 压缩/替换 Web 品牌 logo 与 favicon（`logo2.png` 959KB → 128×128 优化 PNG 17KB；模板增加 `decoding="async"`） | 首屏 1.57MB 中占 61.2%；`load`/`lcp` P95 7.8/7.3s | 首屏静态资源从 1.566MB 降至约 0.62MB（减少约 0.94MB） | 低（视觉回归、favicon 缓存） | 资源字节数已实测；浏览器 Lighthouse/WebPageTest、生产 `load`/`lcp` P95 待复测 |
| P1 | 为 HTML/CSS/JS 启用 GZip/Brotli（应用当前未压缩） | HTML 118KB、CSS 105KB、JS 合计约 300KB 未压缩 | HTML/CSS/JS 传输量下降约 70%；首屏与 API JSON 受益 | 低（CPU、代理重复压缩） | 响应 `Content-Encoding`、传输字节、`load` P95 |
| P1 | Windows 启动阶段埋点 + 启动样本带版本号 | 启动 P50 4.2–4.6s、P95 14.2s；12-18 11:07–11:21 冷启动簇无法归因 | 定位 4–14 秒来源；区分版本/首次运行/AV | 低（仅观测） | 诊断日志阶段耗时、按版本分组的启动 P50/P95 |
| P2 | Windows 非首屏页面懒加载（`MainWindow` 构造时一次性创建全部页面） | 启动 P50 4.2–4.6s；构造期间无同步 I/O | 预计 0.5–2s（需先由阶段埋点确认） | 中（页面互相引用、导航状态） | 启动 P50/P95、NativeChecks、真机启动 |
| P2 | Android SSE 401/403 停止重连或提高退避上限 | 12-18 14:26–15:20 共 57 条 401，约每 60s 一次 | 消除 401 风暴与错误样本；会话过期后不再每分钟请求 | 低（客户端行为） | 401 样本数、会话过期流程、Android 真机/模拟器 |
| P2 | `event_write` 写事务减少 1–2 次数据库往返 | 修复后 `db_query` P95 3.7s，约 5–6 次往返 | P95 预计下降 0.2–0.6s（取决于远程 DB RTT） | 中（事务、幂等回执、冲突检测） | `db_query` P95、同步契约测试、409/412 回归 |
| P2 | Web 按页面延迟加载非关键 JS/CSS | 46 个初始资源、1.57MB；`personal_resume_assistant.js` 56KB 等 | 首屏资源与主线程工作下降 | 中（页面功能、缓存导航） | `load`/`lcp`、页面主流程、Node 测试 |
| P3 | Windows 同步/更新检查增加连接阶段埋点（DNS/TCP/TLS/首字节） | `sync_background` P50 1.0s、P99 6.3s；服务端 P95 0.45s | 确认 1–8 秒来自连接建立还是网络 RTT | 低（仅观测） | 客户端阶段指标、与网络事件时间线对齐 |
| P3 | `update_check` 收紧超时/缓存清单 | 修复后 P95 4.4s、P99 6.3s；源为 Cloudflare R2 | 减少设置页“正在检查更新…”等待 | 低（更新检查语义） | `update_check` P95、更新链路验收 |
| P3 | `note_image` 确认 RustFS 延迟与重试策略 | 修复后 `note_image_storage` P95 3.2s（n=10） | 若确认对象存储，可评估压缩/异步化 | 低–中（图片完整性） | 存储侧 P95、上传/读取回归 |
| P3 | 修正 `cache_render` 测量（后台标签页 rAF 节流） | 单条 27.4s，P50 25ms | 消除伪影，避免误判 | 低（仅观测） | 后台/前台标签页对比 |
| 暂不建议 | 会话鉴权内存缓存 | `auth` P95 0.6–1.2s，但涉及撤销/禁用一致性 | 减少一次 DB 往返 | 高（会话撤销、禁用、多实例） | 需要单独设计与安全评审 |

## 7. 未验证项与风险

- **未对生产 8291 或远程数据库做任何压测/写入**；生产结论全部来自只读 `data/performance.sqlite3` 与代码分析。
- 本地压测使用本地 PG、合成数据和 loopback，没有网络延迟/TLS/边缘/客户端渲染；结果只能证明应用处理能力，不能替代公网验收。
- 未在本地浏览器中实测 `load`/`lcp`/`ttfb`；logo 已替换为 17KB 并实测首屏资源字节下降，但浏览器 `load`/`lcp` 收益与 GZip/Brotli 压缩收益仍需实测确认。
- Windows 启动 12-18 11:07–11:21 的 3 条 `>10s` 原因未确认；遥测样本不带版本，无法与 1.6.9/1.6.10 发布或首次运行关联。未在本地运行 Windows 客户端。
- Android SSE 401 风暴的客户端行为由代码确认，但未取得 Android 设备日志；会话过期的具体触发原因（token 过期/被撤销/账号切换）未确认。
- 外部数据库网络抖动（12-16/12-17 的 100 条 503）无法在应用层根治；需要部署网络/代理侧排查。
- 小样本：`windows_startup` n=11/17、Web `load`/`lcp`/`ttfb` n=7–25、`note_image` n=10、`mobile_session` n=11–36；这些组的 P95/P99 置信度有限，需继续积累样本。
- 7 天窗口包含 12-14 修复前样本；7 天 P99 不代表当前版本。修复后窗口的样本量（15,563）足以判断服务端 >10s 已消除，但写路径（`event_write` n=13）和 `note_image`（n=10）仍需更长观察。
- 12-15 报告中的“503=0”验收条件未满足（外部 DB 网络仍抖动）；本次只验证了快速失败与无 13–23 秒挂起，未验证优雅停机时长（本次未直接测量）。
- 12-15 报告提到的 Android 节点映射不一致（快照/八股）在本次数据中无法确认已对齐；Android 缺少 `mobile_snapshot` 样本。
- 本次分析基于基线 `40f1fb6` 的节点映射；分析期间工作区存在其他任务的未提交改动（`app/core/performance.py`、`app/static/js/performance_collector.js`、`windows/.../NativeApi.cs`、`android/.../NativePerformance.java` 及对应测试），涉及 `bagu`/`mobile_version`/`todo_sync`/`download` 等节点映射，不属于本次只读分析。主 Agent 随后将这些节点映射补齐并提交为 `2bb5044`；部署后需重新核对节点分组，尤其是 Android 快照/八股映射。
- 分析阶段未修改业务源码；主 Agent 随后补齐节点映射（提交 `2bb5044`）并提交本报告与日志。未推送 `main`；GitHub issue 由主 Agent 提交，草稿见 `docs/tasks/2026-12-18-performance/issue-body.md`。

## 8. 复测建议

- 部署任何 P1/P2 改动后，按同一口径观察 24–48 小时：`windows_startup` P50/P95、Web `load`/`lcp`/`ttfb` P95、`mobile_stream` 401 数、`event_write` `db_query` P95、服务端 >10s 与 503 快速失败时长。
- 继续保留 #10 跟踪一个复测周期；若外部数据库网络继续抖动，应同时排查部署网络/代理并记录事件时间线。
- 建议在遥测样本中增加客户端版本（至少启动、更新检查、同步样本），以便区分旧版本残留与新版本回归。
