# pywebview 示例解读文档集（总索引）

本目录收录 8 个条目（7 个 pywebview 应用/框架 + 1 个驱动/验证**运行中**窗口的 AI 工具 [pywebview-mcp](../pywebview-mcp/)），覆盖 pywebview 从入门到高级的全部功能面。除 [PPX](../PPX/) 为**手工策展摘录**（其上游仓库内嵌恶意 dropper，仅取干净的 `ppx_py` 框架包、**不随** `../scripts/sync_upstream.py` 同步）外，其余均为上游完整快照（可 `../scripts/sync_upstream.py` 同步更新），保持应用可运行状态。

## 示例总览与逐篇解读

每个示例都有一篇独立的深度解读（即本目录 01–08，加 [00-共性模式](00-共性模式.md)）——从"架构总览、核心机制链（源码符号级）、设计思想与原则、pywebview API 精解、可借鉴实践、局限批判、文件索引"多维展开。按学习顺序阅读：

1. **[pywebview-react-boilerplate](01-react-boilerplate.md)** — 入门基准：最小双向通信闭环，`@set_interval` + state 同步 + React Hook 消费（`create_window(js_api)`、`events.loaded`）｜项目 [README](../pywebview-react-boilerplate/README.md)
2. **[WatermarkRemover-AI](02-watermark-remover-ai.md)** — 单窗口完整生命周期：隐藏起窗 → 模型异步准备 → AI 子进程 → 流式进度/日志推送 → 可取消 → 关窗清理｜项目 [README](../WatermarkRemover-AI/README.md)
3. **[AutoRewarder](03-autorewarder.md)** — 多窗口 + 关闭到托盘 + 窗口复用 + GUI/headless 双入口（`events.closing`→False、`webview.windows`）｜项目 [README](../AutoRewarder/README.md)
4. **[StellarHub](04-stellarhub.md)** — 生产级：三类窗口 + `evaluate_js` 有序防冻结引擎 + Win32/CoreWebView2 逃逸 + splash 跨进程 handoff + 单实例｜项目 [README](../StellarHub/README.md)
5. **[KLinePlayground](05-kline-playground.md)** — Flask 前后端分离（纯窗口壳）+ 健康门控 + WebView2 运行时离线分发｜项目 [README](../KLinePlayground/README.md)
6. **[littodoo](06-littodoo.md)** — 无边框置顶 widget + JSON 消息桥 + C# 原生 helper 扩展（pin/拖拖/外观）｜项目 [README](../littodoo/README.md)
7. **[PPX](07-ppx.md)** — 手工策展：把 pywebview 包成三平台客户端生成框架；单 RPC 门 + 命名空间注册 + async 适配 + OS 锁单实例（含上游 dropper 安全说明）
8. **[pywebview-mcp](08-pywebview-mcp.md)** — 唯一非应用条目：零改源码注入，从外部驱动/截图运行中窗口（HTTP 桥 + 渲染器 CDP 双通道）｜项目 [README](../pywebview-mcp/README.md)

> 快速选型：想看**最小可运行**读第 1 篇；想看**长任务 + 推送**读第 2 篇；**多窗口/托盘**读第 3 篇；**生产级线程安全与原生逃逸**读第 4 篇；**纯壳 + 后端分离**读第 5 篇；**widget + 原生扩展**读第 6 篇；**框架化/桥设计**读第 7 篇；**运行时验证工具**读第 8 篇。

