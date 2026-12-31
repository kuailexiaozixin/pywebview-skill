# 源码解读 · 多标签页专题解析

> pywebview 只提供窗口级 API，标签页由宿主自建。本专题按「窗口与导航基础 → 单窗虚拟标签与桥接授权 → 选型与实现边界」的顺序展开，源码依据为 [`pywebview/webview/`](../../pywebview/webview/) 与随附官方文档，实测状态按真实窗口断言如实标注。

从 [窗口与导航基础](01-窗口与导航基础.md) 入手，先确认 `create_window`/`start`/`windows` 的单窗口语义、多窗口承载标签时共享 `_js_api` 的实测依据与子窗创建时机，并划清 `on_new_window_request` 的外链分发与应用内标签的边界；再读 [单窗虚拟标签与桥接授权](02-单窗虚拟标签与桥接授权.md)，掌握 `load_url` 重建文档时的 UI 线程投递、document-start 注入不回补首屏、`pywebviewready` 就绪时序，以及 `js_api_auto_origin`/`_js_api_trusted_origins` 如何决定跨源切换后桥接是否可用；最后按 [选型与实现边界](03-选型与实现边界.md) 收敛两种载体、授权判据与超出 pywebview 封装的能力边界。官方用法与安全模型见 [Usage 指南](../../pywebview/docs/guide/usage.md)、[官方安全文档](../../pywebview/docs/guide/security.md) 与 [7.0 迁移说明](../../pywebview/docs/guide/migration.md)，本专题只记源码落点与实测约束。
