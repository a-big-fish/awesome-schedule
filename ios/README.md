# Awesome Schedule for iOS

当前处于 PRD 校准前的准备阶段。仓库已预留目录，尚无 Xcode 工程、可运行 Target 或安装包。开发前阅读 [iOS 规范](AGENTS.md)。

| 目录 | 用途 |
| --- | --- |
| [Sources](Sources/) | 应用源码，模块边界随需求确定 |
| [Resources](Resources/) | 图标、本地化和其他随包资源 |
| [Tests](Tests/) | 业务规则、数据与接口契约测试 |
| [UITests](UITests/) | 用户操作流程测试 |
| [acceptance](acceptance/README.md) | 模拟器、真机和跨端验收证据 |

## PRD 校准清单

| 需要确认 | 校准结果应包含 |
| --- | --- |
| 用户和核心场景 | 首版必须跑通的流程、暂缓功能、与现有端的差异 |
| 设备和系统 | iPhone 与 iPad 的支持范围、最低 iOS 版本、横竖屏要求 |
| 日程与数据 | 读写范围、离线行为、同步冲突、重复实例和图片的验收样例 |
| 系统能力 | 语音、通知、小组件等是否纳入首版，需要的权限和拒绝后的行为 |
| 工程与交付 | 技术选型、构建环境、测试设备、签名归属和分发渠道 |

收到 PRD 后，按条目列出用户操作、预期结果、依赖接口、异常场景和验收方法，标明已确认项与待决问题。工程建立后在本页补充实际工程路径、Scheme、构建和测试命令。

现有参考材料包括[跨端契约](../governance/architecture.md)、[移动端快照与变更通知](../app/controller/mobile_api_controller.py)和[日历投影样例](../tests/fixtures/calendar_projection_v1.json)。进展记录在 [iOS 日志](../logs/ios.md)。
