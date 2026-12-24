# 随身日程 · 液态玻璃验收（2026-12-24）

Windows WPF / .NET 10。应用采用本地隔离目录及合成任务，验收程序创建真实桌面窗口和可控背景，经 DWM 合成后使用 GDI 截取指定合成区域。所有 PNG 均为实际运行截图，背景为验收程序绘制的色块、模拟网页及代码文字。无网络请求或真实账号数据。

## 设计与实现

- 独立预设 `liquid-glass.json`，通过 `Style.Material` 区分无材质、局部磨砂和液态玻璃；历史 JSON 隐式材质仍按历史逻辑读取，原有五种预设及磨砂光学参数语义保留。
- 全窗口共享有色彩空间变化的圆角光学纹理。利用有符号距离、边缘法线及左上环境光生成折射、方向高光和轻微暗部。窗口中心没有折射。
- 独立操作按钮采用轻量胶囊，边缘方向高光及克制 Hover/Pressed 状态；事件按实际完整时间矩形进行低强度着色，保留事件颜色、完成及强调色。内容区块底色透明度上限 3.5%，避免割裂整体。
- 复用逐字形簇前景对比度模块。以最终合成的玻璃及上方控件色为输入，使用原有对比度历史、稳定性及字形描边机制；液态玻璃不启用局部文字玻璃底片。
- 继承既有采样调度及指数退避（变化时 1 秒，稳定后 2 秒），单轮共享背景采样，后台反解、重建、三轮可分离 box blur、光学计算。UI 提交冻结纹理和字形画笔，提交前检查 revision、位置、遮挡及布局有效性。

## 参数

完整参数、校验范围及 JSON 示例见 [PortableStyles/README.md](../../../AwesomeInterview.NativeDemo/PortableStyles/README.md)。

| 参数 | 内置值 |
|---|---:|
| 背景柔化 | 16 DIP，复杂度自适应 |
| 中性色调混合 | 0.14 |
| 色度保留 | 1.0 |
| 纹理 Alpha | 0.78，复杂区与边缘最高 0.84 |
| 浮窗圆角 | 24 DIP |
| 边缘作用范围 | 8 DIP |
| 折射最大偏移 | 3 DIP |
| 主高光宽度 | 1.1 DIP |
| 方向高光 Alpha | 0.32 |

采样按约 3 个物理像素规划格点，最大 256 边长/40,000 点；纹理按约 1.4 DIP 规划，最大 512 边长/180,000 像素。临时重建及模糊缓冲复用 ArrayPool。静止比较对量化误差设容差，平均最大通道差不超过 2.5，通道差超过 6 的点占有效采样不超过 5% 时复用原帧。

## 自身采样反馈

实际运行 WPF 透明层窗口，GDI SourceCopy 获取的是已合成桌面。原始底窗 RGB=(23,153,219)，覆盖窗口后读回 RGB=(176,75,99)。对该透明窗调用 WDA_EXCLUDEFROMCAPTURE 返回 false。因而采用实测可行的下一条路径。

1. 从 WPF 当前视觉树获取 Pbgra32 自身贡献，按相同物理位置从桌面分带读取 GDI 像素。
2. 每通道按 `raw = (observed - premultiplied) / (1-alpha)` 反解。拒绝 Alpha 超过 229、预乘值异常、合成不相容、被其他窗口遮挡的像素。有效覆盖率不足 45% 时使用低成本透明底色。
3. 缺失点使用当前有效邻域重建。旧帧仅参与静止检测，不作为缺失原始像素填充值。
4. 实际两底窗受控测试共 12 帧、48 个测点，叠加 Alpha 175–219，跨窗口改变底色并移动覆盖窗。反解最大通道误差 4，平均各点最大通道误差 2.17。全程无周期隐藏窗口。
5. 4,194,304 物理像素的自身采样快照上限。复用未变化的快照；风格、位置及视觉 revision 变化时释放/失效。极高 DPI 或大到无法快照、遮挡过多、捕获异常时采用低成本透明回退。

## 构建、性能与验收

Release 构建通过，原生检查 675 项通过。渲染器基准（620×540 DIP；206×180 采样、442×385 纹理）交替更改背景的中位数 12.101 ms、约 795,546 B 分配；静止路径 0.132 ms、0 B 分配。此数字测量纯光学渲染器，桌面采样及 WPF 快照/渲染另有开销。

| 场景 | 结果 |
|---|---|
| 暖色夕阳与蓝天（合成色块） | 真实浮窗截图 |
| 高饱和花卉色调（合成色块） | 真实浮窗截图，810×600 缩放后采样有效 |
| 白背景密集文字、深色代码 | 真实浮窗截图，玻璃大面积保留整体明暗，底层文字仍有少量透出 |
| 背景动态切换 | 色块及文字背景切换，新的真实帧成功提交 |
| 背景跨窗口和覆盖窗移动 | 反解探针通过 |
| 第二显示器 | 真实窗口移动至副屏，DPI 144，帧提交成功。截图可控区检测未通过，跳过该截图 |
| 鼠标穿透 | 锁定后实际 HWND 的 WS_EX_TRANSPARENT 为 true，随后解锁 |
| 时间表、今日清单（含任务）、本周打卡 | 真实运行截图 |
| 静止纹理 | 4.6 秒前后同一帧实例，重建通道平均差 0 |
| 原有风格切换 | 五种旧风格轮换时液态纹理对象全部清除，重新切到液态玻璃成功恢复 |

局限：当前透明 WPF 窗口仍有少量未经模糊的底层透射，所以密集文字背景尚可看到淡淡的原始文字。额外 60 秒静置测试两次遇到其他窗口覆盖受控背景区域，验收程序停止采图，未取得有效长时数据。对高速视频、真实自然照片、跨显示器边界的单窗以及数小时长期资源变化尚无完整实测数据。未单独测 GPU 功耗/显存。高对比度系统模式沿用系统背景色。无可用采样时采用透明轻色表面。

## 截图

- [暖色时间表](01-sunset-timeline.png)
- [静止背景复测](01b-sunset-stationary.png)
- [蓝天时间表](02-sky-timeline.png)
- [白色文字背景 · 今日清单](03-today-white.png)
- [深色代码背景 · 本周打卡](04-week-code.png)
- [花卉色背景 · 缩放](05-floral-resized.png)

## 可复测入口

从仓库根目录执行，真实桌面验收会临时弹出隔离的合成背景和随身日程窗口。输出目录需指定在临时位置。

~~~powershell
dotnet run --project windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj -c Release
dotnet run --project windows/acceptance/2026-12-24/portable-liquid-glass/capture-probe/Probe.csproj -c Release
dotnet run --project windows/acceptance/2026-12-24/portable-liquid-glass/live/LiveAcceptance.csproj -c Release -- "$env:TEMP/liquid-accept-screenshots"
~~~

## 文件清单

- `windows/AwesomeInterview.NativeChecks/AwesomeInterview.NativeChecks.csproj`
- `windows/AwesomeInterview.NativeChecks/PortableAppearancePresetChecks.cs`
- `windows/AwesomeInterview.NativeChecks/PortableLiquidBackdropRecoveryChecks.cs`
- `windows/AwesomeInterview.NativeChecks/PortableLiquidGlassChecks.cs`
- `windows/AwesomeInterview.NativeChecks/Program.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/DesktopPreferences.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableAppearance.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableAppearanceEditor.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableAppearancePreset.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableBackdropSamples.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableContrast.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableLiquidBackdropRecovery.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableLiquidGlass.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableLiquidPresentation.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableSchedule.cs`
- `windows/AwesomeInterview.NativeDemo/Desktop/PortableStyle.cs`
- `windows/AwesomeInterview.NativeDemo/PortableStyles/README.md`
- `windows/AwesomeInterview.NativeDemo/PortableStyles/liquid-glass.json`

另含本目录验收程序、真实截图及 Windows 开发日志。
