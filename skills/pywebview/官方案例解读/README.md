# 官方案例解读

> 官方 `pywebview/examples/` 最小示例按功能专题组织的机制级解读，共 8 篇，每篇聚焦单一主题。上游源码实现见 [源码解读](../源码解读/)，社区案例架构与深度机制见 [开源社区案例解读](../开源社区案例/开源社区案例解读/README.md)，工作流主线见 [SKILL.md](../SKILL.md)。

按「从最小可用到可分发」的顺序入手：

- **桥接与求值**：[01](01-桥接与求值.md) — JS↔Python 双向桥接的最小示例（`js_api`/`evaluate_js`/`run_js`/`state`/`expose`）、桥接就绪与 `pywebviewready`、暴露面与令牌纪律、求值限制与投递纪律。
- **窗口生命周期**：[02](02-窗口生命周期.md) — 窗口创建/关闭/事件系统、单实例与文件关联（`events.started` 的 `launch` 字典）、多标签取舍。
- **窗口几何与视觉控制**：[03](03-窗口几何与视觉控制.md) — 几何与外观、透明窗口、无边框拖拽区、Win32 Region 裁剪、首帧与加载遮罩。
- **内容与 DOM**：[04](04-内容与DOM.md) — 内容加载、Python 侧 DOM、`webview.settings` 全局设置与日志、document-start 注入式界面壳。
- **原生系统与交互能力**：[05](05-原生系统与交互能力.md) — pywebview 未直接封装、须在 OS/原生层自行补齐的能力：对话框与菜单、Cookie 与下载、系统托盘与原生外壳（多进程/热键/任务栏隐藏）、无障碍与交互差异。
- **进程内 CDP 调用**：[06](06-进程内CDP调用.md) — 在 pywebview 进程内经 WebView2 CDP（`CallDevToolsProtocolMethodAsync`）补全平台未实现能力的配方。
- **打包与冻结**：[07](07-打包与冻结.md) — PyInstaller 冻结态的后端收集、pythonnet 互操作、WebView2 运行时分发、资源路径与 `sys.frozen`、原生壳降级与入口加固、构建隔离与交付验收。
- **服务与完整项目**：[08](08-服务与完整项目.md) — 内置 HTTP 服务与 `flask_app`/`todos` 完整骨架、服务启动顺序与就绪门、长驻自动化壳。
