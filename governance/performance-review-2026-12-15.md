# 性能长尾排查与改进（GitHub #10）

日期：2026-12-15。关联 issue：[#10](https://github.com/a-big-fish/awesome-schedule/issues/10)。
本文件记录只读复算、根因结论、已合入的缓解措施与复测口径；详细脚本和中间输出保留在本地任务目录（不提交）。

## 数据与口径

- 只读快照：2026-12-15 22:20:35（北京时间），`data/performance.sqlite3` 最近 7 天窗口 `[12-08 22:17:43, 12-15 22:17:43]`，共 22,472 条；`writer_health` 累计写入 75,052 条、dropped=0、write_failures=0。保留策略为 7 天滚动，无法原样复算 12-08 白天已裁剪的样本。
- 在可重叠区间 `[12-08 22:20:14, 12-15 11:51)` 复算，Android 日历 `n=225 / P50 317.6 / P95 3256.5 / P99 37441.2 / >10s=4 / 错误=2`，Windows `mobile` `n=210 / P50 94.4 / P95 3016.9 / P99 19239.0 / >10s=5 / 错误=15`，与 12/15 报告逐项一致；`[12-14 11:33:18, 12-15 11:51)` 新增精确 3,556 条也复现。12-15 11:51 后新增的 2,695 条中，关键组 >10s 与 HTTP 错误均为 0（最大约 6.3 秒）。
- 端点采样字段 `received` 是遥测批次入库时间，不是客户端事件时间；Web 无 trace、客户端与服务端样本不是同一总体，分位数不能相减归因。
- 长尾集中在 12-11 15:06/15:12 重启与数据库不可达、12-14 13:18/18:18/22:21 等应用→数据库网络瞬断、客户端 12/15 秒主动超时，以及被长连接拖住的优雅停机；不是日常业务查询普遍慢。

## 根因结论

1. **Windows `mobile` 19–35 秒主要是通知接口，不是快照**。`/api/mobile/v1/sync/events`（SSE 长连接）与 `/sync/version` 被归入 `node=mobile`。经独立复现，BaseHTTPMiddleware 的 `call_next()` 在响应开始/建流时即返回，不会等待 SSE 连接结束，因此这里记录的是建流前的鉴权/数据库/版本等待，而不是连接寿命。真正的 `mobile_snapshot` 服务端 487 条、P95 880.5ms、0 条 >10s、最大 7.23s。
2. **19–45 秒并非 3 秒连接池超时失效，而是三层叠加**：
   - `psycopg_pool` 的 `timeout` 只约束等待队列，不约束借出时 `check=ConnectionPool.check_connection` 的 `conn.execute("")` 往返；网络黑洞时该检查可阻塞 13–19 秒后才抛 `PoolTimeout`。
   - GET 共享连接归还时，`SharedScope.close()` 触发 `psycopg.Connection.__exit__` 的只读 `COMMIT`；原实现未计入阶段指标，网络中断时可隐藏约 23 秒挂起。22:21 的 37.4 秒 200 中阶段和仅约 14 秒，释放结束时刻与 `discarding closed connection` 吻合。
   - 进程重启后 `auth` 在借池前等待 33–43 秒：`ensure_postgres_database` 全局锁/管理连接、`PostgresAuthMapper` 延迟 schema 初始化锁与 11 条 DDL、元数据预热和 SSE listener 初始化在同一数据库不可达窗口竞争。两条 45.7 秒请求的 `db_pool_wait` 仅 0.21/0.85 秒，说明等待发生在借池前。
3. **优雅停机被 SSE 等长连接拖到 79–241 秒**，重启窗口本身造成请求堆积与客户端超时；12-15 14:51–15:38 的 47 分钟为人工维护窗口，不计入代码问题。
4. **客户端保护阈值放大了“长尾”记录**：Web ideas/日历 12 秒 abort 记成 status 0；Windows 快照 15 秒截止；Android 日历/快照 10 秒读超时。服务端成功且快时客户端仍可能超时，只能归因客户端↔边缘↔服务端网络路径，不能归因 FastAPI 处理。当前客户端没有重试风暴，队列仍按 operation id 幂等重放。
5. 远端 PostgreSQL 自 10-25 未重启，12-14 晚间至 12-15 凌晨 listener 仍反复 `ConnectionTimeout`，外部数据库网络抖动是残余根因；代码只能快速失败并缩短恢复窗口。`PoolTimeout` 等超时错误在 7 天内共 46 条，集中于上述事件。

## 已合入的改进

- **指标口径**（`app/core/performance.py`、`app/main.py`）：SSE 单列 `mobile_stream`，仍按 `request` 计入错误、趋势和 slow 列表；`mobile` 分组不再混入 SSE，但建流错误和慢样本不会被隐藏。`telemetry_overflow`/`telemetry_send` 纳入 Windows 客户端指标，避免被遥测接口 422 丢弃。
- **快速失败与恢复**（`app/core/database_health.py`、`app/core/postgres_pool.py`）：独立连接主动探测数据库（约每秒一次，`connect_timeout=2s`、`statement_timeout=2s`，连续 3 秒无成功即判不可用）；不可用时请求直接 503，恢复时关闭旧连接池，避免继续使用半死连接。初始探测在启动阶段等待最多 2.5 秒；数据库不可达时服务仍可启动但请求快速失败。
- **读取与释放**（`app/core/postgres_pool.py`、`app/main.py`）：GET/HEAD 共享连接改用 autocommit 池，只读释放不再发送 `COMMIT`；`db_release` 纳入阶段指标，并调整中间件顺序使最外层请求计时覆盖连接归还。
- **有界等待**（`app/core/postgres.py`、`app/mapper/postgres_auth_mapper.py`、`app/core/postgres_pool.py`）：数据库存在性检查等待锁最多 0.5 秒、admin 查询 `statement_timeout=10s`；认证 schema 初始化锁等待最多 1 秒；普通池连接设置 `statement_timeout=8s`、`lock_timeout=2s`、`idle_in_transaction_session_timeout=15s`。
- **启动与停机**（`app/main.py`、`app/windows_reload.py`）：认证 schema 纳入后台预热，预热异常只记录 warning，不会跳过 lifespan 清理；Uvicorn 正常/开发重载入口设置 15 秒优雅停机上限，避免长连接拖住部署；仍保留正常长请求在 15 秒内的完成时间。
- 验证：`tests/test_database_health.py`、`tests/test_postgres_pool.py`、`tests/test_postgres_database.py`、`tests/test_performance.py`、`tests/test_server_entrypoint.py` 覆盖探测、快速失败、autocommit、指标分离、阈值与停机配置；全量 Python 657 项通过、8 项跳过；Node 168 项通过；Windows Release 构建与 NativeChecks 391 项通过。生产数据尚未体现补丁（`mobile_stream=0`），因此以上为代码与单测证据，不等于线上趋势已改善。

## 残余风险与复测

- 外部应用→数据库网络仍可能瞬断；探测窗口（约 3 秒）内开始的个别请求仍可能等待旧连接，之后快速 503。不能在应用层根治网络或机房问题。
- `mobile_stream` 记录的是建流/首包前的等待，不是整段连接寿命；SSE/version 客户端尚无 trace 与建连阶段指标，无法区分客户端↔边缘↔服务端各段。
- 客户端 12/15/10 秒超时、Web/Windows 边缘网络延迟、Windows 5 秒 status 0 来源未在本次改动；Android 客户端与服务端部分节点映射不一致（快照 `mobile` vs `mobile_snapshot`、八股 `plaza` vs `mobile`）仍待后续对齐。
- 建议 #10 保留跟踪一个复测周期：部署本提交后按同一口径观察 24–48 小时或下个 7 天窗口，确认关键 `request` 组（`mobile_stream` 单列，但错误与慢样本仍纳入全局）>10s=0、503=0、首次数据库故障无 13–23 秒挂起、`db_release`/`mobile_stream` 样本可见且无新的批量客户端失败后，再关闭 issue。若外部数据库网络继续抖动，应同时排查部署网络/代理并记录事件时间线。

关联提交：`84ba982`（SSE 分组/autocommit/启动与停机）、`324480d`（健康探测/池超时/预热）、`9351fb2`（探测窗口）、`4274e97`（预热异常保护与 SSE 错误可见性修正）。
