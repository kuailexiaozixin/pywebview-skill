# pywebview 示例集

本目录收录 8 个条目（7 个 pywebview 应用/框架 + 1 个驱动/验证**运行中**窗口的 AI 工具 [pywebview-mcp](pywebview-mcp/)），覆盖 pywebview 从入门到高级的全部功能面。除 [PPX](PPX/) 为**手工策展摘录**（其上游仓库内嵌恶意 dropper，仅取干净的 `ppx_py` 框架包、**不随** `../scripts/sync_upstream.py` 同步）外，其余均为上游完整快照（可 `../scripts/sync_upstream.py` 同步更新），保持应用可运行状态。

## 示例总览

| 项目 | 功能面 | 复杂度 | 核心教学点 |
|---|---|---|---|
| [pywebview-react-boilerplate](pywebview-react-boilerplate/) | `create_window(js_api)` + `events.loaded` + `windows[0]` + state 同步 | 入门–中级 | React + Vite 模板；JS 侧 `window.pywebview` 桥接 Hook |
| [WatermarkRemover-AI](WatermarkRemover-AI/) | `create_window(js_api, min_size, bg, hidden)` + `start(http_server, gui)` + 双向桥 + 文件对话框 + 事件 | 中级 | 单窗口完整生命周期；CustomEvents 推送；按平台选后端 |
| [AutoRewarder](AutoRewarder/) | 多窗口 + 窗口复用(`load_url`+`show`) + `events.closing`→False(托盘) + `evaluate_js` 定位 + 40+ API | 高级 | 4 窗口协作；关闭到托盘；dock 定位；`webview.windows` 全局 |
| [StellarHub](StellarHub/) | `frameless`+`easy_drag`+`shadow` + `gui="edgechromium"` + `http_server` + 全事件集 + 有序 `evaluate_js` 线程池 + 多窗口 + `screens`/`FixPoint` | 极高 | 生产级 evaluate_js 线程安全；WinForms/CoreWebView2 逃逸；splash→主窗 handoff |
| [KLinePlayground](KLinePlayground/) | Flask 后端(独立线程) + 健康门控 + `create_window(url)` 壳 + data-viz 前端 | 中级 | 前后端分离（Flask 起本地服务、窗口指 URL）；**随包分发 WebView2 运行时**（`installer_source/`） |
| [littodoo](littodoo/) | `create_window(html, frameless, on_top, easy_drag, background_color, min_size, js_api)` + `start(func=)` + `events.shown.wait()` + C# 原生 helper | 高级 | 无边框置顶 widget 窗口；窗口就绪后初始化钩子；原生 helper 扩展 pin/drag |
| [PPX](PPX/) | `create_window(title, url, js_api, width, height, min_size, resizable, fullscreen, on_top, confirm_close, background_color)` + `start(http_server, gui="cef")` + 自实现单实例 + PyInstaller 生成器 | 高级 | 把 pywebview 包成"三平台客户端生成框架"；js_api Controller + worker 线程；`create_window` 参数最全的一处 |
| [pywebview-mcp](pywebview-mcp/) | FastMCP 服务器：`launch_app`+`screenshot`(CDP)+`get_dom_tree`/`find_element`/`click`/`call_api`(走 `evaluate_js`)+`eval_python`/`get_logs`，**零改 app 源码** | 工具 | 唯一「非应用」条目：驱动/截图**运行中**窗口做端到端验证；截图走渲染器 CDP 口、交互走 pywebview `evaluate_js`；补齐「运行时 UI 验证」面 |

## 按功能面索引

以下按 pywebview 核心 API 分类，列出每个示例中**具体在哪个文件的哪个函数/类**展示了该功能。

### 窗口创建 `webview.create_window`

| 参数 | 示例位置 |
|---|---|
| `title, url` (基本) | [pywebview-react-boilerplate/src/index.py](pywebview-react-boilerplate/src/index.py) 的 `__main__` 块 |
| `js_api=Api()` (双向桥) | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数；[AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `main()` 函数 |
| `min_size=(w, h)` | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数 |
| `background_color='#hex'` | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数；[AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `main()` 函数 |
| `hidden=True` (延迟显示) | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数 |
| `resizable=False` | [AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `main()` 函数 |
| `frameless=True, easy_drag=False, shadow=True` | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `create_main_window()` 函数 |
| `text_select=False` | 参考 [pywebview/webview/window.py](../pywebview/webview/window.py) 的 `Window` 类 |
| `url=Flask_app` (Werkzeug WSGI 作源) | 参考 [pywebview/examples/flask_app/](../pywebview/examples/flask_app/) 的 `src/backend/main.py`（WSGI app 直接传给 `create_window`） |
| `url="http://127.0.0.1:port/"` (本地 Flask 服务作源) | [KLinePlayground/webview_app/main_pywebview.py](KLinePlayground/webview_app/main_pywebview.py) 的 `main()` 函数（起 Flask 线程 + 健康检查后把端口写进 url） |
| `frameless=True, on_top=True, easy_drag=True` (无边框置顶 widget) | [littodoo/windows/todo.py](littodoo/windows/todo.py) 的 `_kw` 窗口参数字典（`frameless`/`on_top`/`background_color`/`min_size` 组合） |

### 应用启动 `webview.start`

| 参数 | 示例位置 |
|---|---|
| `start(func, args)` (启动前钩子) | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数 |
| `http_server=True, http_port=N` (本地 HTTP 服务) | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `launch()` 函数；[WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数 |
| `gui="edgechromium"` (指定 WebView2) | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `launch()` 函数 |
| `gui="qt"` (Qt 后端，跨平台 fallback) | [AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `main()` 函数；[WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数（按 `sys.platform` 选） |
| `gui="cef"` (旧 CEF 后端，可选) | [PPX/ppx-py/src/ppx_py/application.py](PPX/ppx-py/src/ppx_py/application.py) 的 `run()`（`cef` 开关；6.x 中 cef/mshtml 属 RETIRED_GUI_TYPES，默认已走 WebView2） |
| `debug=True` | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `launch()` 函数 |
| `icon=path` | [AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `main()` 函数 |
| `private_mode=True/False` | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `launch()` 函数（`storage_path` 配合） |
| `storage_path=...` (WebView2 数据目录) | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `launch()` 函数 |
| `start(func=on_loaded)` (窗口就绪后初始化钩子) | [littodoo/windows/todo.py](littodoo/windows/todo.py) 的 `on_loaded()`（`webview.start(func=on_loaded)` 内装 C# helper + `evaluate_js` 应用不透明度） |

### JS↔Python 桥接 (`js_api`)

| 模式 | 示例位置 |
|---|---|
| **Python 定义类 → JS 调用** `window.pywebview.api.method(args)` | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `Api` 类（15 方法）；[AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `Api` 类（40+ 方法） |
| **JS 侧桥接初始化** `pywebviewready` 事件 + 轮询 fallback | [WatermarkRemover-AI/ui/index.html](WatermarkRemover-AI/ui/index.html) 的 inline script（`addEventListener('pywebviewready')` + `setInterval` 轮询）；[pywebview-react-boilerplate/src/hooks/pythonBridge.js](pywebview-react-boilerplate/src/hooks/pythonBridge.js) 的 `usePythonApi` / `usePythonState` Hook |
| **Python 侧推送 JS 状态** `window.evaluate_js("...")` | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `update_log()` / `enable_start_button()` 方法（~15 处调用点）；[StellarHub/stellarhub/api/engine_api.py](StellarHub/stellarhub/api/engine_api.py) 的 `_js()` 方法 |
| **Python 侧推送 CustomEvent** `window.dispatchEvent(new CustomEvent(...))` | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `_push_progress()` / `_push_log()` / `_push_complete()` 方法（`pywebview-progress` / `pywebview-log` / `pywebview-complete` 事件） |
| **有序 evaluate_js 线程池**（防阻塞 + 超时 + 冻结检测） | [StellarHub/stellarhub/jssender.py](StellarHub/stellarhub/jssender.py) 的 `JsSender` 类：每窗口独立线程、有界队列、per-call timeout、`_since` 冻结检测器 |
| **JS 侧消费状态同步** `window.pywebview.state.addEventListener('change')` | [pywebview-react-boilerplate/src/hooks/pythonBridge.js](pywebview-react-boilerplate/src/hooks/pythonBridge.js) 的 `usePythonState` Hook；`src/index.py` 的 `@set_interval` 装饰器每 1 秒更新 `window.state.ticker` |
| **JS 侧推送事件到 Python**（SH.emit 模式） | [StellarHub/stellarhub/ui/js/core.js](StellarHub/stellarhub/ui/js/core.js) 的 `api._js(SH.emit(...))` 推送模式 |

### 事件系统 `window.events.*`

| 事件 | 示例位置 |
|---|---|
| `events.loaded` (页面加载完成) | [pywebview-react-boilerplate/src/index.py](pywebview-react-boilerplate/src/index.py) 的 `__main__` 块；[StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `create_main_window()` 函数 |
| `events.shown` (窗口首次显示) | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `create_main_window()` 函数（触发 chrome setup + 媒体权限）；[littodoo/windows/todo.py](littodoo/windows/todo.py) 的 `on_loaded()`（`window.events.shown.wait()` 同步等待显示后再装原生 helper） |
| `events.closing` (即将关闭，可取消) | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `_on_closing`；[AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `on_closing`（返回 `False` → 关闭到托盘而非退出） |
| `events.closed` (窗口已销毁) | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `main()` 函数；[AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `_destroy_secondary_windows` |
| `events.minimized / restored / maximized` | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `create_main_window()` 函数（全量订阅） |

### 窗口管理操作

| 操作 | 示例位置 |
|---|---|
| `window.toggle_fullscreen()` | [pywebview-react-boilerplate/src/index.py](pywebview-react-boilerplate/src/index.py) 的 `Api.fullscreen()` 方法 |
| `window.resize(w, h, fix_point=FixPoint.NORTH)` | 参考 [pywebview/webview/window.py](../pywebview/webview/window.py) 的 `resize()` 方法；[StellarHub/stellarhub/api/widget.py](StellarHub/stellarhub/api/widget.py) 的 widget 窗口 resize |
| `window.load_url(url)` + `window.show()` (窗口复用) | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `_reuse_window()` 方法：检查 `webview.windows` → `load_url` + `show` 而非重复 create |
| `window.hide()` / `window.show()` (关闭到托盘) | [AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `on_closing` → `pystray` + `hide()` 模式 |
| `window.destroy()` (彻底销毁窗口) | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `_on_closing`；[AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `on_closing`（非托盘模式下） |
| `webview.windows` (全局窗口列表) | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `_reuse_window()` 方法；[AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `_destroy_secondary_windows` |
| `webview.screens[0]` (屏幕信息) | 参考 [pywebview/webview/screen.py](../pywebview/webview/screen.py)；[StellarHub/stellarhub/api/widget.py](StellarHub/stellarhub/api/widget.py) 用 `screens[0]` 做 widget 定位 |
| 运行中改窗口属性 `window.on_top` / `window.transparent` / `window.resize` / `window.get_size` / `window.destroy` | [littodoo/windows/todo.py](littodoo/windows/todo.py) 的 `Api.msg()` 方法（按 JS 消息类型切换：`pin`→`window.on_top`、`opacity`→`window.transparent`、`rs`/`r`→`get_size`+`resize`、`close`→`destroy`） |

### 文件对话框 `create_file_dialog`

| 对话框类型 | 示例位置 |
|---|---|
| `webview.OPEN_DIALOG` (打开文件) | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `Api._open_file()` |
| `webview.FOLDER_DIALOG` (选目录) | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `Api._select_folder()` |
| `webview.SAVE_DIALOG` (保存文件) | [pywebview-react-boilerplate/src/index.py](pywebview-react-boilerplate/src/index.py) 的 `Api.save_content()` |
| `file_types` 过滤 + `save_filename` 默认名 | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `Api._open_file()`（`file_types`）；[pywebview-react-boilerplate/src/index.py](pywebview-react-boilerplate/src/index.py) 的 `Api.save_content()` |
| `window.create_file_dialog` 返回值处理 (取消时返回 None) | [pywebview-react-boilerplate/src/index.py](pywebview-react-boilerplate/src/index.py) 的 `Api.save_content()` 的 `if not filename: return` |

### 多窗口架构

| 模式 | 示例位置 |
|---|---|
| **主窗 + 按需创建子窗**（JS 触发 `api.openHistory()` → Python `create_window`） | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `open_history_viewer()` / `open_background_logs()` / `open_stats()` 方法 |
| **主窗 + 托盘面板 + 桌面 Widget**（3 类窗口各有独立 `js_api`） | [StellarHub/stellarhub/api/](StellarHub/stellarhub/api/) 下 5 个模块：`main_window.py`、`tray_panel.py`、`widget.py`、`engine_api.py`、`settings_api.py` |
| **Splash → 主窗 handoff**（第二个窗口作启动画面，加载完毕后 `destroy`） | [StellarHub/stellarhub/splash.py](StellarHub/stellarhub/splash.py) |
| **窗口复用**（`load_url` + `show` 代替重复 `create_window`） | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `_reuse_window()` 方法 |
| **dock 定位**（通过 `evaluate_js` 读取主窗几何 → 计算子窗位置） | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `_dock_position()` 方法 |

### 平台与后端选择

| 模式 | 示例位置 |
|---|---|
| 按 OS 选 pywebview extra (`[pyside6]` / `[qt]` / 默认 macOS) | [WatermarkRemover-AI/requirements.txt](WatermarkRemover-AI/requirements.txt)（`sys.platform` 条件注释） |
| `gui="edgechromium"` 强制 WebView2 | [StellarHub/requirements.txt](StellarHub/requirements.txt) + [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `launch()` 函数 |
| `gui="qt"` 作为 Windows 上 Qt 回退 | [AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `main()` 函数（非 edgechromium 环境） |
| `http_server=True` 使 pywebview 内置 HTTP 服务加载本地 HTML | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py)；[WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) |
| Flask/Werkzeug 应用直接作 `create_window` 内容源 | 参考 [pywebview/examples/flask_app/](../pywebview/examples/flask_app/) 的 `src/backend/main.py` |

### 高级/逃逸模式

| 模式 | 示例位置 |
|---|---|
| **有序 `evaluate_js` 线程池**（每窗口一线程，有界队列，per-call 超时，冻结检测） | [StellarHub/stellarhub/jssender.py](StellarHub/stellarhub/jssender.py) 的 `JsSender` 类 |
| **直接访问 WinForms/CoreWebView2**（`form.Handle`、`form.webview.ZoomFactor`、内存限制、圆角） | [StellarHub/stellarhub/winmgr.py](StellarHub/stellarhub/winmgr.py) 的 `grant_media()` / `round_corners()` / `set_memory_target_level()` 函数 |
| **`evaluate_js` 在窗口销毁期间不可靠**（注释明确说明） | [AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `_destroy_secondary_windows` 函数 |
| **`window.evaluate_js("JSON.stringify({...})")` 读取 JS 侧窗口几何** | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `_dock_position()` 方法 |
| **C# 原生 helper DLL 扩展 pywebview 窗口**（pin/拖拽/外观，pywebview API 之外的 Win32 能力） | [littodoo/windows/windows_integration.py](littodoo/windows/windows_integration.py) 的 `install(window, state)` 调用 `WindowsNative.dll`（`windows-source/WindowsNative.cs`） |
| **Flask 起本地服务 + 窗口指 URL 的前后端分离**（后端线程 + 健康门控） | [KLinePlayground/webview_app/main_pywebview.py](KLinePlayground/webview_app/main_pywebview.py)：`start_flask_server()` 线程 + `/api/health` 重试 + `create_window(url=...)` |

### 运行时验证 / 外部驱动（pywebview-mcp，MCP）

> 唯一「非 pywebview 应用」条目：一个 FastMCP 服务器，让 AI agent 像 Playwright 那样驱动/截图**正在运行**的 pywebview 窗口，零改 app 源码。

| 能力 | 实现位置 |
|---|---|
| `launch_app(cwd, script)` 注入桥并起 app（自动 monkey-patch `webview.start`） | [pywebview-mcp/pywebview_mcp/launch.py](pywebview-mcp/pywebview_mcp/launch.py) 的 `prepare_launch` + `inject_root_for`（隔离 PYTHONPATH，只拷桥模块） |
| `screenshot()` 走 CDP（`REMOTE_DEBUGGING_PORT`/默认 9222 的 `Page.captureScreenshot`，仅 edgechromium/qt） | [pywebview-mcp/pywebview_mcp/cdp.py](pywebview-mcp/pywebview_mcp/cdp.py) 的 `capture_screenshot` |
| `get_dom_tree`/`find_element`/`click`/`type_text`/`scroll`（全走 pywebview `window.evaluate_js`，渲染器无关） | [pywebview-mcp/pywebview_mcp/dom_scripts.py](pywebview-mcp/pywebview_mcp/dom_scripts.py) 的注入 JS + [bridge.py](pywebview-mcp/pywebview_mcp/bridge.py) 的 `_eval_js` |
| `call_api(method)` 直调 js_api（跳过 DOM） | [pywebview-mcp/pywebview_mcp/server.py](pywebview-mcp/pywebview_mcp/server.py) 的 `call_api` |
| `eval_python`/`get_logs`/`get_app_output`/`get_app_status`（能探测主线程被原生对话框阻塞） | [server.py](pywebview-mcp/pywebview_mcp/server.py) 的调试工具组 |
| 被驱动的示例 app（最小可跑） | [pywebview-mcp/examples/test_app.py](pywebview-mcp/examples/test_app.py) |

## 各示例深入说明

### pywebview-react-boilerplate — React + Vite 桥接模板

**上游**: [`r0x0r/pywebview-react-boilerplate`](https://github.com/r0x0r/pywebview-react-boilerplate) @ `355d559`

**架构**: Python 单文件入口 → 加载 Vite 构建的 React 单页 → `js_api` 暴露 3 个方法 → React 通过自定义 Hook 消费 Python 状态。

**pywebview 用法面**:
- `create_window(title, entry, js_api=Api())` — 基本用法
- `window.events.loaded += lambda: update_ticker(window)` — 事件订阅
- `webview.windows[0]` — 全局窗口访问（`fullscreen()` / `create_file_dialog`）
- `window.state.ticker` + `@set_interval` 装饰器 — Python→JS 状态同步（每秒更新）
- `window.pywebview.state.addEventListener('change')` — JS 侧订阅状态变化
- `window.pywebview.api[apiName](apiContent)` — JS 侧调用 Python 方法

**关键文件**:
- [src/index.py](pywebview-react-boilerplate/src/index.py) — Python 入口（`Api` 类 + `@set_interval` + `create_window` + `start`）
- [src/hooks/pythonBridge.js](pywebview-react-boilerplate/src/hooks/pythonBridge.js) — `usePythonState` / `usePythonApi` 两个 React Hook
- [src/index.jsx](pywebview-react-boilerplate/src/index.jsx) — React 组件消费 Hook
- [vite.config.js](pywebview-react-boilerplate/vite.config.js) — 前端构建配置
- [build-windows.spec](pywebview-react-boilerplate/build-windows.spec) / [build-linux.spec](pywebview-react-boilerplate/build-linux.spec) — PyInstaller 跨平台打包
- [requirements.txt](pywebview-react-boilerplate/requirements.txt) — Python 依赖

---

### WatermarkRemover-AI — 单窗口完整生命周期

**上游**: [`D-Ogi/WatermarkRemover-AI`](https://github.com/D-Ogi/WatermarkRemover-AI) @ `127108a`

**架构**: 单窗口 AI 去水印工具。`remwmgui.py` 创建 `Api` 实例 → `create_window(js_api=api, hidden=True)` → `start(startup_func, http_server=True, gui=per-platform)` → JS 侧通过 `pywebviewready` + CustomEvents 与 Python 双向通信。

**pywebview 用法面**:
- `create_window(title, html_path, js_api=api, min_size=..., background_color=..., hidden=True)`
- `webview.start(startup_func, args=(window, api), http_server=True, gui=...)` — 带启动前钩子
- 按 `sys.platform` 选择 pywebview extra（`[pyside6]` / `[qt]` / 默认）
- `window.events.closed += api._close` — 窗口关闭时清理子进程
- `window.create_file_dialog(webview.FileDialog.OPEN / FOLDER, file_types=...)`
- Python→JS 推送: `window.evaluate_js(f"document.dispatchEvent(new CustomEvent('pywebview-progress', ...))")`
- JS→Python: `await pywebview.api.startProcessing(...)` + `pywebviewready` 监听 + 轮询 fallback

**关键文件**:
- [remwmgui.py](WatermarkRemover-AI/remwmgui.py) — 主 GUI（`Api` 类 15 方法 + `create_window` + `start` + CustomEvents 推送）
- [ui/index.html](WatermarkRemover-AI/ui/index.html) — 前端桥接（45 处 `pywebview` 引用）
- [desktop_main.py](WatermarkRemover-AI/desktop_main.py) — 窗口化入口（`pythonw` 隐藏控制台）
- [desktop_runtime.py](WatermarkRemover-AI/desktop_runtime.py) — 运行时路径/配置
- [scripts/check_webview.py](WatermarkRemover-AI/scripts/check_webview.py) — 最小化桥接验证脚本（`create_window(html=..., js_api=Bridge())` + `evaluate_js` 测试）
- [requirements.txt](WatermarkRemover-AI/requirements.txt) — 按平台条件依赖

---

### AutoRewarder — 多窗口 + 托盘 + 窗口复用

**上游**: [`safarsin/AutoRewarder`](https://github.com/safarsin/AutoRewarder) @ `ffbe0fe`

**架构**: 4 窗口（主 + History + BackgroundLogs + Statistics），`js_api` 共享同一个 `Api` 实例。主窗口关闭→托盘（`events.closing` 返回 `False` + `pystray`）。子窗口复用模式（检查 `webview.windows` → `load_url` + `show`）。

**pywebview 用法面**:
- `create_window(title, gui_file, js_api=api, resizable=False, background_color=...)` × 4
- `webview.windows` 全局列表 — `_destroy_secondary_windows` 遍历清理
- `_reuse_window`: 若窗口已存在（`window in webview.windows`）→ `load_url` + `show` 而非 `create_window`
- `events.closed += _destroy_secondary_windows` — 主窗销毁时清理子窗
- `events.closing += on_closing` 返回 `False` → 配合 `pystray` 实现关闭到托盘
- `window.hide()` / `window.show()` — 托盘恢复
- `evaluate_js("JSON.stringify({x: window.screenX, ...})")` — 读取 JS 侧窗口几何做 dock 定位
- `evaluate_js("update_log(...)")` / `"enable_start_button()"` / `"stop_loader()"` — Python→JS 单向推送（~15 处）
- `webview.start(icon=..., gui="qt")` — 带图标 + Qt 后端
- 40+ js_api 方法（[src/api.py](AutoRewarder/src/api.py)）

**关键文件**:
- [AutoRewarder.py](AutoRewarder/AutoRewarder.py) — 入口 + 窗口生命周期 + 托盘逻辑
- [src/api.py](AutoRewarder/src/api.py) — `Api` 类（40+ 方法：窗口管理、搜索执行、设置、统计）
- [src/config.py](AutoRewarder/src/config.py) — 配置持久化
- [gui/index.html](AutoRewarder/gui/index.html) — 主窗 UI
- [gui/history.html](AutoRewarder/gui/history.html) / [gui/background_logs.html](AutoRewarder/gui/background_logs.html) — 子窗 UI
- [AutoRewarder.spec](AutoRewarder/AutoRewarder.spec) / [AutoRewarder_Portable.spec](AutoRewarder/AutoRewarder_Portable.spec) — PyInstaller 打包（含便携版）
- [requirements.txt](AutoRewarder/requirements.txt) — `pywebview==6.1`（锁定版本）

---

### StellarHub — 生产级多窗口 + evaluate_js 线程安全

**上游**: [`estebanarosemena/StellarHub`](https://github.com/estebanarosemena/StellarHub) @ `4ca400d`

**架构**: Windows PC 管理中心。主窗（frameless, edgechromium）+ 托盘面板 + 桌面 Widget（3 类窗口，各有独立 `js_api` 模块）。`JsSender` 线程池保证 `evaluate_js` 有序执行。直接访问 WinForms/CoreWebView2 做圆角/内存限制/权限。

**pywebview 用法面（最完整）**:
- `create_window(title, url, js_api=api, width, height, min_size, frameless=True, easy_drag=False, shadow=True)`
- `webview.start(gui="edgechromium", debug=..., http_server=True, http_port=..., private_mode=False, storage_path=...)`
- 全事件集: `shown` / `closing` / `closed` / `loaded` / `minimized` / `restored` / `maximized`
- `window.destroy()` — 彻底销毁
- `webview.windows[0]` — 全局访问
- `webview.screens[0]` — 屏幕信息（widget 定位）
- `window.resize(w, h, fix_point=FixPoint.NORTH)` — 固定点缩放
- `JsSender` 类: 每窗口独立线程 + 有界队列 + per-call timeout + `_since` 冻结检测
- `grant_media(window)` — 通过 `form.Handle` → `CoreWebView2` 设置媒体权限
- `round_corners()` — 直接 Win32 API 设置圆角

**关键文件**:
- [stellarhub/app.py](StellarHub/stellarhub/app.py) — `create_main_window()` + `launch()`（全部 `create_window` / `start` 参数）
- [stellarhub/jssender.py](StellarHub/stellarhub/jssender.py) — `JsSender` 类（有序 evaluate_js 线程池）
- [stellarhub/winmgr.py](StellarHub/stellarhub/winmgr.py) — 窗口 DPI / 圆角 / 媒体权限 / CoreWebView2 逃逸
- [stellarhub/chrome.py](StellarHub/stellarhub/chrome.py) — frameless 窗口自定义 chrome
- [stellarhub/splash.py](StellarHub/stellarhub/splash.py) — 启动画面（第二个窗口 → handoff → destroy）
- [stellarhub/config.py](StellarHub/stellarhub/config.py) — 路径常量（UI_DIR、WEB_DIR）
- [stellarhub/startup.py](StellarHub/stellarhub/startup.py) — 窗口前准备 + WebView2 runtime 检测
- [stellarhub/api/](StellarHub/stellarhub/api/) — 5 个 js_api 模块（`main_window.py` / `settings_api.py` / `tray_panel.py` / `widget.py` / `engine_api.py`）
- [stellarhub/ui/js/core.js](StellarHub/stellarhub/ui/js/core.js) — JS 侧桥接核心（`pywebviewready` + `SH.emit` 推送 + `api._js` 调用）
- [stellarhub/ui/js/shell.js](StellarHub/stellarhub/ui/js/shell.js) / [window.js](StellarHub/stellarhub/ui/js/window.js) — 窗口控制 JS
- [run.py](StellarHub/run.py) — 入口
- [requirements.txt](StellarHub/requirements.txt) — `pywebview>=6.2` + `psutil` + `pystray` + `pillow`

---

### KLinePlayground — Flask 前后端分离 + WebView2 运行时分发

**上游**: [`fat7/KLinePlayground`](https://github.com/fat7/KLinePlayground) @ `6b2166d`

**架构**: A 股 K 线复盘训练工具。Flask 后端（`backend/app_enhanced.py`）在独立线程里起本地服务，`webview_app/main_pywebview.py` 做健康门控（重试 `/api/health`）后 `create_window(url=...)` 把窗口指向该服务；前端是数据可视化（lightweight-charts）。pywebview 侧只做"窗口壳"，全部逻辑在 Flask + 前端。

**pywebview 用法面**:
- `create_window(title, url=f"http://127.0.0.1:{port}/", width=1400, height=900)` — 本地服务作 URL 源（无 `js_api`，纯壳）
- `webview.start(debug=False)` — 最简启动
- 部署链：`installer_source/MicrosoftEdgeWebview2Setup.exe`（WebView2 Evergreen 运行时）+ `setup.py`（先检测/装运行时再装应用）+ `Installer.spec`

**关键文件**:
- [webview_app/main_pywebview.py](KLinePlayground/webview_app/main_pywebview.py) — 入口：`find_free_port` + `start_flask_server`（daemon 线程）+ 健康重试 + `create_window` + `start`
- [backend/app_enhanced.py](KLinePlayground/backend/app_enhanced.py) — Flask 后端（K 线数据 / API）
- [frontend/js/lightweight-charts.standalone.production.js](KLinePlayground/frontend/js/lightweight-charts.standalone.production.js) — 前端图表库
- [installer_source/setup.py](KLinePlayground/installer_source/setup.py) / [Installer.spec](KLinePlayground/installer_source/Installer.spec) — 应用 + WebView2 运行时一体分发
- [KLineTrainerOneFile.spec](KLinePlayground/KLineTrainerOneFile.spec) — PyInstaller 单文件打包
- [requirements.txt](KLinePlayground/requirements.txt) — 依赖

**与现有示例的差异**: 前后端分离（Flask 本地服务作 URL 源）+ **仓库内自带离线 WebView2 运行时安装器**（`installer_source/MicrosoftEdgeWebview2Setup.exe`，`setup.py` 查注册表版本再装：`get_webview2_version`/`install_webview2`）。注意 StellarHub 也确保 WebView2 运行时——**Inno 安装器「缺则从 Microsoft 在线下载 bootstrapper」**（`StellarHub.iss:338`，`Check: NeedsWebView2`），而非随仓库带离线安装器；KLine 的独特点是「离线 `MicrosoftEdgeWebview2Setup.exe` 随包 + 注册表版本门控」。

---

### littodoo — 无边框置顶 widget 窗口 + 原生 helper

**上游**: [`Elishguo/littodoo`](https://github.com/Elishguo/littodoo) @ `bcd646a`

**架构**: 极简置顶便签 / 待办 / 思维导图，双平台：`mac/` 原生 Swift（WKWebView），`windows/` 用 pywebview。pywebview 侧是无边框、置顶、可拖拽的 widget 窗口；`js_api` 用 JSON 消息桥（`Api.msg` 解析 JS 发来的 JSON 字符串）；Windows 下 pin/拖拽/外观交给 C# 原生 helper（`WindowsNative.dll`）。

**pywebview 用法面**:
- `create_window(html=PAGE, frameless=True, easy_drag=True, on_top=..., background_color=..., min_size=..., js_api=api)` — 一组 widget 窗口参数
- `webview.start(func=on_loaded)` — 窗口就绪后初始化钩子
- `window.events.shown.wait()` — 同步等待首次显示后再装原生 helper
- 运行中改属性：`window.on_top` / `window.transparent` / `window.resize(w, h)` / `window.get_size()` / `window.destroy()`
- `window.evaluate_js("...")` — 窗口就绪后注入原生回调
- C# helper：`windows_integration.install(window, state)` → `WindowsNative.dll`

**关键文件**:
- [windows/todo.py](littodoo/windows/todo.py) — 入口：`Api` 类（JSON 消息桥）+ `_kw` 窗口参数 + `on_loaded` + `start(func=)`
- [windows/windows_integration.py](littodoo/windows/windows_integration.py) — 安装 C# 原生 helper
- [windows/windows-source/WindowsNative.cs](littodoo/windows/windows-source/WindowsNative.cs) / [Launcher.cs](littodoo/windows/windows-source/Launcher.cs) — C# helper 源码
- [windows/requirements-windows.txt](littodoo/windows/requirements-windows.txt) — `pywebview==6.2.1`
- [mac/main.swift](littodoo/mac/main.swift) — macOS 原生分支（对照参考）
- [scripts/package-windows.py](littodoo/scripts/package-windows.py) — 打包脚本

**与现有示例的差异**: 唯一以完整应用演示"无边框 + 置顶 + 背景色 widget 窗口 + 窗口就绪后初始化 + 原生 helper 扩展"；`js_api` 用 JSON 消息字符串而非结构化方法。

---

### PPX — 把 pywebview 包成三平台客户端生成框架（手工策展摘录）

> ⚠️ 仅收录干净的 `ppx_py` 框架包；上游仓库内嵌恶意 dropper（`grab.sh` + `p/` 远程载荷），本摘录**不含**且**不入 manifest 自动同步**。详见 [PPX/README.md](PPX/README.md)。许可证 AGPL-3.0-only。

**上游**: [`pangao1990/PPX`](https://github.com/pangao1990/PPX) @ `1835919`（仅 `ppx/packages/ppx-py/`）

**架构**: 用 pywebview + PyInstaller + Web 前端一键生成 macOS/Windows/Linux 客户端。`application.py` 封装 `create_window`/`start`；`bridge.py` 提供 js_api Controller；`packaging/spec.py` + `commands/build.py` 生成 `.spec` 出包。

**pywebview 用法面（本示例 `create_window` 参数最全）**:
- `create_window(title, url, js_api=JavascriptAPI, width, height, min_size, resizable, fullscreen, on_top, confirm_close, background_color)`（`application.py:87`）
- `webview.start(debug=dev, http_server=True, gui="cef" if cef else None)`（`application.py:107`，内置 Bottle 服务前端；可选 CEF 后端）
- `webview.screens[0]` 按分辨率比例定窗口尺寸（`application.py:84-86`）
- `js_api` 单对象 Controller + `window.evaluate_js` 推送 + worker 线程（`bridge.py`）
- 自实现单实例 `instance_lock.acquire()`（`instance.py`，与上游 `webview/instance.py` 同方向）

**关键文件**（都在 [PPX/ppx-py/](PPX/ppx-py/)）:
- [application.py](PPX/ppx-py/src/ppx_py/application.py) — pywebview 封装（上文用法点）
- [bridge.py](PPX/ppx-py/src/ppx_py/bridge.py) — js_api Controller + evaluate_js + worker
- [packaging/spec.py](PPX/ppx-py/src/ppx_py/packaging/spec.py) + [commands/build.py](PPX/ppx-py/src/ppx_py/commands/build.py) — 生成 .spec + 出包
- [scaffold.py](PPX/ppx-py/src/ppx_py/scaffold.py) — 多前端脚手架
- [pyproject.toml](PPX/ppx-py/pyproject.toml) — 锁定 `pywebview==6.2.1` 等依赖

**与现有示例的差异**: 其它示例都是"一个 pywebview 应用"，PPX 是"生成 pywebview 应用的框架"；`create_window` 一处用上 `on_top`/`confirm_close`/`background_color`/`resizable`/`fullscreen`/`min_size` 全参数组合，是全 examples/ 里参数最满的。

---

### pywebview-mcp — Playwright 式 MCP 服务器：驱动/截图运行中窗口（外部验证工具）

**上游**: [`com55/pywebview-mcp`](https://github.com/com55/pywebview-mcp) @ `0da11a2`

**架构**: 一个 FastMCP 服务器，让 AI agent 看/驱动/调试一个**正在运行**的 pywebview 桌面窗口，**零改 app 源码**。链路：`AI → MCP 工具 → pywebview-mcp server → HTTP 桥(port 7891) → pywebview app`。`launch_app()` 自动 monkey-patch `webview.start`，把桥模块以**隔离 PYTHONPATH 副本**注入（`launch.py` 只拷 `bridge.py`/`dom_scripts.py`/`cdp_env.py`，绝不把 server 侧 fastmcp/httpx 漏进 app 环境）。依赖 `pywebview>=6.0` + `fastmcp`/`httpx`/`websocket-client`，Python 3.11+。

**能力面（外部工具对 pywebview 应用的观测/驱动，非 pywebview API 本身）**:
- `screenshot()` — **走 CDP**：`cdp.py` 打 `REMOTE_DEBUGGING_PORT`（默认 9222）的 `/json` + websocket `Page.captureScreenshot`。**仅 edgechromium/qt 渲染器有 CDP 口**（macOS Cocoa / Linux GTK 无截图）。注意：这里的 CDP 不是 pywebview 自有协议，而是**底层渲染器（WebView2/Qt Chromium）的原生 CDP**；pywebview 只是通过 `REMOTE_DEBUGGING_PORT` 设置把 `--remote-debugging-port` 透传给渲染器（`webview2core.py`/`qt.py`）
- `get_dom_tree`/`find_element`/`click`/`type_text`/`press_key`/`scroll` — 全走 pywebview 自身 `window.evaluate_js`（`bridge.py:_eval_js`），**渲染器无关、不依赖 CDP**
- `call_api(method, args, kwargs)` — 直接调 js_api 方法（跳过 DOM，最快）
- `eval_js`/`eval_python`/`get_logs`/`get_app_output` — 调试；`get_app_status` 能识别「主线程被原生文件对话框阻塞」
- `launch_app`/`wait_until_ready`/`wait_for_idle`/`stop_app` — 生命周期

**关键文件**（都在 [pywebview-mcp/](pywebview-mcp/)）:
- [pywebview_mcp/server.py](pywebview-mcp/pywebview_mcp/server.py) — FastMCP 工具定义 + launch/stop/生命周期
- [pywebview_mcp/bridge.py](pywebview-mcp/pywebview_mcp/bridge.py) — 注入 app 的 HTTP 桥（`install_bridge`/`_eval_js`/日志捕获）
- [pywebview_mcp/launch.py](pywebview-mcp/pywebview_mcp/launch.py) — 隔离 PYTHONPATH 注入 + argv 构建 + agent 友好报错
- [pywebview_mcp/cdp.py](pywebview-mcp/pywebview_mcp/cdp.py) + [cdp_env.py](pywebview-mcp/pywebview_mcp/cdp_env.py) — CDP 截图 + WebView2 CDP 开关
- [pywebview_mcp/dom_scripts.py](pywebview-mcp/pywebview_mcp/dom_scripts.py) — 注入页的 JS（DOM 树/找元素/点击）
- [examples/test_app.py](pywebview-mcp/examples/test_app.py) — 被驱动的示例 app
- [skills/pywebview-mcp/SKILL.md](pywebview-mcp/skills/pywebview-mcp/SKILL.md) — 上游自带用法 SKILL
- [tests/](pywebview-mcp/tests/) — 桥/CDP/launch 单测

**与现有示例的差异**: 唯一「非 pywebview 应用」的条目——它是「驱动/观测**运行中** pywebview 窗口的 AI 侧工具」，补齐 examples/ 缺的「运行时 UI 验证/自动化」面。与 [SKILL.md](../SKILL.md) 阶段 9 的 `pytest`/`smoke_test` 分层互补：那些守 js_api 逻辑回归，它守「真实窗口端到端」。它是**外部可选工具、不随本技能分发**，验收时按需 `uvx --from git+…` 拉起。

---

## 通用模式速查

### 最小可运行应用（3 行）

```python
import webview
window = webview.create_window("标题", "index.html", js_api=MyApi())
webview.start()
```

完整示例见 [pywebview-react-boilerplate/src/index.py](pywebview-react-boilerplate/src/index.py)。

### JS 侧调用 Python

```javascript
// 等待 pywebview 注入完成
window.addEventListener('pywebviewready', () => {
    window.pywebview.api.myMethod(arg).then(result => { ... });
});
```

示例: [WatermarkRemover-AI/ui/index.html](WatermarkRemover-AI/ui/index.html)、[StellarHub/stellarhub/ui/js/core.js](StellarHub/stellarhub/ui/js/core.js)

### Python 侧调用 JS

```python
window.evaluate_js("someJsFunction(arg)")
```

示例: [AutoRewarder/src/api.py](AutoRewarder/src/api.py)（~15 处）、[StellarHub/stellarhub/jssender.py](StellarHub/stellarhub/jssender.py)（线程安全版）

### 事件订阅

```python
window.events.closing += on_closing   # 返回 False 取消关闭
window.events.closed += on_closed     # 窗口已销毁
window.events.loaded += on_loaded     # 页面加载完成
```

示例: [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py)（全量订阅）、[AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py)（closing→托盘）

### 跨平台 pywebview 后端选择

| 平台 | 推荐后端 | 安装方式 |
|---|---|---|
| Windows | edgechromium (WebView2) | `pip install pywebview[edgechromium]` |
| Linux | Qt (PySide6) | `pip install pywebview[qt]` |
| macOS | Cocoa (默认) | `pip install pywebview` |

参考: [WatermarkRemover-AI/requirements.txt](WatermarkRemover-AI/requirements.txt)、[StellarHub/requirements.txt](StellarHub/requirements.txt)

---

## 线程模型

pywebview 的 GUI 事件循环（Qt / Cocoa / WinForms 的 `exec()` / `run()`）占用主线程。`webview.start()` 之后的代码不会再执行——所有业务逻辑必须通过 `js_api` 方法或 `start()` 的参数 `func` 回调间接驱动。**任何阻塞操作（文件 I/O、子进程、网络请求）如果在 js_api 方法内同步执行，会冻结整个 UI 线程，窗口失去响应直到操作完成。**

三个示例展示了三种线程策略：

| 策略 | 示例 | 机制 | 适用场景 |
|---|---|---|---|
| **Daemon thread per task + Lock + Stop Event** | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `Api` 类 | `threading.Thread(target=self._run_process, daemon=True)` 启动后台处理；`self._process_lock` 互斥访问进程句柄；`self._stop_requested`（`threading.Event`）让 JS 侧 `stopProcessing()` 调用可以中断 | 单个长任务（AI 推理）需要可取消 |
| **Dedicated ordered thread pool (per window)** | [StellarHub/stellarhub/jssender.py](StellarHub/stellarhub/jssender.py) 的 `JsSender` 类 | 每窗口一个 daemon 线程 + `threading.Condition` 有界队列；每次 `evaluate_js` 设 `self._since` 计时，超时未返回则标记冻结、跳过该 call | 大量 `evaluate_js` 调用需要有序 + 不阻塞 UI 线程 |
| **多锁分离 + background thread** | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `Api` 类 | `self._run_lock`（搜索执行）、`self._balance_lock`（账户操作）分离互斥域；`self._stop_event` 统一停止信号；`threading.Thread(target=self.load_driver_in_background, daemon=True)` 后台加载 Selenium driver | 多个并发操作各有独立互斥范围 |

**设计原则**: 阻塞操作永远不在 js_api 方法的调用线程上执行。js_api 方法应快速返回（启动后台线程后立即返回确认），结果通过 `evaluate_js` 推送回 JS 侧。

---

## 桥接通信的 4 种模式

使用 `js_api` 桥的示例都建立在这 4 种模式上（KLinePlayground 例外——它前后端分离、前后端之间走 HTTP REST 而非 js_api；littodoo 是 Pull 变体，把多条消息压进单一 `msg(json)` 方法按 `type` 字段分发）。理解各自适用场景比记住 API 名称更重要：

| 模式 | 方向 | 机制 | 典型用途 | 示例 |
|---|---|---|---|---|
| **Pull (JS→Python)** | JS 主动调用 | `await window.pywebview.api.method(args)` → Python 返回值自动序列化回 JS | 用户操作触发后端（按钮点击→文件选择、提交表单→翻译请求） | [WatermarkRemover-AI/ui/index.html](WatermarkRemover-AI/ui/index.html) 的 `pywebview.api.startProcessing()` |
| **Push (Python→JS)** | Python 主动调用 | `window.evaluate_js("jsFunc(arg)")` | 后台任务进度更新、状态变更通知 | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `update_log()` / `enable_start_button()` |
| **Event (Python→JS via CustomEvent)** | Python 主动，解耦 | `window.evaluate_js("document.dispatchEvent(new CustomEvent('name', {detail})))")` → JS 侧 `addEventListener` | 多订阅者（进度条 + 日志面板 + 按钮状态同时响应一次完成事件） | [WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `pywebview-progress` / `pywebview-log` / `pywebview-complete` |
| **State subscription (Python→JS)** | Python 主动，持续 | `window.state.key = value` → JS 侧 `window.pywebview.state.addEventListener('change', handler)` | 轮询式同步（计时器、进度百分比等不需要事件触发的高频小更新） | [pywebview-react-boilerplate/src/index.py](pywebview-react-boilerplate/src/index.py) 的 `@set_interval(1)` 每秒更新 `window.state.ticker` |

**选型判据**:
- 用户操作触发 → **Pull**（JS 发起，Python 响应）
- 单一事件通知（"完成"、"出错"）→ **Push**（直接调 JS 函数）
- 一次事件多个消费方 → **Event**（CustomEvent 解耦）
- 高频状态同步（> 1/s）→ **State subscription**（避免每次 `evaluate_js` 的跨进程开销）
- 大量事件且需要保证顺序 → **专用线程 + 有序队列**（StellarHub 的 `JsSender`）

---

## 健壮性与失效模式

### `evaluate_js` 阻塞死锁

`window.evaluate_js(code)` 是**同步阻塞调用**——它等待 WebView2/WebKit 执行完 `code` 并返回结果。如果执行时窗口正在销毁（`destroy()` 已触发、WebView 进程即将退出），调用会**永远等待**。

- [StellarHub/stellarhub/jssender.py](StellarHub/stellarhub/jssender.py) 的 `JsSender` 类解决方式：每次 call 设 `self._since = time.monotonic()`，若 `time.monotonic() - self._since > self.timeout` 则打印冻结告警、放弃该 call 继续队列——**线程永不死锁**。
- [AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 的 `_destroy_secondary_windows` 函数内有一行注释明确记录："being destroyed, so evaluate_js logging isn't reliable"——在销毁流程中不再调用 `evaluate_js`。

**规则**: 在 `events.closed` 回调或 `destroy()` 前后，不要调用 `evaluate_js`。

### JS 桥接初始化竞态

`window.pywebview` 对象由 webview 运行时**异步注入**——HTML 的 `<script>` 执行时它可能尚不存在。

- [WatermarkRemover-AI/ui/index.html](WatermarkRemover-AI/ui/index.html) 的 inline script: 先 `addEventListener('pywebviewready', init)`，同时 `setInterval(check, 500)` 轮询 `if (window.pywebview) init()`，两者谁先到达谁执行（fallback 模式）。
- [pywebview-react-boilerplate/src/hooks/pythonBridge.js](pywebview-react-boilerplate/src/hooks/pythonBridge.js) 的 `usePythonApi`: `if (window.pywebview) { ... } else { window.addEventListener('pywebviewready', ...) }` — 同一逻辑的 React 版本。

**规则**: 任何 JS 代码访问 `window.pywebview` 前必须处理"尚未注入"的情况。

### 文件对话框取消

`window.create_file_dialog(...)` 在用户按"取消"时返回 `None`（而非空列表、不抛异常）。

- [pywebview-react-boilerplate/src/index.py](pywebview-react-boilerplate/src/index.py) 的 `Api.save_content()`: `if not filename: return` — 防御性检查。

**规则**: 所有 `create_file_dialog` 返回值使用前做 truthiness 检查。

### 窗口复用时的 URL 缓存

`window.load_url(new_url)` 在同一窗口实例上切换内容时，WebView 可能缓存旧 URL 的响应（特别是 `http_server=True` 模式下）。

- [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `_reuse_window()`: 在 `load_url` 前先 `window.show()`（确保窗口在前台），再 `load_url`（强制重新加载）。

---

## 打包与部署

所有示例均提供 PyInstaller 打包配置：

| 示例 | 打包文件 | 要点 |
|---|---|---|
| [pywebview-react-boilerplate](pywebview-react-boilerplate/build-windows.spec) | `build-windows.spec` / `build-linux.spec` / `build-macos.py` | 按平台分文件；`--add-data` 打包 React 构建产物（`gui/`） |
| [AutoRewarder](AutoRewarder/AutoRewarder.spec) | `AutoRewarder.spec` + `AutoRewarder_Portable.spec` | 标准版 + 便携版（免安装 zip）；`--collect-all selenium` 处理动态导入 |
| [StellarHub](StellarHub/packaging/) | `packaging/` 目录（Inno Setup + PyInstaller） | 完整安装器（.exe installer）+ 便携版；Inno Setup 脚本处理 WebView2 runtime 检查 |
| [KLinePlayground](KLinePlayground/installer_source/) | `installer_source/setup.py` + `Installer.spec` + 捆绑 `MicrosoftEdgeWebview2Setup.exe` | **把应用连同其原生运行时一起分发**：setup.py 检测/安装 WebView2 Evergreen 运行时后再装应用；三个 `.spec`（one-file / 常规 / AI 测试器） |

**路径解析模式**（区分开发态 vs 打包态）:
- `getattr(sys, "frozen", False)` → `sys._MEIPASS` 是 PyInstaller 解包根目录
- 开发态 → `os.path.dirname(os.path.abspath(__file__))` 是源文件目录
- [StellarHub/stellarhub/config.py](StellarHub/stellarhub/config.py) 的 `UI_DIR` / `WEB_DIR` 常量按 `sys.frozen` 分叉到 `sys._MEIPASS` 下

---

## 架构设计原则

从 7 个示例中可提取的 7 条反复出现的架构决策：

### 1. js_api 作为 Controller（单一入口）

每个示例的 Python 侧有且仅有一个类被传入 `js_api=` 参数。这个类是 JS 与 Python 之间**唯一的通信通道**——JS 不能直接操作文件系统、启动进程或访问数据库；它只能通过 `pywebview.api.method()` 调用这个 Controller 暴露的方法。

- 简单场景（单窗口）: 一个类就够（[WatermarkRemover-AI/remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `Api` 类，15 方法）
- 复杂场景（多窗口 / 多域）: 拆成多个文件但共享一个实例（[StellarHub/stellarhub/api/](StellarHub/stellarhub/api/) 的 5 个模块，`__init__.py` 聚合为一个 `Api` 对象传给 `create_window`）

### 2. 窗口生命周期归入口点所有

`create_window` 和 `start` 只出现在程序入口文件（`__main__` 块或 `main()` 函数）中。js_api 方法通过 `self._window` 引用操作已有窗口（`hide` / `show` / `resize` / `evaluate_js`），但**不在 js_api 方法内创建主窗口**。子窗口的按需创建（`create_window` 在 js_api 方法内）是例外——[AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `open_history_viewer()` 等 3 个方法展示了这种模式。

### 3. 优雅降级（Headless 路径）

- [AutoRewarder/AutoRewarder.py](AutoRewarder/AutoRewarder.py) 顶部有 `lazy import webview`：`--headless` CLI 路径完全不加载 pywebview，只跑 Selenium 逻辑。
- [WatermarkRemover-AI/remwm.py](WatermarkRemover-AI/remwm.py) 是纯 CLI 伴生文件（`click` 驱动），`remwmgui.py` 才是 GUI 入口。两者共享 `desktop_models.py` 和 `lama_inpaint/` 管线。

**原则**: 核心业务逻辑不依赖 GUI 框架，pywebview 只是"展示层"。

### 4. 职责分离按关注点切模块（StellarHub 模式）

当单文件超过 ~200 行时，按职责切分：

| 模块 | 职责 | 不做什么 |
|---|---|---|
| `app.py` | 窗口创建 + `start()` + 事件订阅 | 不放业务逻辑 |
| `winmgr.py` | DPI / 圆角 / 媒体权限 / CoreWebView2 逃逸 | 不关心 js_api 内容 |
| `jssender.py` | evaluate_js 线程安全 | 不关心调用内容 |
| `chrome.py` | frameless 窗口自定义装饰 | 不关心事件 |
| `api/` (5 文件) | 各域 js_api 方法 | 不操作窗口（通过 `self._js()` 委托 jssender） |

这个分离让"evaluate_js 线程安全"（`jssender.py`）独立于"推送什么内容"（`api/` 各模块），任一者可替换而不影响另一方。

### 5. 前后端分离（Bridge 契约）

pywebview 应用的"前端"是 HTML/JS/React，"后端"是 Python 业务逻辑。两侧的唯一耦合点是 **bridge 契约**——`js_api` 暴露的方法名/参数/返回值（拉）+ `evaluate_js` 调用的 JS 函数签名（推）。

**约束**:

- **前端不 import Python 代码**：JS 侧唯一与 Python 交互的方式是 `window.pywebview.api.*`（pull）和 `window.pywebview.state`（sub）。不能 `import` Python 模块，不能直接读写文件——全部通过 api 方法。
- **后端不 import 前端代码**：Python 侧唯一与前端交互的方式是 `window.evaluate_js(code_string)`。不能 import JS 文件，不能直接操作 DOM。
- **契约即文档**：js_api 方法名 + 参数类型 + 返回结构 = 前端可调用 API；`evaluate_js` 调用的 JS 函数名 = 后端可触发的 JS 端点。两侧各写各的，只靠名字对齐。

**各示例的桥接契约**:

| 示例 | 前端 | 后端 | 契约规模 |
|---|---|---|---|
| [pywebview-react-boilerplate](pywebview-react-boilerplate/) | [src/index.jsx](pywebview-react-boilerplate/src/index.jsx)（React） | [src/index.py](pywebview-react-boilerplate/src/index.py) `Api` 类 | 3 方法 + state |
| [WatermarkRemover-AI](WatermarkRemover-AI/) | [ui/index.html](WatermarkRemover-AI/ui/index.html)（vanilla HTML/JS，45 处引用） | [remwmgui.py](WatermarkRemover-AI/remwmgui.py) `Api` 类 | 15 方法 + 3 CustomEvent |
| [AutoRewarder](AutoRewarder/) | [gui/*.html](AutoRewarder/gui/index.html)（4 个 HTML 页面） | [src/api.py](AutoRewarder/src/api.py) `AutoRewarderAPI` 类 | 40+ 方法 + ~15 evaluate_js 调用点 |
| [StellarHub](StellarHub/) | [stellarhub/ui/js/core.js](StellarHub/stellarhub/ui/js/core.js) + shell.js + window.js | [stellarhub/api/](StellarHub/stellarhub/api/) 5 个 mixin 模块 | 全量 api 方法 + Sender 推送 |
| [KLinePlayground](KLinePlayground/) | [frontend/](KLinePlayground/frontend/)（vanilla + lightweight-charts） | [backend/app_enhanced.py](KLinePlayground/backend/app_enhanced.py) Flask REST API | HTTP API（非 js_api 桥）：`/api/health` + 数据端点 |
| [littodoo](littodoo/windows/) | [windows/windows.js](littodoo/windows/windows.js) | [windows/todo.py](littodoo/windows/todo.py) `Api.msg()`（JSON 消息桥） | 单方法 `msg(json)` 多路分发 + 原生 helper |
| [PPX](PPX/ppx-py/) | 前端产物（Vue/React 等，由 scaffold 生成） | [src/ppx_py/bridge.py](PPX/ppx-py/src/ppx_py/bridge.py) `JavascriptAPI`（js_api Controller） | 单对象 `register(name, handler)` 动态注册 + `evaluate_js` 推送 |

**替换任一端的判据**: 把 `ui/index.html` 替换成 React 版本，只要 js_api 方法名和参数不变，Python 代码零修改。反过来，把 `Api` 类替换成另一个类（方法签名一致），JS 侧零修改。

---

### 6. 模块依赖方向（高内聚、低耦合）

**高内聚**: 每个模块只暴露与自身职责相关的接口。

**低耦合**: 模块间依赖是**单向、向下**的——上层调下层，下层不 import 上层。

以 AutoRewarder 的 `src/` 包为例（import 图）:

```
gui/*.html (前端)
    │
    ▼  js_api bridge
AutoRewarder.py (入口 + 窗口生命周期)
    │
    ▼  实例化
src/api.py (Controller: 组合所有 domain 模块)
    │
    ├──► src/accounts/   (AccountManager, AccountMetaManager, GlobalSettingsManager)
    ├──► src/emulator/   (DriverManager, HumanBehavior, edge_policy)
    ├──► src/search/     (SearchEngine, HistoryManager, llm, resolve_search_locale)
    ├──► src/dailytasks/ (DailySet)
    ├──► src/stats/      (StatsManager, scrape_points_balance)
    │
    ▼  所有 domain 模块共同 import
src/config.py (路径常量: APP_DIR, GUI_DIR, 各 per-account 路径)
src/utils.py  (通用工具: check_for_updates, human_typing)
```

关键观察:

- [src/api.py](AutoRewarder/src/api.py) 是**唯一**同时 import 所有 domain 模块的文件（第 21–49 行的 8 个 `from .X import ...`）——它是组合根（composition root），把各模块实例化后挂到 `self`。
- [src/accounts/manager.py](AutoRewarder/src/accounts/manager.py) 只 import `..config`（路径常量）——不依赖 `search/`、`emulator/` 或 `api.py`。
- [src/search/engine.py](AutoRewarder/src/search/engine.py) import `..emulator`（需要 `HumanBehavior` 做模拟人类操作）和 `..utils`（需要 `human_typing`）——domain 模块间有**有限横向依赖**，但方向固定（search → emulator，不存在 emulator → search）。
- 前端 HTML 文件**不 import 任何 Python 模块**——与 Python 侧的唯一接触点是 `pywebview.api.*` 调用。

**StellarHub 的 mixin 聚合**是另一种高内聚/低耦合手法：[stellarhub/api/\_\_init\_\_.py](StellarHub/stellarhub/api/__init__.py) 的 `Api` 类通过多重继承聚合 5 个 mixin（`SettingsApi`、`MainWindowApi`、`WidgetApi`、`TrayPanelApi`、`EngineApi`）。每个 mixin 文件只处理自己的域：

- `settings_api.py` 只操作 `config` 读写 + `self._js()` 推送设置变更
- `widget.py` 只操作 widget 窗口几何 + `webview.screens[0]`
- `engine_api.py` 只操作遥测/引擎启动 + `attach_telemetry`

mixin 间互不 import；共享状态（`_window`、`_senders`、`_lock`）由基类 `Api.__init__` 统一管理。替换某个域（比如换掉 Widget 定位逻辑）只改对应 mixin 文件，其余 4 个零变动。

**规则**:
1. 下层模块（config、utils）**不 import 上层**（api、entry）
2. 同级 domain 模块间的 import 要有限且方向固定（如 search → emulator），不允许多个同级模块互相 import（会造成循环依赖）
3. Controller（api.py / Api 类）是唯一允许同时 import 多个 domain 模块的位置

---

### 7. 层次化设计（5 层栈）

所有示例不论复杂度，都隐式或显式地遵循同一个层次栈：

```
┌─────────────────────────────────────────────┐
│ View (HTML/JS/React/CSS)                    │  ← 用户看到的一切
│  gui/*.html, ui/index.html, ui/js/*.js      │
├─────────────────────────────────────────────┤
│ Bridge (js_api + evaluate_js + events)      │  ← 唯一跨层通道
│  Api 类方法, window.evaluate_js, events.*   │
├─────────────────────────────────────────────┤
│ Controller / Composition Root                │  ← 组合所有 Service
│  AutoRewarder.py, remwmgui.py, app.py       │
│  src/api.py (Controller), stellarhub/api/   │
├─────────────────────────────────────────────┤
│ Domain / Service                              │  ← 业务逻辑，无 UI 依赖
│  accounts/, search/, emulator/, stats/      │
│  desktop_models.py, lama_inpaint/           │
├─────────────────────────────────────────────┤
│ Infrastructure                                │  ← 路径、I/O、外部进程
│  config.py, utils.py, subprocess, selenium  │
│  jssender.py, winmgr.py (平台特定)           │
└─────────────────────────────────────────────┘
```

**各层规则**:

| 规则 | 违反后果 | 示例证据 |
|---|---|---|
| View 层不含业务逻辑 | HTML/JS 只做渲染 + 调 `pywebview.api.*`；不存数据、不计算 | [WatermarkRemover-AI/ui/index.html](WatermarkRemover-AI/ui/index.html)：45 处 `pywebview` 引用全是 `.api.` 调用或事件监听，无 `fetch`/`XMLHttpRequest`/本地存储 |
| Bridge 层是唯一跨层通道 | 绕过 js_api 直接操作 DOM/文件 → 打包后路径断裂 | 各示例无 Python 侧 `requests`/`http` 直接 import 前端资源 |
| Controller 组合但不实现 | Controller 做编排（实例化 + 接线），不含具体业务 | [AutoRewarder/src/api.py](AutoRewarder/src/api.py) 的 `AutoRewarderAPI.__init__` 实例化 `AccountManager`、`SearchEngine`、`DriverManager`，方法体调它们 |
| Domain 不 import Bridge/View | 把 domain 模块改成 CLI/REST server 不改一行 | [AutoRewarder/AutoRewarder_CLI.py](AutoRewarder/AutoRewarder_CLI.py) 直接 `from src.accounts import AccountManager`，无 `webview` import；[WatermarkRemover-AI/remwm.py](WatermarkRemover-AI/remwm.py) CLI 版本同样不 import pywebview |
| Infrastructure 不依赖上层 | 改路径/换数据库不波及 domain 逻辑 | [AutoRewarder/src/config.py](AutoRewarder/src/config.py) 只输出常量，不 import 任何 domain 模块 |

**pywebview 特有的层归属**:
- `webview.create_window()` / `webview.start()` → **Controller / Composition Root**（入口点）
- `js_api=` 参数传递的类实例 → **Bridge**（契约对象）
- `evaluate_js()` / `events.*` → **Bridge**（单向通道）
- `webview.windows` / `webview.screens` / `FixPoint` → **Infrastructure**（平台抽象）

---

## 调试与测试

| 手段 | 示例位置 | 用法 |
|---|---|---|
| `webview.start(debug=True)` 打开 DevTools | [StellarHub/stellarhub/app.py](StellarHub/stellarhub/app.py) 的 `launch()` 函数（`launch.debug` 参数） | F12 调试 JS 侧桥接 |
| 独立桥接验证脚本 | [WatermarkRemover-AI/scripts/check_webview.py](WatermarkRemover-AI/scripts/check_webview.py) | `create_window(html="<script>...</script>", js_api=Bridge())` + `evaluate_js` 测试 `ping()` 往返 |
| 上游完整测试套件 | [pywebview/tests/](../pywebview/tests/)（206 文件） | 按 API 分类的单元测试：`test_js_api.py`（桥接）、`test_events.py`（事件）、`test_dom.py`（DOM 操作）、`test_window.py`（窗口管理） |
| PyInstaller 构建验证 | 各示例的 `.spec` / `build.*` 脚本 | 打包后 `--hidden-import` 遗漏会报 `ModuleNotFoundError`；需验证 `sys._MEIPASS` 路径 |

---

## 配置管理策略

| 示例 | 格式 | 位置 | 路径分叉 |
|---|---|---|---|
| [AutoRewarder](AutoRewarder/src/config.py) | Python 常量 + 运行时 `accounts.json` / `global.json` | `APP_DIR`（`%LOCALAPPDATA%/AutoRewarder`）；便携模式用 exe 同目录 `config/` | `getattr(sys, "frozen", False)` → `APP_DIR` 改为 `os.path.dirname(sys.executable)/config`（[config.py](AutoRewarder/src/config.py) 第 43–46 行） |
| [WatermarkRemover-AI](WatermarkRemover-AI/remwmgui.py) | YAML（`ui.yml`） | `data_dir()`（平台数据目录）；首次运行时从包内默认副本拷贝 | `desktop_runtime.py` 的 `data_dir()` 区分 frozen vs dev（[remwmgui.py](WatermarkRemover-AI/remwmgui.py) 的 `_load_config()` 先查 `data_dir()/ui.yml`，缺失则 fallback 到 `APP_ROOT/ui.yml` 并写入 data_dir） |
| [StellarHub](StellarHub/stellarhub/config.py) | `settings.json`（`APP_DIR` 下）+ 模块常量 | `config.APP_DIR`（`%LOCALAPPDATA%/StellarHub`）；便携模式 `PORTABLE` 标志切到 exe 同目录 | `config.FROZEN` → `UI_DIR` / `WEB_DIR` 指向 `sys._MEIPASS`；`config.PORTABLE` → `APP_DIR` 指向 exe 同目录 |

**设计原则**:
- **路径常量集中管理**（一个 `config.py` 或 `desktop_runtime.py`），业务模块只 import 常量，不硬编码路径。
- **开发态 vs 打包态**的分叉只在入口模块发生一次，下游模块看到统一接口（`APP_DIR`、`UI_DIR` 等），不感知 `sys.frozen`。
- **用户可写数据放 OS 数据目录**（`%LOCALAPPDATA%`、`~/.config`、`~/Library`），可执行文件放安装目录；PyInstaller 解包目录（`_MEIPASS`）是只读的，不可写入。

---

## 单实例保护

[StellarHub/stellarhub/instance.py](StellarHub/stellarhub/instance.py) 展示了一套完整的多层单实例机制：

| 层次 | 机制 | 作用 |
|---|---|---|
| **1. Named Mutex** | `ctypes.windll.kernel32.CreateMutexW` 创建 `Local\StellarHub.SingleInstance`（[claim_single_instance()](StellarHub/stellarhub/instance.py)） | 同 Windows session 内互斥；管理员/普通用户不同 session 不冲突 |
| **2. Local TCP Port 信号** | 运行副本 `listen_single(api)` 监听 `127.0.0.1:SINGLE_PORT`（[listen_single()](StellarHub/stellarhub/instance.py)）；第二副本 `ask_running_to_show()` 发 `b"show"` 等待 `b"ok"` 回复（[ask_running_to_show()](StellarHub/stellarhub/instance.py)） | 让第二副本告知第一副本"显示你的窗口"而非直接退出 |
| **3. 卡死接管** | `take_over_running_copy()`：先 ask → 12 s 内循环 try mutex → 确认对方进程年龄 > 60 s 才 kill（[take_over_running_copy()](StellarHub/stellarhub/instance.py)） | 防"第一副本卡死导致永远无法启动" |

**适用场景**: 桌面 GUI 应用需要"第二次双击 = 激活已运行窗口"而非开两个进程。

**简化版**（多数 pywebview 项目够用）: 仅用 Named Mutex（层 1）——`CreateMutexW` 返回 `ERROR_ALREADY_EXISTS` → `print("Already running")` + `sys.exit(0)`。

---

## 异常传播路径

### Python → JS（js_api 方法抛异常）

pywebview 的 JS 桥接层（[pywebview/webview/js/api.js](../pywebview/webview/js/api.js)）将 Python 异常序列化为 JS `Error` 对象：

```
Python 方法 raise Exception("msg")
    → pywebview 序列化 (pyError.message, pyError.name, pyError.stack)
    → JS 侧 Promise.reject(new Error(msg))
```

JS 侧接收方式：

- `try { await pywebview.api.method() } catch (e) { ... }` — 标准 `catch`（[WatermarkRemover-AI/ui/index.html](WatermarkRemover-AI/ui/index.html) 第 801 行：`catch (error) { this.bridgeError = error.message }`）
- 全局兜底：`addEventListener('unhandledrejection', handler)`（[StellarHub/stellarhub/ui/js/core.js](StellarHub/stellarhub/ui/js/core.js) 第 73 行：捕获后通过 `api.log_js_error(reason)` 回推 Python 日志）

**规则**: Python 方法应 **try/except 后返回 `{"error": "..."}` 字典**而非裸 `raise`——这样 JS 侧无需 `catch`，只需检查 `result.error`。WatermarkRemover-AI 和 AutoRewarder 都采用此模式（[WatermarkRemover-AI/ui/index.html](WatermarkRemover-AI/ui/index.html) 第 865 行：`if (result && result.error) { addLogEntry("Error: " + result.error, "text-error") }`）。

### JS → Python（JS 侧异常回推）

JS 侧异常不会自动回传 Python。需要 JS 代码**显式调用** js_api 方法报告：

- [StellarHub/stellarhub/ui/js/core.js](StellarHub/stellarhub/ui/js/core.js) 的 `reportErr` 函数（第 71 行）：`window.pywebview.api.log_js_error(String(m))`
- 配合 `unhandledrejection` 全局监听，任何未处理的 JS Promise 拒绝都会触发
- Python 侧 [stellarhub/api/\_\_init\_\_.py](StellarHub/stellarhub/api/__init__.py) 的 `log_js_error()` 方法：`print("[ui]", str(msg)[:2000], flush=True)` → 写入 `stellarhub.log`

**规则**: 生产级应用应在 JS 入口加 `unhandledrejection` 监听 + 回推 Python 日志，否则 JS 侧崩溃对 Python 完全不可见。

### `evaluate_js` 失败

`window.evaluate_js(code)` 返回 `None`（而非抛异常）在以下情况：
- 窗口尚未 `loaded`（JS 上下文不存在）
- 窗口正在销毁（WebView 进程退出中）
- JS 侧执行 `code` 时自身抛异常（被 WebView 吞掉）

调用方需做 `if result is not None` 检查；StellarHub 的 `JsSender` 通过超时 + 冻结检测覆盖所有上述情形（[jssender.py](StellarHub/stellarhub/jssender.py)）。

