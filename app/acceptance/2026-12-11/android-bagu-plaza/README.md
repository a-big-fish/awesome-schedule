# Android 原生八股广场（记忆卡片）

面经页顶部导航新增「逛八股广场」，用一问一答的记忆卡片先跑通浏览、收藏和复习；复习接口已经返回 `review_count`、`next_review_at`、`ease`、`interval_days`，界面先原样展示，后续接艾宾浩斯遗忘曲线排期。

## 设备与构建

- 设备：Redmi 13C 5G（`HIKVYTYLX84PBMIV`），Android 13，USB，360×800dp，density 320。
- 包名：`xyz.hunaochufang.awesomeinterview.acceptance`（`-PusbFixture=true`）。
- 版本：`versionCode 1444`，`versionName 1.4.0-alpha4.444-27968e3.20261211175853`，APK SHA-256 `6a2b1ed710677d9277010694ac5281da136dcef024b694b66a441070fadacf58`（基线 `27968e3`）。
- 对照图 `00-before-experience-nav.png` 来自改动前的上一版验收包（`versionCode 1441`）。
- 服务端：`http://127.0.0.1:8878`（`adb reverse tcp:8878 tcp:8879`）→ 主机 `android/tests/ui_refresh_fixture.py --port 8879`，账号 `fixture@example.com`。
- 构建：`assembleDebug -PusbFixture=true`、`lintDebug -PusbFixture=true` 通过。
- 数据：全部为合成数据。夹具的八股卡片（MySQL 索引、Redis 持久化）与 `tests/fixtures/bagu_cards_v1.json` 的样例卡都是合成内容。

## 夹具与验收开关

`android/tests/ui_refresh_fixture.py` 新增八股接口，并用 `--bagu` 切换数据形态：

- `--bagu cards`（默认）：返回 2 张合成卡，支持 `q`/`technology` 过滤，收藏与复习写回夹具内存。
- `--bagu empty`：返回空列表，用来验证本机兜底卡片。
- `--bagu error`：返回 503，用来验证失败与重试。

## 改动与验证

### 入口与导航

- `NativeExperienceHub` 顶部导航从 3 项扩到 4 项：逛面经广场 / 逛八股广场 / 新建面经 / 草稿箱。
- 4 项在 360dp 上放不下，导航改成可横向滚动的一行；只有当前项被挤出可视区时才滚动，1.0 倍字体下不滚动、不裁切。
- 返回键：卡片反面时先翻回正面，再按一次回面经广场。
- 八股广场占满底部操作区，浮动语音按钮在这一页隐藏。
- 截图：[00-before-experience-nav.png](00-before-experience-nav.png)、[01-experience-nav.png](01-experience-nav.png)、[17-bagu-back-plaza.png](17-bagu-back-plaza.png)。

### 记忆卡片

- 正面：分类 / 难度 / 技术栈标签、收藏按钮、进度（第 N / 总数，含已收藏数）、问题、翻面提示。
- 反面：答案要点（必答 / 补充）、参考答案、常见错误、追问方向、笔记；内容可滚动，顶部固定标题栏，底部「‹ 回到问题」翻回正面。
- 翻面用 90° 旋转动画（先转到侧面换内容，再转回来），130ms + 150ms。
- 上一张 / 下一张在卡片下方，首尾自动禁用；加载满 20 张后继续翻会按 offset 追加下一页。
- 截图：[02-bagu-front.png](02-bagu-front.png)、[03-bagu-answer.png](03-bagu-answer.png)、[03b-bagu-answer-scrolled.png](03b-bagu-answer-scrolled.png)、[06-bagu-next.png](06-bagu-next.png)、[16-bagu-back-flip.png](16-bagu-back-flip.png)。

### 收藏与复习

- 收藏调用 `POST /api/v1/bagu/{card_id}/annotation`，按钮在「收藏 / 已收藏」之间切换，卡片上的已收藏计数同步变化。
- 「记住了」提交 `rating=good`，「没记住」提交 `rating=again`，成功后翻回正面并在按钮下方显示「已复习 N 次 · 下次复习 … · 间隔 N 天」，同时用 toast 提示下次复习时间。
- 截图：[04-bagu-marked.png](04-bagu-marked.png)、[05-bagu-reviewed.png](05-bagu-reviewed.png)。

### 筛选

- 筛选行：关键词输入框 + 「搜索」按钮（键盘搜索键同样生效），下面一行技术栈胶囊（全部 + 已加载卡片里出现过的技术栈）。
- 技术栈用接口的 `technology`，关键词用 `q`，都从 `offset=0` 重新加载。
- 截图：[07-bagu-filter-technology.png](07-bagu-filter-technology.png)、[09-bagu-keyword-hit.png](09-bagu-keyword-hit.png)。

### 空状态、失败与本机兜底

- 无卡片：空状态文案 + 「清空筛选」（有筛选时）。
- 失败：`暂时无法加载` + 「重试」；已有卡片时改为 toast「已保留当前卡片」，不把已看到的卡清掉。
- 接口返回空列表且没有筛选条件时，debug 验收包读取打包进 assets 的 `tests/fixtures/bagu_cards_v1.json` 第一张卡兜底，并在卡片上方显示「本机合成卡片 · 仅用于界面验收」。
- 截图：[08-bagu-empty-filtered.png](08-bagu-empty-filtered.png)、[10-bagu-fallback-card.png](10-bagu-fallback-card.png)、[11-bagu-error.png](11-bagu-error.png)、[12-bagu-retry-ok.png](12-bagu-retry-ok.png)。

### 字体放大

- 系统字体 1.3 倍：导航横向滚动，点到的标签自动滚进可视区；卡片、按钮、答案要点都不裁切。
- 截图：[13-bagu-font-1.3-nav.png](13-bagu-font-1.3-nav.png)、[13b-bagu-font-1.3-nav-scrolled.png](13b-bagu-font-1.3-nav-scrolled.png)、[14-bagu-font-1.3-front.png](14-bagu-font-1.3-front.png)、[15-bagu-font-1.3-answer.png](15-bagu-font-1.3-answer.png)。

## 未验证

- 只连合成夹具，没有接真实服务端的八股数据；真实卡片的分页（`total > 20`）、长答案、空 `answer_points` 只经代码审查。
- 加载中状态（转圈 + 「正在加载八股卡片…」）只在实际请求期间短暂出现，没有单独留截图。
- 平板、横屏和超长技术栈名称未复验。
- 艾宾浩斯排期尚未接入，界面只展示服务端返回的复习字段。
