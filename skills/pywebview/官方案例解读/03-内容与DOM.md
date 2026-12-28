# 官方案例解读 · 内容与 DOM

> 本系列解读随 pywebview-core 同步的官方 `pywebview/examples/` 最小示例（每个文件演示一个 API 点），按主题分篇；实证增量与跨案例判据按主题就地融入。示例源码见 [上游 examples/](../pywebview/examples/)。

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

---

## 专题实证 · 03-dom-and-styling

## Python 侧 DOM（探针已断言）

> **适用场景**：无需写 JS，直接用 Python 查询/增删/修改页面元素。适合桌面壳侧的轻量 UI 干预（如注入提示条、动态改状态角标）；**大块 UI 仍应由后端框架的 SSR/HTMX 渲染**，`window.dom` 只做壳层补充。
> 全部 API 已经本机真实内省并经源代码应用断言；实测版本见本节各条目的时点标注，升级后用能力探针复核。

```python
from webview.dom import ManipulationMode

# DOM 查询（须在 events.loaded 之后）
el   = window.dom.get_element('#content')      # 单个，无匹配返回 None
els  = window.dom.get_elements('.item')        # 列表
body = window.dom.body                          # <body> 句柄
doc  = window.dom.document                      # document 句柄
win  = window.dom.window                        # JS window 句柄

# 创建元素：html 片段 + 父元素/选择器 + 插入模式
p = window.dom.create_element('<p id="p1">hi</p>', parent=el,
                              mode=ManipulationMode.LastChild)
# ManipulationMode: LastChild / FirstChild / Before / After / Replace

# Element 常用成员（实测全集节选）
p.text                          # 读文本
p.tag                           # 'p'
p.id                            # 'p1'
p.classes.append('marked')      # 类名操作（ClassList，支持 append/remove/toggle）
p.style['color'] = 'red'        # 样式读写（propsdict）
p.attributes['data-x'] = '1'    # 属性读写
p.hide(); p.show(); p.toggle()  # 显隐
p.append('<span>child</span>')  # 追加子元素
p.remove()                      # 删除自身
# 其余：blur/focus/focused/children/parent/next/previous/copy/move/empty/value/visible/node/on/off
```

**事件绑定**：`el.on('click', handler)` / `el.off('click', handler)`，或 `el.events.click += DOMEventHandler(handler, prevent_default=True)`（拖放章节同款机制）。

> ⚠️ `window.dom` 的所有调用都要求窗口 DOM 就绪（`window.events.loaded` 之后），过早调用会拿到 `None` 或抛异常。

---

## `webview.settings` 常用字段（默认值以源码为准）

须在 `webview.start()` 之前设置。**字段全集与默认值以快照 `webview/__init__.py` 的 `settings` 字典为准**（版本升级后重读，不一致即说明版本或运行环境已漂移）；字段含义以 [pywebview 官方 API 参考](../pywebview/docs/api/README.md) 为准，本表只给本机实测中易错的默认值与坑：

| 字段 | 默认值 | 说明 |
|------|--------|------|
| `ALLOW_DOWNLOADS` | `False` | 允许文件下载（见"文件下载"节） |
| `ALLOW_FILE_URLS` | `False` | 允许 `file://` URL（**注意默认是 False**，源码实证；要加载本地 HTML 需显式设 True） |
| `ALLOWED_ORIGINS` | `[]` | js_api 来源白名单（见 02 桥接篇安全边界） |
| `DRAG_REGION_SELECTOR` | `'.pywebview-drag-region'` | 无边框拖拽区选择器 |
| `DRAG_REGION_DIRECT_TARGET_ONLY` | `False` | 拖拽区是否仅元素自身生效 |
| `DEFAULT_HTTP_PORT` | `42001` | 内置 http server 默认端口（本栈自管 uvicorn，一般不用） |
| `OPEN_EXTERNAL_LINKS_IN_BROWSER` | `True` | 外链用系统浏览器打开 |
| `OPEN_DEVTOOLS_IN_DEBUG` | `True` | debug 模式自动开 DevTools |
| `REMOTE_DEBUGGING_PORT` | `None` | WebView2 远程调试端口（仅调试用途，界面质检不依赖此端口） |
| `IGNORE_SSL_ERRORS` | `False` | 忽略 SSL 证书错误（仅调试用） |
| `JS_API_MAX_DEPTH` | `10` | js_api 参数递归序列化深度上限 |
| `LOG_FORMAT` | `'[%(name)s] %(levelname)-8s %(message)s'` | 应用日志格式 |
| `SHOW_DEFAULT_MENUS` | `True` | 显示默认右键菜单 |
| `WEBVIEW2_RUNTIME_PATH` | `None` | 指定 WebView2 固定版本运行时路径（离线/受控环境部署） |

**`REMOTE_DEBUGGING_PORT` 的写法约束**（源码实证，易踩）：`webview.settings` 是 `ImmutableDict`（`webview/util.py` 的 `ImmutableDict` 类）——**不能新增键、不能删键，只能改已存在的键**，写新键抛 `KeyError`；该键默认 `None`（`webview/__init__.py` 的 `settings` 字典），赋值必须在 `webview.start()` 之前才生效。它与 `debug` 是**两套独立开关**：`debug` 控 F12 DevTools 界面，`REMOTE_DEBUGGING_PORT` 控底层渲染器的 CDP 端口（实现在 `webview/platforms/webview2core.py` 的 `_build_browser_args`，向 `AdditionalBrowserArguments` 追加 `--remote-debugging-port=<port>`；Qt 后端在 `webview/platforms/qt.py` 的 `setup_app` 同款注入），两者可组合。`debug=True`/F12 只开给人看的界面，**不等于对外暴露 CDP 端口**——外部工具接管须显式设此键。CDP 三种用法与官方分类见 [WebView2 官方 CDP 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)，案例落地见 [pywebview-mcp 解读](../开源社区案例解读/08-pywebview-mcp.md)。

## 外部链接行为的内部实现

webbrowser.open`：外链行为的内部实现（实证 6.2.1 源码）

`OPEN_EXTERNAL_LINKS_IN_BROWSER=True`（上方 G6）的底层实现正是 Python 标准库 `webbrowser.open()`。pywebview 在 **6 个平台后端**中内部调用它，将外链导航交给系统默认浏览器：

| 后端 | 源码调用位置 | 触发条件 |
|------|-------------|---------|
| `edgechromium.py` | `webbrowser.open(str(args.get_Uri()))` | `OPEN_EXTERNAL_LINKS_IN_BROWSER=True` 时拦截 `NewWindow` 事件 |
| `cef.py` | `webbrowser.open(url)` | 用户手势触发的外链导航 |
| `mshtml.py` | `webbrowser.open(args.Url)` | 新窗口请求 |
| `qt.py`（2 处） | `webbrowser.open(url.toString(), 2, True)` | `navigationIntercepted` 拦截外链 + `createWindow` 新窗口 |
| `cocoa.py` | `webbrowser.open(action.request().URL().absoluteString(), 2, True)` | `decidePolicyForNavigation` 外链检测 |
| `gtk.py` | `webbrowser.open(uri, 2, True)` | `_blank` 目标跳转 |

> **与 G6 的关系**：G6（`OPEN_EXTERNAL_LINKS_IN_BROWSER`）是 pywebview 暴露给用户的**行为开关**，`webbrowser.open` 是该开关的**内部实现机制**。二者构成"配置项 → 实现"的依赖链——没有 `webbrowser.open`，G6 的 `True` 分支无法生效。

**桌面应用中 `webbrowser.open` 的合法使用场景**：

```python
import webbrowser, threading

# 场景 1：备选启动入口（pywebview 窗口失败时的 fallback）
threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
# pywebview 壳已自带浏览器窗口，自动打开系统浏览器这一步不是必需的。
# 可以保留作为备选（当 pywebview 窗口无法打开时用户可通过浏览器访问）。

# 场景 2：非 pywebview 部署模式（纯 Web 服务 + 浏览器访问）
# 开发调试时不用 pywebview 壳，直接用浏览器打开本地服务

# 场景 3：从应用内主动打开外部 URL（如帮助文档、官方网站）
webbrowser.open("https://example.com/docs")
```

> ⚠️ **不要因为 pywebview 原生窗口已承载页面就认定 `webbrowser.open` 无意义**。pywebview 使用它处理用户点击的外部链接；桌面应用也可用它显式打开帮助文档或官方网站。

## 日志控制（默认值实测：INFO，不是 WARNING）

日志控制 `PYWEBVIEW_LOG`（实证 6.2.1）

pywebview 使用 Python `logging` 模块，日志器名为 `'pywebview'`。可通过环境变量 `PYWEBVIEW_LOG` 控制日志级别：

```python
import os
# 开发调试时开启 pywebview 内部日志
os.environ['PYWEBVIEW_LOG'] = 'DEBUG'     # 或 'INFO' / 'WARNING' / 'ERROR'

# 常规运行时保留 WARNING 级别（通常无需设置）
# os.environ['PYWEBVIEW_LOG'] = 'ERROR'
```

> 该环境变量在 `webview` 模块导入时读取，须在 `import webview` **之前**设置。默认日志级别为 `WARNING`，控制台仅显示警告和错误；调试时设为 `DEBUG` 可查看后端选择、窗口创建、JS 桥接等详细日志。

订正：`_create_logger()` 在模块级读 `os.environ.get('PYWEBVIEW_LOG', 'INFO')`；`debug=True` 且未设环境变量时再升到 DEBUG。旧表述「默认 WARNING」不成立，以源码为准。

## 透明窗口

透明窗口（`transparent=True`，实证 6.2.1）

`transparent=True` 使窗口背景透明（与 `frameless=True` 配合使用），适合自绘异形窗口、 Splash 启动动画等场景：

```python
html = '''
<html><body style="background:rgba(0,0,0,0);margin:0;">
  <div style="width:300px;height:200px;border-radius:16px;
              background:rgba(50,50,50,0.9);color:#fff;padding:20px;">
    透明窗口内容
  </div>
</body></html>
'''

window = webview.create_window(
    '透明窗口', html=html,
    transparent=True,      # 透明背景
    frameless=True,        # 无边框（透明窗口通常需要）
    easy_drag=True,        # 整窗可拖（因无标题栏）
)
webview.start()
```

> **平台差异**：
> - **Windows**：基于 WebView2，`transparent=True` 使窗口背景透明但 WebView 内容区域仍渲染。需配合 CSS `background:rgba(0,0,0,0)` 才能看到透明效果。
> - **macOS**：cocoa 后端原生支持透明。
> - **Linux**：GTK 后端支持透明（需合成管理器如 compton/mutter）。
>
> ⚠️ `transparent=True` 与 `background_color` 互斥——设透明后 `background_color` 无效。
> `transparent` 与 `vibrancy`（仅 macOS 毛玻璃）是不同效果：前者完全透明，后者是系统级毛玻璃模糊。
> 要的是「只显示窗口的一部分」请用下面的 Region 裁剪，**不要用 `transparent`**：WebView 内容区仍渲染，透明不等于裁剪。

**Windows 透明窗口三大版本坑（issue #1611/#1779 + 本地源码，按顺序处理）**：

1. **必须与 shadow 互斥**：`transparent=True` 时同时设 `shadow=False`。维护者定性「shadow 引入后破坏了透明」（#1611）；有边框/阴影时透明背景会异常。
2. **必须 hidden + show/hide 接力**：用 `create_window(..., hidden=True, transparent=True)`，否则背景显示为系统主题色。本地 6.2.1 快照 `winforms.py` 保留官方 hack——透明窗口创建后走 `show()→hide()`，在 `Navigating` 事件才真正显示（源码注释 "no idea why this works"）。这是官方实现，不是野路子。
3. **透明区域 click-through 未解**：透明区域的鼠标点击会穿透到下层窗口，WebView2 不支持时无解（#1779 维护者 2026-02 "out of ideas"，6.0 分支有部分修复但不通用）。**需要点击交互的悬浮件优先用 Region 裁剪而非 `transparent`**（见下节）。

> 状态标注：坑 1/2 有本地源码直接印证；坑 3（click-through）为 issue 一手定性，跨平台/跨 WebView2 版本行为不一，落地前用目标环境实测。frameless 缩放另依赖 WinUI3 新分支（#1749），标准 WinForms frameless 不可缩放。

> ⚠️ `evaluate_js` 的代码会被包进普通函数体执行，**不能用顶层 `await`**（实证抛 `SyntaxError: await is only valid in async functions`）。需要异步逻辑时用 `.then()` 链或由 Python 侧发起 HTTP 请求。

---

## 无边框拖拽区

> **适用场景**：`frameless=True` 自绘标题栏时，让某块区域承担"按住拖动窗口"的原生标题栏行为。

做法：给充当标题栏的元素加类名 `pywebview-drag-region`（后端框架里即 `cls="pywebview-drag-region"`）：

```python
# 后端框架侧（`cls=` 为框架组件的类名参数）
Div("My App", cls="pywebview-drag-region", style="height:32px;")

# pywebview 侧
window = webview.create_window('App', url, frameless=True, easy_drag=False)
```

- 选择器可通过 `webview.settings['DRAG_REGION_SELECTOR']` 定制（默认 `'.pywebview-drag-region'`）。
- **⚠️ 旧 API 已弃用（实证有 DeprecationWarning）**：`webview.DRAG_REGION_SELECTOR` 模块常量已 deprecated，**必须**改用 `webview.settings['DRAG_REGION_SELECTOR']`。
- 关联字段 `webview.settings['DRAG_REGION_DIRECT_TARGET_ONLY']`（默认 `False`）：为 `True` 时仅元素自身（不含子元素）响应拖动。
- `easy_drag=True` 是另一种方案（整窗可拖），与 drag-region 二选一；表单类应用整窗可拖会干扰文本选择，**推荐 drag-region**。

**静态 vs 动态拖拽区（issue #1355）**：`.pywebview-drag-region` 只在**页面首次加载时**被扫描初始化；运行时由脚本动态注入的拖拽元素（SPA 换页、HTMX 局部刷新）**不会自动生效**。两条对策：

1. 重新初始化：用 `MutationObserver` 监听 DOM 变化，注入后重建拖拽区（社区方案，**未本机复现**）；
2. 自行接管拖拽消息：JS 里调 `window.pywebview._bridge.call('pywebviewMoveWindow', [x, y], 'move')`（#1355 用户验证可行，属内部桥接、版本敏感，优先方案 1）。

> 判据：静态 HTML 里的拖拽区自动生效；SPA/HTMX 动态插入的必须显式重初始化。

---

## 窗口形态与区域裁剪（Win32 Region）

> **适用场景**：悬浮件 / 桌宠 / 贴边收纳——同一窗口在「正常 / 细条 / 窄栏」间切换，不重建窗口。
> 几何读数与 DPI 换算集中在 [01 窗口与生命周期](../源码解读/01-模块地图与行为路由.md) 的「Win32 几何实测读数」，本节只写流程与判据。

1. **定形态参数**：`create_window(..., frameless=True, shadow=False, min_size=(40, 40))`。`min_size` 缺省 (200, 100) 会咬住细条，必须先显式覆盖。
2. **取句柄**：`before_show` 后用 `window.native.Handle.ToInt32()`；ctypes 调用传 `c_void_p(hwnd)`，GDI 句柄 `restype=c_ssize_t`。
3. **切尺寸**：`window.resize(w, h)` 传**逻辑像素**；需要精确落位时改用 `SetWindowPos`（物理像素 = 逻辑 × DPI scale）。
4. **裁剪**：`CreateRectRgn(0, 0, w*scale, h*scale)` → `SetWindowRgn(hwnd, hrgn, True)`。Region 归系统所有，成功后不要再 `DeleteObject`。
5. **读回校验**：`GetWindowRgn(hwnd, probe)` + `GetRgnBox(probe, rect)` 看可见区域；**不要拿 `SetWindowRgn` 的返回值当判据**（坏句柄也返回 True）。
6. **每次改尺寸后重设 Region**：Region 是窗口级状态，不随 resize 自动收缩。

**判据**（6.2.1 / DPI 200% 实测）：

- `GetRgnBox` 尺寸 == 目标物理尺寸，且 `GetWindowRect` 不被 Region 改变 → 形态正确；
- 想要 40 逻辑像素的窄栏，先给 `min_size=(40, 40)`；否则得到的是被缺省值咬住的 200×100 逻辑；
- `frameless + shadow=False` 下 `GetWindowRect` 与 `GetClientRect` 一致，判定统一用 `GetWindowRect`。

## 首帧与加载遮罩

> **适用场景**：WebView2 冷启动首绘延迟造成白屏 / 闪烁；需要进度百分比与稳定最短展示时长。
> 判定顺序（前一阶段产出是后一阶段输入）：

1. **页面侧铺遮罩**：`#bootCover` + CSS 变量 `--boot-pct`；形态分档用**纯 CSS 媒体查询**，不要在 JS 里读窗口宽度判断形态（读到的时机与 DPI 域都不稳）。
2. **Python 侧立就绪门**：`_ready=False`；`window.events.loaded` 里置真并投递 `__bootDone()`。所有 `pywebview.api.*` 调用必须等前端 `pywebviewready`（见 [02 JS↔Python 桥接](01-桥接与求值.md)）。
3. **装看门狗**：`threading.Timer(timeout, ...)`，超时视为链路断，用 `window.run_js('window.__bootDone && window.__bootDone()')` 兜底——**投递而不求值**。
4. **前端收起**：`__bootDone()` 内部按 `MIN_DISPLAY - (performance.now() - T0)` 补时，再给遮罩加 `.done` 淡出；既避免闪白，也避免永久转圈。
5. **实测两条路径**：人为让页面不调用 `__bootDone` 验兜底；正常调用时确认 `api` 被调用且看门狗未触发。本机 6.2.1 两条路径均通过（兜底触发后遮罩收起、正常路径未走兜底）。

> 不要因为「首帧慢」就改用 `transparent=True` 或去掉遮罩；透明与裁剪是两件事（见上文）。

---

## document-start 注入式 UI 壳（整块 chrome 每页重建）

> **适用场景**：应用的 UI（工具栏/面板/菜单这类壳层 chrome）不由页面自身渲染，而要覆盖**任意导航到的页面**（做浏览器壳、给任意页面加统一控件时）。`evaluate_js` / `window.dom` 都只在"当前这一页"生效——页面一导航，注入的元素全没了。WebView2 的文档起始钩子把注入提升到"每次导航自动重跑"。
> pywebview 6.2.1 **未封装**此 API（`load_css` 只注入样式且无此语义）；须在 `CoreWebView2InitializationCompleted` 之后经 `window.native` 直调：

```python
core = window.native.browser.webview.CoreWebView2
core.AddScriptToExecuteOnDocumentCreatedAsync(shell_js)   # 返回 id；RemoveScriptToExecuteOnDocumentCreatedAsync(id) 可撤销
```

三个实测要点：

1. **每页重建 ⇒ UI 不得持状态**：钩子在每份文档创建时执行，页面内变量全部归零。壳层 JS 的结构必须是「纯渲染函数 + 状态从宿主现取」：DOM 由 `render(state)` 重建，状态每次经 js_api 拉取（`await pywebview.api.get_state()` 后重建 UI），而不是把状态存页面变量里指望跨页存活。这是它与"应用自己写的页面"（SPA）在架构上的根本差别。
2. **时机**：必须在首次导航**之前**注册（初始化完成后立刻调），否则第一页错过注入；后注册的页有效、已加载的页不会补注入。
3. **第二个 WebView 不继承**：分屏/多窗格场景下新 WebView2 控件有自己的 `CoreWebView2`，须在其 `CoreWebView2InitializationCompleted` 里**再注册一次**，主窗格的注入不会自动覆盖它。

> 与 08 篇油猴路线的关系：油猴脚本走同一条 API，目标是"改造别家页面"；本节把整块应用 chrome 作为注入主体，State 模式（SKILL.md 阶段 4）的"高频状态"在此落地为「变更型 js_api 返回新 state → 前端立即重渲染」的现取式同步。安全权衡（跨所有导航复用的风险）见 [WebView2 官方安全文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)。
