# 源码解读 · 运行时注入专题解析

> 按 pywebview 运行时子系统与宿主侧原生能力组织：从 [文档注入与导航生命周期](01-文档注入与导航生命周期.md) 理解 `inject_pywebview()`、`pywebviewready`、导航时 `_invalidate_js_api()` 撤销桥接与 `_cancel_load()` 回退，到 [内置 HTTP 服务与本地资源](02-内置HTTP服务与本地资源.md) 掌握 `BottleServer.start_server()` 的 `common_path` 服务根、`_host_checked()` 的 Host 校验与 `_can_serve()` 的目录边界，再到 [WebView2 原生系统能力](03-WebView2原生系统能力.md) 核对截图、打印、PDF、MHTML、站点数据清理与内存挂起等宿主侧扩展。窗口与事件见 [窗口与事件专题解析](../窗口与事件专题解析/README.md)，设置与调试见 [设置、调试与冻结](../API专题解析/17-设置、调试与冻结.md)。
