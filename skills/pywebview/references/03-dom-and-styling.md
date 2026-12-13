# 03 DOM 操作与样式注入

> 上游 `guide/dom.md` 与 `api/README.md` 已覆盖 DOM 元素 API 与 settings 字段签名；本文件只记：6.2.1 的实测默认值、实现级行为（外链到底谁在开）、日志读取时点与透明窗口的互斥条件。
> 本地实证时点：pywebview 6.2.1（探针 A1–A8/C1/C2 全过）。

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

## `webview.settings` 全 11 字段（6.2.1 默认值实测）

须在 `webview.start()` 之前设置。字段含义以[上游 api 文档](https://pywebview.flowrl.com/api/)为准；下表为本机 6.2.1 逐字段读出的默认值，不一致即说明版本或运行环境已漂移：

| 字段 | 默认值 | 说明 |
|------|--------|------|
| `ALLOW_DOWNLOADS` | `False` | 允许文件下载（见"文件下载"节） |
| `ALLOW_FILE_URLS` | `True` | 允许 `file://` URL |
| `DRAG_REGION_SELECTOR` | `'.pywebview-drag-region'` | 无边框拖拽区选择器 |
| `DRAG_REGION_DIRECT_TARGET_ONLY` | `False` | 拖拽区是否仅元素自身生效 |
| `DEFAULT_HTTP_PORT` | `42001` | 内置 http server 默认端口（本栈自管 uvicorn，一般不用） |
| `OPEN_EXTERNAL_LINKS_IN_BROWSER` | `True` | 外链用系统浏览器打开 |
| `OPEN_DEVTOOLS_IN_DEBUG` | `True` | debug 模式自动开 DevTools |
| `REMOTE_DEBUGGING_PORT` | `None` | WebView2 远程调试端口（仅调试用途，界面质检不依赖此端口） |
| `IGNORE_SSL_ERRORS` | `False` | 忽略 SSL 证书错误（仅调试用） |
| `SHOW_DEFAULT_MENUS` | `True` | 显示默认右键菜单 |
| `WEBVIEW2_RUNTIME_PATH` | `None` | 指定 WebView2 固定版本运行时路径（离线/受控环境部署） |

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

> ⚠️ `evaluate_js` 的代码会被包进普通函数体执行，**不能用顶层 `await`**（实证抛 `SyntaxError: await is only valid in async functions`）。需要异步逻辑时用 `.then()` 链或由 Python 侧发起 HTTP 请求。

---

## 无边框拖拽区

> **适用场景**：`frameless=True` 自绘标题栏时，让某块区域承担"按住拖动窗口"的原生标题栏行为。

做法：给充当标题栏的元素加类名 `pywebview-drag-region`（后端框架里即 `cls="pywebview-drag-region"`）：

```python
# 后端框架侧（以 FastHTML 为例，`cls=` 为其类名参数）
Div("My App", cls="pywebview-drag-region", style="height:32px;")

# pywebview 侧
window = webview.create_window('App', url, frameless=True, easy_drag=False)
```

- 选择器可通过 `webview.settings['DRAG_REGION_SELECTOR']` 定制（默认 `'.pywebview-drag-region'`）。
- **⚠️ 旧 API 已弃用（实证有 DeprecationWarning）**：`webview.DRAG_REGION_SELECTOR` 模块常量已 deprecated，**必须**改用 `webview.settings['DRAG_REGION_SELECTOR']`。
- 关联字段 `webview.settings['DRAG_REGION_DIRECT_TARGET_ONLY']`（默认 `False`）：为 `True` 时仅元素自身（不含子元素）响应拖动。
- `easy_drag=True` 是另一种方案（整窗可拖），与 drag-region 二选一；表单类应用整窗可拖会干扰文本选择，**推荐 drag-region**。

---
