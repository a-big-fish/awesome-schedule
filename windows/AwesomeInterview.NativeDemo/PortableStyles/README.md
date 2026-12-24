# 随身日程样式

在主窗口的「设置与版本 → 随身日程外观」点击「打开目录」。用记事本编辑或复制一个 JSON 文件，保存后在设置里选择该样式并点「重新读取」。也可用「导入 JSON」复制并立即应用外部文件，或用「导出 JSON」保存当前外观及透明度调整。应用后，设置会保存到当前 Windows 用户。

示例文件为 `solid.json`（默认实色）、`soft-silhouette.json`、`clear-outline.json`、`frosted-glass.json`、`minimal-dark.json`（极简深色）和 `liquid-glass.json`（液态玻璃，Liquid Glass）。复制时请换一个文件名，并把 `Name` 改为想在应用中看到的名称。格式支持 UTF-8、行注释和末尾逗号。

| 字段 | 含义 |
| --- | --- |
| `Version` | 格式版本，填 `1` |
| `Name` | 样式名称，1–40 字符 |
| `OverallTransparency`、`TextTransparency` | 整体和字体透明度，0–90 的整数 |
| `BackgroundTransparency`、`BorderTransparency` | 底色和普通描边透明度，0–100 的整数 |
| `Style.TextColor`、`Style.MutedTextColor` | 正文和次要文字的基础色。启用文字自适应时可以调整实际字色 |
| `Style.AccentColor` | 时间数字、时间线和选中按钮强调色 |
| `Style.SectionColor`、`Style.EventColor`、`Style.OutlineColor` | 区块底色、未完成日程卡片底色和描边色。底色透明度为 100 时底色不可见 |
| `Style.FillWindow` | `true` 时将底色铺到整个组件，省略时只给各区块上底色 |
| `Style.AdaptiveText` | 独立文字模块。true 为启用逐字形自适应，false 为固定文字色。省略时液态玻璃关闭，其他旧风格保持启用。外观面板可即时启停。 |
| `Style.Material` | 可选显式材质类型。`none` 为无玻璃材质，`local-frosted-glass` 为局部磨砂，`liquid-glass` 为整窗液态玻璃。省略时保留原有按磨砂强度选择材质的兼容行为。 |
| `Style.GlassStrength` | 局部磨砂强度，0–85 的整数。设为 0 可关闭 |
| `Style.GlassRadius` | 磨砂平滑半径，2–22 DIP |
| `Style.GlassFeather` | 磨砂在文字周围的扩展和渐隐距离，3–24 DIP |
| `Style.GlassTone` | `dark` 为深玻璃白字，`light` 为浅玻璃黑字，`auto` 按整块玻璃的背景明度选择。内置磨砂预设选 `auto`，自定义文件省略此项时为 `dark` |
| `Style.GlassRefraction` | 边缘最大取样偏移，0–12 DIP。设为 0 可关闭折射，省略时为 6 |

颜色用 `#RRGGBB`。整个 `Style` 可省略，省略的颜色沿用内置色，磨砂参数默认依次为 0、8、10。旧样式可继续把 `GlassStrength` 设为大于 0 启用局部磨砂。显式 `local-frosted-glass` 需要大于 0 的磨砂强度，显式 `none` 需要磨砂强度为 0。四个透明度字段要保留。

## 液态玻璃

液态玻璃的光学设置独立放在 `Style.LiquidGlass` 对象，只在 `Style.Material` 等于 `liquid-glass` 时启用。该材质要求 `GlassStrength` 为 0 且 `FillWindow` 为 false，以免重复铺设整窗实色或局部磨砂。旧的磨砂半径、羽化、色调和折射字段均保留原有含义。

液态玻璃的窗体纹理 Alpha 由 `SurfaceOpacity` 控制。底色透明度则继续控制日程卡片等区块着色，两者独立。内置风格保留 12% 的卡片底色不透明度和完整的字体不透明度。内置液态玻璃默认更强的 24 DIP 柔化、0.82 纹理 Alpha、light 色调及关闭文字自适应。旧配置省略光学字段时仍使用下表的兼容默认值。

| `Style.LiquidGlass` 字段 | 默认值 | 范围与含义 |
| --- | ---: | --- |
| `BlurRadius` | 16 | 2–32 DIP，背景柔化半径 |
| `TintMix` | 0.14 | 0–0.30，纹理中性色调混合比例 |
| `Chroma` | 1.0 | 0.85–1.15，背景色度保留系数 |
| `SurfaceOpacity` | 0.78 | 0.08–0.84，整窗玻璃 Alpha 上限 |
| `CornerRadius` | 24 | 10–32 DIP，窗体圆角 |
| `EdgeRange` | 8 | 2–16 DIP，边缘光学效果范围 |
| `Refraction` | 3 | 0–5 DIP，边缘折射最大偏移 |
| `HighlightWidth` | 1.1 | 0.5–3 DIP，主高光宽度 |
| `HighlightOpacity` | 0.32 | 0–0.42，方向性高光 Alpha |
| `SurfaceTone` | natural | light 为浅色柔光和固定深色默认字，dark 为深色柔光和固定浅色默认字，natural 保留背景明暗。可通过外观面板切换。显式 TextColor 等字段可覆盖默认字色。 |

可复制 JSON 修改上述参数。省略液态玻璃对象或其中任一字段时使用默认值。无须运行独立的样式工具。

## 模块组合

文字自适应独立于材质选择，可与任意风格组合。关闭后，实色和清透等无需材质采样的风格停止文字读屏，液态玻璃仍采样整窗背景，局部磨砂仍绘制原有局部材质。当前选择保存在本机偏好，导出 JSON 可将组合保存为独立风格。重新应用某个预设会使用它自身的模块配置。

液态玻璃光学参考 [Glass-HQ/liquid-glass](https://github.com/Glass-HQ/liquid-glass) 的独立背景材质及 light/dark 外观、前景内容分层设计。WPF 保留现有桌面捕获与后台合成实现；无需引入 Web 渲染器。
