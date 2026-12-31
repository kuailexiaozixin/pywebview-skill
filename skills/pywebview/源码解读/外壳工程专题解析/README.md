# 源码解读 · 外壳工程专题解析

> 面向在 pywebview 之上自建外壳的工程层，按「注入与导航生命周期 → 内置 HTTP 服务与本地资源 → 原生窗口能力与事件 → 设置、调试与冻结」的顺序展开。源码依据为 [`pywebview/webview/`](../../pywebview/webview/) 与随附官方文档，实测状态按真实窗口断言如实标注。

从 [外壳注入与导航生命周期](01-外壳注入与导航生命周期.md) 入手，理解 `inject_pywebview()`、`pywebviewready`、导航时 `_invalidate_js_api()` 撤销桥接与 `_cancel_load()` 回退的源码链路；接着读 [内置 HTTP 服务与本地资源](02-内置HTTP服务与本地资源.md)，掌握 `BottleServer.start_server()` 的 `common_path` 服务根、`_host_checked()` 的 Host 校验与 `_can_serve()` 的目录边界；再在 [原生窗口能力与事件](03-原生窗口能力与事件.md) 中按 `window.py` 与 `event.py` 核对库已封装的窗口方法、事件容器与下载模态框的替换处方；最后以 [设置、调试与冻结](04-设置调试与冻结.md) 收敛 `settings` 生效时机、调试端口与进程内 CDP 的边界及随包 PyInstaller hook。官方用法、安全模型与调试说明见 [Usage 指南](../../pywebview/docs/guide/usage.md)、[官方安全文档](../../pywebview/docs/guide/security.md) 与 [官方调试指南](../../pywebview/docs/guide/debugging.md)，本专题只记源码落点与实测约束。
