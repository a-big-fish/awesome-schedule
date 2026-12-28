# Web 备注图片抖动：上传状态与图片尺寸不再改变备注高度（GitHub issue #21）

日期：2026-12-24（任务日，北京时间）。基线：`main` `5ca3ff7`，工作区包含本次未提交的 Web 实现。验收只读取当前实现，不提交、不推送。

## 环境

- 本地隔离服务：`docs/tasks/20261224-web-note-image-jitter/serve_synthetic.py`，`APP_MODE=local`、`STORAGE_BACKEND=memory`，独立 `PERFORMANCE_DB_PATH=data/test-runtime/web-note-image-jitter-performance.sqlite3`、`LOG_DIR=data/test-runtime/web-note-image-jitter-logs`，`AI_PROVIDER=static`、`EVENT_TEXT_PARSER_ENGINE=rules`、`SPEECH_MODE=0`、`CALENDAR_SYNC_NOTIFICATIONS=false`、`PERFORMANCE_ENABLED=false`。
- 单端口 `127.0.0.1:8941`，内存 mapper 中的合成数据在服务退出后消失。未访问生产、远程 PostgreSQL、真实账号、真实日程或对象存储。
- 浏览器：本机 Edge headless CDP（`C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe`），由 Node 22 内置 WebSocket 驱动；`deviceScaleFactor=1`，视口 1440×1080。
- 临时脚本在 `docs/tasks/20261224-web-note-image-jitter/`（`serve_synthetic.py`、`repro.mjs`、`manifest.mjs`、`experiment*.mjs`），运行数据在 `data/test-runtime/web-note-image-jitter/`，均未提交。

## 合成数据

- `serve_synthetic.py` 在当天（2026-12-28）创建两个合成日程：`备注图片抖动复现`（10:00–11:00，备注 `第一段：合成备注文字，用于在段落末尾粘贴图片。`）与 `备注图片对照组`（14:00–15:00，无图片）。
- `repro.mjs` 打开 `备注图片抖动复现` 的编辑对话框，在备注第一段末尾粘贴一张 canvas 绘制的合成 PNG（默认 1200×800，另有 800×1200 竖图与 300×200 小图），然后在上传被延迟/失败期间在图片下方的新段落输入 `在图片下方打字，输入框不应跳动。继续输入`。
- 上传延迟通过页面内包装 `window.fetch` 实现：对 `POST /my-schedule/note-images` 延迟 1200–1500ms；失败场景第一次返回 422（`图片损坏或格式不支持`），点击重试时走真实上传。
- 每 40ms 采样一次 figure 高度/位置、图片宽高与属性、状态文字与显示方式、重试按钮、下方段落 top、备注滚动容器 `scrollTop` 与光标位置；`manifest.json` 汇总 6 次运行。

## 复现（修复前）

修复前（`5ca3ff7` 的 `personal_note_images.js` 与 CSS）在 1200×800 上传场景中：

- 上传中 figure 高 390.2px（图片 363.2px + 状态条 27px），上传完成清空状态后变为 363.2px（-27px）。
- 图片下方段落 top 从 713.5px 变为 686.5px（-27px），光标 top 从 721.5px 变为 694.5px（-27px）；备注滚动容器 `scrollTop` 保持 0，所以这 27px 直接表现为输入时整段内容跳动。
- 上传失败时 figure 高 390.2px → 430.2px（+40px，状态文字 + 流式重试按钮），下方段落 top 713.5px → 753.5px（+40px）。
- 状态条 `display` 从 `block` 变为 `none`；重试按钮 `hidden` 从 `true` 变为 `false`。保存校验仍拦截（`图片正在上传，请稍候再保存。`），点击放大仍打开查看器。

证据：`before-upload.json`、`before-failure.json` 与 `before-*.png`。

## 根因

1. `.personal-note-status` 是 figure 内的普通流式 `figcaption`（`margin: 6px 0 0`），上传中显示“正在上传图片…”增加 27px，上传完成清空后 `:empty { display: none; }` 又减少 27px；失败时状态文字加流式重试按钮（`margin-top: 6px`）增加 40px。备注编辑器是 `overflow-y: auto; overflow-anchor: none` 的滚动容器，figure 高度变化直接推动下方段落和光标。
2. 图片预览没有预留尺寸。`img` 的 `width: auto; height: auto` 覆盖了 `width`/`height` 属性；`NoteImage.upload` 直接 `figure.querySelector('img').src = this.url`，预览 blob 与持久化图片（可能经过压缩）之间没有固定盒子，图片加载/替换 `src` 时高度不受约束。
3. `figure` 不是定位上下文，状态与重试只能占据流式高度。

## 修复

### 预留图片盒子（`app/static/js/personal_note_images.js`）

- 新增 `imageSize`、`reserveImageSize`、`measureImage`、`prepareImageSize`；`prepareImage` 保留原返回值，压缩/透明 PNG/GIF/8MB 限制逻辑不变。
- 新粘贴的图片在 `render()` 里先设置 `figure.dataset.notePending` 占位（CSS `min-width: 12rem; min-height: 8rem`），`measurePreview()` 解码文件得到 `naturalWidth/naturalHeight` 后写入 `img` 的 `width`/`height` 属性，并在设置预览 `src` 之前用 `fitImage()` 写入与自然 CSS 规则一致的像素宽高（`min(1, 可用宽度/宽, 28rem/高)`，不放大、不拉伸），随后才设置预览 `src`。
- 上传前 `prepareImageSize` 返回压缩后的尺寸；`upload()` 在替换 `src` 之前用该尺寸再次 `reserveImageSize` + `fitImage`，所以持久化图片（可能是压缩后的 2560 边 JPEG）与预览占位一致，替换 `src` 不再塌陷或改变高度。
- `ResizeObserver` 监听 figure 及其所在块容器，在对话框/窗口宽度变化时重新计算；`destroy()` 断开。`figure` 改为 `width: fit-content; max-width: 100%`，状态/重试层宽度与图片一致。
- `makeImagePreview` 的 `load` 监听在缺少尺寸属性时用 `naturalWidth/naturalHeight` 补齐（现有备注图片与摘要图片预览）。

### 状态/重试改为覆盖层（`app/static/css/personal_calendar_workspace.css`，仅备注图片规则）

- `.personal-note-image` 改为 `position: relative`；`.personal-note-image .personal-note-status` 改为 `position: absolute; left/right/bottom: 0`，半透明白底、`pointer-events: none`（点击穿透仍可放大图片），错误色保留。
- 重试按钮 `.personal-note-image .btn` 改为 `position: absolute; bottom: 8px; left: 50%; transform: translateX(-50%)`，去掉 `margin-top: 6px`；失败时状态条上移到 `bottom: 46px`，重试按钮仍可点击。
- 状态/重试的显示与隐藏不再参与 figure 高度；`data-note-state="uploading"/"failed"`、`assertNoteReady` 的保存校验、8MB 限制、压缩、重试、粘贴与图片 URL 契约均未改。

## 修复前后测量

| 场景（合成 PNG） | 修复前 figure 高度 | 修复前 下方段落 top | 修复后 figure 高度 | 修复后 下方段落 top |
| --- | --- | --- | --- | --- |
| 上传成功，1200×800 | 390.2 → 363.2（-27px） | 713.5 → 686.5（-27px） | 尺寸确定后 363.2 恒定（67 个采样 range 0；插入瞬间占位 128 → 363.2 一次） | 尺寸确定后 686.5 恒定（67 个采样） |
| 上传失败，1200×800 | 390.2 → 430.2（+40px） | 713.5 → 753.5（+40px） | 363.2 恒定（104 个采样 range 0） | 686.5 恒定（104 个采样） |
| 竖图 800×1200 | 未采集 | 未采集 | 448 恒定（62 个采样；宽 298.7，28rem 上限） | 首帧 771.4，既有粘贴光标追踪滚动备注 28px 后 61 个采样保持 743.4 |
| 小图 300×200 | 未采集 | 未采集 | 200 恒定（61 个采样；插入瞬间占位 128 → 200；不放大） | 523.4 恒定（61 个采样） |

- 修复后 1200×800 上传场景：图片尺寸确定后 67 个采样，figure 高度只有 363.2，下方段落 top 只有 686.5，`scrollTop` 只有 0，光标 top 只有 694.5。插入瞬间先用 128px 占位（`data-note-pending`），尺寸解码完成后一次变为 363.2，这是图片出现的正常过渡；随后上传完成、打字都不再改变高度。
- 修复后失败/重试场景共 104 个采样：figure 高度只有 363.2，下方段落 top 只有 686.5；重试按钮点击前（failed）363.2px、重试成功后仍 363.2px，`src` 换为持久化 URL，尺寸属性保持 1200×800。
- 竖图插入时因图片 448px 高于可视区域，既有粘贴光标追踪把备注容器滚动 28px 一次以保持光标可见（首帧段落 top 771.4，之后 61 个采样 743.4）；figure 高度与内容高度不再变化，上传完成不再移动。
- 对话框宽度从 1440 收窄到 1000 时，1200×800 图片从 544.8×363.2 重排为 419.5×279.7（比例保持 1.5），恢复宽度后回到 544.8×363.2；竖图与小图在收窄时保持原尺寸（高度上限/不放大）。
- 点击放大：修复前后查看器均打开并加载持久化图片（`viewer.opened=true`、`loaded=true`、naturalWidth/Height 与合成图一致）。
- 上传中保存：修复前后均被拦截并提示 `图片正在上传，请稍候再保存。`；失败后重试按钮可点击并成功完成上传。

## 截图

| 文件 | 展示内容 |
| --- | --- |
| `before-upload-before-paste.png` | 修复前：粘贴前备注只有第一段。 |
| `before-upload-uploading.png` | 修复前：上传中，状态条在图片下方占据流式高度（figure 390.2px）。 |
| `before-upload-after-upload.png` | 修复前：上传完成，状态清空，figure 缩回 363.2px，下方段落上移 27px。 |
| `before-failure-uploading.png` | 修复前：失败前上传中（figure 390.2px）。 |
| `before-failure-after-upload.png` | 修复前：失败后状态文字 + 流式重试按钮，figure 430.2px，下方段落下移 40px。 |
| `after-upload-before-paste.png` | 修复后：粘贴前。 |
| `after-upload-uploading.png` | 修复后：上传中，状态条覆盖在图片底部，figure 363.2px，下方段落位置不变。 |
| `after-upload-after-upload.png` | 修复后：上传完成，状态隐藏，figure 仍 363.2px，下方段落位置不变。 |
| `after-failure-uploading.png` | 修复后：失败前上传中。 |
| `after-failure-after-upload.png` | 修复后：失败后状态条与重试按钮覆盖在图片底部，figure 仍 363.2px。 |
| `after-failure-retry-success.png` | 修复后：点击重试上传成功，状态清空，figure 仍 363.2px。 |
| `after-tall-upload-*.png` | 修复后：800×1200 竖图按 28rem 上限显示为 298.7×448，状态条与重试层贴合图片宽度。 |
| `after-small-upload-*.png` | 修复后：300×200 小图按原尺寸显示（不放大），状态条宽度与图片一致（300px）。 |

## 验证结论

- 修复后 1200×800 上传与失败/重试场景中，图片尺寸确定后 figure 高度与下方段落位置在上传中/后、打字期间均保持稳定（67/104 个采样 range 0）；修复前的 27px/40px 跳动消失。插入瞬间的 128px 占位到图片实际高度是一次性的图片出现过渡，之后不再变化。
- 竖图按 28rem 高度上限等比缩放，小图不放大；`fitImage()` 与自然 CSS 规则一致（1200×800 在 544.8px 宽容器中为 544.8×363.2）。
- 点击放大、粘贴插入、图片下方段落输入、上传中保存校验、失败重试、8MB/压缩逻辑与图片 URL 契约保持不变。
- Node 测试：`tests/js/personal_note_images.test.cjs` 23 项通过；`tests/js/*.test.cjs` 239 项通过。
- pytest：`tests/test_personal_schedule_pages.py` 52 项通过；完整 `tests` 715 项通过、8 项跳过。

## 实际命令

```sh
node --test tests/js/personal_note_images.test.cjs
# 23 passed, 0 failed

node --test tests/js/*.test.cjs
# 239 passed, 0 failed

uv run pytest -q tests/test_personal_schedule_pages.py
# 52 passed, 1 warning

uv run pytest -q tests
# 715 passed, 8 skipped, 2 warnings in 223.33s

# 隔离服务（后台）
uv run python docs/tasks/20261224-web-note-image-jitter/serve_synthetic.py --port 8941

# 复现与修复后测量（Edge headless CDP）
node docs/tasks/20261224-web-note-image-jitter/repro.mjs --base http://127.0.0.1:8941 --event note-jitter --label before --scenario upload --out data/test-runtime/web-note-image-jitter/before-upload.json --shot-dir app/acceptance/2026-12-24/web-note-image-jitter --delay-ms 1500
node docs/tasks/20261224-web-note-image-jitter/repro.mjs --base http://127.0.0.1:8941 --event note-jitter --label before --scenario failure --out data/test-runtime/web-note-image-jitter/before-failure.json --shot-dir app/acceptance/2026-12-24/web-note-image-jitter --delay-ms 1200
node docs/tasks/20261224-web-note-image-jitter/repro.mjs --base http://127.0.0.1:8941 --event note-jitter --label after --scenario upload --out data/test-runtime/web-note-image-jitter/after-upload.json --shot-dir app/acceptance/2026-12-24/web-note-image-jitter --delay-ms 1500
node docs/tasks/20261224-web-note-image-jitter/repro.mjs --base http://127.0.0.1:8941 --event note-jitter --label after --scenario failure --out data/test-runtime/web-note-image-jitter/after-failure.json --shot-dir app/acceptance/2026-12-24/web-note-image-jitter --delay-ms 1200
node docs/tasks/20261224-web-note-image-jitter/repro.mjs --base http://127.0.0.1:8941 --event note-jitter --label after-tall --scenario upload --out data/test-runtime/web-note-image-jitter/after-tall-upload.json --shot-dir app/acceptance/2026-12-24/web-note-image-jitter --delay-ms 1200 --image 800x1200
node docs/tasks/20261224-web-note-image-jitter/repro.mjs --base http://127.0.0.1:8941 --event note-jitter --label after-small --scenario upload --out data/test-runtime/web-note-image-jitter/after-small-upload.json --shot-dir app/acceptance/2026-12-24/web-note-image-jitter --delay-ms 1200 --image 300x200
node docs/tasks/20261224-web-note-image-jitter/manifest.mjs
```

## 未验证项

- 未验证真实账号、生产部署、PostgreSQL 或对象存储；严格使用本地内存合成数据。
- 未验证 Firefox/Safari、真实浏览器缩放菜单/DPR/系统字体差异、触屏与屏幕阅读器；`ResizeObserver`、`width: fit-content` 与 `getComputedStyle` 按现代 Chromium 行为验证。
- 未在浏览器端到端验证 >512KB 且 >2560px 的大图压缩路径（合成 PNG 均小于 512KB，不触发压缩）；`prepareImageSize` 的 2560 边缩放、透明 PNG/JPEG 选择与 8MB 限制由 `tests/js/personal_note_images.test.cjs` 覆盖。
- 未验证带 EXIF 旋转的真实照片尺寸与 `createImageBitmap`/`<img>` 方向一致性；合成 PNG 无 EXIF。
- 未验证已保存备注中图片（从 note 加载）的首次加载占位：这类图片没有已知尺寸，仍按加载后的自然尺寸出现；本次修复针对“粘贴后在上方插入图片、在下方段落打字”的场景。
- 未修改 Android/Windows 文件；未提交、未推送。
