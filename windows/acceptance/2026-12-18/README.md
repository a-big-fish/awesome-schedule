# 随身日程重叠日程自适应缩放验收

本轮处理反馈：随身日程在缩放场景下，超出可展示区域的重叠日程会被隐藏；改为先按可用宽度等比缩小每条日程的列宽与文字，只有缩到最小可读宽度仍放不下时才折叠到「另有 N 项重叠」。

同日的随身日程三场景、纯离线模式与设置页改版验收见 [win-scenes-settings](win-scenes-settings/README.md)。

> 隐私说明：原截图背景含真实终端目录，已从当前版本移除；列宽与折叠策略由下方文字和 NativeChecks 覆盖。

## 环境

- Windows 11、1920×1080 主屏（100% 缩放）、Release 构建。
- 构建：`dotnet build windows/AwesomeInterview.NativeDemo/AwesomeInterview.NativeDemo.csproj -c Release` 通过。
- 检查：`dotnet run --project windows/AwesomeInterview.NativeChecks/... -c Release` 395 项通过（新增 4 项列宽策略检查）。

## 改动

- `PortableTimelineLayout.Lanes(available, laneCount, gap, minWidth, maxWidth)`：先计算所有列等分后的宽度；`>= 48` 时全部显示，`< 48` 时按最小宽度计算可显示列数，其余折叠。
- `PortableSchedule.Fit()` 使用该策略：列宽不再固定按 100px 计算，而是随窗口宽度自适应；同时按 `width / 100` 缩放标题字号（最小 8）、时间字号（最小 7）和卡片内边距（最小 0.5 倍），窄列下标题仍可读。
- 列宽上限仍为 180，单列时不会无限拉宽。

## 验证

- 420×339（最小宽度）：5 条重叠日程全部显示，列宽约 57px，标题与时间缩小后仍可读（原截图已移除）。
- 620×540：同一组日程列宽约 84px，全部显示（原截图已移除）。
- 新增 NativeChecks：窄窗口先缩列再隐藏、宽窗口全部显示、列宽上限 180、单列保持上限。

## 未验证

- 超过 6 条重叠、缩到最小宽度仍放不下的折叠提示未在真机截图验证（逻辑由 NativeChecks 覆盖）。
- 多显示器、混合 DPI 下的缩放未验证。
