# Android 更新红点验收

2026 年 12 月 3 日在小米 23124RN87C（Android 13，USB）安装独立验收包 9033。使用本机模拟更新清单，在版本 9033 和 9034 之间切换，验收只检查提示状态。

| 步骤 | 结果 |
| --- | --- |
| 从日程表启动，更新源返回新版 | [底栏「我的」出现红点](01-calendar-update-badge.png)。 |
| 打开「我的」 | [版本号、「检查更新」和底栏同时展示红点](02-account-update-badges.png)。 |
| 更新源返回当前版本，点「检查更新」 | [显示「当前已是最新版本」，红点全部隐藏](03-current-version-no-badges.png)。 |
| 更新源再次返回新版，点「检查更新」 | [显示新版信息，红点同时恢复](04-manual-refresh-update-badges.png)。 |

Android Debug APK 构建成功，后端测试 441 项通过，1 项跳过。
