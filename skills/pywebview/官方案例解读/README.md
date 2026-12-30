# 官方案例解读

> 官方 `pywebview/examples/` 最小示例按功能专题组织的机制级解读，共 10 篇，每篇聚焦单一主题。上游源码实现见 [源码解读](../源码解读/)，社区案例架构与深度机制见 [开源社区案例解读](../开源社区案例/开源社区案例解读/README.md)，工作流主线见 [SKILL.md](../SKILL.md)。

按「从最小可用到可分发」的顺序入手：

- **桥接与求值**：[01](01-桥接与求值.md) — JS↔Python 双向桥接的最小示例（`js_api`/`evaluate_js`/`run_js`/`state`/`expose`）、桥接就绪与 `pywebviewready`、暴露面与令牌纪律、求值限制与投递纪律。
- **窗口生命周期**：[02](02-窗口生命周期.md) — 窗口创建/关闭/事件系统、单实例与文件关联（`events.started` 的 `launch` 字典）、多标签取舍。
- **窗口几何与视觉控制**：[03](03-窗口几何与视觉控制.md) — 几何与外观、透明窗口、无边框拖拽区、Win32 Region 裁剪、首帧与加载遮罩。
- **内容与 DOM**：[04](04-内容与DOM.md) — 内容加载、Python 侧 DOM、`webview.settings` 全局设置与日志、document-start 注入式界面壳。
- **原生对话框与数据**：[05](05-原生对话框与数据.md) — pywebview 已封装的原生对话框与菜单（`FileDialog`/`Menu`）、文件拖入、Cookie 与浏览数据清除（`clear_data`）、下载开关。
- **CDP 两条路线：进程内调用与远程调试端口**：[06](06-进程内CDP与远程调试端口.md) — 路线一进程内 `CallDevToolsProtocolMethodAsync`（不开端口）；路线二 `REMOTE_DEBUGGING_PORT` + Playwright `connect_over_cdp`（端点、origin 收敛与 `--remote-allow-origins` / `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`、线程纪律、对象生命周期、打包、6 层故障诊断、沙箱降级）。
- **打包与冻结**：[07](07-打包与冻结.md) — PyInstaller 冻结态的后端收集、pythonnet 互操作、WebView2 运行时分发、资源路径与 `sys.frozen`、原生壳降级与入口加固、构建隔离与交付验收、Android 打包（buildozer.spec）。
- **服务与就绪门**：[08](08-服务与就绪门.md) — 内置 HTTP 服务与 per-window server 隔离、自定义服务器与 `server`/`server_args` 注入机制、服务启动顺序与就绪门、长驻自动化壳。
- **完整项目骨架**：[09](09-完整项目骨架.md) — `flask_app/` 前后端分离（Flask app 直接作 `url=`、`verify_token` 装饰器、`gui_dir` 双路径）与 `todos/` serverless js_api 直调（`js_api=Api()`、内置 Bottle server 只服务静态文件）两种架构的选型判据与逐文件拆解。
- **系统外壳与未封装能力**：[10](10-系统外壳与未封装能力.md) — pywebview 未直接封装、须在 OS/原生层自行补齐的能力：系统托盘（零依赖 `Shell_NotifyIconW` 与第三方 `pystray` 两条路径）、任务栏隐藏、全局热键、多进程隔离（`multiprocess.py`）与无障碍差异。
