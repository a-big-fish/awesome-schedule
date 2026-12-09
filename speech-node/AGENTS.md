# SenseVoice sidecar 开发规范

先读 [根治理](../AGENTS.md)。本模块由 Shared 维护，FastAPI [SenseVoice 适配器](../app/service/sensevoice_speech_service.py) 是直接消费者。改动同时查看 [FastAPI 规范](../app/AGENTS.md) 和 [跨端架构](../governance/architecture.md)，验证默认语音路径与显式指定百度的路径。

使用 [安装和部署手册](README.md) 的 Node、sherpa-onnx 和模型校验方式。从本目录运行 `npm run check`；涉及音频协议时再启本地 sidecar 检查 `/health`，用合成音频验证转写、坏输入、超时和已配置的失败回退。默认监听回环地址，隔离端口并保持音频不落盘、不进日志。依赖变更同步维护 `package.json` 和 `package-lock.json`。模型、开发依赖和凭据由部署环境提供。
