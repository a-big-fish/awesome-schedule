# Android 桌面组件三档布局验收

Android 13 小米真机，独立验收包 versionCode 9043。截图使用合成日程。

| 截图 | 验收内容 |
| --- | --- |
| [01-compact.png](01-compact.png) | 64dp 紧凑档，显示最高优先级的 17:00 面试。 |
| [02-calendar.png](02-calendar.png) | 228dp 中档，显示事件时间段与对应的时间条。 |
| [03-todos.png](03-todos.png) | 228dp 中档切到待办，显示当天未完成的待办。 |
| [04-expanded.png](04-expanded.png) | 400dp 大档，显示完整示例日程、待办及语音入口。 |
| [05-guest-calendar.png](05-guest-calendar.png) | 未登录的原生日视图，包含重叠事件和全天重复的「要开心！」。 |
| [06-my-widget-entry.png](06-my-widget-entry.png) | 「我的」页的添加按钮、桌面组件列表和调整尺寸说明。 |

前四张为同一个 Glance 组件布局生成的真机 RemoteViews 预览。预览环境不承载启动器滚动集合，实际组件使用可滚动列表。
使用设备验证了语音入口的跳转动作，可进入带悬浮麦克风的新建日程页。

当前小米启动器仍未弹出固定组件确认。系统桌面的放置、拖动改尺寸和组件内模式切换尚未完成实机验收。
