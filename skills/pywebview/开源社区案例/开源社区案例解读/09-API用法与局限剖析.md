# 开源社区案例解读 · API 用法与局限剖析

> 按案例汇总社区中 pywebview API 的真实调用形态与已知边界，每组「用法表 + 局限」相邻呈现，便于边查边判。权威签名以 [pywebview 官方 API 参考](../../pywebview/docs/api/README.md) 为准，机制实现见 [源码解读](../../源码解读/README.md)，跨案例的准则收敛见 [设计思想与工程准则](08-设计思想与工程准则.md)。

阅读时先定位与目标形态相近的案例，对照其 API 表确认调用参数，再读紧随其后的局限条目核对平台约束、版本差异与反模式；同一 API 在不同案例中的取舍差异，正体现了 pywebview 能力边界与工程权衡。

### pywebview API 精解 · react-boilerplate

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(title, url, js_api)` | 三参数基本形态 | `url` 是本地 HTML 相对路径；`js_api=Api()` 传实例而非类 |
| `events.loaded +=` | 挂载周期任务启动 | `loaded` 在页面加载完成后触发，晚于 `shown` |
| `webview.windows[0]` | 全局访问主窗 | 索引 0 是 master 窗口（第一个创建的） |
| `window.state.x = v` | 每秒写 ticker | 6.0+ 内置跨语言状态；仅顶层属性自动同步 |
| `toggle_fullscreen()` / `create_file_dialog()` | 全屏切换 / 保存对话框 | 都是 Window 实例方法，需经 `windows[0]` 拿到 |
| `webview.start()` | 无参最简启动 | 默认 gui 链：Windows=WebView2、macOS=cocoa、Linux=gtk |

### 局限与批判 · react-boilerplate

- `usePythonApi` 未处理 `pywebviewready`，若在桥注入前调用会抛错——生产项目应比照 `usePythonState` 加上就绪判断。
- `webview.SAVE_DIALOG` 是旧别名；上游 6.x 推荐 `webview.FileDialog.SAVE`（见 [原生对话框与数据](../../官方案例解读/05-原生对话框与数据.md) 的签名订正）。
- 仅演示 state 单向推送（Python→JS），没有演示 js_api 返回值回填（JS→Python 结果）——完整双向模式见 WatermarkRemover-AI。
- `get_entrypoint` 只覆盖 py2app/Mac 布局，PyInstaller 的 `sys._MEIPASS` 布局需自行扩展（对照 KLinePlayground 的 `get_resource_path`）。
- **双 spec 都是「跨平台模板、实际 Windows-only」**：[`build-linux.spec`](../pywebview-react-boilerplate/build-linux.spec) 里 `hiddenimports=['clr']`（pythonnet 的 Windows CLR 运行时模块，应用代码从不 `import clr`）且 `pathex=['.\\dist']`、`added_files` 用 `'.\\gui'` Windows 反斜杠——是从 Windows 模板复制而未清理的 Linux 模板，直接照搬会在 Linux 构建失败；属跨平台 spec 的真实陷阱，复刻时须按目标平台重写 `hiddenimports` 与路径分隔符。

### pywebview API 精解 · WatermarkRemover-AI

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(..., hidden=True, min_size=, background_color=)` | 隐藏起窗 | 配合 startup 钩子做延迟显示，避免空窗 |
| `webview.start(startup, args=(window, api), http_server=True, gui=...)` | 带钩子启动 | `gui="qt" if win32 else None`：Windows 用 qt，其它走默认链 |
| `window.events.closed += api._close` | 关窗清理 | `closed` 在窗口销毁后触发，适合资源回收 |
| `window.evaluate_js(js)` | 单向推送 | 包一层 `try/except` 吞掉关窗期异常 |
| `window.create_file_dialog(webview.FileDialog.OPEN/FOLDER, file_types=...)` | 选文件/目录 | 见 `browse_file`/`browse_folder`；取消返回 None |
| `js_api=api` | 双向桥 | 单一 Api 实例，符合单一 Controller 原则 |

### 局限与批判 · WatermarkRemover-AI

- `_call_js` 吞掉所有异常，推送失败无任何日志——调试期难以发现"前端没收到事件"。可加 `logger.debug` 而不是完全静默。
- 高频逐行推日志没有节流/批量，AI 输出密集时 `evaluate_js` 调用可能堆积——StellarHub 的 `JsSender` 有界队列正是为此而生。
- `gui="qt"` 在 Windows 强制 Qt 后端（需 `pywebview[qt]` 依赖），与技能推荐的"Windows 默认 WebView2"路线不同；这是上游项目历史选择，复刻时需权衡依赖体积。
- `webview.start(startup, ...)` 里 `startup` 钩子若抛异常，窗口可能停在 hidden 状态——生产代码应在钩子里做 `try/finally` 保证显示。

### pywebview API 精解 · littodoo

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(html=PAGE, frameless=, on_top=, easy_drag=, background_color=, min_size=, js_api=)` | widget 参数全组合 | HTML 字符串直接作内容源 |
| `webview.start(func=on_loaded)` | 就绪后初始化钩子 | func 在 GUI 启动后调用 |
| `window.events.shown.wait()` | 等首次显示 | 装原生 helper 前的时序保障 |
| `window.on_top` / `window.transparent` / `window.resize()` / `window.get_size()` / `window.destroy()` | 运行中改属性 | 按 type 分发操作 |
| `window.evaluate_js(...)` | 注入原生回调 | `&&` 短电路安全调用 |
| `window.native` | 传给 C# helper | WinForms Form 实例 |

### 局限与批判 · littodoo

- **`except ImportError: pip install` 自安装**：在应用运行时静默 pip 安装依赖是反模式（网络失败、权限、供应链风险都不可控），生产应改为明确报错+引导，或打包时确保依赖齐全。
- **JSON 消息桥无类型校验**：`msg` 只做 `json.loads`，字段缺失/类型错误静默吞掉（多处 `except: pass`），调试困难。
- **`opacity` 在 Windows 直接 return**：透明度完全交给 C# helper，pywebview 侧无 fallback，helper 加载失败则功能缺失。
- **双平台双实现**：macOS 用 Swift、Windows 用 pywebview，两套代码维护成本高，但换来了各平台原生体验——这是有意的取舍。
- 状态写盘 `STATE.write_text` 无原子性（直接覆盖），异常中断可能损坏文件——可用"写临时文件+rename"改进。

## 框架级 API 封装

### pywebview API 精解 · KLinePlayground

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(title, url=http_url, width=, height=)` | 纯壳，无 js_api | url 指向本地 Flask 服务 |
| `webview.start(debug=False)` | 最简启动 | 无 gui 参数，走默认后端链 |
| （无）js_api | 不用桥 | 前后端通信走 HTTP，不经 pywebview 桥 |

> 注意：该案例**不用** js_api/state/evaluate_js 等 pywebview 核心机制——它的价值恰恰在于展示"pywebview 可以只是一个 Web 窗口壳"。桥接机制见「桥接与状态同步」。

## 事件、生命周期与多窗口

### 局限与批判 · KLinePlayground

- `create_window` 无 `js_api`，前后端通信全靠 HTTP——若要做"原生文件对话框""窗口控制"等桌面特有功能，仍需引入 js_api，本例未覆盖。
- `check_dependencies` 用 `__import__` 检查，对包名与导入名不一致的库会误报（如 `pillow`→`PIL` 已由 `replace('-','_')` 部分处理，但不通用）。
- `find_free_port` 探测与实际绑定之间存在 TOCTOU 竞态（端口可能被别的进程抢占）——生产可用重试或让 Flask 自己报实际端口。
- 随包带 `MicrosoftEdgeWebview2Setup.exe` 增大安装包体积且需随上游更新，长期维护成本高于在线下载方案。

### pywebview API 精解 · AutoRewarder

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(..., resizable=False, background_color=)` ×4 | 多窗口 | 共享同一 `js_api=api` 实例 |
| `api.set_window(window)` | 注入主窗引用 | 让 api 能 `evaluate_js` 推日志到主窗 |
| `webview.windows` | 全局窗口列表 | 复用检查 + `closed` 时统一 destroy |
| `window.load_url(url)` + `show()` | 窗口复用 | 已存在则唤醒，不新建 |
| `window.hide()` / `show()` | 托盘隐藏/恢复 | 配 `closing` 返回 False |
| `events.closing +=`（返回 False） | 拦截关闭 | 区分"隐藏到托盘"与"真退出" |
| `events.closed +=` | 真关闭后清理 | 回收所有子窗（不是 `closing`） |
| `evaluate_js("JSON.stringify({x: window.screenX,...})")` | 读 JS 侧几何 | 用于 dock 定位：从 JS 拿窗口坐标回 Python |
| `start(icon=..., gui="qt")` | 带托盘图标启动 | Windows 用 qt 后端 |

### 局限与批判 · AutoRewarder

- 4 个窗口共享一个 Api，Api 公开方法过多，已成"上帝对象"——StellarHub 用 5 个 js_api 模块按窗口切分是更可扩展的做法。
- `gui="qt"` 强制 Qt 后端，需 `pywebview[qt]` 依赖，与默认 WebView2 路线不同。
- 窗口复用用 `webview.windows` 全局列表做"按类型查找"，但列表里没有窗口类型标签，实际是靠 url/标题匹配——窗口多时易脆弱。
- **标准/便携双 spec 的实质差异**：[`AutoRewarder.spec`](../AutoRewarder/AutoRewarder.spec)（onedir）`EXE(exclude_binaries=True)`+`COLLECT`，额外 `copy_metadata('gdown')`+`copy_metadata('nlpaug')` 保留包元数据；[`AutoRewarder_Portable.spec`](../AutoRewarder/AutoRewarder_Portable.spec)（onefile）`EXE` 内联 `a.binaries`/`a.datas`、无 `COLLECT`、`runtime_tmpdir=None`、只 `collect_data_files('nlpaug')`。两者共用按平台补 `pystray._win32`/`PySide6`/`gi` 的 `hidden_imports`，且都以 `a.datas = [...]` 后置列表推导剔除 `assets/screenshots` 防占位截图进包——「一 spec 一交付形态、差异只在 EXE 参数」比硬编码 `if portable` 更干净。
- **线程模型是「多锁 + 后台 daemon」而非 Sender 式队列**：`src/api.py` 用 `_run_lock`（运行互斥）、`_balance_lock`（余额刷新互斥，`acquire(blocking=False)` 失败即跳过）、`_stop_event` 三个原语，后台任务全部 `threading.Thread(daemon=True)`（`load_driver_in_background`、`run_update_check`、余额后台刷新等）。与 StellarHub `JsSender` 的有序求值队列是两种取舍——前者靠锁保证不并发执行，后者靠队列保证有序投递，按「并发任务多不多」选。
- 托盘依赖 pystray + Pillow（额外依赖），对"零依赖托盘"有需求的场景可参考 [系统外壳与未封装能力](../../官方案例解读/12-托盘任务栏与全局热键.md) 的 `Shell_NotifyIconW` 路径。

### pywebview API 精解 · StellarHub

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(frameless=True, easy_drag=False, shadow=True, hidden=, x=-32000, min_size=)` | 三类窗口 | 全参数演示；x/y 放屏幕外做 reveal 前隐藏 |
| `webview.start(gui="edgechromium", http_server=True, http_port=, private_mode=False, storage_path=)` | 指定 WinForms/WebView2 | `storage_path=WEB_DIR` 控制用户数据目录 |
| `events.shown/closing/closed/loaded/minimized/restored/maximized` | 全事件集 | 各挂不同逻辑；窗口线程回调不等待 |
| `window.destroy()` | 彻底销毁 | handoff 时关旧窗 |
| `webview.windows[0]` / `webview.screens[0]` | 全局访问 | widget 按屏幕信息定位 |
| `window.resize(w, h, fix_point=FixPoint.NORTH)` | 固定点缩放 | 从顶部锚定缩放 |
| `window.evaluate_js`（经 Sender） | 有序推送 | 从不直接从窗口线程调 |
| `window.native`（WinForms Form） | 逃逸入口 | 拿 Handle/CoreWebView2 |

### 局限与批判 · StellarHub

- **平台强绑定**：Win32/DWM/CoreWebView2 逃逸只在 edgechromium + Windows 成立，跨平台需整段条件隔离——它不是通用模板，是 Windows 专项参考。
- **复杂度极高**：大量 Python 与前端源码、多层抽象，小项目照搬会过度工程化。应按需摘取（如只取 jssender.py）。
- **pystray 依赖**：托盘用 pystray（第三方），与 [系统外壳与未封装能力](../../官方案例解读/12-托盘任务栏与全局热键.md) 的零依赖 ctypes 路径是两种取舍。
- **窗口标题作 IPC**：handoff 用标题编码状态，依赖标题不被截断/改写，属"技巧性方案"，跨平台/多显示器场景需谨慎。

## 桥接、state 与求值

### pywebview API 精解 · PPX

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(title, url, js_api, width, height, min_size, resizable, fullscreen, on_top, confirm_close, background_color)` | 全参数 | 本库参数最全一处 |
| `webview.screens[0]` | 按分辨率比例定尺寸 | 多分辨率适配 |
| `webview.start(debug, http_server=True, gui=)` | 内置服务 + 可选 CEF | `gui="cef"` 在 6.x 已退役 |
| `js_api=JavascriptAPI(bridge)` | 单门面对象 | 门面转调 Bridge 内核 |
| `window.evaluate_js(...)` | emit 推送 | ensure_ascii 防 U+2028/2029 |

### 局限与批判 · PPX

- **AGPL-3.0 强 copyleft**：与 examples 下其它 MIT 示例不同，若把其代码融入闭源项目有合规风险——本摘录仅作参考，不直接复用代码。
- **上游不可信**：这是最关键的局限——正常使用 PPX 官方流程（`bash grab.sh`）会执行 dropper，绝不按上游 README 操作本摘录。
- **手工策展、无自动同步**：好处是安全，代价是上游修复（如 bug fix）不会自动跟进，需人工审查后手动更新。
- **CEF 后端已退役**：`gui="cef"` 在 6.x 不可用，复刻时应改为默认 WebView2。
- **框架复杂度**：完整 PPX 是大型框架，仅收录 pywebview 相关部分，不是可运行项目——别期待 `pip install` 后直接跑。

### pywebview API 精解 · pywebview-mcp

| 机制 | 本例用法 | 要点 |
|---|---|---|
| `window.evaluate_js` | DOM 查询/点击/调 API 的底层通道 | 带超时，主线程忙时会卡 |
| `REMOTE_DEBUGGING_PORT` | 透传给渲染器开 CDP | pywebview 设置，非自有协议 |
| `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` | 加 `--remote-allow-origins=*` | WebView2 CDP 必需，环境创建前设 |
| `window.destroy()` | 请求 app 优雅退出 | stop 时先礼后兵 |
| `js_api`（app 侧） | call_api 直调 | 有 js_api 时优先于 DOM 模拟 |

> 注意：这一例的价值不在"用 pywebview API"，而在"从外部驱动/观测 pywebview 窗口"——它依赖的是 pywebview 的 evaluate_js 和渲染器 CDP 两个口子。

### 局限与批判 · pywebview-mcp

- **eval_python 是巨大风险面**：在 app 进程 eval 任意代码，仅适合本地调试，绝不能暴露到不受信网络。
- **截图平台受限**：CDP 截图仅 edgechromium/qt，macOS/Linux 用户拿不到截图——README 已诚实标注，但功能不完整。
- **依赖 WebView2 CDP flag（为何必须）**：[`cdp.py`](../pywebview-mcp/pywebview_mcp/cdp.py) 用 `websocket.create_connection(..., header=['Origin: http://127.0.0.1'])` **主动带 Origin**，而 Python `websocket-client` 即使不传 header 也**自动补 Origin**——未设 `--remote-allow-origins=*` 时，带 Origin 与不带 Origin 的握手**都 403**（body：`Rejected an incoming WebSocket connection from the ... origin`）。所以本例必须先 `ensure_webview2_cdp_flags` 放行、再带 Origin 握手，这是一套自洽方案（放行后带任何 Origin 或不带都 OK）。**另一套方案**是不带 Origin（Node 原生 WebSocket / Playwright 框架自动处理，或 `websocket-client` 用 `suppress_origin=True`），此时无需放行 flag、安全性更高——该方案的通行 CDP 纪律是「客户端握手不带 Origin，宿主即无需放行 flag」。两套互斥，按客户端库是否自动补 Origin 选用，本例选前者是因为它主动带 Origin。
- **外部工具、不随技能分发**：本例是"按需拉起"的工具（`uvx --from git+...`），不在技能运行时路径上——它的 SKILL 在 [`skills/pywebview-mcp/SKILL.md`](../pywebview-mcp/skills/pywebview-mcp/SKILL.md) 单独分发。
- **注入机制版本敏感**：monkey-patch `webview.start` 依赖 pywebview 内部实现，pywebview 升级可能破坏——上游锁定 `pywebview>=6.0`。

## 对话框、菜单与浏览数据
