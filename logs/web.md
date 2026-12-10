# Web 开发日志

本文件只记录 Web / FastAPI / Jinja2 / 浏览器侧的变化。Windows、Android 的日志分别由对应维护者维护，不在此处代写。

格式：日期、关联提交、解决的问题、采用的方法、验证方式。

---

## 2026-12-10 · 日程重叠提示与备注图片光标

- 浏览器预检和服务端保存按提交的起止时间检查活跃日程，排除已完成及已废除事项。按重复任务的自身时区检查发生日期和单次完成状态，同系列其他未完成日期仍提示重叠。
- 粘贴图片后将光标放到图片后的段落，仅调整备注区的滚动位置。预览与上传后的图片陆续加载时保持当前光标可见。用户移动焦点、主动滚动或继续输入后停止跟随。
- `node --test tests/js/*.test.cjs` 通过 141 项。`uv run pytest -q` 通过 591 项、跳过 6 项。Chromium 用合成账号和图片验证尾部续写、文本中间、复用下一段、跨段选区、图片逆序加载、焦点移开和窄屏滚动。确认粘贴时页面滚动位置保持原值。

## 2026-12-10 · Web 实时日程同步

- 已登录用户打开日程表或新点子页时，通过同源 SSE 接收账号变更版本。短时间内的更新合并处理，日程与新点子沿用已有读取接口补拉，保留 IndexedDB 中的待同步操作和失败草稿。日程详情或编辑弹窗关闭后应用新的日程表视图。
- 页面切到后台、离开同步页面、离线或退出会话时释放连接。重新可见或联网时接收服务端最新版本，已应用的版本无需再次拉取。连接不可用时保留原有进入页面、恢复连接和手动同步流程。
- 验证命令为 `node --test tests/js/*.test.cjs`（139 项通过）和 `uv run pytest -q`（588 项通过、5 项跳过）。新增回归覆盖快速连续变更、读失败重试、重连、会话关闭和本地草稿的投影。

## 2026-12-09 · 备注图片显示与恢复

- 已确认一条现有日程引用的 PNG 完全透明且保留颜色数据。使用保留颜色的可见 PNG 替换该处引用，回读存储和日程验证，原对象留存。
- Web 上传时恢复同类剪贴板 PNG，保留有有效透明度的图。图片加载失败时显示可重试状态。
- 使用合成图验证上传、日程详情、模拟加载失败后的重试和放大预览。

## 2026-12-09 · 模拟面试历史与出题依据

- 模拟面试记录公司画像、公开面经的加载状态和实际每题来源。画像读取失败时尝试公开面经匹配，日志仅记录匿名会话标识、状态、样本量、题类和来源。
- 历史页展示已保存的题目、回答和未作答题，早期会话缺少来源字段时按未知展示。突出我的面试工具栏切换，简历日常按版本自动检查，加载失败时可重试。
- 全库结构检查 1,628 张八股卡片，人工逐张审阅 63 张。6 条原答缺失要点的草稿卡已补答并记录审阅，另 1 条已有人工确认保留提案。正式证据状态由原审核流程管理。
- 模拟面试、简历页接口用例及 Chromium 合成数据验收通过。三端同步设计见 [日程变更通知](../governance/sync-notifications.md)。

## 2026-12-09 · 主线整合前 Web 验收

- 修复八股解析拆分长段后突破八个要点上限及错记必答要点的问题，补充定向回归。
- 八股解析测试使用合成输入。PostgreSQL 集成测试显式使用独立测试库配置，避免自动从部署配置取库。
- Web JavaScript 132 项通过，相关 Python 用例 37 项通过，5 项因未配置独立测试库跳过。运行结果并入主线整合记录。

## 2026-12-09

### Web 文档、状态页与三端日志规则

- 关联提交：本次文档提交；Web 代码基线 `b36b1ac`
- 解决的问题：
  - `docs/current-status.md` 停在 2026-12-04，未反映八股广场、模拟面试、真实模型验收等近期 Web 能力；
  - 根 README 和 `app/README.md` 仍使用旧的「练一练 / 简历优化」入口描述；
  - 用户要求三端各维护一份可提交的开发日志。
- 方法：
  - 在三端共用约定中固定 `logs/web.md`、`logs/windows.md`、`logs/android.md`，日志随代码提交；
  - 新建 `logs/web.md`，按提交记录功能点、方法和验证；
  - 更新根 README 的「面试、面经与简历」「开发进展」；
  - 更新 `app/README.md` 的面试训练、简历分析、八股广场和模型说明；
  - 更新 `docs/current-status.md` 为 2026-12-09 状态，作为本地详细文档；
  - 不在本日志记录 Windows/Android 的功能细节。
- 验证：
  - 文档中的入口名称与模板实际按钮一致（模拟面试、简历分析）；
  - 八股广场计数按当前数据库状态写为 1628 总卡 / 1625 可见；
  - `uv run pytest tests -q`：586 passed, 1 skipped；
  - `node --test tests/js/*.test.cjs`：132 passed。

## 2026-12-08

### 真实模型追问验收与 C2 通用改写回退修复

- 关联提交：`d3a1801`
- 解决的问题：
  - 真实 Provider 下，下一题偶尔丢失上一轮回答的具体对象/数字；
  - C2 的通用 `REWRITE/FALLBACK`（`index·核心原理`、`请说明这项技术`、`请介绍一个实际项目`）覆盖了 C1 已经生成的具体问题；
  - 需要真实模型数据，而不是只看 Prompt 单测。
- 方法：
  - 新增 `scripts/mock_interview_real_eval.py`，用 3 份合成简历跑 project / mixed / unknown-tech 三个场景；
  - 每场景 10 轮，记录问题、回答、分析缺失点、跟进机会、延迟、报告；
  - D 服务在 C2 状态为 `FALLBACK` 或文本为通用模板时保留 C1 原问题；
  - 新增 `_is_generic_rewrite` 回归测试；
  - 真实模型脚本要求显式 `--allow-paid`，避免误触发费用。
- 验证：
  - 第一轮 3 场景 30 轮：mixed 出现 1 次重复，project/mixed/unknown 出现通用题；
  - 修复后重跑：3 场景均 FINISHED，重复问题 0，严重跑偏 0；
  - 完整轮次均值约：project 19.39s、mixed 15.32s、unknown 15.18s；
  - 人工 Rubric：28 条 2 分、2 条 1 分、0 条 0 分，平均 1.93；
  - 结果：`data/real-model-eval-final.json`（本地忽略），报告见 `docs/真实模型追问验收-2026-12-08.md`；
  - 未测首字延迟/token，已在报告中明确。

### 八股广场懒加载、自动筛选与全部时间选择器

- 关联提交：`10adaae`、`c2a360e`
- 解决的问题：
  - 「加载更多」需要点击且刷新页面；
  - 筛选需要手动点“筛选”；
  - 首屏一次加载太多答案导致卡顿；
  - 时间选择器小时/分钟列表太短，选择较晚时间需要内部滚动。
- 方法：
  - 首屏加载 24 张、只展示 12 张；滚动到约 80% 自动披露下一批 12 张，并后台请求下一页 24 张；
  - 新批次通过 `batch=1` 返回 HTML 片段追加，不刷新整页；
  - 筛选框 `change` 立即提交；关键词 350ms 防抖，兼容中文输入法 composition；新增“清空筛选”；
  - 时间选择器小时 4 列、分钟 6 列，取消内部 `max-height`，放大弹窗；
  - 时间网格增加 `data-kind`、`is-clock` class，便于按小时/分钟分别排版。
- 验证：
  - `tests/test_bagu_plaza.py`：batch、懒加载 data 属性、自动筛选、REJECTED 隐藏；
  - `tests/test_personal_time_picker_ui.py`：小时/分钟网格、无内部滚动、移动端 6 列；
  - 全量测试 586 passed, 1 skipped；JS 132 passed。

## 2026-12-08

### 八股广场学习模式、SQL 分页、重复卡清理

- 关联提交：`402cfa0`、`60ba43a`、`bb89214`
- 解决的问题：
  - 详情答案默认直接展示，用户会先看到答案；
  - 需要背题模式（显示答案摘要）和过关模式（隐藏摘要）；
  - 旧广场每次请求读取 1628 张完整 JSONB，再在 Python 过滤排序，页面明显卡顿；
  - 3 张重复旧卡待人工确认；
  - `depth=` 空值导致筛选 422。
- 方法：
  - 详情答案默认 CSS 模糊，提供“显示答案/隐藏答案”；
  - 列表增加 `过关模式 / 背题模式`，状态存 localStorage；
  - `BaguCardMapper` 增加 SQL `search_page` 和 `facets`，一次查询计数+分页，facets 缓存 60 秒；
  - 默认每页 24（后续改为首屏展示 12 + 懒加载），排除 `REJECTED`；
  - 3 组重复卡保留旧卡 ID，合并新答案/来源，新卡标 `REJECTED`；
  - `scripts/merge_bagu_duplicates.py` 可重跑，写入审核记录和备份；
  - 控制器 `depth` 按字符串接收后安全转 int，空值不报错。
- 验证：
  - 当前数据库：1628 总卡，1280 VERIFIED，345 DRAFT，3 REJECTED；广场默认可见 1625；
  - `tests/test_bagu_plaza.py` 覆盖筛选、batch、模式、模糊答案、REJECTED 隐藏；
  - 全量测试与 JS 测试通过。

## 2026-12-08

### 模拟面试历史、结束页和参考面经

- 关联提交：`7560bfb`
- 解决的问题：
  - 模拟面试没有历史入口，结束后无法回看；
  - 没有可验证技术样本时仍展示技术正确率/薄弱点/练习建议，像“空报告”；
  - 简历分析历史入口在无记录时不可见；
  - 简历 Skill 默认未勾选；
  - 模拟面试对 B1/B2 面经画像利用不足。
- 方法：
  - Session Mapper 增加 `list_for_owner`；
  - 新增 `GET /my-schedule/resume/assistant/mock/sessions`，只返回摘要；
  - 前端增加“历史模拟面试”，可恢复进行中/已结束 Session；
  - 报告在没有 `valid_correctness_denominator` 时只显示“面试结束 + 鼓励”，不生成空指标；
  - 分析历史入口固定显示，无记录时提示；
  - `use_skill` 默认勾选；
  - 模拟面试新增“参考公司面经方向”，使用 B2 representative questions 作为主题方向，不照抄面经；
  - Provider 出题 Prompt 加入近期问答、简历边界、具体缺失点/追问机会。
- 验证：
  - `tests/test_mock_interview_api.py`：历史接口不泄露参考答案；
  - `tests/test_mock_interview_integration.py`：参考面经主题进入 context，不直接进入当前问题；
  - `tests/test_resume_assistant_ui.py`、`tests/test_resume_review.py`：入口、历史、Skill 默认值；
  - 全量测试通过。

## 2026-12-08

### 小林coding 八股 PDF 导入与答案来源

- 关联提交：`728901d`
- 解决的问题：
  - 用户要求把高质量小林coding Q&A 合辑并入现有八股卡片；
  - 已有卡片需要检查可合并/可补全项；
  - 不能把用户口述的“答案正确”直接当成无来源的 VERIFIED。
- 方法：
  - `bagu_pdf_importer.py` 按字体/章节/TOC 解析问答；
  - `merge_lin_coding_bagu.py` 去重、补缺、合并旧卡、附 textbook 证据并标记 VERIFIED；
  - 长答案点按 1800 字切块；
  - 旧 VERIFIED 不被更长 DRAFT 覆盖；
  - 修复 BaguReviewRecord review_id 同秒冲突；
  - 3 张相近旧卡进入人工确认，后续已合并。
- 验证：
  - 解析 11 个合辑、1514 条问答，过滤 517 条相似，补入 218 张；
  - 最终 1628 张：1280 VERIFIED、345 DRAFT、3 REJECTED；
  - 广场真实页面显示 1625 张可见卡；
  - `tests/test_bagu_lin_coding.py`、`tests/test_bagu_pdf_importer.py` 通过；
  - 原始 PDF 未修改、未提交。

## 2026-12-08

### 简历助手入口收敛与示范改进

- 关联提交：`81581a2`、`e3b4b42`
- 解决的问题：
  - 简历助手入口过多，旧“练一练/简历优化”与模拟面试边界不清；
  - 简历分析对空泛项目缺少可参考的示范，但不应把示范写成用户事实；
  - 历史入口和 Skill 选项不够明显。
- 方法：
  - 只保留「模拟面试」「简历分析」两个入口；
  - 旧练习/优化 pane 保留兼容但不作为主入口；
  - `sample_improvement` 仅在项目/证据类建议中生成，UI 加 `[示范改进（仅作参考）]`；
  - 示范使用通用公司/业务/数据，不冒用真实公司，不编造未提供的技术；
  - 分析后端仍走 `/my-schedule/resume/review`，模拟面试走 `mode=mock_interview`，不把两套服务耦合。
- 验证：
  - `tests/test_resume_assistant_ui.py`：仅两个入口；
  - `tests/test_resume_review.py`：分析 pane 和 Skill；
  - 全量测试通过。

## 2026-12-09

### 日程 NLP：本周内每日任务展开为多日事件

- 关联提交：`b36b1ac`
- 解决的问题：
  - 用户说“这周每天……”时，NLP 只生成单日或错误跨天结果。
- 方法：
  - 在 `schedule_nlp/temporal.py` 识别本周范围并按天展开；
  - 保留多日事件的起止边界与时区；
  - 解析器只改时间范围，不改事项标题/优先级。
- 验证：
  - `tests/test_schedule_nlp.py` 新增本周每日任务展开用例；
  - 全量测试通过。

## 2026-12-09 · Web 分支整理

- 关联提交：`feat/Web` @ `7984106`
- 解决的问题：
  - 远端长期使用开发分支名 `feat/interviewer-c2`，与「main / feat(Android) / feat(Web) / feat(Windows)」的分支约定不一致；
  - Web 开发提交分散在功能分支上，远端难以区分当前平台分支。
- 方法：
  - 将当前集成提交推送到 `feat/Web`；
  - 删除远端 `feat/interviewer-c2`，保留其本地别名；
  - 当前 Web 分支跟踪 `origin/feat/Web`；
  - 未改动 Android / Windows 分支；远端 `codex/android-native-pages` 由 Android 维护者合并到 `feat/Android` 后删除。
- 验证：
  - `git ls-remote --heads origin` 当前为 `main`、`feat/Web`、`codex/android-native-pages`；
  - `feat/Web` 与本地 HEAD 一致，工作区无 Web 未提交改动；
  - 其他端仍有未提交/未合并分支，待各端维护者处理。