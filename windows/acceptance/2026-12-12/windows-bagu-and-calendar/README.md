# Windows 原生八股与日程验收

2026-12-12 在 Windows 上运行原生 WPF 窗口。题卡、日程、账号及 HTTP 环境均使用隔离的合成数据，未写入线上账号。

- 八股广场连接隔离 FastAPI 与 PostgreSQL。随机首批 20 张后继续浏览至第 21 张。已到期的红黑树与 AVL 树题可打开答案并选择四档评级，提交「记住了」后退出到期队列。「我的收藏」显示本次收藏。模拟列表接口返回 503 时，仍可从本机缓存显示题面与答案。 [随机刷题](01-random.png) · [到期复习](02-due-ratings.png) · [离线答案](03-offline-answer.png)
- 在 759 DIP 时间轴中验证，单卡宽 360 DIP、重叠双卡各宽 339 DIP。日程高度仍对应起止时间。 [半屏日视图](01-calendar-half-screen.png)
- 随身日程锁定或悬停临时交互时隐藏新增入口，完全解锁后显示。隐藏主窗口时保留未保存保护，最小化后点击恢复到原生编辑器，按浮窗 12-12 预填 08:30–18:00。主日历仍选 12-19。 [解锁](02-portable-unlocked.png) · [锁定](03-portable-locked.png) · [原生编辑器](04-native-editor.png)

服务端隔离 PostgreSQL 全量测试 626 项通过，Windows NativeChecks 284 项通过。Release 编译通过，当前工程有三条既有编译警告。
