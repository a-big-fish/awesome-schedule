# Android 桌面快捷方式与日程组件验收

使用 Android 13 小米真机与独立的 `.acceptance` 调试包（versionCode 9040）。日程均为合成示例。

| 截图 | 说明 |
| --- | --- |
| [01-launcher-shortcuts.png](01-launcher-shortcuts.png) | 小米启动器实际长按菜单，裁掉其它桌面元素。 |
| [02-new-schedule-shortcut.png](02-new-schedule-shortcut.png) | 从长按菜单点击「新建日程」后的原生页面。 |
| [03-widget-today-redacted.png](03-widget-today-redacted.png) | 在真机运行验收入口，用应用的 Glance 组件布局生成 RemoteViews，预览「今天」和隐藏标题。 |
| [04-widget-week-titles.png](04-widget-week-titles.png) | 同一组件布局预览「未来 7 天」和显示标题。 |

快捷入口已在启动器注册，系统已发现组件接收器。打开应用内的添加入口后，当前小米启动器未弹出添加确认。桌面放置、从已放置组件打开配置、调整尺寸和后台更新仍未在系统桌面验收。

「今天日程」和「面经广场」的冷启动入口也在真机验证，分别进入日视图和面经广场。
