# 随身日程时间网格文字避让

采用独立的 WPF HwndSource 合成窗口与 RenderTargetBitmap，使用现有 PortableGlyphText 字形渲染及真实 Border 网格线。窗口置于屏幕之外，未读取个人桌面、未登录、未访问网络。两张 PNG 是同一实测合成控件的原始 WPF 渲染结果。

- grid-before.png：规则线位于文字笔画中间，原始绘制方式。
- grid-after.png：启用 PortableTimelineInkClip 后，按已排版字形墨迹边界外扩 1.25 DIP 剪除规则线所在区域。透明 Canvas 保持原背景，未添加填充遮罩。
- 配套自动检查验证几何合并、全覆盖、分数 DIP、真实控件布局变化、规则线位置及命中区域保持、材质模式清除剪裁。独立合成验收共 12 项断言通过。

验收仅针对真实 WPF 控件及合成内容，未执行多屏实物混合 DPI、锁定穿透、真实桌面视频或系统高对比度人工观察。
