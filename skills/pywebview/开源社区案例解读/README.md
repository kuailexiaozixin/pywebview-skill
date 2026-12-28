# pywebview 示例解读文档集（总索引 + 共性模式）

> 本篇是解读文档集的入口：前半部分是 9 个条目的**总索引与学习路径**，后半部分是**共性模式**（按功能面索引、线程模型、桥接 4 模式、架构原则、健壮性、打包部署、配置/单实例/异常传播等横切主题）。每个条目的**机制级深度展开**在 01–09 各篇。

## 第一部分：总索引与学习路径

本目录收录 pywebview 应用/框架与驱动**运行中**窗口的 AI 工具 [pywebview-mcp](../开源社区案例/pywebview-mcp/) 的解读，覆盖 pywebview 从入门到高级的全部功能面。除 [PPX](../开源社区案例/PPX/) 为**手工策展摘录**（其上游仓库内嵌恶意 dropper，仅取干净的 `ppx_py` 框架包、**不随** `../scripts/sync_upstream.py` 同步）外，其余均为上游完整快照（可 `../scripts/sync_upstream.py` 同步更新），保持应用可运行状态。

## 示例总览与逐篇解读

每个示例都有一篇独立的深度解读（即本目录 01–08）——从"架构总览、核心机制链（源码符号级）、设计思想与原则、pywebview API 精解、可借鉴实践、局限批判、文件索引"多维展开；共性模式见[本篇第二部分](#第二部分共性模式与横切主题)。按学习顺序阅读：

1. **[pywebview-react-boilerplate](01-react-boilerplate.md)** — 入门基准：最小双向通信闭环，`@set_interval` + state 同步 + React Hook 消费（`create_window(js_api)`、`events.loaded`）｜项目 [README](../开源社区案例/pywebview-react-boilerplate/README.md)
2. **[WatermarkRemover-AI](02-watermark-remover-ai.md)** — 单窗口完整生命周期：隐藏起窗 → 模型异步准备 → AI 子进程 → 流式进度/日志推送 → 可取消 → 关窗清理｜项目 [README](../开源社区案例/WatermarkRemover-AI/README.md)
3. **[AutoRewarder](03-autorewarder.md)** — 多窗口 + 关闭到托盘 + 窗口复用 + GUI/headless 双入口（`events.closing`→False、`webview.windows`）｜项目 [README](../开源社区案例/AutoRewarder/README.md)
4. **[StellarHub](04-stellarhub.md)** — 生产级：三类窗口 + `evaluate_js` 有序防冻结引擎 + Win32/CoreWebView2 逃逸 + splash 跨进程 handoff + 单实例｜项目 [README](../开源社区案例/StellarHub/README.md)
5. **[KLinePlayground](05-kline-playground.md)** — Flask 前后端分离（纯窗口壳）+ 健康门控 + WebView2 运行时离线分发｜项目 [README](../开源社区案例/KLinePlayground/README.md)
6. **[littodoo](06-littodoo.md)** — 无边框置顶 widget + JSON 消息桥 + C# 原生 helper 扩展（pin/拖拖/外观）｜项目 [README](../开源社区案例/littodoo/README.md)
7. **[PPX](07-ppx.md)** — 手工策展：把 pywebview 包成三平台客户端生成框架；单 RPC 门 + 命名空间注册 + async 适配 + OS 锁单实例（含上游 dropper 安全说明）
8. **[pywebview-mcp](08-pywebview-mcp.md)** — 唯一非应用条目：零改源码注入，从外部驱动/截图运行中窗口（HTTP 桥 + 渲染器 CDP 双通道）｜项目 [README](../开源社区案例/pywebview-mcp/README.md)
9. **[内置 Playwright 自指自动化](09-内置Playwright自指自动化.md)** — 跨三技能专题：Playwright 套 pywebview 壳 + PyInstaller/Inno 打包后，内置 Playwright 经 CDP 驱动宿主自身（通道/端点/打包三问 + 实测 + 实施工作流）

> 快速选型：想看**最小可运行**读第 1 篇；想看**长任务 + 推送**读第 2 篇；**多窗口/托盘**读第 3 篇；**生产级线程安全与原生逃逸**读第 4 篇；**纯壳 + 后端分离**读第 5 篇；**widget + 原生扩展**读第 6 篇；**框架化/桥设计**读第 7 篇；**运行时验证工具**读第 8 篇；**内置 Playwright 自指自动化宿主（含打包分发）**读第 9 篇。



---

## 第二部分：共性模式与横切主题

> 以下把各 pywebview 示例中反复出现的 API 用法与横切主题集中成速查地图，机制级展开见 01–08 各篇（第 9 篇是跨三技能的自指自动化专题、不在此列）。

> 本篇把各 pywebview 示例中反复出现的 **API 用法（按功能面索引）** 与 **横切主题**（线程模型、桥接 4 模式、健壮性、打包部署、架构原则、配置/单实例/异常传播）集中成一篇，是 [解读文档集总索引](README.md) 的配套速查。每个主题的**机制级深度展开**在各项目篇（01–08）里，本篇给的是「哪个示例的哪个文件展示了它」的横切地图。

## 按功能面索引

以下按 pywebview 核心 API 分类，列出每个示例中**具体在哪个文件的哪个函数/类**展示了该功能（更完整的机制解释见 01–08 各篇）。

### 窗口创建 `webview.create_window`

| 参数 | 示例位置 |
|---|---|
| `title, url` (基本) | [pywebview-react-boilerplate/src/index.py](../开源社区案例/pywebview-react-boilerplate/src/index.py) 的 `__main__` 块 |
| `js_api=Api()` (双向桥) | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数；[AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py) 的 `main()` 函数 |
| `min_size=(w, h)` | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数 |
| `background_color='#hex'` | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数；[AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py) 的 `main()` 函数 |
| `hidden=True` (延迟显示) | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数 |
| `resizable=False` | [AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py) 的 `main()` 函数 |
| `frameless=True, easy_drag=False, shadow=True` | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py) 的 `create_main_window()` 函数 |
| `url="http://127.0.0.1:port/"` (本地 Flask 服务作源) | [KLinePlayground/webview_app/main_pywebview.py](../开源社区案例/KLinePlayground/webview_app/main_pywebview.py) 的 `main()` 函数 |
| `frameless=True, on_top=True, easy_drag=True` (无边框置顶 widget) | [littodoo/windows/todo.py](../开源社区案例/littodoo/windows/todo.py) 的 `_kw` 窗口参数字典 |
| `全参数（含 on_top/confirm_close/fullscreen/min_size）` | [PPX/ppx_py/application.py](../开源社区案例/PPX/ppx_py/application.py) 的 `create_window` 封装（详见[解读第 7 篇](07-ppx.md)） |

### 应用启动 `webview.start`

| 参数 | 示例位置 |
|---|---|
| `start(func, args)` (启动前钩子) | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数 |
| `http_server=True, http_port=N` | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py) 的 `launch()`；[WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) |
| `gui="edgechromium"` (指定 WebView2) | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py) 的 `launch()` |
| `gui="qt"` (Qt 后端) | [AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py)；[WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) |
| `gui="cef"` (旧 CEF 后端，6.x 已退役) | [PPX/ppx_py/application.py](../开源社区案例/PPX/ppx_py/application.py) 的 `run()` |
| `debug=True` | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py) 的 `launch()` |
| `icon=path` | [AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py) 的 `main()` |
| `private_mode/storage_path` | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py) 的 `launch()` |
| `start(func=on_loaded)` (就绪后初始化) | [littodoo/windows/todo.py](../开源社区案例/littodoo/windows/todo.py) 的 `on_loaded()` |

### JS↔Python 桥接 (`js_api`)

| 模式 | 示例位置 |
|---|---|
| **Python 定义类 → JS 调用** | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `Api`（15 方法）；[AutoRewarder/src/api.py](../开源社区案例/AutoRewarder/src/api.py) 的 `Api`（40+ 方法） |
| **JS 侧桥接初始化** `pywebviewready` + 轮询 fallback | [WatermarkRemover-AI/ui/index.html](../开源社区案例/WatermarkRemover-AI/ui/index.html)；[pywebview-react-boilerplate/src/hooks/pythonBridge.js](../开源社区案例/pywebview-react-boilerplate/src/hooks/pythonBridge.js) |
| **Python→JS 推送** `evaluate_js` | [AutoRewarder/src/api.py](../开源社区案例/AutoRewarder/src/api.py) 的 `update_log()`；[StellarHub/stellarhub/api/engine_api.py](../开源社区案例/StellarHub/stellarhub/api/engine_api.py) 的 `_js()` |
| **Python→JS CustomEvent** | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `_push_*()` |
| **单 RPC 门 + 命名空间注册** | [PPX/ppx_py/bridge.py](../开源社区案例/PPX/ppx_py/bridge.py) 的 `Bridge.call` / `@api_method`（详见[解读第 7 篇](07-ppx.md)） |
| **JSON 消息桥** | [littodoo/windows/todo.py](../开源社区案例/littodoo/windows/todo.py) 的 `Api.msg(raw)` |

### 事件系统 `window.events.*`

| 事件 | 示例位置 |
|---|---|
| `events.loaded` | [pywebview-react-boilerplate/src/index.py](../开源社区案例/pywebview-react-boilerplate/src/index.py)；[StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py) |
| `events.closing`（返回 False 取消） | [AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py) 的 `on_closing`（托盘） |
| `events.closed`（销毁后清理） | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `api._close`；[AutoRewarder](../开源社区案例/AutoRewarder/AutoRewarder.py) |
| `events.shown` | [littodoo/windows/todo.py](../开源社区案例/littodoo/windows/todo.py) 的 `shown.wait()`；[StellarHub](../开源社区案例/StellarHub/stellarhub/app.py) |
| 全事件集（minimized/restored/maximized/shown/...） | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py) |

### 窗口管理操作

| 操作 | 示例位置 |
|---|---|
| `webview.windows` 全局列表 | [AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py) 的 `_destroy_secondary_windows` |
| 窗口复用 `load_url` + `show` | [AutoRewarder/src/api.py](../开源社区案例/AutoRewarder/src/api.py) 的 `_reuse_window` |
| `hide()` / `show()` | [AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py) 托盘路径 |
| `destroy()` | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py)；[littodoo](../开源社区案例/littodoo/windows/todo.py) |
| `resize(fix_point=FixPoint.NORTH)` | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py) |
| 运行中改属性 `on_top/transparent` | [littodoo/windows/todo.py](../开源社区案例/littodoo/windows/todo.py) |

### 文件对话框 `create_file_dialog`

| 用法 | 示例位置 |
|---|---|
| `FileDialog.OPEN` / `FOLDER` + `file_types` | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `browse_file`/`browse_folder` |
| `SAVE_DIALOG` + 取消处理 | [pywebview-react-boilerplate/src/index.py](../开源社区案例/pywebview-react-boilerplate/src/index.py) 的 `save_content` |

### 多窗口架构

| 形态 | 示例位置 |
|---|---|
| 4 窗口共享一个 Api | [AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py) |
| 三类窗口 + 独立 js_api 模块 + splash handoff | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py)（详见[解读第 4 篇](04-stellarhub.md)） |

### 平台与后端选择

| 维度 | 示例位置 |
|---|---|
| 按 `sys.platform` 选 extra | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py)；[requirements.txt](../开源社区案例/WatermarkRemover-AI/requirements.txt) |
| `gui="edgechromium"` + CoreWebView2 逃逸 | [StellarHub/stellarhub/winmgr.py](../开源社区案例/StellarHub/stellarhub/winmgr.py) |
| WebView2 运行时离线分发 | [KLinePlayground/installer_source/setup.py](../开源社区案例/KLinePlayground/installer_source/setup.py) |

### 高级/逃逸模式

| 手法 | 示例位置 |
|---|---|
| Win32/DWM/CoreWebView2 逃逸（圆角/权限/内存/触摸键盘） | [StellarHub/stellarhub/winmgr.py](../开源社区案例/StellarHub/stellarhub/winmgr.py) |
| frameless 自定义 chrome（原生移动/缩放/贴靠） | [StellarHub/stellarhub/chrome.py](../开源社区案例/StellarHub/stellarhub/chrome.py) |
| C# 原生 helper 扩展（pin/drag/外观） | [littodoo/windows/windows_integration.py](../开源社区案例/littodoo/windows/windows_integration.py) |
| 单实例（命名互斥 / OS 文件锁） | [StellarHub/stellarhub/instance.py](../开源社区案例/StellarHub/stellarhub/instance.py)；[PPX/ppx_py/instance.py](../开源社区案例/PPX/ppx_py/instance.py) |
| 窗口标题作跨进程 IPC | [StellarHub/stellarhub/splash.py](../开源社区案例/StellarHub/stellarhub/splash.py) 的 `handoff_title`/`parse_handoff` |

### 运行时验证 / 外部驱动（pywebview-mcp，MCP）

| 能力 | 示例位置 |
|---|---|
| 零改源码注入（隔离 PYTHONPATH + monkey-patch） | [pywebview-mcp/pywebview_mcp/launch.py](../开源社区案例/pywebview-mcp/pywebview_mcp/launch.py) |
| HTTP 桥 + evaluate_js / call_api / 日志捕获 | [pywebview-mcp/pywebview_mcp/bridge.py](../开源社区案例/pywebview-mcp/pywebview_mcp/bridge.py) |
| CDP 截图 + WebView2 CDP flag | [pywebview-mcp/pywebview_mcp/cdp.py](../开源社区案例/pywebview-mcp/pywebview_mcp/cdp.py) + [cdp_env.py](../开源社区案例/pywebview-mcp/pywebview_mcp/cdp_env.py)（详见[解读第 8 篇](08-pywebview-mcp.md)） |

> **CDP 能力面**（跨项目抽象）：Chromium 系（WebView2/Qt）的 DevTools 协议用于「补平台未实现的能力」，本例走「外部开端口 + websocket 接管」一条路；注意 F12/`debug=True` 只开 DevTools 界面、不等于暴露 CDP 端口。官方三种用法的完整分类与辨析见[解读第 8 篇](08-pywebview-mcp.md) 与 [WebView2 官方 CDP 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)。

---

## 通用模式速查

### 最小可运行应用（3 行）

```python
import webview
window = webview.create_window("标题", "index.html", js_api=MyApi())
webview.start()
```

完整示例见 [pywebview-react-boilerplate/src/index.py](../开源社区案例/pywebview-react-boilerplate/src/index.py)。

### JS 侧调用 Python

```javascript
window.addEventListener('pywebviewready', () => {
    window.pywebview.api.myMethod(arg).then(result => { ... });
});
```

示例: [WatermarkRemover-AI/ui/index.html](../开源社区案例/WatermarkRemover-AI/ui/index.html)、[StellarHub/stellarhub/ui/js/core.js](../开源社区案例/StellarHub/stellarhub/ui/js/core.js)

### Python 侧调用 JS

```python
window.evaluate_js("someJsFunction(arg)")
```

示例: [AutoRewarder/src/api.py](../开源社区案例/AutoRewarder/src/api.py)（~15 处）、[StellarHub/stellarhub/jssender.py](../开源社区案例/StellarHub/stellarhub/jssender.py)（线程安全版）

### 事件订阅

```python
window.events.closing += on_closing   # 返回 False 取消关闭
window.events.closed += on_closed     # 窗口已销毁
window.events.loaded += on_loaded     # 页面加载完成
```

示例: [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py)（全量订阅）、[AutoRewarder/AutoRewarder.py](../开源社区案例/AutoRewarder/AutoRewarder.py)（closing→托盘）

### 跨平台 pywebview 后端选择

| 平台 | 推荐后端 | 安装方式 |
|---|---|---|
| Windows | edgechromium (WebView2) | `pip install pywebview[edgechromium]` |
| Linux | Qt (PySide6) | `pip install pywebview[qt]` |
| macOS | Cocoa (默认) | `pip install pywebview` |

参考: [WatermarkRemover-AI/requirements.txt](../开源社区案例/WatermarkRemover-AI/requirements.txt)、[StellarHub/requirements.txt](../开源社区案例/StellarHub/requirements.txt)

---

## 线程模型

pywebview 的 GUI 事件循环（Qt / Cocoa / WinForms 的 `exec()` / `run()`）占用主线程。`webview.start()` 之后的代码不会再执行——所有业务逻辑必须通过 `js_api` 方法或 `start()` 的参数 `func` 回调间接驱动。**任何阻塞操作（文件 I/O、子进程、网络请求）如果在 js_api 方法内同步执行，会冻结整个 UI 线程，窗口失去响应直到操作完成。**

三个示例展示了三种线程策略：

| 策略 | 示例 | 机制 | 适用场景 |
|---|---|---|---|
| **Daemon thread per task + Lock + Stop Event** | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `Api` 类 | `threading.Thread(target=self._run_process, daemon=True)` 启动后台处理；`self._process_lock` 互斥访问进程句柄；`self._stop_requested`（`threading.Event`）让 JS 侧 `stopProcessing()` 调用可以中断 | 单个长任务（AI 推理）需要可取消 |
| **Dedicated ordered thread pool (per window)** | [StellarHub/stellarhub/jssender.py](../开源社区案例/StellarHub/stellarhub/jssender.py) 的 `JsSender` 类 | 每窗口一个 daemon 线程 + `threading.Condition` 有界队列；每次 `evaluate_js` 设 `self._since` 计时，超时未返回则标记冻结、跳过该 call | 大量 `evaluate_js` 调用需要有序 + 不阻塞 UI 线程 |
| **多锁分离 + background thread** | [AutoRewarder/src/api.py](../开源社区案例/AutoRewarder/src/api.py) 的 `Api` 类 | `self._run_lock`（搜索执行）、`self._balance_lock`（账户操作）分离互斥域；`self._stop_event` 统一停止信号；`threading.Thread(target=self.load_driver_in_background, daemon=True)` 后台加载 Selenium driver | 多个并发操作各有独立互斥范围 |

**设计原则**: 阻塞操作永远不在 js_api 方法的调用线程上执行。js_api 方法应快速返回（启动后台线程后立即返回确认），结果通过 `evaluate_js` 推送回 JS 侧。

---

## 桥接通信的 4 种模式

使用 `js_api` 桥的示例都建立在这 4 种模式上（KLinePlayground 例外——它前后端分离、前后端之间走 HTTP REST 而非 js_api；littodoo 是 Pull 变体，把多条消息压进单一 `msg(json)` 方法按 `type` 字段分发）。理解各自适用场景比记住 API 名称更重要：

| 模式 | 方向 | 机制 | 典型用途 | 示例 |
|---|---|---|---|---|
| **Pull (JS→Python)** | JS 主动调用 | `await window.pywebview.api.method(args)` → Python 返回值自动序列化回 JS | 用户操作触发后端 | [WatermarkRemover-AI/ui/index.html](../开源社区案例/WatermarkRemover-AI/ui/index.html) 的 `pywebview.api.startProcessing()` |
| **Push (Python→JS)** | Python 主动调用 | `window.evaluate_js("jsFunc(arg)")` | 后台任务进度更新、状态变更通知 | [AutoRewarder/src/api.py](../开源社区案例/AutoRewarder/src/api.py) 的 `update_log()` |
| **Event (Python→JS via CustomEvent)** | Python 主动，解耦 | `window.evaluate_js("document.dispatchEvent(new CustomEvent('name', {detail})))` → JS `addEventListener` | 多订阅者（进度条 + 日志 + 按钮同时响应一次完成事件） | [WatermarkRemover-AI/remwmgui.py](../开源社区案例/WatermarkRemover-AI/remwmgui.py) 的 `pywebview-progress`/`log`/`complete` |
| **State subscription (Python→JS)** | Python 主动，持续 | `window.state.key = value` → JS `addEventListener('change', handler)` | 高频小更新（计时器、进度） | [pywebview-react-boilerplate/src/index.py](../开源社区案例/pywebview-react-boilerplate/src/index.py) 的 `@set_interval(1)` |

**选型判据**:
- 用户操作触发 → **Pull**（JS 发起，Python 响应）
- 单一事件通知（"完成"、"出错"）→ **Push**（直接调 JS 函数）
- 一次事件多个消费方 → **Event**（CustomEvent 解耦）
- 高频状态同步（> 1/s）→ **State subscription**
- 大量事件且需要保证顺序 → **专用线程 + 有序队列**（StellarHub 的 `JsSender`）

---

## 健壮性与失效模式

### `evaluate_js` 阻塞死锁

`window.evaluate_js(code)` 是**同步阻塞调用**——它等待 WebView2/WebKit 执行完 `code` 并返回结果。如果执行时窗口正在销毁（`destroy()` 已触发、WebView 进程即将退出），调用会**永远等待**。

**规则**: 在 `events.closed` 回调或 `destroy()` 前后，不要调用 `evaluate_js`；大量推送要用有界队列 + 超时 + 冻结检测。两种真实实现（StellarHub 的 `_since`/Condition 防冻结引擎、AutoRewarder 的销毁期禁调用）见[第 4 篇](04-stellarhub.md) 与[第 3 篇](03-autorewarder.md)。

### JS 桥接初始化竞态

`window.pywebview` 对象由 webview 运行时**异步注入**——HTML 的 `<script>` 执行时它可能尚不存在。**规则**: 任何 JS 代码访问 `window.pywebview` 前必须处理"尚未注入"的情况（`pywebviewready` 监听 + 轮询 fallback）。两种实现见[第 2 篇](02-watermark-remover-ai.md) 与[第 1 篇](01-react-boilerplate.md)。

### 文件对话框取消

`window.create_file_dialog(...)` 在用户按"取消"时返回 `None`（而非空列表、不抛异常）。**规则**: 返回值使用前做 truthiness 检查（实现见[第 1 篇](01-react-boilerplate.md)）。

### 窗口复用时的 URL 缓存

`window.load_url(new_url)` 在同一窗口切换内容时，WebView 可能缓存旧响应。**规则**: 复用窗口时先 `show()` 再 `load_url`（实现见[第 3 篇](03-autorewarder.md)）。

---

## 打包与部署

所有示例均提供 PyInstaller 打包配置：

| 示例 | 打包文件 | 要点 |
|---|---|---|
| [pywebview-react-boilerplate](../开源社区案例/pywebview-react-boilerplate/build-windows.spec) | `build-windows.spec` / `build-linux.spec` / `build-macos.py` | 按平台分文件；`--add-data` 打包 React 产物 |
| [AutoRewarder](../开源社区案例/AutoRewarder/AutoRewarder.spec) | `AutoRewarder.spec` + `_Portable.spec` | 标准版 + 便携版；`--collect-all selenium` |
| [StellarHub](../开源社区案例/StellarHub/packaging/) | Inno Setup + PyInstaller | 完整安装器 + 便携版；Inno 脚本处理 WebView2 runtime 检查 |
| [KLinePlayground](../开源社区案例/KLinePlayground/installer_source/) | `setup.py` + `Installer.spec` + 捆绑 `MicrosoftEdgeWebview2Setup.exe` | 应用连同运行时一起分发 |

**路径解析模式**: `getattr(sys, "frozen", False)` → `sys._MEIPASS` 是 PyInstaller 解包根目录；开发态用 `__file__` 目录。[StellarHub/stellarhub/config.py](../开源社区案例/StellarHub/stellarhub/config.py) 的 `UI_DIR`/`WEB_DIR` 按 `sys.frozen` 分叉。

---

## 架构设计原则

从各示例中可提取反复出现的架构决策（各篇解读有更深入的机制级展开）：

### 1. js_api 作为 Controller（单一入口）

每个示例的 Python 侧有且仅有一个类被传入 `js_api=`——这是 JS 与 Python 之间**唯一的通信通道**。简单场景一个类就够（[WatermarkRemover-AI](02-watermark-remover-ai.md) 15 方法）；复杂场景拆多个文件但共享一个实例（[StellarHub/stellarhub/api/](../开源社区案例/StellarHub/stellarhub/api/) 5 模块聚合）。

### 2. 窗口生命周期归入口点所有

`create_window`/`start` 只在入口文件中。js_api 通过 `self._window` 操作已有窗口，不在方法内创建主窗口。子窗口按需创建是例外（[AutoRewarder/src/api.py](../开源社区案例/AutoRewarder/src/api.py)）。

### 3. 优雅降级（Headless 路径）

核心业务逻辑不依赖 GUI 框架，pywebview 只是"展示层"。[AutoRewarder](../开源社区案例/AutoRewarder/AutoRewarder.py) 的 `--headless` 完全不加载 pywebview；[WatermarkRemover-AI/remwm.py](../开源社区案例/WatermarkRemover-AI/remwm.py) 是纯 CLI 伴生文件。

### 4. 职责分离按关注点切模块（StellarHub 模式）

单文件超过 ~200 行时按职责切分：`app.py`（窗口+start）、`winmgr.py`（DPI/圆角/权限）、`jssender.py`（evaluate_js 线程安全）、`chrome.py`（frameless 装饰）、`api/`（各域 js_api）。让"线程安全机制"独立于"推送内容"。

### 5. 前后端分离（Bridge 契约）

两侧唯一耦合点是 bridge 契约——js_api 方法名/参数/返回值（拉）+ evaluate_js 的 JS 函数签名（推）。前端不 import Python、后端不 import 前端，只靠名字对齐。替换任一端只要契约不变，另一端零修改。

### 6. 模块依赖方向（高内聚、低耦合）

依赖单向向下：上层调下层，下层不 import 上层。Controller（api.py）是唯一允许同时 import 多个 domain 模块的位置（组合根）。[StellarHub 的 mixin 聚合](04-stellarhub.md) 是另一手法：基类统一管理共享状态，各 mixin 互不 import。

### 7. 层次化设计（5 层栈）

```
View (HTML/JS/React) → Bridge (js_api/evaluate_js/events) → Controller/组合根
→ Domain/Service (业务逻辑，无 UI 依赖) → Infrastructure (路径/I/O/平台特定)
```

各层规则：View 不含业务逻辑；Bridge 是唯一跨层通道；Controller 组合但不实现；Domain 不 import Bridge/View（改成 CLI/REST 不改一行）；Infrastructure 不依赖上层。

---

## 调试与测试

| 手段 | 示例位置 | 用法 |
|---|---|---|
| `webview.start(debug=True)` 打开 DevTools | [StellarHub/stellarhub/app.py](../开源社区案例/StellarHub/stellarhub/app.py) | F12 调试 JS 侧桥接 |
| 独立桥接验证脚本 | [WatermarkRemover-AI/scripts/check_webview.py](../开源社区案例/WatermarkRemover-AI/scripts/check_webview.py) | `create_window(html=..., js_api=Bridge())` + `evaluate_js` 测 `ping()` 往返 |
| 上游完整测试套件 | [pywebview/tests/](../pywebview/tests/) | 按 API 分类的单元测试 |
| 运行时 UI 端到端验证 | [pywebview-mcp](08-pywebview-mcp.md) | 零改源码驱动/截图运行中窗口 |

---

## 配置管理策略

| 示例 | 格式 | 位置 | 路径分叉 |
|---|---|---|---|
| [AutoRewarder](../开源社区案例/AutoRewarder/src/config.py) | Python 常量 + 运行时 JSON | `%LOCALAPPDATA%/AutoRewarder`；便携模式 exe 同目录 | `sys.frozen` → 便携路径 |
| [WatermarkRemover-AI](../开源社区案例/WatermarkRemover-AI/remwmgui.py) | YAML（`ui.yml`） | `data_dir()` 平台数据目录 | `data_dir()` 区分 frozen/dev |
| [StellarHub](../开源社区案例/StellarHub/stellarhub/config.py) | JSON + 模块常量 | `%LOCALAPPDATA%/StellarHub` | `FROZEN`→`_MEIPASS`；`PORTABLE`→exe 同目录 |

**原则**: 路径常量集中管理；开发态/打包态分叉只在入口发生一次；用户可写数据放 OS 数据目录，`_MEIPASS` 只读。

---

## 单实例保护

两种实现路线：命名互斥 + 端口信号 + 卡死接管（[第 4 篇](04-stellarhub.md)）、OS 文件锁随崩溃自动释放（[第 7 篇](07-ppx.md)）。共性判据：单实例要覆盖"新进程唤起旧窗而非退出"，且锁须能容忍进程崩溃（否则残留锁文件会永久挡住新实例）。具体符号（Named Mutex/`msvcrt.locking` 等）见对应项目篇。

---

## 异常传播路径

### Python → JS（js_api 方法抛异常）

pywebview 将 Python 异常序列化为 JS `Error` → `Promise.reject`。**规则**: Python 方法应 try/except 后返回 `{"error": "..."}` 而非裸 `raise`——JS 侧只需检查 `result.error`（[WatermarkRemover-AI](02-watermark-remover-ai.md) 与 AutoRewarder 均采用）。

### JS → Python（JS 侧异常回推）

JS 异常不会自动回传，需 JS 显式调 js_api 方法报告：[StellarHub/stellarhub/ui/js/core.js](../开源社区案例/StellarHub/stellarhub/ui/js/core.js) 的 `reportErr` + `unhandledrejection` 全局监听 → Python `log_js_error()` 写日志。**规则**: 生产级应用应加 `unhandledrejection` 监听 + 回推，否则 JS 崩溃对 Python 不可见。

### `evaluate_js` 失败

`evaluate_js` 在窗口未 loaded / 正在销毁 / JS 执行自身抛错时返回 `None`。调用方需 `if result is not None` 检查；StellarHub 的 `JsSender` 通过超时+冻结检测覆盖。


---

## 第三部分：经典开发方法论对照（教科书视角）

> 前两部分是**从真实项目归纳工程实务**（"这些项目做了什么"）。本部分补上**教科书方法论教学**（"这些方法论是什么、在本例库里如何体现"），让解读集既能抄作业、也能系统学习。每种方法论给三件事：**定义**（教科书口径）、**本例库体现**（带证据，不虚构）、**教学要点**（怎么用）。凡本例库未体现的，如实标注"未体现"，不给项目硬贴标签。

### 1. 模块化设计（Modular Design）

**定义**：把系统按功能/职责切分为相互独立、可单独理解与维护的模块，模块通过明确接口协作。**本例库体现**：各 pywebview 项目解读均从"架构分层"展开——[StellarHub](04-stellarhub.md) 把 `app.py`（窗口编排）/`winmgr.py`（DPI/圆角/权限）/`jssender.py`（线程安全推送）/`chrome.py`（frameless 装饰）/`api/`（各域桥接）分文件；[KLinePlayground](05-kline-playground.md) 窗口壳与 Flask 后端彻底分离。**教学要点**：模块边界按"变化原因"切——不同原因导致的变化放不同模块；单文件超过约 200 行就该考虑切分（见上文架构原则第 4 条）。

### 2. 关注点分离（Separation of Concerns, SoC）

**定义**：不同关注点（如 UI、业务、数据、平台适配）由不同代码负责，互不混杂。**本例库体现**：上文架构原则第 4 条"让线程安全机制独立于推送内容"（`jssender.py` 只管线程安全、业务模块只管推什么）；第 5 条"前后端只靠 bridge 契约对齐，前端不 import Python"。**教学要点**：判断 SoC 是否到位——改一个关注点是否只需动一处？若改 UI 要动业务代码，说明未分离。

### 3. 高内聚、低耦合（High Cohesion, Low Coupling）

**定义**：内聚＝模块内部元素彼此相关的紧密程度（越高越好）；耦合＝模块间相互依赖的程度（越低越好）。**本例库体现**：上文架构原则第 6 条——依赖单向向下、下层不 import 上层、Controller 是唯一组合根；[StellarHub](04-stellarhub.md) 各 mixin 互不 import 而由基类统一管理共享状态；[WatermarkRemover-AI](02-watermark-remover-ai.md) 用 CustomEvent 做松耦合事件总线。**教学要点**：画依赖图，若出现环或下层反向依赖上层，就是耦合失控的信号。

### 4. 契约式设计（Design by Contract, DbC）

**定义**：组件间以"契约"（前置条件、后置条件、不变式）明确约定责任——调用方须满足前置条件，被调方保证后置条件。**本例库体现（实质，非术语）**：上文架构原则第 5 条 Bridge 契约"两侧唯一耦合点是方法名/参数/返回值，替换任一端只要契约不变另一端零修改"；[PPX](07-ppx.md) 的 `Bridge.call` 用 `inspect.signature(...).bind()` 强校验参数（前置条件）、返回结构化 `{code, message, request_id}`（后置条件）；参数不符返回 `INVALID_PARAMS` 而非裸异常。**教学要点**：把接口契约显式化并校验，别依赖"调用方应该会传对"——Py webview 场景下尤其重要，因为 JS 与 Python 是弱类型跨语言边界。**未点名说明**：本例库用的是"契约"思想与校验机制，未直接用 DbC 术语（前置/后置/不变式）。

### 5. TDD（测试驱动开发，Test-Driven Development）

**定义**：先写一个失败的测试，再写刚好让它通过的实现，最后重构（红→绿→重构循环）。**本例库体现**：**未体现**。库内有测试相关实务但性质不同——上文"调试与测试"的桥接验证脚本、上游单元测试套件、[pywebview-mcp](08-pywebview-mcp.md) 的运行时端到端验证，[StellarHub](04-stellarhub.md) 的 `ISOLATED` 测试隔离标志（测试副本不写用户状态）；这些是**测试策略与隔离**，不是"测试先行"。**教学要点**：TDD 的核心价值是"以可执行规格驱动设计"，适合逻辑复杂、易回归的模块；GUI 应用因验证依赖真实窗口，TDD 常与其他测试手段配合而非单独使用——这正是本例库侧重运行时验证的原因。**本例库立场**：不虚构 TDD 实践，明确标注为方法论教学补充。

### 6. YAGNI（You Aren't Gonna Need It）

**定义**：不为假想的未来需求提前设计/实现——需要时再做。**本例库体现**：**未作为原则点名**，但[pywebview-react-boilerplate](01-react-boilerplate.md) 的"最小可运行闭环"、上文"3 行最小应用"体现了"先够用"的精神。**教学要点**：YAGNI 反对的是"过度设计"，不是反对必要抽象——当抽象有明确当前收益时（如单一 Controller 收敛暴露面）就不属于 YAGNI 禁止范围。**本例库立场**：未点名，作为方法论教学列出。

### 7. KISS（Keep It Simple, Stupid）

**定义**：在能工作的前提下优先选择最简单的方案，避免不必要的复杂。**本例库体现**：**未作为原则点名**，但[AutoRewarder](03-autorewarder.md) 的"可变容器穿透闭包"（用一个 dict 解决跨回调共享状态、而非引入状态管理框架）是简单方案的典型。**教学要点**：KISS 与"必要复杂度"不冲突——[StellarHub](04-stellarhub.md) 的有界队列、splash handoff 是为真实并发/启动问题引入的，不是无谓复杂。**本例库立场**：未点名，作为方法论教学列出。

### 8. DRY（Don't Repeat Yourself）

**定义**：同一知识只在一处表达，避免重复逻辑导致修改不同步。**本例库体现（"复用"视角）**：上文架构原则第 3 条"一份业务、两种呈现"（[AutoRewarder](03-autorewarder.md) GUI 与 headless 共用后端）、Window 复用 `load_url`+`show` 而非新建、[WatermarkRemover-AI](02-watermark-remover-ai.md) CLI 伴生文件复用核心业务。**教学要点**：DRY 针对的是"知识重复"，不是所有代码重复——两段偶尔相似但会独立变化的代码，重复反而好过错误抽象。**未点名说明**：本例库以"复用"表述体现，未用 DRY 术语。

### 9. 函数式编程（Functional Programming）

**定义**：以纯函数、不可变数据、无副作用为理想，强调表达式与组合。**本例库体现（元素级，非范式）**：多处用 `lambda` 回调（`events.loaded += lambda`、`TYPE_MAP` 的文件类型谓词 `lambda n, sz: ...`）、[AutoRewarder](03-autorewarder.md) 用可变容器 dict 绕过闭包限制——这些是函数式**元素**的使用，而非整体函数式范式。**教学要点**：Python 桌面应用多为混合范式——回调/谓词用函数式手法，窗口/状态管理用面向对象；不必强求纯函数式（GUI 本质有副作用）。**本例库立场**：局部体现，未上升为范式。

### 10. 面向对象（Object-Oriented Programming, OOP）

**定义**：以对象（封装状态与行为）为基本单元，通过封装、继承、多态组织代码。**本例库体现（明确，以具体手法）**：所有示例的 js_api 都是类封装；上文架构原则第 6 条 [StellarHub](04-stellarhub.md) 的"mixin 聚合"——基类管理共享状态、各 mixin 职责单一、互不 import；"Controller/组合根"是面向对象组合优于继承的实践。**教学要点**：优先"组合"而非"继承"（本例库 mixin 是受控的多继承，用于横切能力聚合）；封装的边界＝对外只暴露契约、内部实现可自由改。**未系统覆盖**：继承/多态未作为主题展开。

### 11. 结构化方法（Structured Method）

**定义**：自顶向下、逐步细化，按"顺序/分支/循环"与控制流组织程序，强调单入口单出口与层次分解。**本例库体现（实质，非术语）**：上文架构原则第 7 条"5 层栈"（View→Bridge→Controller→Domain→Infrastructure）是层次化分解的直接体现；各篇"核心机制链"按请求生命周期串成一条链，也是结构化叙述。**教学要点**：结构化方法在现代主要体现在"控制流清晰、层次可追踪"——避免深层嵌套与跨层跳转。**未点名说明**：本例库未用"自顶向下/逐步细化"术语，层次化设计是其当代形态。

### 12. SOLID

**定义**：面向对象设计的五原则——S 单一职责、O 开闭、L 里氏替换、I 接口隔离、D 依赖倒置。**本例库体现（部分精神，未点名）**：
- **SRP**≈架构原则第 4 条职责分离（每模块一个变化原因）；
- **OCP**≈第 5 条"契约不变则另一端零修改"（对扩展开放、对修改封闭）；
- **DIP**≈第 6 条依赖单向向下、Controller 组合根（高层不依赖低层实现细节，依赖抽象契约）。
**未体现/未点名**：LSP（里氏替换）、ISP（接口隔离）在本例库无对应讨论。**教学要点**：SOLID 是 OOP 的细化原则，适合大型长期维护系统；[PPX](07-ppx.md) 把 pywebview 封装成框架、 exposing 窄接口，是 SOLID 思路的集中体现。**本例库立场**：有 3 条精神、未点名、不硬贴全五条标签。

### 方法论覆盖一览

| 方法论 | 本例库覆盖 | 层级 |
|---|---|---|
| 模块化设计 / 关注点分离 / 高内聚低耦合 / 面向对象 | 明确讨论 | 实务归纳 |
| 契约式设计 / DRY / 函数式 / 结构化方法 / SOLID(部分) | 实质体现但未点名 | 教学补充标注 |
| TDD / YAGNI / KISS / SOLID(LSP/ISP) | 未体现 | 纯教学补充，如实标注 |

> 阅读建议：想抄架构作业读第一部分学习路径 + 第二部分共性模式；想系统学方法论读本部分，注意"本例库体现"栏的真伪区分——标"未体现/未点名"的是教学补充，不是项目实践。
