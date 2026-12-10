# Android 备注图片实服务验收

本轮通过 USB 读取 Redmi 13C 5G 上已安装应用的 APK 元数据和 DEX。现装 `1.4.0-alpha7.1330` 的 APK 没有备注图片请求路径和渲染组件。当前主线的渲染功能已在 `71f90f6` 加入。

从 Web 接口上传合成 PNG，保存包含图片前后两段文字的日程。使用独立包名登录隔离 FastAPI 和 PostgreSQL，确认预览和详情中的受保护图片请求均返回 200，Android 把像素内容显示在原位置。

- [Android 10 模拟器预览](01-emulator-preview.png)
- [Android 10 模拟器详情](02-emulator-detail.png)
- [Redmi 13C 5G 真机预览](03-usb-preview.png)
- [Redmi 13C 5G 真机详情](04-usb-detail.png)

真机通过 USB 反向端口访问隔离服务。系统取消直接 USB 安装后，通过系统文件界面安装独立 Debug 包。手机同时安装原应用和验收包。
