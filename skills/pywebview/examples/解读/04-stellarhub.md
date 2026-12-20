# StellarHub 深度解读

> 这是各示例中**复杂度与工程化程度最高**的一个，是全库的"高阶参考"。它把 pywebview 推到生产级：三类窗口、有序且防冻结的 `evaluate_js` 线程池、Win32/CoreWebView2 逃逸、启动画面跨进程交接、单实例、内存优化。理解它，等于理解 pywebview 桌面应用在 Windows 上能做到的边界。它绕不开的底层约束（多进程模型、UI 线程消息泵、闲置 WebView 内存管理）以微软官方文档为准：[进程模型](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/process-model.md)、[线程模型](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/threading-model.md)、[性能最佳实践](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/performance.md)，本篇只讲 StellarHub 的源码级做法、不重复官方内容。
> 项目本体：[../StellarHub/](../StellarHub/)　|　项目 README：[../StellarHub/README.md](../StellarHub/README.md)
> 上游：[`estebanarosemena/StellarHub`](https://github.com/estebanarosemena/StellarHub) @ `4ca400d`（上游完整快照）

## 一、它解决什么问题

StellarHub 是 Windows PC 管理中心，窗口形态有三种：主窗（frameless、edgechromium、带自定义 chrome）、托盘面板、桌面 Widget。它要解决 pywebview 在实际产品里最棘手的一批问题：① 多个线程都想 `evaluate_js` 时如何不死锁、不冻结、有序；② frameless 窗口如何保留原生移动/缩放/贴靠手感；③ 启动画面如何在"单实例新进程唤起旧进程"时无缝交接；④ 如何绕过 pywebview API 直接调 Win32/DWM/CoreWebView2 做圆角、媒体权限、内存限制；⑤ 如何保证同一会话只有一个实例。

## 二、架构分层

```
run.py → stellarhub/app.py（编排中枢）
├── startup.py    启动前准备：splash、UI 缓存、browser args、.NET 预取
├── splash.py     启动画面 + 跨进程 handoff（窗口标题编码状态）
├── instance.py   单实例（命名互斥 + 本地端口 + 端口文件）
├── winmgr.py     Win32/DWM/CoreWebView2 逃逸：工作区、置顶、圆角、内存、权限、触摸键盘
├── chrome.py     自定义窗口框架（WM_NCLBUTTONDOWN 走原生移动/缩放/贴靠）
├── jssender.py   Runner + Sender：有序、带超时、防冻结的 evaluate_js 引擎
├── tray.py       托盘
├── engine/       jobs（长任务通知）、autopilot（自动化例程）、telemetry
├── api/          5 个 js_api 模块：main_window / settings_api / tray_panel / widget / engine_api
├── ui/js/        core.js（pywebviewready + SH.emit + api._js）、shell.js、window.js
└── config.py     路径常量（UI_DIR / WEB_DIR）
```

## 三、核心机制链一：`evaluate_js` 的线程安全引擎（全例精华）

这是 StellarHub 最值得学的部分，解决一个根本矛盾：**pywebview 的 `evaluate_js` 会同步等待 WebView2 回复，而回复来自窗口线程——所以窗口线程上任何代码都不能直接调它；后台线程调它又可能永久卡住（脚本跑不了、页面正被替换）。** `jssender.py` 用两层抽象解决：

**第一层 `Sender`（有序 + 有界 + 可丢弃）**：
- **每窗口一个 Sender**，内部 `collections.deque` 队列 + `threading.Condition` 做阻塞等待；`_run` 线程不断从队头取代码执行。
- `put(code, lossy=False)`：入队；若队列达 `LIMIT=600`，**优先丢弃最老的 lossy 项**（job 进度），没有 lossy 才丢最老的普通项——**保证"结束"类消息（end）永不丢失**，只牺牲可再生的进度。这是背压策略的精细设计。
- `_since` + `busy_for()`：记录当前 `evaluate_js` 起时刻，供冻结检测器判断卡了多久。

**第二层 `Runner`（超时 + 线程换新）**：
- `run(code)`：把 code 交给工作线程执行，`done.wait(timeout=15)` 有界等待；正常返回 True。
- 超时：打印"页面未在 15s 内应答"，调 `_new()` **丢弃卡住的线程**（它成本一个驻留线程，无法强杀）并起新线程接管后续调用。工作线程里有个精妙的代际判断 `if box._go is not go: return`——若自己等待期间已被新线程取代，就自行退出，避免两个线程同时执行。
- `stop()`：窗口销毁时结束线程，修复了"每关一个 widget 就遗留一个驻留线程"的泄漏。

**调用链**：窗口线程上的 UI 代码（如 `events.shown` 回调）不直接 `evaluate_js`，而是 `api._js(code)` → `sender.put(code)` → Sender 线程 → `runner.run(code)` → 真正 `evaluate_js`。`engine_api` 的长任务通知用 `lossy=True`（进度可丢），结束通知用默认（不可丢）。

**链条结论**：`有界队列 + lossy 优先级 + Condition 串行 + 15s 超时换线程 + 冻结检测`——这是 pywebview 生态里最完整的 `evaluate_js` 治理方案，直接呼应 [02 JS↔Python 桥接](../../references/02-js-python-bridge.md) 的"投递而不求值"纪律和 [CODEMAP](../../CODEMAP.md) 的死锁不变式。

## 四、核心机制链二：启动编排与 splash 交接

`app.py` 的窗口创建不是简单一句 `create_window`，而是一整套编排：

1. **窗口先放屏幕外**：`x=-32000, y=-32000 if launch.splash`——启动画面期间把主窗放屏幕外，等就绪后再 reveal，避免先闪一个半成品窗口。
2. **45 秒兜底 Timer**：`threading.Timer(45, api._reveal)` daemon——无论模型/服务是否就绪，最多 45 秒后必定显示主窗，杜绝"永远停在启动页"。
3. **托盘异步启动**：`threading.Thread(target=start_tray, daemon=True).start()`——注释明确"图标绘制与注册不占启动路径，窗口不等它"。
4. **.NET 预取重叠**：注释揭示一个性能细节——`let_windows_shut_down`/`set_browser_args` 放在最后，因为 pythonnet（`.NET`）由预取线程还在加载，前面的托盘/引擎/遥测工作正好与它加载重叠，省约 0.2s。
5. **splash handoff**（`splash.py`）：跨进程交接用了巧思——旧进程的启动卡片把状态（epoch/light/pos/scale/status）**编码进窗口标题**（`handoff_title`），新进程用 `parse_handoff(title)` 从标题解析、`_take_over` 接管旧卡片，`other_showing()` 判断是否有别进程卡片在显示。用窗口标题作跨进程 IPC，绕开文件锁/端口的复杂度。`webview.start` 后若有 `_handoff`，有界等 5 秒（每 50ms 轮询）直到新启动页出现，做到"屏幕上无缝隙"。

## 五、核心机制链三：Win32 / CoreWebView2 逃逸（`winmgr.py` / `chrome.py`）

StellarHub 大量绕过 pywebview API 直接操作原生对象，这是它"生产级"的体现：

- **取 HWND**：`window.native` 是 WinForms `BrowserForm`，`form.Handle.ToInt32()` 拿句柄——与 [01 窗口与生命周期](../../references/01-window-and-lifecycle.md) 的 HWND 取法一致。
- **工作区计算**（`work_area`）：`SystemParametersInfoW(0x0030=SPI_GETWORKAREA)` 拿可用工作区（排除任务栏），`main_window_sizes` 按比例算窗口尺寸。
- **工具窗口样式**（`tool_window_style`）：`GetWindowLongPtrW`/`SetWindowLongPtrW` 设 `WS_EX_TOOLWINDOW` 并清 `WS_EX_APPWINDOW`，让 Widget 不进任务栏——对应 [04 原生交互](../../references/04-native-interaction.md) 的任务栏隐藏。
- **置顶**（`keep_topmost`/`show_topmost`）：`SetWindowPos(HWND_TOPMOST, ..., SWP_SHOWWINDOW)`。
- **DWM 圆角/边框/深色标题栏**（`round_corners`/`style_titlebar`）：`DwmSetWindowAttribute` 设 `DWMWA_WINDOW_CORNER_PREFERENCE=ROUND`、`DWMWA_BORDER_COLOR`、`DWMWA_USE_IMMERSIVE_DARK_MODE`。
- **CoreWebView2 媒体权限**（`grant_media`）：`form.webview.CoreWebView2` → `CoreWebView2Profile.SetPermissionState`，让音频无需用户点击即可播放；配 `set_browser_args`（`--autoplay-policy=no-user-gesture-required`）。
- **内存优化**（`wv_visible`/`_memory_target`）：Widget 收起时设 `CoreWebView2MemoryUsageTargetLevel.Low`，展开回 Normal——微软官方对"闲置 WebView"的建议。
- **触摸键盘**（`show_touch_keyboard`）：用 `CLSIDFromString` + `CoCreateInstance` + 手动 vtbl 调用触发系统触摸键盘（详细到虚表偏移 `vtbl[2]`/`vtbl[3]`）。
- **自定义 chrome**（`chrome.py`）：frameless 窗口用 `WM_NCLBUTTONDOWN` + `HTCAPTION`/`HTLEFT` 等 hit-test 码，走 Windows 原生移动/缩放/贴靠循环，手感与普通窗口一致；`_on_resize` 拦截系统 maximize（会盖住任务栏）转成自己的 maximize（尊重工作区）。`_ui(fn, wait)` 用 `form.Invoke`/`BeginInvoke` 把 WinForms 操作切回 UI 线程。

**这一切的前提**：`gui="edgechromium"`（WinForms + WebView2），只有在 Windows 才能拿到 `window.native` 的 WinForms 对象。这是平台强绑定的高阶技巧，不可跨平台照搬。

## 六、核心机制链四：单实例与冻结检测

- **单实例**（`instance.py`）：双重机制——① 命名互斥（`.NET` `Mutex`，`claim_single_instance`，`OpenMutexW(0x00100000=SYNCHRONIZE)` 检测提权副本）；② 本地端口（`SINGLE_PORT`，第二副本 `socket.create_connection` 请求首实例 show 后退出）。端口被占用时写 `_port_file()` 记录迁移端口，避免"健康实例因端口被占被误判卡死"而遭后续双击结束。
- **冻结检测**（`winmgr.watch_ui`）：每 2 秒检查，若 `busy_for()`（Sender 卡住时长）超 8 秒，打印所有线程栈到日志一次——把 `evaluate_js` 卡死从"无声挂起"变成"有据可查"。

## 七、设计思想与原则

1. **窗口线程零阻塞**：所有可能等待 WebView 回复的操作都投递给 Sender，窗口线程只做即时事件转发（`on_state` 注释"called from the window thread: never wait here"）。
2. **丢进度不丢终态**：背压时优先丢 lossy 进度项，保证用户看到"完成/失败"。
3. **启动路径极度精简**：重活（托盘、引擎、遥测、UI 缓存）全部异步或与 .NET 预取重叠，窗口显示前只留必要工作。
4. **逃逸但有边界**：直接 Win32/DWM/CoreWebView2 操作都封装在 `winmgr.py`，与业务逻辑隔离；try/except 保证某平台不支持时不崩。
5. **测试隔离**：`ISOLATED` 标志控制测试副本不跑用户例程、不写用户状态、用独立 profile（`_drop_test_profile`）。
6. **任一无依赖即降级**：托盘装不上、单实例端口拿不到，都打印警告后继续，不让辅助功能拖垮主流程。

## 八、pywebview API 精解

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

## 九、可借鉴实践

- 任何"多线程推 JS"的应用，都应引入 Sender 模式：有界队列 + lossy 优先级 + 超时换线程 + 冻结检测。这比裸 `evaluate_js` 稳健一个数量级。
- 启动画面用 `hidden=True` + x/y 离屏 + 兜底 Timer，杜绝白屏和"永远Loading"。
- 辅助功能（托盘/单实例）异步启动、失败降级，不进关键启动路径。
- DPI/几何计算一律用 `GetDpiForWindow/96` 换算，Win32 几何是物理像素、`resize` 收逻辑像素。

## 源码级机制链：evaluate_js 有序防冻结引擎

这是全库最核心的源码级机制，逐层落到 `jssender.py` 的真实行号：

1. **Runner：单次调用的超时保护**（`jssender.py:7-52`）：类注释（第 8-12 行）直陈问题——pywebview 的 `evaluate_js` 在页面无响应时会永久等待；`run()`（第 43-52 行）用 `done.wait(self.timeout)` 限时等待，超时打印告警后**放弃该 call 继续队列**，不让一个卡死调用拖垮后续所有调用。核心执行在第 30 行 `box.window.evaluate_js(code)`。

```python
# jssender.py:43-52（真实摘录）
def run(self, code):
    ...
    if done.wait(self.timeout):
        ...
    else:
        print(f"[js] the page did not answer an evaluate_js in {self.timeout:.0f} s; going on without it", flush=True)
```

2. **Sender：队列 + 条件变量**（`jssender.py:57-109`）：每窗口一个 Sender，`self._q = collections.deque()`（第 65 行）+ `self._cv = threading.Condition()`（第 66 行）构成有界队列；`put(code, lossy=False)`（第 77 行）入队，`_run()`（第 97 行）串行从队头取代码执行。

3. **冻结检测**（`jssender.py:68, 72-75, 105-109`）：`self._since = 0.0` 记录当前 `evaluate_js` 起始时刻，`busy_for()`（第 72 行）返回 `time.monotonic() - s`；`_run()` 在调用前置 `self._since = time.monotonic()`（第 105 行）、完成后清 0（第 109 行）。外部可据此判断"卡了多久"。

**链条结论**：`put 入队 → Condition 串行出队 → Runner.run 限时 evaluate_js → 超时放弃 → _since 冻结检测`——四层叠加保证"有序 + 不阻塞 UI + 单点卡死不扩散"。这直接呼应 [02 JS↔Python 桥接](../../references/02-js-python-bridge.md) 的"投递而不求值"纪律，是全库把该纪律做到极致的实现。


## 十、局限与批判

- **平台强绑定**：Win32/DWM/CoreWebView2 逃逸只在 edgechromium + Windows 成立，跨平台需整段条件隔离——它不是通用模板，是 Windows 专项参考。
- **复杂度极高**：158 个代码文件、多层抽象，小项目照搬会过度工程化。应按需摘取（如只取 jssender.py）。
- **pystray 依赖**：托盘用 pystray（第三方），与 [04 原生交互](../../references/04-native-interaction.md) 的零依赖 ctypes 路径是两种取舍。
- **窗口标题作 IPC**：handoff 用标题编码状态，依赖标题不被截断/改写，属"技巧性方案"，跨平台/多显示器场景需谨慎。

## 十一、关键文件索引

| 文件 | 职责 |
|---|---|
| `stellarhub/app.py` | 编排中枢：create_window / start / 全事件 / 引擎装配 |
| `stellarhub/jssender.py` | Runner + Sender：有序防冻结 evaluate_js 引擎 |
| `stellarhub/winmgr.py` | Win32/DWM/CoreWebView2 逃逸全集 |
| `stellarhub/chrome.py` | frameless 自定义框架（原生移动/缩放/贴靠） |
| `stellarhub/splash.py` | 启动画面 + 窗口标题 handoff |
| `stellarhub/instance.py` | 单实例（互斥 + 端口 + 端口文件） |
| `stellarhub/api/` | 5 个按窗口切分的 js_api 模块 |
| `stellarhub/ui/js/core.js` | JS 侧桥接核心（pywebviewready + SH.emit） |
| `stellarhub/startup.py` / `config.py` | 启动准备 / 路径常量 |
