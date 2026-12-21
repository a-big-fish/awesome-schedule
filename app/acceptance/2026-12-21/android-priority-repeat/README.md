# Android 日历色彩与重复任务左右布局验收

Redmi 真机独立 acceptance 包，合成日程 calendar-repeat-layout。
同一时段临期普通任务在左侧，重复任务采用中性底色贴右侧，UI 树边界分别为 [123,394][315,1448] 和 [556,394][720,1448]。
Debug、lintDebug 和 CalendarLayoutTest 检查通过。该截图未包含真实日程。
