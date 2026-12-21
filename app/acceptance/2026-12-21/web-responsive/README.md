# Web 周视图折叠、快速日历与响应式视觉验收

日期：2026-12-21（北京时间）。基线：`main` `4dad282`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不修改业务源码，不提交、不推送。

## 环境

- 本地隔离服务：`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/web-responsive-performance.sqlite3`、`LOG_DIR=data/test-runtime/web-responsive-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 两个独立端口：`127.0.0.1:8911`（`responsive` 数据集）和 `127.0.0.1:8912`（`light` 数据集）。未访问生产 8291、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；`deviceScaleFactor=1`，浅色背景。
- 合成数据只存在于内存 mapper，服务退出即消失；临时脚本在 `docs/tasks/20261221-web-responsive/`，运行数据在 `data/test-runtime/`，均未提交。

## 合成数据

### responsive（8911）

- 20 个唯一任务：12 个单日任务（周一至周日，覆盖面试、笔试、会议、个人事项）、3 个跨天任务、1 个临期任务（自动优先级 30）、1 个重复任务（周一至周五）、1 个已完成、1 个已废除。
- 周视图 `2026-12-21` 至 `2026-12-27`：28 张日卡片、19 个唯一看板行；默认“未完成”过滤下 17 行。默认折叠显示前 5 行，展开显示全部 17 行；切换“全部日程”后显示 19 行。
- 所有标题均为合成文本（如“周一 面试复盘”“跨天 项目冲刺”“临期 今晚截止”），不含真实账号、真实日程或对象存储地址。

### light（8912）

- 3 个任务、3 行，用于验证看板行数不超过 5 时不显示折叠按钮。

## 截图

| 文件 | 视口 | 展示内容 |
| --- | --- | --- |
| `week-collapsed-5-rows-1440x1080.png` | 1440x1080 | 周视图默认折叠：只显示前 5 行，看板底部“展开全部 17 行”按钮，`aria-expanded=false`；快速日历默认折叠；右侧“接下来的安排”。 |
| `week-expanded-all-rows-1440x2200.png` | 1440x2200 | 点击“展开全部”后显示全部 17 行，底部“收起至 5 行”，`aria-expanded=true`；跨天条/箭头、重复任务、优先级边线与期限底色保持。使用较高视口以完整展示所有行。 |
| `quick-calendar-collapsed-1440x1080.png` | 1440x1080 | 日视图下快速日历默认折叠：工具栏左侧日历图标按钮 `aria-expanded=false`，主日历占满宽度。 |
| `quick-calendar-desktop-open-1440x1080.png` | 1440x1080 | 桌面快速日历展开为左侧 200px 卡片：标题、月份切换、星期/日期网格、今天/选中态、回到今天；与主日历、右侧栏间距协调。 |
| `quick-calendar-drawer-480x540.png` | 480x540 | 小宽度快速日历展开为带遮罩的左侧抽屉：关闭按钮聚焦、点击遮罩/Esc 关闭、底部“回到今天”；无横向溢出。 |
| `quick-calendar-drawer-341x384.png` | 341x384 | 1/4 屏幕最小典型宽度：抽屉宽 300px、占满高度，日期网格与“回到今天”可用；无横向溢出。 |
| `layout-960x1080.png` | 960x1080 | 1920x1080 的 1/2 屏幕：单列布局，工具栏两行，看板 5 行，右侧栏在下方堆叠。 |
| `layout-683x768.png` | 683x768 | 1366x768 的 1/2 屏幕：工具栏两行，看板 5 行，无横向溢出。 |
| `layout-480x540.png` | 480x540 | 1920x1080 的 1/4 屏幕：工具栏两行，看板可横向滚动（表头与日期列同步），页面无横向溢出。 |
| `layout-341x384.png` | 341x384 | 1366x768 的 1/4 屏幕：工具栏单列三行（日期导航/操作/视图切换），按钮不重叠；看板可横向滚动；浮动“新点子”缩为图标。 |
| `layout-800x1200.png` | 800x1200 | 2:3：单列，看板 5 行完整显示，卡片标题不截断，右侧栏下方堆叠。 |
| `layout-900x900.png` | 900x900 | 1:1：单列，看板 5 行，页面纵向滚动。 |
| `week-light-3-rows-1440x1080.png` | 1440x1080 | `light` 数据集 3 行：不显示折叠按钮，全部 3 行可见。 |

`manifest.json` 保存了每张截图的视口、页面宽高、横向溢出、按钮重叠、看板折叠状态和快速日历状态，以及 22 项浏览器交互检查结果。

## 验证结论

- 截图报告：13 张截图全部 `horizontalOverflow=false`、`overflowers=0`、`buttonOverlaps=0`。
- 周视图折叠：默认只显示 5 行；按钮文案、`aria-expanded`、`aria-controls` 同步；展开后显示全部 17 行（全部日程 19 行）；行数不超过 5 时不显示按钮；SSR 首屏和客户端导航（`weekHTML` + `repack`）均支持；切换“全部日程/未完成日程”后折叠状态保持；resize 后折叠状态保持；跨天条、重复任务、优先级排序和日期列语义未改变。
- 快速日历：桌面和窄屏默认折叠；桌面展开为内联卡片，窄屏展开为带遮罩抽屉；打开时焦点移到关闭按钮，Esc/遮罩关闭并回到切换按钮；翻月只重绘不导航；点击日期在窄屏关闭抽屉并跳转；`personal:navigated` 后重新初始化；桌面展开状态跨客户端导航保持。
- 响应式：1/2、1/4、2:3、1:1 典型视口无页面横向溢出；工具栏按钮可点且不重叠；看板在窄宽度下可横向滚动且表头/日期语义清晰；右侧“接下来的安排”在 1000px 以下单列堆叠；文字不截断到不可读。
- 现有行为：自动优先级 21–30、期限色、优先级边线、拖拽限制、完成/废除过滤由现有 Node/pytest 用例覆盖并通过；本次未改拖拽逻辑。
- 为消除窄屏遮挡，额外调整：1000px 以下移动导航默认收起（`personal_navigation.js`），避免导航覆盖工具栏；浮动“新点子”在 1000px 以下缩为紧凑胶囊、420px 以下缩为图标（`personal_idea_bubble.css`）。

## 实际命令

```powershell
# 1. 启动隔离服务（后台）
uv run python docs/tasks/20261221-web-responsive/serve_synthetic.py --dataset responsive --port 8911
uv run python docs/tasks/20261221-web-responsive/serve_synthetic.py --dataset light --port 8912

# 2. 截图（示例：周视图折叠态）
node docs/tasks/20261221-web-responsive/capture.mjs --url "http://127.0.0.1:8911/my-schedule?view=week&date_value=2026-12-21" --out "app/acceptance/2026-12-21/web-responsive/week-collapsed-5-rows-1440x1080.png" --report "data/test-runtime/web-responsive-final-week-collapsed-5-rows-1440x1080.json" --width 1440 --height 1080 --wait-ms 2500

# 3. 交互检查
node docs/tasks/20261221-web-responsive/interact.mjs --url "http://127.0.0.1:8911/my-schedule?view=week&date_value=2026-12-21" --report "data/test-runtime/web-responsive-interact.json"

# 4. 测试
node --test tests/js/*.test.cjs
uv run pytest -q tests/test_personal_schedule_pages.py
uv run pytest -q tests
```

`capture.mjs` 通过 CDP 读取 `getComputedStyle`、`dataset` 和 `getBoundingClientRect`，并调用 `Page.captureScreenshot` 保存真实页面截图；`interact.mjs` 通过真实 DOM 点击、合成键盘事件和 `Emulation.setDeviceMetricsOverride` 验证折叠、抽屉、焦点和断点切换。

## 测试结果

- `node --test tests/js/*.test.cjs`：182 tests，182 pass，0 fail。
- `uv run pytest -q tests/test_personal_schedule_pages.py`：43 passed，1 warning。
- `uv run pytest -q tests`：696 passed，8 skipped，2 warnings。
- 浏览器交互检查：22 passed，0 failed。
- 截图报告：13 张全部无横向溢出、无按钮重叠、无页面级溢出元素。

## 未验证项与说明

- 未在真实手机/平板触屏、Safari/Firefox、系统缩放/字体放大、深色模式下验证；本次只覆盖 Edge headless 的典型视口。
- 未验证屏幕阅读器实际朗读；只检查了 `aria-expanded`、`aria-controls`、`aria-label`、`role`、`aria-modal` 和焦点移动。
- 未验证生产部署、真实账号、真实日程、远程 PostgreSQL、对象存储；本次严格使用本地内存合成数据。
- 展开态截图使用 1440x2200 视口以展示全部 17 行；在 1440x1080 典型高度下，展开后的看板在自身滚动区域内滚动（设计如此），折叠态 5 行在 1440x1080 完整可见。
- 窄屏周看板采用横向滚动（最小宽度 640px），未改为纵向堆叠卡片；341/480 宽度下已验证可滚动且表头/日期对齐，但未覆盖所有中间宽度。
- 浮动“新点子”在 420px 以下缩为图标，仍可能覆盖页面右下角少量内容；它可拖动，且工具栏仍有“新点子”按钮。
- 移动导航默认收起是本次为消除工具栏遮挡而做的行为调整；未验证禁用 JavaScript 时的导航回退。
- 未验证周看板卡片拖拽（看板本身不支持拖拽；优先级拖拽仅在日视图时间网格）；现有拖拽测试通过。
- 未验证“切换全部日程”后展开按钮的出现/隐藏在所有边界组合下；已覆盖：默认未完成 17 行、全部 19 行、全部时折叠/展开、未完成时折叠/展开、仅完成行被隐藏时按钮存在但隐藏（pytest）。
