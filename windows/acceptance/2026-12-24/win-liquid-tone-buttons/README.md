# Windows 随身日程外观：液态玻璃「玻璃色调」改为横排三个按钮

基线 `67775d3`（`main`）。2026-12-24 实测，仅涉及 Windows 原生客户端。全部数据来自仓库自带的合成样式预设，临时设置目录在结束后删除；不读取真实账号、桌面或图片。

## 问题

随身日程「外观」面板和「设置与版本 → 桌面行为 → 随身日程外观」里的「玻璃色调」是一个下拉框（默认显示「柔光浅色」）。三个色调是并列的单选，下拉框既多一次点击，也看不出当前有哪几个选项，用户反馈太丑。

## 方法

`Desktop/PortableAppearanceEditor.cs` 的 `AddPortableLiquidToneControl` 把 `ComboBox` 换成横排三个 `RadioButton`，值仍为 `light` / `dark` / `natural`：

- **布局**：保留「玻璃色调」标签和整行；行改为 `Grid`，标签占 `Auto` 列，三个按钮各占一列 `*`，因此等宽、横排、不换行；按钮统一右外边距 4，行宽随面板宽度伸缩。
- **选中态**：选中按钮为蓝色主按钮（`#285DDD` 底、白字、蓝色边框），未选中为白底、`#DCE3ED` 边框、`#263650` 文字；悬停、按下、键盘焦点、禁用态在按钮模板里补齐，选中按钮获得焦点时用深蓝边框（`#16347A`）区分。
- **行为**：点击按钮触发 `Checked`，写入 `SurfaceTone`、`SavePreferences()`、`ApplyPortableAppearance()`，与旧下拉框完全一致；保存失败回滚偏好；重复点击已选中的色调保持选中。非液态玻璃样式仍隐藏整行。
- **无障碍**：三个按钮是同一父级下的单选组，Tab 可聚焦、方向键切换；`AutomationProperties.Name` 为「玻璃色调：柔光浅色 / 深色 / 自然透色」，选中项 `ItemStatus` 为「当前色调」，单选状态由 WPF 原生 `RadioButton` 暴露。
- 未改液态玻璃的其他光学参数、文字自适应开关、预设切换、保存/读取逻辑。

## 自动回归

- `dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release`：0 错误，3 个既有警告。
- `dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release`：**683 项通过**（与基线相同）。

## 真实 WPF 控件合成验收

`Program.cs` 加载真实 `App.xaml` 资源，通过生产入口 `TogglePortableAppearance` 和 `AddPortablePreferences` 构建真实外观面板与设置页，使用真实 `Window`、`RadioButton`、`CheckBox`、`Slider`、`ComboBox` 等控件，在离屏窗口里布局、点击并渲染。共 **60 项通过**。

覆盖：

- 色调行只有三个按钮、没有下拉框；标签与顺序为「柔光浅色 / 深色 / 自然透色」。
- 默认选中「柔光浅色」；选中按钮蓝色主按钮、白字，未选中白底次要按钮。
- 点击「深色」「自然透色」：偏好、磁盘 JSON、界面选中态同步更新，并触发 `ApplyPortableAppearance`；其他液态玻璃光学参数与文字自适应开关不变；再次点击已选中的色调保持选中。
- 无障碍名称、`ItemStatus`、Tab 停靠点、同一单选组。
- 620px 默认面板、420px 最窄随身日程窗口、640px 设置页三种宽度下：按钮等宽、同一行、不重叠、不超出面板。
- 非液态玻璃样式隐藏整行，切回液态玻璃后恢复。

| 截图 | 内容 |
| --- | --- |
| [01-tone-light.png](01-tone-light.png) | 默认 620px 面板：「柔光浅色」选中 |
| [02-tone-dark.png](02-tone-dark.png) | 点击「深色」后 |
| [03-tone-natural.png](03-tone-natural.png) | 点击「自然透色」后 |
| [04-narrow-420.png](04-narrow-420.png) | 420px 最窄面板：三个按钮仍等宽横排、不溢出 |
| [05-settings-panel.png](05-settings-panel.png) | 设置页「随身日程外观」复用同一控件 |

复现命令（从仓库根运行，使用仓库内便携 SDK）：

~~~powershell
$root = (Resolve-Path windows/.tools/dotnet).Path
$env:DOTNET_ROOT = $root
$env:DOTNET_MULTILEVEL_LOOKUP = '0'
& "$root/dotnet.exe" run --project windows/acceptance/2026-12-24/win-liquid-tone-buttons/VisualAcceptance.csproj -c Release -p:NuGetAudit=false -- windows/acceptance/2026-12-24/win-liquid-tone-buttons
~~~

## 未验证项

- 未在真实桌面会话抓屏；本验收是离屏 `RenderTargetBitmap` 真实控件渲染，不是真实屏幕截图。
- 未用真实鼠标点击和真实键盘 Tab/方向键走查焦点顺序与焦点环观感（用生产 `OnClick` 路径、命中布局和 `Focusable`/`IsTabStop` 验证）。
- 未验证 DPI/多显示器、真实透明液态玻璃窗口上的面板观感、真实账号与本地设置目录。
- 未发布安装包，未改版本号，未提交/推送。
