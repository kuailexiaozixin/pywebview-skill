# pywebview 源码模块路由

本文件是 `pywebview/` 目录（上游快照，r0x0r/pywebview @ master）的导航图。
不解释 API（上游 docstring 已够），而是回答：**"X 行为在哪实现 / 排查 X 异常时看哪个文件"**。

本技能用途是使用 pywebview，不修改其源码；此图帮助理解内部机制以正确调用 API。

同步替换时本文件保留（位于技能根目录，不在 `pywebview/` 快照内）。

---

## 1. 模块地图（含关键符号）

```
pywebview/                    ← 上游快照根目录
├── webview/                  ← Python 包（pip install pywebview 安装的就是这个）
│   │
│   │  ─── 公开 API 层 ───
│   ├── __init__.py
│   │   • create_window()     工厂函数：构造 Window 实例入 windows 列表；
│   │                         若 start() 已执行（guilib 非 None）则立即创建 GUI 窗口
│   │   • start()            GUI 主循环入口：init backend → load JS → create server
│   │                         → create master window → thread(func) → guilib.create_window
│   │   • active_window()    返回当前焦点 Window（委托 guilib.get_active_window）
│   │   • FileDialog         IntEnum: OPEN=10, FOLDER=20, SAVE=30（旧名 OPEN_DIALOG 已 deprecate）
│   │   • settings           ImmutableDict：ALLOW_FILE_URLS / JS_API_MAX_DEPTH / DRAG_REGION_SELECTOR 等
│   │   • windows[]          全局 Window 实例列表（destroy() 后不清除）
│   │   • screens            惰性属性：__getattr__ 拦截，首次访问时初始化 guilib 并枚举显示器
│   │   • __generate_ssl_cert()  自签 RSA-2048 证书（start(ssl=True) 时生成临时 keyfile/certfile）
│   │
│   │  ─── 核心类 ───
│   ├── window.py
│   │   • Window             主类：uid, title, gui 引用, events 容器, state, dom
│   │   • 装饰器 @_shown_call / @_loaded_call / @_before_load_call
│   │   │     等待对应事件 set()（timeout=20s）才放行方法体；
│   │   │     在 blocking handler 内调用则跳过等待（死锁规避）
│   │   • 装饰器 @_protected
│   │   │     标记方法不出现在 JS API 中（load_url / load_html / evaluate_js / run_js /
│   │   │     create_file_dialog / expose）——JS 无法调用
│   │   • 属性: width, height, x, y（getter 需 _shown_call 保护；_shown_call 前访问 raise）
│   │   • 方法: load_url() / load_html() / load_css() / set_title() / clear_cookies() /
│   │     get_cookies() / get_current_url() / destroy() / show() / hide() /
│   │     set_window_size() / resize(w,h,fix_point) / maximize() / minimize() / restore() /
│   │     toggle_fullscreen() / move(x,y) / run_js() / evaluate_js() /
│   │     create_confirmation_dialog() / create_file_dialog() / expose()
│   │   • _initialize()     初始化 gui 引用、resolve URL、fire events.initialized
│   │   • evaluate_js()     核心方法：支持同步（阻塞等结果）和异步（callback）两种模式；
│   │                       内部构造 pywebview._invoke() 的 JS 调用字符串
│   │   • _create_server()  为 WSGI app / 本地文件创建独立 BottleServer 实例
│   │
│   ├── event.py
│   │   • Event              核心事件类：_items (handler 列表) + threading.Event
│   │     • blocking (should_lock=True): 同步执行 handler（主线程），返回值可取消（any False → 取消）
│   │     • non-blocking: 在后台线程执行 handler（不阻塞 GUI）
│   │     • set(*args)      触发事件，遍历 handler；blocking 模式下 handler 不能是 async
│   │     • __add__ / __sub__  支持 events.x += handler / events.x -= handler 语法
│   │   • EventContainer     window.events 的容器，按属性名存储各 Event 实例
│   │   • in_blocking_handler()  线程局部变量检测（防 evaluate_js 在 blocking handler 内调用）
│   │
│   ├── state.py
│   │   • State(dict)       Python→JS 状态同步容器
│   │     • __setitem__     触发 evaluate_js 通知 JS 侧（_set key, value, token）
│   │     • add_event_listener(type, handler)  监听 JS 侧 state 变更回调（change / delete）
│   │   • StateEventType    CHANGE='change' / DELETE='delete'
│   │   • _HALT_UPDATE 前缀  JS 侧内部写入不带 token 时 Python 不触发 handler
│   │
│   │  ─── JS 桥接注入层 ───
│   ├── js/                   运行时注入到每个 WebView 的 JS 代码（Python 模板 → token 替换）
│   │   ├── api.js            核心桥接：window.pywebview 对象
│   │   │   • _createApi()   遍历 Python 端暴露的方法列表，生成 JS 可调用 proxy
│   │   │   • _invoke(func, params, id, token)  JS→Python 调用入口
│   │   │   • _checkValue()  Python 异常 → JS Error reject
│   │   │   • _return()      Python 返回值 → Promise.resolve
│   │   │   • 保护: reservedWords 过滤 / _protected 方法不出现在 funcList
│   │   ├── state.js          window.pywebview.state 字典实现 + change/delete CustomEvent
│   │   ├── customize.js      自定义注入 CSS（drag region / text_select / 背景色）
│   │   ├── finish.js        页面加载完成：触发 pywebviewready 事件 + 初始化 API
│   │   └── lib/             工具函数（DOM 序列化、getNodeId、insertNode）
│   │
│   │  ─── DOM 操作子包 ───
│   ├── dom/
│   │   ├── dom.py            DOM 类：get_element(selector) / get_elements / create_element /
│   │   │                     body / document / window 属性；每次 loaded 事件后重置缓存
│   │   ├── element.py        Element 类：click() / set_value() / add_event_handler /
│   │   │                     query_selector() / 属性读写（通过 evaluate_js 实现）
│   │   ├── event.py         DOM 事件辅助
│   │   ├── classlist.py     CSS classList 操作（add / remove / toggle）
│   │   ├── propsdict.py     属性字典（DOM 属性序列化/反序列化）
│   │   └── __init__.py      ManipulationMode 枚举（LastChild/FirstChild/Before/After/Replace）
│   │                        + DOMEventHandler dataclass（callback / prevent_default /
│   │                          stop_propagation / debounce）
│   │
│   │  ─── 平台后端（互斥加载） ───
│   ├── platforms/
│   │   ├── edgechromium.py  Windows WebView2：CoreWebView2 初始化 / 权限 / 事件 /
│   │   │                   evaluate_js 走 CoreWebView2.ExecuteScriptAsync
│   │   ├── webview2core.py  CoreWebView2 辅助：grant_media() / ZoomFactor / 内存限制
│   │   │                   （直接 ctypes 调 Win32 + 调 .NET CoreWebView2 对象）
│   │   ├── winforms.py      Windows WinForms（旧默认）：pythonnet 桥接 System.Windows.Forms；
│   │   │                   evaluate_js 走 WebView2 的 postWebMessage
│   │   ├── winui3.py        Windows WinUI 3：Windows App SDK（Python 3.11+）；
│   │   │                   不支持 fallback（显式指定 gui='winui3' 时 import 失败直接 raise）
│   │   ├── win32.py         Win32 API 底层工具：DPI 感知 / 圆角 / SetProcessDpiAwareness /
│   │   │                   进程管理（TerminateProcess）
│   │   ├── qt.py            Qt（PySide6 / PyQt5 / PyQt6）：QWebEngineView 或 QWebView；
│   │   │                   evaluate_js 走 page.runJavaScript()
│   │   ├── gtk.py           GTK（Linux）：WebKit2GTK 或旧 WebKit
│   │   ├── cocoa.py         macOS Cocoa：WKWebView（Webkit.framework via PyObjC）
│   │   └── android/         Android（Kivy 驱动）：PyWebView（Java 侧）+
│   │                         @JavascriptInterface 桥接
│   │
│   │  ─── 辅助模块 ───
│   ├── guilib.py            后端选择引擎：
│   │   • initialize(forced_gui) 按平台 + gui 参数 + PYWEBVIEW_GUI 环境变量决定加载哪个
│   │   • Windows: ['winforms', 'winui3']（默认）或单选
│   │   • Linux: ['gtk', 'qt']（默认）
│   │   • macOS: ['cocoa', 'qt']（默认）
│   │   • 每个 backend 的依赖库缺失 → try/except ImportError → 尝试下一个
│   ├── http.py               内置 Bottle 服务器：
│   │   • start_global_server(port, urls, server)  服务本地文件 / WSGI app
│   │   • BottleServer 基类  每个窗口可创建独立 server 实例
│   │   • 支持 SSL（自签证书）/ 自定义 port / 自定义 server class
│   ├── menu.py               Menu / MenuItem 数据类（桌面应用菜单）
│   ├── screen.py             Screen 数据类（width/height/x/y/primary）+ FixPoint 枚举
│   ├── errors.py             WebViewException / JavascriptException / SecurityException
│   ├── localization.py       菜单/对话框本地化字符串（original_localization dict）
│   ├── util.py               内部工具：
│   │   • abspath()          解析文件路径（frozen / dev 两种模式）
│   │   • token / _TOKEN     每实例唯一桥接 token（防跨窗口消息注入）
│   │   • js_api_guard()     js_api 安全：protected 检查 / origin 白名单 / 递归深度限制
│   │   • call_maybe_async() 同步/异步函数统一调用器
│   │   • set_event_loop()   管理 asyncio event loop（async js_api 方法 / 事件 handler）
│   │   • is_app() / is_local_url()  判断 URL 是 WSGI app / 本地路径
│   │   • load_js_files()    注入 js/ 目录所有文件到窗口（fail-fast 检查）
│   │   • set_local_tls_cert() / ImmutableDict
│   ├── _pythonnet.py         Windows .NET 互操作：加载 pythonnet + CoreWebView2 程序集
│   ├── __pyinstaller/        PyInstaller 钩子：hook-webview.py（收集 JS 文件 / 平台后端）
│   ├── lib/                  平台依赖二进制
│   │   └── Microsoft.Web.WebView2/  WebView2 SDK 的 .NET DLL（edgechromium/winforms 后端需要；
│   │                                PyInstaller 打包时自动收集到输出目录）
│   ├── models.py             内部数据模型
│   └── py.typed             PEP 561 标记
│
├── interop/                  Android Java 侧桥接（与 webview/platforms/android/ 配对）
│   └── android/
│       ├── PyJavascriptInterface.java    @JavascriptInterface 入口
│       ├── JsApiCallbackWrapper.java     JS→Python 回调接口
│       ├── EventCallbackWrapper.java     事件回调接口
│       ├── JavascriptValueCallback.java  JS 方法返回值回调
│       ├── PyWebChromeClient.java        自定义 WebChromeClient（alert/confirm 对话框）
│       ├── PyWebViewClient.java          自定义 WebViewClient（页面导航/加载事件）
│       └── WebViewRequestInterceptor.java 网络请求拦截（ALLOW_DOWNLOADS 控制）
│
├── tests/                    上游测试套件
│   ├── test_*.py             44 个 API 分类测试（一个文件测一个功能面）
│   ├── conftest.py          pytest fixtures（创建窗口 / 等待事件）
│   ├── run.py / run_qt.py   按 backend 运行测试的脚本入口
│   ├── android/             Android 环境测试（含完整 webview/ 包镜像）
│   └── smoke_test/          打包后冒烟测试（含完整 webview/ 包镜像）
│
├── examples/                 官方 mini 示例（60 个单文件脚本 + flask_app/ + todos/）
├── docs/                     官方文档源（VuePress Markdown，构建产物已剔除）
│   ├── guide/              使用者文档（发布在 pywebview.flowrl.com）
│   ├── api/                API 参考
│   ├── blog/               版本公告（pywebview3/5/6）
│   ├── examples/           示例文档
│   └── contributing/       库作者文档（开发流程 / 提 bug / 发版）
└── ...
```

---

## 2. 行为路由表

"理解 X 行为 / 排查 X 异常时看哪个文件"：

| 行为 / 需求 | 实现位置 |
|---|---|
| `create_window` 后窗口何时真正出现 | `__init__.py:start()` → `guilib.create_window(windows[0])`；`start()` 前只入列表 |
| `gui='edgechromium'` 时窗口如何创建 | `platforms/edgechromium.py` |
| WebView2 媒体权限（grant_media / Zoom） | `platforms/webview2core.py`（ctypes 调 CoreWebView2 .NET 对象） |
| Win32 圆角 / DPI / 内存限制 / 进程管理 | `platforms/win32.py` |
| Qt 文件对话框 / 窗口创建 | `platforms/qt.py`（QWebEngineView + QMessageBox） |
| macOS 窗口 / vibrancy / WKWebView | `platforms/cocoa.py` |
| Android 后端 JS↔Python 桥接 | `platforms/android/`（Python 侧 Kivy）+ `interop/android/`（Java `@JavascriptInterface`） |
| 多窗口延迟创建（子窗） | `__init__.py:start()` → `_create_children` 后台线程（等 `events.shown` 后创建） |
| 内置 HTTP 服务（本地文件 / WSGI serving） | `http.py` 的 `start_global_server()` + `BottleServer` |
| `pywebviewready` 何时触发 | `js/finish.js`（页面 load 完成后执行） |
| `evaluate_js` 如何跨到 JS 侧并取回结果 | `window.py:evaluate_js()` 构造 `pywebview._invoke` 字符串 → 平台 `evaluate_js` → JS 执行 → `js/api.js:_return()` 回传 |
| `js_api` 方法被 JS 调用时的安全检查 | `util.py:js_api_guard` + `window.py:_js_api_origins` / `_js_api_restricted` |
| `js_api` 的 `@_protected` 方法为何 JS 调不到 | `js/api.js:_createApi` 生成 funcList 时跳过 `_pywebview_protected` 方法 |
| 事件系统（closing 可取消） | `event.py:Event.set()`（blocking 模式：handler 返回 False → `any(value is False)` → 取消） |
| 事件在 blocking handler 内如何不死锁 | `event.py:in_blocking_handler()` 检测 + `window.py:_api_call` 跳过等待 |
| `window.state.x = v` 同步到 JS | `state.py:State.__setitem__` → `evaluate_js` → `js/state.js` 更新字典 + 触发 CustomEvent |
| 后端选择逻辑（fallback 顺序） | `guilib.py:initialize()` |
| TLS 自签证书生成 | `__init__.py:__generate_ssl_cert()`（RSA-2048，1 年有效期，临时文件） |
| DOM 操作（get_elements / click / 赋值） | `dom/dom.py` + `dom/element.py`（全部通过 `evaluate_js` 实现） |
| `window.destroy()` 后 windows 列表为何还有它 | `window.py:destroy()` 只调 `gui.destroy_window(uid)`，不操作全局 `windows` 列表 |
| `load_url` / `load_html` 为何标记 `@_protected` | `window.py` 的 `@_protected` 装饰器 → JS 侧不可见（防 XSS 切换 URL 逃逸） |
| `settings['ALLOW_FILE_URLS']` 如何控制文件访问 | `util.py:is_protected()` 检查 → 平台后端的 navigation 拦截 |
| 打包（PyInstaller）收集后端和 JS 文件 | `__pyinstaller/hook-webview.py` |

---

## 3. 关键不变式

以下约束是库正确运行的前提；违反时 API 调用会 raise 或行为异常：

1. **主线程约束**：`start()` 必须从主线程调用（`threading.current_thread().name != 'MainThread'` → `raise WebViewException`）。`create_window` 若在非主线程调用且 `start()` 已执行，则立即创建 GUI 窗口；否则只入 `windows` 列表。
2. **第一个窗口是 master**：`create_window` 在 `windows` 为空时给 uid `'master'`；`start()` 内部只 `guilib.create_window(windows[0])`，子窗在后台线程 `_create_children` 中创建（等 `windows[0].events.shown.wait(10)` 超时 → raise）。
3. **guilib 全局变量**：`start()` 执行前为 `None`；所有 Window 方法通过 `@_shown_call` 装饰器等 `events.shown` 后才真正操作 `self.gui`。
4. **JS 注入一次性 + fail-fast**：`start()` 内 `load_js_files(windows[0], renderer)` 把所有 `js/` 文件注入；缺失 → 立即 raise（不延迟到页面加载时才发现）。
5. **`windows` 列表在 destroy 后不清除**：`destroy()` 只销毁 GUI 对象；`webview.windows` 中仍保留 Window 实例（检查 `window.gui is None` 判断已销毁）。
6. **`settings` 和 `_state` 是 ImmutableDict**：只允许单 key 赋值，不允许整体替换。
7. **blocking 事件 handler 不能是 async**：`Event._check_handler` 在 `should_lock=True` 时 `raise TypeError`（blocking 模式在调用线程同步执行，无法 await）。
8. **blocking handler（`closing`/`before_show`/`before_load`）内的 API 调用**：官方 6.x docs 明确这些 handler 在 **GUI 线程**运行，API 调用可用——GUI 循环边等边泵消息（同模态框）；`evaluate_js`/`get_cookies` 需页面已 loaded，从 `before_show` 或首次 `before_load` 调会 `raise WebViewException`。**平台例外**：Android / WinUI3 上这两个方法从 blocking handler 调用抛 `RuntimeError`（WinUI3 多数对话框亦然）；EdgeChromium 从 `before_load` 调亦抛 `RuntimeError`——官方建议改从另一线程调用。本机 6.2.1/EdgeChromium 实测补充：worker 线程 `destroy()` 触发的 `closing` handler 里 `evaluate_js` 与 `run_js` 均挂起（handler 本身在 GUI 线程、正常返回），关窗前的 JS 交互须在 `closing` 之前完成。
9. **Region 是窗口级状态，不随 resize 自动更新**：`SetWindowRgn` 对坏句柄也返回 True，不能作判据；读回用 `GetWindowRgn` + `GetRgnBox`（见 03/01）。
10. **Win32 几何是物理像素，`resize` 收逻辑像素**：`min_size` 缺省 `(200,100)` 会咬住细条形态，必须显式覆盖；缩放比由 `GetDpiForWindow/96` 给出（见 01）。
11. **首帧桥接有双重就绪门**：前端 `pywebviewready` 后才可调 api；遮罩需最短展示时长 + watchdog 兜底，否则白屏或永久转圈（见 02/03）。
12. **原生外壳能力在 pywebview 之外**：托盘 / 任务栏 / 全局热键须自补；`Window` 不可 pickle，不能传进子进程；热键注册线程必须有消息泵（见 04）。
13. **冻结态 dist 被运行进程占用时无法重建**：`WinError 5/32` 是症状而非 spec 错误；退出须优雅 `closing → destroy`（见 07）。

### 使用者诊断表

遇到异常 / 非预期行为时，按现象查对应不变式：

| 你看到的现象 | 违反的不变式 | 根因 |
|---|---|---|
| 启动即 `raise WebViewException: pywebview must be run on a main thread` | §3.1 | 在子线程/asyncio 协程里调了 `start()` |
| `start()` 后 10s 窗口没出现，日志报 "Main window failed to load" | §3.2 | 主窗 `events.shown.wait(10)` 超时；通常是 WSGI server 绑定失败或 WebView2 初始化异常 |
| `window.evaluate_js(...)` 调用后 20s 后 `raise WebViewException: Main window failed to start` | §3.3 | 在 `events.shown` 前调了需要 shown 的方法（`@_shown_call` 装饰器超时） |
| 页面 JS 里 `window.pywebview` 是 undefined | §3.4 | `js/` 文件未正确注入（PyInstaller 打包漏收 JS 文件）；查 `__pyinstaller/hook-webview.py` |
| `window.destroy()` 后 `webview.windows` 里还能看到它 | §3.5 | **这是正常行为**——`windows` 列表不清除；检查 `window.gui is None` 判断已销毁 |
| `settings['ALLOW_FILE_URLS'] = True` 不生效 | §3.6 | `settings` 是 ImmutableDict，必须 `webview.settings['ALLOW_FILE_URLS'] = True`（模块级），不能在运行时整体替换 settings |
| `events.closing += async def my_handler(...)` → 启动即 TypeError | §3.7 | blocking 事件 handler 不能是 async；改为同步 def，需要异步逻辑时用 `asyncio.run_coroutine_threadsafe` |
| 在 `events.closing` handler 里调 `evaluate_js`/`run_js` 后 UI 卡死 | §3.8 | blocking handler 在 GUI 线程持有事件锁，JS 求值/投递等待页面响应 → 挂起；本轮实测两者都挂起（不只是取结果的 evaluate_js）。关窗前完成 JS 交互；Android/WinUI3 更是直接抛 RuntimeError，须改从另一线程调 |
| JS 调 `pywebview.api.myMethod()` 返回 `SecurityException` | §4.2 guard | 页面 origin 不在 `_js_api_origins`；需 `webview.settings['ALLOWED_ORIGINS']` 白名单 |
| `create_window(html='...')` 后 JS 调 api 返回 "token invalid" | §3.4 + §4.2 | `load_html` 后 token 重置；必须等 `pywebviewready` 再调 |
| 切形态后窗口闪烁 / 全不可见 | §3.9 | 先看 Region 是否真生效：`GetWindowRgn`+`GetRgnBox` 读回；`SetWindowRgn` 返回值连坏句柄都给 True，不可作判据 |
| 细条拉不窄（卡在约 200×100 逻辑） | §3.10 | `min_size` 缺省咬住，不是系统下限；先传 `min_size=(40,40)`，尺寸按 DPI 换算 |
| 首帧白屏 / 永久转圈 | §3.11 | 缺遮罩最短展示与 watchdog 兜底，或 JS 在 `pywebviewready` 前调 api；按 03 首帧工作流补 |
| 关窗后任务栏仍残留图标 | §3.12 | 只设 `WS_EX_TOOLWINDOW` 不够，须再调 `ITaskbarList::DeleteTab` 摘掉已存在的按钮 |
| js_api 回调里 `evaluate_js` 偶发卡住 | §3.8 + 版本 | 先跑 `pywebview_capability_probe.py` 回调计时项：6.2.1 实测毫秒级；互等是 4/5.x 的版本相关坑，不先改架构 |
| js_api 高频调用让 JS 掉帧 | 版本（6.0 已修） | 旧版 `_checkValue` 1ms setInterval 是瓶颈，6.0 改 callback 已修；6.x 正常使用即可，锁 5.x 才降频（见 02） |
| 透明窗口背景异常 / 点击穿透 | 03 透明三坑 | `transparent` 须配 `shadow=False` + `hidden` 接力；click-through 是 WebView2 未解限制，需交互的悬浮件改用 Region 裁剪（见 03） |
| 打包后 EXE 旁多出 `<app>.exe.WebView2` 目录 | 07 运行时排障 | 显式设 `webview.start(storage_path=...)` 指向可写用户目录（见 07） |
| SPA/HTMX 动态注入的拖拽区拖不动 | 03 静态 vs 动态 | 拖拽区只在首次加载扫描，动态元素需 MutationObserver 重初始化或自接管桥接（见 03） |
| 6.x 窗口不居中（左上/随机位置） | 01 窗口定位 | 6.x 早期 DPI 定位回归，master 已修；确认版本后 `window.move()` 手动居中兜底（见 01） |
| 热键注册成功但按键没反应 | 04 全局热键 | 独立线程方案：注册与消息泵须同线程；UI 线程方案：hwnd 热键须 `BeginInvoke` 回投 GUI 线程；两者都要真泵消息（见 04） |

**使用方式**：你的代码抛异常 / 行为异常 → 查本表找最匹配的行 → 看"根因"列确认 → 按不变式约束修正调用方式。

---

## 4. 数据流

### 4.1 `evaluate_js(code)` 调用

```
Python: window.evaluate_js("myFunc()")
  → window.py: evaluate_js()
    ├─ @_protected 检查（JS 侧不可调）
    ├─ 构造 JS 字符串:
    │   pywebview._invoke('myFunc()', '', '{id}', '{token}')
    └─ 分发到平台 evaluate_js:
        edgechromium → webview.CoreWebView2.ExecuteScriptAsync(js_code)
        qt           → page.runJavaScript(js_code, result_callback)
        winforms    → webview postWebMessage → 消息循环
  → JS 侧执行 code
  → JS: pywebview._return(result, id, token)
    → 平台后端收到消息 → Python 侧回调
  → evaluate_js 返回值（同步模式：threading.Event.wait）
```

### 4.2 `js_api` 调用（JS→Python）

```
JS: await window.pywebview.api.myMethod(arg)
  → js/api.js: _createApi 生成的 proxy 拦截 .api.myMethod(arg)
    → 参数 JSON 序列化
    → pywebview._invoke('myMethod', JSON.stringify([arg]), id, token)
  → 平台后端收到消息 → Python 侧分发
  → window.py: _run_js_api_js()
    → js_api_guard 检查:
      • token 匹配（防跨窗口注入）
      • 方法不在 _protected 列表
      • 当前页面 origin 在 _js_api_origins 中
      • 递归深度 < settings['JS_API_MAX_DEPTH']（默认 10）
    → 调用 js_api_instance.myMethod(arg)
  → 返回值 JSON 序列化
  → JS: pywebview._return(value, id, token)
    → js/api.js: _checkValue() 检查 isError 标记
    → Promise.resolve(value) 或 Promise.reject(new Error(msg))
```

### 4.3 `window.state.x = v` 同步

```
Python: window.state.x = 42
  → state.py: State.__setitem__('x', 42)
    → evaluate_js("pywebview.state._set('x', 42, '{token}')")
  → js/state.js: 更新内部字典 → 触发 CustomEvent('change', {key:'x', value:42})
  → JS 侧:
    window.pywebview.state.addEventListener('change', (e) => {
      e.detail.key   // 'x'
      e.detail.value // 42
    })

反向（JS 写 state）:
JS: window.pywebview.state.x = 99
  → js/state.js 更新 + 发 CustomEvent
  → 同时通过 pywebview._invoke 通知 Python 侧
  → Python: State.add_event_listener('change', handler) 的 handler 被调用
```

### 4.4 事件系统（以 `events.closing` 为例）

```
用户点 X → 平台后端 on_closing 回调
  → window.py: 触发 self.events.closing.set()
    → Event.set(): should_lock=True → 同步执行
      → handler 1: my_closing_handler(window) → return False
      → any(v is False) → True → Event 返回 True
  → 平台后端收到 True → 取消关闭（隐藏到托盘等）
  → 若 handler 返回 None/True → 平台正常关闭 → 触发 events.closed.set()
```

---

## 5. interop/android/ 详解

Android 后端由两部分配对工作：Python 侧（`webview/platforms/android/`，Kivy 驱动）和 Java 侧（`interop/android/`，运行在 Android WebView 进程内）。

### 文件清单与职责

| 文件 | 职责 | 关键符号 |
|---|---|---|
| **PyJavascriptInterface.java** | JS→Python 桥接入口。Android WebView 通过 `@JavascriptInterface` 注解暴露此类给页面 JS；JS 调用 `pywebview.call(func, params, id, token)` 即触发此方法 | `call(String func, String params, String id, String token)` → 委托 `callbackWrapper.callback(...)` |
| **JsApiCallbackWrapper.java** | 接口：定义 `callback(func, params, id, token)` 签名。Python 侧（Kivy）实现此接口，接收 JS 调用的 Python 方法名 + 序列化参数 | `void callback(String func, String params, String id, String token)` |
| **EventCallbackWrapper.java** | 接口：定义事件回调签名。用于通知 Python 侧页面事件（loaded / title changed / 导航） | `void callback(String event, String data)` |
| **JavascriptValueCallback.java** | JS 方法返回值回传：`evaluate_js` 的异步结果通过此接口回到 Python | `void receiveValue(Object value)` |
| **PyWebChromeClient.java** | 继承 `WebChromeClient`：拦截 `alert()` / `confirm()` JS 调用，转为 Android AlertDialog 显示 | `onJsAlert()` / `onJsConfirm()`；通过 `EventCallbackWrapper` 把用户选择回传 |
| **PyWebViewClient.java** | 继承 `WebViewClient`：拦截页面导航（`shouldOverrideUrlLoading`）、加载完成（`onPageFinished`），通知 Python 侧 | `onPageStarted` / `onPageFinished` / `shouldOverrideUrlLoading` |
| **WebViewRequestInterceptor.java** | 网络请求拦截：实现 `DownloadListener`（文件下载）+ 配合 `settings['ALLOW_DOWNLOADS']` 决定是否允许 | `onDownloadStart()` |

### 数据流（JS→Python，Android 路径）

```
JS: pywebview.call('myMethod', '{"arg": 42}', '{id}', '{token}')
  → PyJavascriptInterface.call(func, params, id, token)
  → JsApiCallbackWrapper.callback(...)     [Python/Kivy 侧实现]
  → Python 分发到 window._run_js_api_js()
  → js_api_guard 检查（同 §4.2）
  → 调用 js_api_instance.myMethod(42)
  → 结果通过 JavascriptValueCallback.receiveValue(result) 回传
  → JS 侧 pywebview._return(result, id, token) → Promise.resolve
```

### 注意

- 这些 Java 文件是**预编译的 AAR 组件**（`interop/android/build.gradle` 定义 Gradle 构建），在 Android 打包时通过 Kivy + Buildozer 合入 APK
- `PyWebChromeClient.onJsAlert` 源码注释 `// TODO: This code crashes the app`——Android 上 `alert()` 行为不稳定
- 非 Android 平台完全不需要 `interop/` 目录（Windows/macOS/Linux 走 `js/api.js` + 平台 evaluate_js）

---

## 6. Examples → 源码对应

| examples/ 或 examples/解读/00-共性模式.md 中的行为 | 库源码位置 |
|---|---|
| `gui='edgechromium'` 使用 WebView2 | `platforms/edgechromium.py` + `webview2core.py` |
| `gui='qt'` 使用 Qt 后端 | `platforms/qt.py` |
| `frameless=True` 无边框窗口 | `window.py` 存 `Window.frameless` 属性 → 平台 `create_window(window)` 读属性应用（`platforms/cocoa.py:740`；`edgechromium` 同） |
| `on_top` / `background_color` / `transparent` / `min_size`（widget 窗口四参，littodoo） | 均存 `Window` 属性 → 平台 `create_window` 读属性应用：`platforms/cocoa.py:879`（on_top）/`:843`（background_color）/`:839`（transparent）/`:757`（min_size）；`platforms/edgechromium.py:99`（background_color）/`:102`（transparent）；`on_top` 仅部分平台（Windows/macOS）支持 |
| `events.shown.wait()` 同步等窗口首次显示（littodoo `on_loaded` 再装原生 helper） | `event.py:Event.wait()`（line 110，委托 `threading.Event.wait`，带可选超时）；`window.py:91 _shown_call = _api_call('shown')` |
| `easy_drag` 拖拽区域 | `js/customize.js`（CSS `.pywebview-drag-region`）+ `settings['DRAG_REGION_SELECTOR']` |
| `evaluate_js` 线程安全（JsSender） | 纯用户代码（StellarHub），库层无此机制 |
| `http_server=True` 本地 serving | `http.py` 的 `BottleServer` + `__init__.py` 的 `start_global_server` |
| `events.closing` 返回 False 阻止关闭 | `window.py` 的 events.closing → `event.py:Event.set()` 的 `any(False)` → 平台 `on_closing` 回调 |
| `window.state.ticker` 每秒更新 | `state.py` + `js/state.js` |
| `create_file_dialog` 各类型 | `window.py` 的 `create_file_dialog()` → 平台 `show_file_dialog()` |
| `webview.screens[0]` 屏幕信息 | `__init__.py` 的 `__getattr__('screens')` → `guilib.get_screens()` → `screen.py` |
| `FixPoint.NORTH` 固定点 resize | `screen.py` 的 `FixPoint` 枚举 + `window.py:resize()` |
| `private_mode` / `storage_path` | `__init__.py` 的 `_state` → 平台 `apply_private_mode()` |
| DOM `get_elements('div')` / `element.click()` | `dom/dom.py:get_elements()` + `dom/element.py:click()`（全走 evaluate_js） |
| `window.load_url()` 切换内容 | `window.py:load_url()`（`@_protected`）→ 停止旧 server → 新建 → `gui.load_url()` |
| `webview.start(func)` 启动前钩子 | `__init__.py:start()` → `threading.Thread(target=call_maybe_async, args=(func, *args)).start()` |
| js_api `async def` 方法 | `util.py:call_maybe_async()` 检测协程 → `set_event_loop` 的 loop 执行 |
| 自己起 Flask + 窗口指本地/远程 URL（KLine 前后端分离：`url=http://127.0.0.1:port/`） | 窗口装的是一个可访问的 URL——`util.py:is_local_url()` 判定本地/WSGI；若是"外部服务 URL"，pywebview 不起 bottle、只做 WebView 容器，内容由用户自己的 Flask 提供 |
| 随包分发 WebView2 运行时（KLine `installer_source/MicrosoftEdgeWebview2Setup.exe` + `setup.py`） | `webview/lib/Microsoft.Web.WebView2/`（§1 line 138，edgechromium/winforms 后端的 .NET DLL）+ `__pyinstaller/hook-webview.py` 收集到输出目录；运行时本身（Evergreen runtime）是系统级组件，需安装器随包 |

---

## 7. 配套资源路由

### 7.1 `pywebview/examples/` — 官方 mini 示例（60 个单文件脚本 + 2 个完整项目）

每个文件演示**一个 API 点**的最小可运行用法。按功能面分组，每个文件标注其涉及的库 API 调用和演示的设计模式。

---

#### A. JS↔Python 桥接

**`js_api.py`** — 无 HTTP 服务器的纯桥接应用
- APIs：`create_window(html=..., js_api=Api())`、`start(func, window)`、`threading` + `time.sleep`
- 模式：`class Api` 内方法暴露给 JS（`pywebview.api.rand()`），JS 侧用 `window.pywebview.api.rand().then(...)` 消费 Promise；Python 侧用 `threading.Timer` 定时调 `window.evaluate_js` 推回 JS。演示**无 Web 服务器、纯 js_api 骨架**的完整形态。

**`async_api.py`** — asyncio 协程 API
- APIs：`create_window(html=..., js_api=Api())`、`start(event_loop=loop)`、`asyncio.to_thread()`
- 模式：`Api.fetch_data` 是 `async def`（库自动调度到 event loop）；事件 handler `on_loaded` 也是 `async def`，内部用 `asyncio.to_thread` 避免阻塞 loop（窗口方法本身是同步的）。JS 侧 `pywebview.api.fetch_data(1)` 仍返回 Promise。

**`expose.py`** — 运行时增量暴露
- APIs：`window.expose(f1, f2)`、`window.evaluate_js('pywebview.api.lol()')`
- 模式：先 `expose(lol, wtf)`（create 前），后在 start 的 func 内 `expose(echo)`（运行时追加）。JS 侧无需 await Promise 也行（`evaluate_js` 直调），对比 `js_api=` 的"全量一次性定"。

**`state.py`** — 双向共享状态
- APIs：`window.state.counter = 0`、`window.state += handler`、`create_window(html=..., js_api=Api())`
- 模式：Python 设初始值；JS 侧 `pywebview.state.counter++` 触发 `change` 事件；Python handler 收到 `(event_type='change', key, value)`；Python 侧 `Api.decrease_counter` 写回 `window.state.counter -= 1`。演示**无需 evaluate_js 的响应式同步**。

---

#### B. Python 调 JS

**`evaluate_js.py`** — 同步取回 JS 执行结果
- APIs：`window.evaluate_js(code)` → 返回最后表达式的值
- 模式：构造 DOM、改样式、返回 `navigator.userAgent`；异常路径：`evaluate_js('syntaxerror#$%#$')` 捕获 `JavascriptException`。

**`evaluate_js_async.py`** — 异步 + callback
- APIs：`window.evaluate_js(promise_code, callback)`
- 模式：JS 侧构造 `new Promise`（`setTimeout` 300ms）；Python 侧传 callback 而非阻塞；适合不阻塞主循环的长任务。

**`run_js.py`** — fire-and-forget
- APIs：`window.run_js(code)`（`@_protected`，JS 侧不可调用）
- 模式：无返回值、无异常处理——执行 JS 定义函数但不取结果。用于 CSP `unsafe-eval` 场景（`evaluate_js` 被 `eval` 包裹，`run_js` 不包裹）。

**`alert.py`** — 最小 evaluate_js
- APIs：`window.evaluate_js('alert("...")')`
- 模式：`start(custom_logic, window)` 中 5 秒后执行 JS 弹框。展示最简 Python→JS 调用链。

---

#### C. 窗口生命周期

**`simple_browser.py`** — 最小可用窗口
- APIs：`create_window(title, url)`、`start()`
- 模式：3 行代码打开 URL。所有复杂示例的原型起点。

**`multiple_windows.py`** — 多窗口 + 延迟创建
- APIs：`create_window`（×3）、`start(func)`、`webview.windows`
- 模式：`start()` 前创建 2 个窗口（master + second 延迟显示）；`start` 的 func 内创建第 3 个（运行时 `create_window` 立即创建 GUI 窗口因 guilib 非 None）。

**`destroy_window.py`** — 程序化销毁
- APIs：`window.destroy()`、`start(func, window)`
- 模式：func 内 sleep 5s 后 `destroy()`。注意 §3.5：destroy 后 `webview.windows` 列表仍保留实例。

**`hide_window.py`** — 隐藏/显示循环
- APIs：`create_window(..., hidden=True)`、`window.show()`、`window.hide()`
- 模式：`hidden=True` 延迟显示 → func 内依次 show/hide/show。用于启动加载完成后才显示窗口。

**`window_state.py`** — minimize / restore / maximize
- APIs：`create_window(..., minimized=True)`、`window.restore()`、`window.maximize()`、`window.minimize()`
- 模式：`minimized=True` 创建后 func 内 5s restore → 5s maximize → 5s minimize。

**`focus.py`** — 非焦点窗口
- APIs：`create_window(..., focus=False)`
- 模式：窗口可显示但不可获得键盘焦点（浮动工具、KPI 面板场景）。

**`on_top.py`** — 置顶窗口
- APIs：`create_window(..., on_top=True)`、`window.on_top = False`
- 模式：创建即置顶；func 内 20s 后取消置顶并更新 HTML。属性 `on_top` 可运行时读写。

---

#### D. 窗口几何与外观

**`frameless.py`** — 无边框 + 拖拽
- APIs：`create_window(..., frameless=True, easy_drag=True)`
- 模式：`easy_drag=True` 启用 CSS `.pywebview-drag-region` 类作为拖拽区。无系统标题栏，用户拖动标题区域移动窗口。

**`drag_region.py`** — 动态拖拽区
- APIs：`create_window(..., frameless=True, easy_drag=True)`
- 模式：JS 动态给/移除 `.pywebview-drag-region` class → 拖拽区位置在运行时切换。演示拖拽区不必须静态存在。

**`custom_title_bar.py`** — WinUI3 自定义 XAML 标题栏
- APIs：`create_window(..., frameless=True)`、`window.events.before_show += inject`
- 模式：仅 Windows WinUI3 后端。`before_show` 事件内注入 XAML 替换系统标题栏（含自定义按钮），`evaluate_js` 回退用于非 WinUI3 平台。

**`transparent.py`** — 透明窗口 + 自绘 chrome
- APIs：`create_window(..., frameless=True, transparent=True)`
- 模式：窗口背景全透明，HTML 内容区域自绘圆角/阴影。适合"浮层"类 UI（歌词、计时器）。

**`vibrancy.py`** — macOS 毛玻璃效果
- APIs：`create_window(..., transparent=True, vibrancy=True)`、`window.load_css()`
- 模式：仅 macOS。`vibrancy=True` 启用系统毛玻璃背景；`load_css('body { background: transparent !important; }')` 去掉内容区底色让毛玻璃透出。

**`resize.py`** — 运行时改尺寸
- APIs：`window.resize(w, h)`、`window.width` / `window.height`（getter）
- 模式：读取当前尺寸 → sleep → 改尺寸 → 再读。`resize` 接受可选 `fix_point=FixPoint` 参数。

**`move_window.py`** — 运行时改位置
- APIs：`window.move(x, y)`、`window.x` / `window.y`、`webview.screens`
- 模式：读取 `screens[0].width/height` 计算目标坐标 → `move()`。演示多显示器定位。

**`min_size.py`** — 最小尺寸约束
- APIs：`create_window(..., min_size=(400, 200))`
- 模式：窗口可缩小但不可低于 min_size。平台层在 resize 时钳制。

**`fullscreen.py`** — 创建即全屏
- APIs：`create_window(..., fullscreen=True)`
- 模式：与 `toggle_fullscreen.py` 对比——此处是初始状态全屏。

**`toggle_fullscreen.py`** — 运行时切换全屏
- APIs：`window.toggle_fullscreen()`
- 模式：func 内 sleep 5s 后切换。可反复调（进/出全屏）。

**`screens.py`** — 多显示器信息
- APIs：`webview.screens`（惰性属性）→ 列表 of `Screen` 对象
- 模式：遍历 `screens` 打印 x/y/width/height/scale/dpi/physical_width/physical_height；每个显示器上各开一窗（`create_window(..., screen=screen)`）。

**`icon.py`** — 窗口图标
- APIs：`start(icon='../assets/logo.png')`
- 模式：GTK/QT/macOS/Windows 支持；Android 在打包时设置。

**`loading_animation.py`** — 加载态
- APIs：`create_window(html=...)` + `start(func, window)`
- 模式：先显示 CSS spinner；func 内 sleep 后 `window.load_url('real_page')`。加载完成替换为实际内容。

---

#### E. 事件系统

**`events.py`** — 全量事件订阅/取消
- APIs：`events.before_show += / -=`、`events.shown`、`events.closing`、`events.closed`、`events.loaded`、`events.before_load`、`events.initialized`、`events.minimized`、`events.maximized`、`events.restored`、`events.resized`、`events.moved`
- 模式：所有 12 种事件逐一订阅打印；`on_loaded` 内 `-= on_loaded` 取消自身（一次触发后不重复）。blocking handler 返回值可取消默认行为。

**`window_title_change.py`** — 循环改标题 + 优雅退出
- APIs：`window.title = new_val`（属性写）、`window.events.closed.wait(3)`（threading.Event.wait 带超时）
- 模式：`while True` 循环中用 `events.closed.wait(3)` 作退出信号（3s 后超时返回 False 继续循环；窗口关闭返回 True break）。演示**后台线程安全退出模式**。

**`confirmation_dialog.py`** — 程序化确认框
- APIs：`window.create_confirmation_dialog(title, content)` → 返回 True/False
- 模式：`start(func, window)` 中弹确认框；用户点 OK/Cancel 返回布尔值。

**`confirm_close.py`** — 关闭确认（参数级）
- APIs：`create_window(..., confirm_close=True)`
- 模式：与 `events.closing` 手动实现相比，这是**一行参数版**：平台弹系统确认框，用户取消则不关。

**`headers.py`** — 拦截/注入 HTTP 头
- APIs：`events.before_load += handler`（handler 签名 `(window, request)`，可改 `request.headers` 或返回 False 取消）；`events.loaded += handler`（handler 签名 `(window, response)`）
- 模式：Bottle 后端 + WSGI 窗口；`before_load` 拦截每个请求加 header 或取消 favicon 请求。

---

#### F. 内容加载与切换

**`change_url.py`** — 运行时切 URL
- APIs：`window.load_url('https://...')`（`@_protected`）
- 模式：func 内 sleep 10s 后切 URL。旧 server 停止、新 URL 加载。

**`load_html.py`** — 运行时切 HTML
- APIs：`window.load_html('<h1>...</h1>')`（`@_protected`）
- 模式：func 内 sleep 5s 后替换为内联 HTML。等价于 JS 侧 `document.open/write/close` 但走平台层。

**`load_css.py`** — 运行时注入 CSS
- APIs：`window.load_css('body { background: red !important; }')`
- 模式：不替换页面、不重新加载——仅追加 `<style>` 标签。适合运行时主题切换。

**`get_current_url.py`** — 读当前 URL
- APIs：`window.get_current_url()`
- 模式：`start(func, window)` 中打印当前 URL。SPA 路由跟踪场景。

**`user_agent.py`** — 自定义 User-Agent
- APIs：`start(user_agent='Custom user agent')`
- 模式：全局设置，影响所有窗口的请求头。

**`cookies.py`** — 读/清 cookies + 持久化
- APIs：`window.get_cookies()`、`window.clear_cookies()`、`start(..., private_mode=False, http_server=True, http_port=13377)`
- 模式：`private_mode=False` + 指定 port → 启用磁盘持久化（默认 private 模式 cookies 不保存）。JS 侧 `Api.clearCookies()` 调 Python 清 cookies。

---

#### G. 对话框与文件

**`open_file_dialog.py`** — 打开文件对话框
- APIs：`window.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=True, file_types=(...))` → 返回路径列表
- 模式：`start(func, window)` 中触发；多文件 + 类型过滤。

**`save_file_dialog.py`** — 保存文件对话框
- APIs：`window.create_file_dialog(webview.FileDialog.SAVE, directory='/', save_filename='test.file')`
- 模式：指定默认目录和默认文件名；sleep 5s 后弹。

---

#### H. DOM 操作

**`dom_manipulation.py`** — 完整 DOM 操作面板
- APIs：`window.dom.create_element(html, parent)`、`element.remove()`、`element.move(target)`、`element.attributes = {...}`、`element.click()`、`element.toggle()`、`element.copy()`、`element.empty()`、`element.classes.toggle(cls)`
- 模式：按钮触发各种 DOM 操作（创建随机色方块、移除、移动容器间、清空）；每次操作后更新按钮 disabled 状态。

**`dom_traversal.py`** — 子/父/兄弟遍历
- APIs：`element.children`（list）、`element.parent`、`element.next`、`element.previous`
- 模式：CSS selector 取固定元素后，按 DOM 树关系打印邻居。

**`dom_events.py`** — DOM 事件绑定 + DOMEventHandler
- APIs：`window.dom.document.events.scroll += DOMEventHandler(handler, prevent_default, stop_propagation, debounce)`、`element.events.click += handler`
- 模式：scroll 事件用 `debounce=100` 防抖；click/input 事件直绑；取消绑定用 `-= handler`。handler 签名 `e` 是 dict-like（`e['target']['value']` 等）。

**`drag_drop.py`** — 文件拖放
- APIs：`window.dom.document.events.drop += DOMEventHandler(on_drop, True, True)`
- 模式：监听 `dragenter/dragstart/dragover/drop` 四类事件（前三用 `prevent_default=True` 允许 drop）；`on_drop` 读 `e['dataTransfer']['files']`，每个 file 有 `pywebviewFullPath` 属性（平台层注入的文件系统绝对路径）。

**`get_elements.py`** — 批量 CSS 查询
- APIs：`window.dom.get_elements('#id')` → 单个、`get_elements('.class')` → 列表
- 模式：对比 `get_element`（取第一个）vs `get_elements`（取全部）。

---

#### I. 设置 / 全局行为

**`settings.py`** — 修改全局行为
- APIs：`webview.settings['OPEN_EXTERNAL_LINKS_IN_BROWSER'] = False`、`settings['OPEN_DEVTOOLS_IN_DEBUG'] = False`、`settings['ALLOWED_ORIGINS'] = [...]`
- 模式：模块级 ImmutableDict 在 `create_window` 前设置；改一次影响所有窗口。

**`downloads.py`** — 启用文件下载
- APIs：`webview.settings['ALLOW_DOWNLOADS'] = True`
- 模式：默认下载被拦截；设 True 后浏览器下载行为生效（平台原生保存对话框）。

**`links.py`** — 内外链行为
- APIs：`create_window(html=...)`（含 `target='_blank'` 链接）
- 模式：默认 `OPEN_EXTERNAL_LINKS_IN_BROWSER=True`（`_blank` 走系统浏览器）；普通链接在窗口内跳。

**`remote_debugging.py`** — 远程调试端口
- APIs：`webview.settings['REMOTE_DEBUGGING_PORT'] = 9222`
- 模式：仅 edgechromium / winui3 后端。外部 Playwright/Chrome DevTools 可连 `http://localhost:9222`。

**`debug.py`** — DevTools 面板
- APIs：`start(debug=True)`
- 模式：自动打开 DevTools（默认 `OPEN_DEVTOOLS_IN_DEBUG=True`）。

---

#### J. 多进程 / 多线程 / 系统集成

**`multiprocess.py`** — 多进程共享 state
- APIs：`multiprocessing.Process`、`window.state`（跨进程共享）
- 模式：主进程跑 pywebview（`start()` 阻塞在 GUI 线程）；子进程写 `window.state.message` 共享给 GUI。主线程不阻塞——对比单进程 `start(func)` 模式。

**`pystray_icon.py`** — 系统托盘 + pywebview
- APIs：`pystray.Icon`、`multiprocessing.Process`（或 macOS `spawn` context）
- 模式：pystray 在**主进程**跑托盘事件循环；pywebview 在**子进程**跑 GUI（`start()` 阻塞子进程）。托盘菜单控制子进程（启动/停止 webview）。

**`qt_test.py`** — 强制 Qt 后端
- APIs：`start(gui='qt')`
- 模式：Linux 上默认 GTK，此处强制走 Qt。最小后端切换示例。

---

#### K. 菜单 / 本地化 / 原生组件

**`menu.py`** — 原生应用菜单
- APIs：`webview.Menu`、`webview.MenuItem`、`webview.MenuAction`、`webview.MenuSeparator`、`webview.active_window()`、`window.load_html()`
- 模式：构建嵌套菜单树（File → New/Open/Save、Help → About）；`MenuAction` 绑回调；`active_window().load_html()` 响应菜单动作。多窗口下 `active_window()` 路由到当前焦点窗。

**`localization.py`** — 本地化系统字符串
- APIs：`start(localization={...})`、`create_window(localization={...})`（窗口级覆盖）
- 模式：模块级 `localization` dict 覆盖所有系统对话框/菜单文字（俄文示例）；`create_window` 的 `localization` 参数可单窗覆盖。完整 key 列表见 `webview/localization.py`。

---

#### L. 打包 / 冻结

**`py2app_setup.py`** — py2app 打包脚本
- APIs：`setuptools.setup(app=..., data_files=..., options={'py2app': {...}})`
- 模式：macOS 专用。`tree()` 递归收集数据文件；`includes` 指定 WebKit/Foundation/webview；`argv_emulation=False`。

**`http_server.py`** — 内置 HTTP 服务器
- APIs：`create_window('...', 'assets/index.html')`（相对路径自动启 Bottle server）、`start(ssl=True)`
- 模式：相对路径 → 自动启内置 HTTP 服务器（无需 Flask/Bottle）；`ssl=True` 升级为 HTTPS（自签证书）。

**`multiple_servers.py`** — 每窗口独立服务器
- APIs：`bottle.Bottle()`（×2）、`create_window('...', app)`（WSGI app 作 url）、`webview.windows`
- 模式：两个独立 Bottle 实例分别给两个窗口；第三个窗口用全局 server。演示 per-window server 隔离（各 window 有独立 BottleServer 实例，不共享端口）。

**`localhost_ssl.py`** — 本地 HTTPS
- APIs：`create_window('...', 'assets/index.html')`、`start(ssl=True)`
- 模式：与 `http_server.py` 相同内容但强制 HTTPS。自签 RSA-2048 证书（§3 数据流 4.1 的 `_generate_ssl_cert`）。

---

#### M. 前后端分离完整项目

**`flask_app/`** — Flask + pywebview 前后端分离骨架

```
flask_app/
├── README                  说明：入口在 src/backend/main.py
├── gui/index.html          前端页面（模板渲染，注入 webview.token）
├── requirements.txt        flask
└── src/backend/
    ├── main.py             入口：redirect_stdout + create_window(server) + start()
    ├── server.py           Flask app：路由 + verify_token 装饰器 + 文件对话框/全屏/外链
    └── app.py              业务逻辑（initialize/do_stuff 桩函数）
```

- 模式：**WSGI app 直接传给 `create_window(url=server)`**——pywebview 内置 Bottle server 服务 Flask 静态文件 + API。
- **CSRF 防护**：`verify_token` 装饰器校验 `request.data` 中的 `token == webview.token`（§3 不变式 4：token per-session 不可预测）。
- 路径分叉：`gui_dir` 先试开发路径（`../../gui`），再试冻结路径（同级 `gui/`）——打包前后都可用。
- 前端 `index.html` 由 `render_template` 渲染并注入 token → JS 侧每个 POST 请求携带 token。

**`todos/`** — 无服务器待办应用（Serverless 架构）

```
todos/
├── README.md               说明：Serverless 架构示例
├── assets/
│   ├── index.html          前端 UI
│   ├── script.js           调用 pywebview.api.* 的 JS 逻辑
│   └── styles.css          样式
├── buildozer.spec          Android 打包配置
└── main.py                 入口
```

- 模式：**纯 js_api 无 HTTP 服务器**（`create_window('assets/index.html', js_api=Api())`）。内置 Bottle server 仅服务静态文件（相对路径自动触发），业务逻辑全走 `pywebview.api.*`。
- `Api` 类含 5 个方法（add/remove/edit/toggle item + toggleFullscreen）；JS 侧直接 `pywebview.api.addItem(title).then(...)`。
- `buildozer.spec` 提供 Android 打包配置（Kivy + pywebview[android]）。

---

**何时翻 examples**：
- 按 API 点找文件：文件名即答案（"frameless 怎么配"→ `frameless.py`；"state 怎么用"→ `state.py`）。
- 按架构模式找：前后端分离→`flask_app/`；无服务器→`todos/`；多进程→`multiprocess.py`；系统托盘→`pystray_icon.py`。
- 比读 docs 快：示例文件平均 30 行 vs docs 概念页 200 行；"这个参数到底怎么传"直接看 import + create_window 那几行。

---

### 7.2 `pywebview/tests/` — 测试套件

44 个 `test_*.py` 各覆盖一个 API 面的**预期行为 + 边界条件**。

| 确认什么 | 文件 | 关键断言 |
|---|---|---|
| `js_api` 返回值序列化 | `test_js_api.py` + `test_serialization.py` | int/str/dict/list 直传；dataclass 转 dict；不可序列化对象 raise |
| js_api 安全守卫 | `test_js_api_origins.py` | 非 allowlisted origin 调 api → `SecurityException` |
| `evaluate_js` 死锁 | `test_deadlocks.py` | 在 `events.closing` handler 内调用不阻塞 |
| 事件回调 + 取消 | `test_events.py` | `events.closing` handler 返回 False → 窗口不关 |
| state 事件 | `test_state.py` | Python 写 → JS `change`；JS 写回 → Python handler |
| 多窗口顺序 | `test_multi_window.py` | 主窗 shown 后才创建子窗 |
| `start()` 主线程 | `test_start.py` | 非主线程 → raise |
| DOM 边界 | `test_dom.py` | 无效 selector 不 raise；element.remove() 后再操作 → 异常 |
| 打包冒烟 | `tests/smoke_test/` | PyInstaller onefile 下 create_window + evaluate_js 正常 |

**注意**：`tests/android/webview/` 和 `tests/smoke_test/webview/` 是完整包镜像（隔离测试用），查阅 API 行为只看 `tests/test_*.py` 根目录文件。

---

### 7.3 `pywebview/docs/` — 官方文档源

**主要是使用者文档**（发布在 pywebview.flowrl.com），仅 `contributing/` 是给库贡献者的。按使用场景排序：

| 文件 | 实际覆盖内容 | 适用场景 |
|---|---|---|
| `docs/guide/architecture.md` | 4 种骨架决策（内置 server + JS API / 自己 WSGI / HTML 字符串 / 远程 URL）；backend logic 放哪（`start(func)` / 事件 handler / 独立线程）；每种的最佳场景 | **选应用骨架时必读** |
| `docs/guide/security.md` | 安全模型 3 层：①哪些页面拿到 JS API（origin 白名单 + 导航后 token 重置）②API 里能调什么（`@_protected` 方法不出现在 JS 侧）③调用如何认证（per-document token）；不可防护面（第三方脚本 / 本地 HTTP 无 auth） | **决定暴露多少 API + 怎么设 ALLOWED_ORIGINS** |
| `docs/guide/interdomain.md` | 跨域 js_api 规则：origin 匹配细节 / redirect 处理 / 非 HTTP 文档授权 / Punycode 边界 | 多源应用 |
| `docs/guide/freezing.md` | PyInstaller / cx_Freeze / Py2App：`--hidden-import` 规则、`--collect-all` 平台后端、`sys._MEIPASS` 路径解析 | **打包时翻** |
| `docs/guide/web_engine.md` | WebView2 / WebKit / Edge / QtWebEngine 特性矩阵、版本要求、性能差异 | **选 backend 时翻** |
| `docs/guide/usage.md` | 快速入门（create_window 最小用法 / 多窗口 / 事件 / js_api 基本模式） | 起步阶段 |
| `docs/guide/debugging.md` | DevTools（`debug=True` / 远程端口）/ 日志（`PYWEBVIEW_LOG=DEBUG`）/ 常见问题排查 | 排查异常 |
| `docs/guide/faq.md` | 高频问题（Qt+Wayland 崩溃 / Android 多窗口限制 / `evaluate_js` 返回 None 的三种原因） | 排查异常 |
| `docs/guide/dom.md` | DOM API 使用指南：`get_elements` / 事件绑定 / 属性修改 / 创建删除 | 写 DOM 操作 |
| `docs/guide/migration.md` | 3→4→5→6 破坏性变更清单 | 升级依赖时 |
| `docs/guide/installation.md` | 安装 + 各平台依赖（WebView2 runtime / pythonnet / PySide6） | 搭环境 |
| `docs/api/README.md` | 完整 API 参考（每个方法参数 / 返回值 / 异常） | 查签名 |
| `docs/blog/pywebview6.md` | v6 变更说明（新事件 / 安全模型 / 弃用列表） | 确认 API 是否 deprecated |
| `docs/contributing/development.md` | 库作者：开发环境搭建 / 测试运行 | 仅贡献时 |

**使用路径**：
- 新应用 → `architecture.md`（选骨架）→ `usage.md`（起步）→ `security.md`（暴露面）
- 排查 bug → `faq.md` + `debugging.md`
- 打包 → `freezing.md`
- 选后端 → `web_engine.md`
- 贡献库 → `contributing/`

---

## 维护说明

- 本文件在技能根目录，`sync_upstream.py` 整体替换 `pywebview/` 目录时**不触及本文件**。
- 上游大版本（新增 `platforms/` 子目录、改名、拆包）时手动更新 §1 和 §2。
- 新增 examples/ 项目时在 §6 补行。
- 上游新增 `examples/*.py` 或 `tests/test_*.py` 时检查 §7 是否需补条目（通常不需——命名规律一致）。
- `docs/` 内容随上游版本迭代；若某文档被重命名/删除，更新 §7.3 对应行。
