# 源码解读

> 上游 `pywebview/webview/` 源码的模块地图、运行时不变式与诊断表，以及 WebView2 / Android WebView 官方文档（厂商平台文档，区别于 pywebview 库文档）的运用指南，共 3 篇顶层总纲；API 逐层解析（公开 API → 桥接层 → **8 个平台后端**（Windows WebView2×2 / WinUI3 / macOS WebKit2 / Linux WebKitGTK / Qt / Android）→ JS 注入层 → 测试专题）统一收纳在 [API专题解析](API专题解析/)，测试套件的逐文件断言拆解与外部质检收纳在 [测试专题解析](测试专题解析/)。官方最小示例的功能解读见 [官方案例解读](../官方案例解读/README.md)，社区案例架构见 [开源社区案例解读](../开源社区案例/开源社区案例解读/README.md)，工作流主线见 [SKILL.md](../SKILL.md)。

- **模块地图与行为路由**：[01](01-模块地图与行为路由.md) — 公开 API 层、核心类、JS 注入层、DOM 子包、平台后端与辅助模块的「行为 → 实现文件」定位表，附调用链总览（链接 API专题解析各篇）。
- **不变式与诊断表**：[02](02-不变式与诊断表.md) — 库正确运行的前提约束（主线程/初始化顺序、JS 注入、事件与 handler、桥接来源、原生能力边界、Win32 几何），以及按现象定位根因的异常诊断表。
- **WebView2 / Android WebView 官方文档运用指南**：[03](03-WebView2与AndroidWebView官方文档运用指南.md) — 根目录 `docs/` 两套厂商平台文档（微软 WebView2 Runtime 与 Android WebView）的运用指南：场景 → 官方文档 → pywebview 源码对接点映射、`release-notes/` 与 `reference/` 未引用资产的收编入口、v159 沙箱已知问题与 [02](02-不变式与诊断表.md) 诊断表的互证。
- **API 专题解析**：[API专题解析](API专题解析/) — 16 篇逐层源码解析：01-09 公开 API 与桥接层（start/create_window/Window 方法群/evaluate_js·run_js/expose·JS 桥/三重令牌/event/state/DOM），10-16 平台后端与底层（10 Windows·WebView2·WinForms、11 Android·jnius、12 JS 注入层与模板插值、13 macOS·WebKit2(Cocoa)、14 Linux·WebKitGTK、15 Qt·QWebEngine、16 WinUI3·Windows App SDK）。每篇引用真实源码行号。
- **测试专题解析**：[00-19](测试专题解析/) — 00 体系总览与断言口径速查（含取代原顶层「测试套件断言」总表）、01-16 逐测试文件深解、17 实机 smoke、18 Android 真机、19 外部窗口质检与截图首帧。每篇均按真实源码逐层解析。
