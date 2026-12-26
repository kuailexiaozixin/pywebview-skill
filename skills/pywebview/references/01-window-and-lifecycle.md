# 01 窗口创建与生命周期

> 只记上游 [pywebview 官方文档](../pywebview/docs/api/README.md) 未覆盖的判断与陷阱；完整参数签名以该 API 参考的 `webview.create_window` / `webview.start` / `Window events` 为准，本文件不重复抄录。窗口背后的 WebView2 进程模型与多实例内存开销见 [WebView2 官方进程模型](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/process-model.md)、生命周期与导航时序见 [WebView2 官方导航事件](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/navigation-events.md)。
> 本地实证时点：pywebview 6.2.1，`D:\Python` 3.13.18；升级后用 `scripts/pywebview_capability_probe.py` 复核。

## 建窗与启动顺序（上游未强调的错误形态）

窗口必须在 `webview.start()` 之前创建。`start()` 入口先检查 `webview.windows` 是否非空，为空直接抛 `WebViewException: You must create a window first before calling this function.`。`start(func, args)` 的第一个位置参 `func` 是主线程并发逻辑（典型如启动本地服务），不是建窗入口。正确顺序：先 `create_window(...)`（可多个），再 `start()`（或 `start(func, (arg,))`——`args` 必须是可迭代对象，详见 06 文档）。

## `gui` 取值：跨平台不要硬编码

| 取值 | 适用 | 说明 |
|---|---|---|
| `None`（推荐） | 全部平台 | 信任官方默认链：Windows=WinForms/WebView2、macOS=cocoa、Linux=gtk。三端共用同一份业务代码 |
| `'edgechromium'` / `'mshtml'` | 仅 Windows | 旧 Windows-only 写法会锁死多端，确需指定时只在 Windows 分支使用 |
| `'cocoa'` / `'qt'` | 仅 macOS | 同上 |
| `'gtk'` / `'qt'` | 仅 Linux | 同上 |
| `'cef'` | Python ≤3.9 | 新版本不可选 |

## 运行时窗口控制要点

`title` / `on_top` 可直接赋值；`resize(width, height, fix_point=FixPoint.NORTH|FixPoint.WEST)` 的 `fix_point` 控制缩放时固定的角/边，可位运算组合（默认 NORTH|WEST 即左上角固定、向右下生长）。实证（6.2.1 签名）：`Window.resize(self, width: int, height: int, fix_point: FixPoint = NORTH|WEST)`，`FixPoint` 成员为 NORTH/WEST/EAST/SOUTH。`get_current_url()`、`run_js(script)`、`set_title(title)` 均有实证签名，完整清单见上游 api 文档，本文件只登记签名易错的一条：`run_js` 是同步返回值，`evaluate_js` 的回调式见 02 文档。

### 原生窗口句柄 `window.native`（已实证 6.2.1）

> **适用场景**：需要访问平台原生窗口对象进行深度定制（如 Windows DPI 感知、macOS NSWindow 行为调整、Linux GTK 信号连接）。

`window.native` 返回当前平台的原生窗口对象。**仅在 `before_show` 事件后可用**（建窗早期无句柄）：

| 平台 | `window.native` 类型 | `window.native.webview` 类型 |
|------|---------------------|-----------------------------|
| Windows | `System.Windows.Forms.Form` | WebView2 COM 对象 |
| macOS | `AppKit.NSWindow` | `WebKit.WKWebView` |
| Linux (GTK) | `Gtk.ApplicationWindow` | `WebKit2.WebView` |
| Linux (QT) | `QMainWindow` | `QWebEngineView` |

```python
window = webview.create_window('App', url)

def on_before_show():
    # 此时 window.native 已可用
    native = window.native
    # Windows 示例：设置 DPI 感知
    # native 是 System.Windows.Forms.Form 实例
    # macOS 示例：native 是 NSWindow，可调 native.setStyleMask_()

window.events.before_show += on_before_show
webview.start()
```

> ⚠️ `window.native` 在 `before_show` **之前**访问会返回 `None` 或抛异常。始终在 `before_show` / `shown` / `loaded` 等事件回调中使用。
> `window.native.webview` 返回 WebView 引擎对象，可用于更深层的引擎级操作（如 WebView2 的 CoreWebView2 接口）。

#### 从 `window.native` 取 HWND（Win32 几何的唯一入口）

1. `before_show` 之后取 `hwnd = window.native.Handle.ToInt32()`。上游**没有** `win32_hwnd` API（源码零命中），别去找不存在的方法。
2. 所有 ctypes Win32 调用传 `ctypes.c_void_p(hwnd)`，不传裸 int；GDI 句柄的 `restype` 显式设 `c_ssize_t`（x64 下默认 `c_int` 会截断）。
3. Win32 几何全是**物理像素**；`window.resize(w, h)` 收的是**逻辑像素**。换算：`scale = user32.GetDpiForWindow(c_void_p(hwnd)) / 96`，物理 = 逻辑 × scale。
4. **窗口初始定位**：`create_window(x=..., y=...)` 的 `x/y` 是逻辑像素坐标。6.x 早期版本（issue #1771）曾因 DPI 缩放定位逻辑导致窗口不居中（出现在左上/随机位置），5.4 无此问题，维护者已在 master 修复。遇到不居中先确认版本，再用 `window.move(x, y)` + 屏幕工作区手动居中兜底（社区方案，标注未本机复现）。本机 6.2.1 实测窗口正常落位，与「已修复」一致。
4. 判定统一用 `GetWindowRect`；frameless + `shadow=False` 时它与 `GetClientRect` 一致，有边框/阴影才差边框厚度（见下方读数块）。

```python
def get_hwnd(window):
    hwnd = window.native.Handle.ToInt32()   # 6.2.1 实测：BrowserForm
    scale = ctypes.windll.user32.GetDpiForWindow(ctypes.c_void_p(hwnd)) / 96
    return hwnd, scale

window.events.before_show += lambda: ...    # 此时才可取；回调里先存好 hwnd
```

#### Win32 几何实测读数（集中收纳，带时点）

> 2026-12-15，Windows 11 / DPI 200% / pywebview 6.2.1 / WebView2；缩放比例不同读数会变，**判据看比例关系不看绝对值**。升级后用 `scripts/pywebview_capability_probe.py` 复核。

| 项 | 读数 |
|---|---|
| `window.native` 类型 / HWND | `BrowserForm` / 可取（实测非零） |
| `GetDpiForWindow(hwnd) / 96` | `2.0` |
| frameless + `shadow=False` 的 `GetWindowRect` 与 `GetClientRect` | **完全一致**（均 600×320 物理） |
| `resize(300, 160)`（默认 `min_size`） | 600×320 物理 |
| 缺省 `min_size=(200, 100)` 下 `resize(40, 40)` | 被咬住为 400×200 物理（200×100 逻辑） |
| 传 `min_size=(40, 40)` 后 `resize(40, 40)` | 80×80 物理（40×40 逻辑），细条形态成立 |
| `SetWindowRgn`（600×80 物理）后 `GetWindowRgn`+`GetRgnBox` | 可见区域 600×80；窗口矩形不变 |
| 改尺寸后 Region | **不随窗口收缩**，须重设 |
| `SetWindowRgn` 传入坏句柄 | **仍返回 True** → 返回值不可作判据；用 `GetWindowRgn`+`GetRgnBox` 读回 |

形态切换的完整工作流见 [03 DOM 与样式](03-dom-and-styling.md) 的「窗口形态与区域裁剪」。

---

## 事件：必须用窗口实例查，不能用类查

`initialized` / `before_load` / `before_show` / `request_sent` / `response_received` 都是 `Window.__init__` 里动态挂载的**实例属性**（`self.events.initialized = Event(self, True)` 等，`window.py` 源码可核）。类级 `hasattr(Window, "events")` 为假阴性——用「类级 hasattr / dir(EventContainer)」检查会误判不存在。本机 6.2.1 实证：类上无 `events`，实例上事件齐全且真实触发。完整事件清单与回调签名以上游 api 文档 `Window events` 为准；上游未强调的是：`initialized` 回调返回假值或抛异常可中止建窗，`request_sent` 的请求对象可改写请求头。

```python
window = webview.create_window('App', url)

window.events.before_load += lambda: print('页面即将加载（可拦截）')
window.events.loaded += lambda: print('页面加载完成')
window.events.before_show += lambda: print('窗口即将显示')
window.events.initialized += lambda gui: print('窗口已初始化, 后端=', gui)  # gui 为渲染后端；回调返回假值/抛异常可中止建窗
window.events.shown += lambda: print('窗口已显示')
window.events.closing += lambda: print('窗口正在关闭...')
window.events.closed += lambda: print('窗口已关闭')
# 事件名以实例为准：6.2.1 实测为 minimized/maximized/restored/resized（无 on_ 前缀）。
# 早期 issue 曾提议改成 on_* 名，但当前版本未采用，勿照抄旧结论。
window.events.resized += lambda: print('窗口大小已变')
window.events.moved += lambda: print('窗口位置已变')
window.events.minimized += lambda: print('窗口已最小化')
window.events.maximized += lambda: print('窗口已最大化')
window.events.restored += lambda: print('窗口已还原')

# 网络请求级事件（实证 6.2.1：window.py 以实例动态赋值创建，edgechromium 后端有完整实现）
# ⚠ 注意：这两个事件是 Window.__init__ 里动态挂载的实例属性（self.events.request_sent = Event(self)），
#   用「类级 hasattr / dir(EventContainer)」检查会得到不存在的假象——必须用实例检查或读 window.py 源码。
window.events.request_sent += lambda w, req: print('请求发出:', req.url)        # 可改 req.headers 注入自定义请求头
window.events.response_received += lambda w, resp: print('收到响应:', resp.url)
```

---

## 多窗口与活跃窗口

```python
window1 = webview.create_window('窗口一', 'http://127.0.0.1:5001')
window2 = webview.create_window('窗口二', 'http://127.0.0.1:5001')
webview.start()
```

> 上例只演示"开两个窗口"，未涉及窗口间如何共享状态或互相通知。注意 `create_window()` **返回 `Window` 对象**（见上方 `window.title = ...` / `window.evaluate_js(...)` 等用法），这是实现窗口协作的关键。

#### 多窗口状态共享 / 窗口间通信

pywebview 没有内置的"窗口间消息总线"，靠以下两种机制实现（均基于本文件已列出的 API）：

**方案 A：共享 Python 状态对象（推荐，最简单）**
把同一个 Python 对象通过 `js_api` 注入每个窗口；任意窗口的 JS 调用 `js_api` 方法时，操作的是同一份内存，从而自然共享状态。
```python
class SharedState:
    def __init__(self):
        self.windows = []            # 收集各窗口的 Window 句柄
    def push_to(self, target, msg): # 经 registry 向指定窗口发指令
        for w in self.windows:
            if w.title == target:
                w.evaluate_js(f"window.onMessage({msg!r})")

shared = SharedState()
w1 = webview.create_window('主窗口', url, js_api=shared)
w2 = webview.create_window('详情',  url, js_api=shared)
shared.windows = [w1, w2]            # create_window 返回后即可收集句柄
webview.start()
```

**方案 B：窗口句柄注册表 + `evaluate_js` 定向推送**
维护一个 `title → Window` 映射，需要联动时调用目标窗口的 `evaluate_js(...)` 注入 JS（刷新、跳转、弹提示等）。`evaluate_js` 的返回值 / 回调（见本文件 §js_api 桥接）可把结果回传 Python。

> 注意：多窗口在 `webview.start()` 下标记为"⚠️ 不稳定"（见上方能力矩阵）。跨窗口强一致状态建议收敛到后端（后端框架的共享 session / DB），前端只做展示与触发，避免多窗口各自持状态导致不一致。

#### 活跃窗口查询与全局窗口列表

```python
# 获取当前活跃（聚焦）的窗口实例
active = webview.active_window()     # 返回 Window 实例或 None（无窗口时）

# 获取所有已创建的窗口列表
all_windows = webview.windows        # 返回 list[Window]，在 start() 前后均可用

# 场景：从托盘唤醒时找到已有窗口而非新建
def on_tray_show():
    if webview.windows:
        w = webview.active_window() or webview.windows[0]
        w.show()
        w.restore()
    else:
        # 所有窗口已关闭，新建
        webview.create_window('App', url)
```

> `webview.windows` 是模块级属性（不是函数），返回当前所有 `create_window()` 创建的窗口实例列表。`webview.active_window()` 返回当前聚焦的窗口（无聚焦窗口时返回 `None`）。两者均在 `webview.start()` 之前也可用（已创建但尚未启动时 `windows` 非空、`active_window()` 返回最后创建的窗口）。

## 单实例与多标签（6.x 官方能力与边界）

**单实例**：`webview.start(single_instance=True)` 是 6.x 官方能力——后续再启动同一 app 时，新进程把命令行参数交给已在运行的实例、随即退出，运行中的实例恢复显示并触发 `webview.events.started`。`events.started` 的回调拿到的是新启动时传入的 `args`（典型用于「文件关联/第二次双击打开某文件」）。**参数签名与事件语义以 [pywebview 官方文档](../pywebview/docs/api/README.md) 为准**；本机约束：① 单实例是 `start()` 的参数，不是 `create_window()` 的；② `events.started` 与 `events.loaded`（首屏就绪）是不同事件，别混用；③ 老版本 pywebview 无此能力，别照搬到 5.x。

**多标签 / tab 管理**：pywebview 没有原生 tab 控件——一个 `Window` 对应一个原生窗口/一个 WebView。要 tab 形态只有两条路（按 SKILL.md「判据不满足停本步」取舍）：① **多窗口**：每个 `create_window()` 一个真窗口，用 `webview.windows` 管理、`window.show()/hide()` 或 `active_window()` 切换，适合「标签需独立进程/独立 UDF/可拖出成窗」；② **虚拟标签**：单窗口内用 JS/CSS 画 tab 条、切页时 `evaluate_js` 换 DOM 或 `load_url` 换页，适合「共享一次会话/轻量切换」。两者都不是原生浏览器 tab，别当成真 tab 期待（原生 tab 的会话隔离、后台挂起需自行实现）。具体 tab 条 UI 与状态同步属业务前端范畴，本技能不展开。

---


## 调试模式

```python
# 开发阶段：启用调试工具（F12 打开 DevTools）
# ⚠️ debug 是 webview.start() 的参数，不是 create_window() 的（6.2.1 实测签名核对；
#   上游 api/README.md 的 create_window 签名表中确无 debug 一项）
webview.create_window('App', url)
webview.start(debug=True)

# 常规源代码桌面启动时保持 debug=False
```

---

## Windows WebView2 Runtime（源代码运行）

Windows pywebview 通常使用 Edge WebView2。项目启动器检查常见安装位置并在缺失时提示用户安装，不要在启动时静默安装运行时。运行时的两种分发模式（Evergreen/Fixed）与随包文件见 [WebView2 官方分发文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md)，各平台依赖安装见 [pywebview 官方安装文档](../pywebview/docs/guide/installation.md)。

**白屏且页面级 CDP 求值时超时的排障增量（本机实测）**：WebView2 159 + pywebview 6.2.1 在部分 Windows 环境下出现「窗口已出但页面全白、页面级 `evaluate`/CDP 全部超时」，排除服务未就绪与 URL 配置后，可在**创建 WebView2 控件之前**设置 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` 并加入 `--no-sandbox`（若同时需外接 CDP，再一并带 `--remote-debugging-port=...`），本机该组合下页面渲染与求值恢复正常；故障根因未作断言，仅作为排障选项。边界以官方文档为准：`--no-sandbox` 仅作测试用途（见 [WebView2 官方浏览器标志](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/webview-features-flags.md)），且**提权宿主进程会忽略 `WEBVIEW2_*` 环境变量覆盖**（见 [WebView2 官方安全文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)），此时不能依赖该注入。

**复用旧壳的 CDP 握手判据**：`/json/version` 返回 200 只证明调试端点存活，**不等于页面已正常渲染**——白屏旧壳同样会应答版本接口，而页面级 `Runtime.evaluate` 全部超时。复用既有调试端口前，必须对已打开的 page 目标做一次页面级求值探活（如 `Runtime.evaluate` 求值 `1+1` 并核对返回值）：探活通过才复用；失败则报明确错误并以非零退出码退出，提示先处置失效旧壳，**不静默叠加第二个壳占同一端口**。若根因是上述沙箱阻断，须在控件创建前注入 `--no-sandbox` 并重启壳，再按同一判据复验。

## 版本差异（5.x → 6.x）

**完整的破坏性变更清单以 [pywebview 官方迁移文档](../pywebview/docs/guide/migration.md) 为准，本文件不重复**；只记两条官方文档易踩错的实测增量：① `easy_drag` 在 6.2.1 即为 `create_window` 默认 `True`（官方注明 v6.2+，别误读成 v6.3+）；② 模块本身无 `__version__` 属性，读它报 AttributeError，核验版本须用 `importlib.metadata.version("pywebview")`。新项目用 6.x，依赖声明保持 `pywebview>=5.0`。

## 冻结构建（不在本技能范围）

本技能不维护冻结运行时与构建：冻结入口、构建 hooks、平台 hidden imports、`sys._MEIPASS` 资源路径、`sys.frozen` 分支、安装程序与子进程模式均不在本文范围。
