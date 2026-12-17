# littodoo 深度解读

> 这是**无边框置顶 widget 窗口 + 原生 helper 扩展 + 双平台（Windows/macOS）**的范本。它用极小代码量实现一个桌面便签/待办：frameless + on_top + easy_drag 窗口、JSON 消息桥、Windows 下用 C# helper 补齐 pywebview 缺失的 pin/drag/外观能力。它的价值在于展示"pywebview 做 widget 窗口"和"用原生 dll 扩展能力边界"两条思路。
> 项目本体：[../littodoo/](../littodoo/)　|　项目 README：[../littodoo/README.md](../littodoo/README.md)
> 上游：[`Elishguo/littodoo`](https://github.com/Elishguo/littodoo) @ `bcd646a`（上游完整快照）

## 一、它解决什么问题

置顶便签类应用需要：无边框、可拖拽、可置顶、半透明、记住位置和颜色、双平台（macOS 走 Swift/WKWebView，Windows 走 pywebview）。Windows 侧的问题是 pywebview 对"置顶切换、系统级拖拽、窗口外观"支持有限，于是项目用 C# 编一个 `WindowsNative.dll`（`NativeChrome`）来补齐。它要示范：① widget 窗口参数组合；② 窗口就绪后再装原生 helper 的时序；③ JSON 消息桥这种极简 js_api 用法。

## 二、架构分层

```
windows/todo.py（pywebview 侧入口）
├── 平台/路径判断：IS_WINDOWS、DATA（各平台应用数据目录）、STATE=state.json
├── BOOT 注入：把 __PLATFORM__/__INIT__/windows.css/icon(base64) 拼进 HTML
├── Api.msg(raw)：JSON 消息桥（save/close/pin/opacity/drag/appearance/rs/r）
├── _kw 窗口参数：frameless/on_top/easy_drag/background_color/min_size
├── on_loaded()：events.shown.wait() → windows_integration.install() → evaluate_js 应用透明度
└── start(func=on_loaded)
windows/windows_integration.py：clr.AddReference(WindowsNative.dll) → NativeChrome.Install()
windows/windows-source/*.cs：C# helper 源码
mac/main.swift：macOS 原生分支（WKWebView，对照参考）
```

## 三、核心机制链一：HTML 引导注入（BOOT）

`todo.py` 不写单独的引导 JS 文件，而是**在 Python 里拼一段 `<script>` 注入 HTML**：

```python
BOOT = f"<script>window.__PLATFORM__={json.dumps(PLATFORM)};window.__INIT__={INIT};</script>"
if IS_WINDOWS:
    BOOT += "<style>" + windows.css内容 + "</style>"
    BOOT += "<script>window.__WINDOWS_ICON__='data:image/png;base64," + base64(icon.png) + "';</script>"
PAGE = HTML.replace("</head>", BOOT + "</head>", 1)
if IS_WINDOWS:
    PAGE = PAGE.replace("</body>", "<script>" + windows.js内容 + "</script></body>", 1)
```

要点：
- **状态注入**：`__INIT__` 是 `load_state()` 读出的 JSON 字符串（含 color/pin/opacity/items），前端启动时直接读 `window.__INIT__` 恢复状态——避免"开窗后再异步拉状态"的闪烁。
- **资源内联**：CSS 和图标（base64）直接内联进 HTML，冻结后无需额外资源文件。
- **`json.dumps` 转义**：平台名和状态都经 json.dumps，防止注入破坏脚本。
- 这是"HTML 字符串 + 数据注入"骨架变体（见 [05 服务与窗口集成](../../references/05-server-window-integration.md) 的骨架分类）的巧用——比起 HTTP 服务轻量，适合单页 widget。

## 四、核心机制链二：JSON 消息桥（`Api.msg`）

大多数示例用"一个 js_api 方法对应一个功能"，littodoo 反其道：**只暴露一个 `msg(raw)` 方法，前端把所有操作编码成 JSON 字符串传进来**：

```python
def msg(self, raw: str):
    try: b = json.loads(raw)
    except Exception: return
    t = b.get("type")
    if t == "save": save_state(b.get("json") or "")
    elif t == "close": ...
    elif t == "pin": ...
    ...
```

- **单入口分发**：前端 `pywebview.api.msg(JSON.stringify({type:'pin', on:true}))`，Python 按 `type` 分发。好处是 js_api 暴露面极窄（只有 msg 一个方法），符合"收敛暴露面"纪律；代价是失去方法级类型检查和 IDE 提示。
- **平台分流在 Python 端**：`pin`/`drag`/`appearance` 在 Windows 转给 `self._chrome`（C# helper），其它平台用 pywebview 原生（`w.on_top`）。`opacity` 在 Windows 直接 return（交给原生 helper 处理）。
- **缩放手势状态**（`rs`/`r`）：`rs` 记录起始尺寸 `_start`，`r` 按 dx/dy 算新尺寸并 `w.resize(max(200,...), max(180,...))`——带最小尺寸钳制。

## 五、核心机制链三：窗口就绪后装原生 helper

`on_loaded` 作为 `start(func=on_loaded)` 的启动钩子，是时序关键：

```python
def on_loaded():
    if IS_WINDOWS:
        window.events.shown.wait()          # 同步等窗口首次显示
        api._chrome = windows_integration.install(window, st)
    try:
        window.evaluate_js("window.__native && window.__native.applyOpacity && window.__native.applyOpacity()")
    except Exception: pass
```

1. **`events.shown.wait()`**：`start(func=)` 的 func 在 GUI 线程启动后被调用，但此刻窗口可能尚未真正显示；原生 helper 的 `NativeChrome.Install(window.native, ...)` 需要有效句柄，故先 `shown.wait()` 同步等首次显示。对应 [01 窗口与生命周期](../../references/01-window-and-lifecycle.md) 的"HWND 必须在窗口创建后取"。
2. **`clr.AddReference(WindowsNative.dll)`**（`windows_integration.py`）：用 pythonnet（`clr`）加载 C# dll，`from ToDoTie.Windows import NativeChrome` 拿到类，`NativeChrome.Install(window.native, icon, launcher, color, opacity)` 传入 WinForms 窗口实例和状态。
3. **装完回推前端**：`evaluate_js("window.__native && ...applyOpacity()")` 用短电路 `&&` 安全调用，让前端应用透明度。

**链条结论**：`start(func) → shown.wait() → clr 加载 dll → NativeChrome.Install(window.native) → evaluate_js 通知前端`。这是"窗口就绪后注入原生能力"的标准时序。

## 六、设计思想与原则

1. **widget 参数组合拳**：`frameless=True + on_top + easy_drag + background_color + min_size` 是桌面挂件的最小参数集；Windows 下改为 `easy_drag=False, resizable=True` 并把拖拽交给原生 helper（手感更好）。
2. **JSON 消息桥收窄暴露面**：单 `msg` 入口代替多方法，暴露面最小。
3. **状态前置注入**：启动时把持久化状态内联进 HTML，无异步闪烁。
4. **能力边界用原生补**：pywebview 缺失的 pin/系统拖拽/外观，用 C# dll + pythonnet 补，不修改 pywebview 本身。
5. **双平台对照**：同一应用 macOS 用原生 Swift、Windows 用 pywebview，`mac/main.swift` 作为对照参考——体现"按平台选最合适技术"的务实态度。
6. **运行缺失自安装**：`try: import webview except ImportError: pip install --user pywebview`——轻量自举（值得商榷，见批判）。

## 七、pywebview API 精解

| API | 本例用法 | 要点 |
|---|---|---|
| `create_window(html=PAGE, frameless=, on_top=, easy_drag=, background_color=, min_size=, js_api=)` | widget 参数全组合 | HTML 字符串直接作内容源 |
| `webview.start(func=on_loaded)` | 就绪后初始化钩子 | func 在 GUI 启动后调用 |
| `window.events.shown.wait()` | 等首次显示 | 装原生 helper 前的时序保障 |
| `window.on_top` / `window.transparent` / `window.resize()` / `window.get_size()` / `window.destroy()` | 运行中改属性 | 按 type 分发操作 |
| `window.evaluate_js(...)` | 注入原生回调 | `&&` 短电路安全调用 |
| `window.native` | 传给 C# helper | WinForms Form 实例 |

## 八、可借鉴实践

- 单页 widget 用"HTML 字符串 + 状态注入"比起 HTTP 服务更轻。
- js_api 暴露面要窄时，用单 `msg(type, payload)` 消息桥统一分发。
- 原生能力扩展用 `window.native`（WinForms Form）+ pythonnet 加载 C# dll，封装在一个 install 函数里。
- `start(func=)` + `events.shown.wait()` 是"窗口就绪后初始化"的正确时序。

## 源码级机制链：JSON 消息桥接极简 js_api

沿 `windows/todo.py` 的真实行号串起"JS 发 JSON → Python msg() 分派 → 窗口操作"：

1. **唯一桥方法**（`todo.py:60-66`）：`class Api` 的核心只有一个 `msg(self, raw: str)`——JS 侧把所有操作序列化成 JSON 字符串传进来，Python 侧 `json.loads(raw)`（第 67 行）后按 `type` 分派。**这是"单 RPC 入口"的最简形态**：整个应用对 JS 只暴露一个方法名 `msg`。

```python
# windows/todo.py:66-79（真实摘录）
def msg(self, raw: str):
    try:
        b = json.loads(raw)
    except Exception:
        return
    t = b.get("type")
    w = self._win
    if t == "save":
        save_state(b.get("json") or "")
    elif t == "close":
        ...
```

2. **按 type 分派**（`todo.py:71-95`）：`save` → `save_state()`（第 72-73 行）；`close` → Windows 走 `self._chrome.Close()` 否则 `w.destroy()`；`pin` → Windows 走 `self._chrome.SetPinned()` 否则 `w.on_top = ...`；`opacity` → `w.transparent = True` + `set_window_size`。每个操作一个 if 分支，无额外框架。

3. **平台双轨**（`todo.py:74-95`）：同一操作在 Windows 走原生 `self._chrome`（WindowsNative.dll 封装），非 Windows 走 pywebview 原生属性（`w.on_top`/`w.transparent`）。这是"能力边界外补 Win32"的极简实例。

4. **建窗配置**（`todo.py:129-140`）：`frameless=True, easy_drag=True`（第 129-130 行）起步，再按平台 `_kw.update(...)`（第 137 行）覆盖；第 140 行 `webview.create_window(**_kw)`。

**链条结论**：`JS msg(JSON) → json.loads → type 分派 → 原生/pywebview 双轨操作`。以一个方法覆盖全部交互，是 KISS 与单入口的典型；代价是 type 分支膨胀时可读性下降。


## 九、局限与批判

- **`except ImportError: pip install` 自安装**：在应用运行时静默 pip 安装依赖是反模式（网络失败、权限、供应链风险都不可控），生产应改为明确报错+引导，或打包时确保依赖齐全。
- **JSON 消息桥无类型校验**：`msg` 只做 `json.loads`，字段缺失/类型错误静默吞掉（多处 `except: pass`），调试困难。
- **`opacity` 在 Windows 直接 return**：透明度完全交给 C# helper，pywebview 侧无 fallback，helper 加载失败则功能缺失。
- **双平台双实现**：macOS 用 Swift、Windows 用 pywebview，两套代码维护成本高，但换来了各平台原生体验——这是有意的取舍。
- 状态写盘 `STATE.write_text` 无原子性（直接覆盖），异常中断可能损坏文件——可用"写临时文件+rename"改进。

## 十、关键文件索引

| 文件 | 职责 |
|---|---|
| `windows/todo.py` | 入口：BOOT 注入、Api.msg 消息桥、_kw 窗口参数、on_loaded |
| `windows/windows_integration.py` | clr 加载 WindowsNative.dll → NativeChrome.Install |
| `windows/windows-source/*.cs` | C# 原生 helper 源码（pin/drag/外观） |
| `windows/ui.html` / `windows.css` / `windows.js` | 前端页面与平台样式 |
| `mac/main.swift` | macOS 原生分支（对照参考） |
| `scripts/package-windows.py` | Windows 打包脚本 |
