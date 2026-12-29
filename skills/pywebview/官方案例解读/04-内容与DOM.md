# 官方案例解读 · 内容与 DOM

> 解读官方 `pywebview/examples/` 中内容加载、DOM 操作与全局行为的最小示例（[上游 examples/](../pywebview/examples/)），并把 Python 侧 DOM、settings 与跨导航注入按主题就地展开。窗口形态与视觉控制见 [窗口与生命周期](02-窗口生命周期.md)，安全边界见 [桥接与求值](01-桥接与求值.md)。

## 官方示例

[`change_url.py`](../pywebview/examples/change_url.py) 在启动回调中延时调用 `window.load_url()` 切换 URL（旧 server 停止、新 URL 加载）；[`load_html.py`](../pywebview/examples/load_html.py) 用 `window.load_html()` 替换为内联 HTML；[`load_css.py`](../pywebview/examples/load_css.py) 仅追加 `<style>` 标签而不重载页面，适合运行时主题切换；[`get_current_url.py`](../pywebview/examples/get_current_url.py) 读取当前 URL 用于 SPA 路由跟踪；[`user_agent.py`](../pywebview/examples/user_agent.py) 通过 `start(user_agent=...)` 全局设置请求头；[`cookies.py`](../pywebview/examples/cookies.py) 以 `private_mode=False` 加固定 `http_port` 启用磁盘持久化，并经 `Api.clearCookies()` 调用 `window.clear_cookies()`；其伴随页 [`assets/cookies.html`](../pywebview/examples/assets/cookies.html) 演示前端设/读 cookie 与 localStorage，经 `pywebview.api.clearCookies()` 触发 Python 侧清除。

[`dom_manipulation.py`](../pywebview/examples/dom_manipulation.py) 展示 `create_element`、`remove`、`move`、`attributes`、`click`、`toggle`、`copy`、`empty` 与 `classes.toggle`；[`dom_traversal.py`](../pywebview/examples/dom_traversal.py) 用 `children`、`parent`、`next`、`previous` 遍历 DOM 树；[`dom_events.py`](../pywebview/examples/dom_events.py) 以 `DOMEventHandler(handler, prevent_default, stop_propagation, debounce)` 绑定 scroll 防抖与 click/input 事件，handler 的 `e` 为 dict-like（如 `e['target']['value']`），用 `-=` 解绑；[`drag_drop.py`](../pywebview/examples/drag_drop.py) 监听 `dragenter`/`dragstart`/`dragover`/`drop` 并在 `on_drop` 中读 `e['dataTransfer']['files']` 的 `pywebviewFullPath` 属性；[`get_elements.py`](../pywebview/examples/get_elements.py) 对比 `get_element`（取第一个）与 `get_elements`（取全部）。

[`settings.py`](../pywebview/examples/settings.py) 在 `create_window` 前设置模块级 `webview.settings`（如 `OPEN_EXTERNAL_LINKS_IN_BROWSER`、`OPEN_DEVTOOLS_IN_DEBUG`、`ALLOWED_ORIGINS`），一次修改影响所有窗口；[`downloads.py`](../pywebview/examples/downloads.py) 设 `ALLOW_DOWNLOADS = True` 启用浏览器原生下载；[`links.py`](../pywebview/examples/links.py) 演示默认 `OPEN_EXTERNAL_LINKS_IN_BROWSER=True` 时 `_blank` 走系统浏览器、普通链接在窗口内跳转；[`remote_debugging.py`](../pywebview/examples/remote_debugging.py) 设 `REMOTE_DEBUGGING_PORT = 9222` 供外部 DevTools 或 Playwright 接入；[`debug.py`](../pywebview/examples/debug.py) 以 `start(debug=True)` 打开 DevTools 面板。

## Python 侧 DOM

无需写 JS 即可用 Python 查询与修改页面元素，适合桌面壳侧的轻量 UI 干预；大块 UI 仍由后端框架渲染。

```python
from webview.dom import ManipulationMode

el   = window.dom.get_element('#content')      # 单个，无匹配返回 None
els  = window.dom.get_elements('.item')        # 列表
body = window.dom.body
doc  = window.dom.document
win  = window.dom.window
p = window.dom.create_element('<p id="p1">hi</p>', parent=el,
                              mode=ManipulationMode.LastChild)
p.text                          # 读文本
p.classes.append('marked')      # ClassList：append / remove / toggle
p.style['color'] = 'red'
p.attributes['data-x'] = '1'
p.hide(); p.show(); p.toggle()
p.append('<span>child</span>')
p.remove()
```

`ManipulationMode` 取 `LastChild`/`FirstChild`/`Before`/`After`/`Replace`；`Element` 还提供 `blur`/`focus`/`focused`/`children`/`parent`/`next`/`previous`/`copy`/`move`/`empty`/`value`/`visible`/`node`/`on`/`off`。事件绑定可用 `el.on('click', handler)` / `el.off('click', handler)`，或 `el.events.click += DOMEventHandler(handler, prevent_default=True)`。所有 `window.dom` 调用要求窗口 DOM 就绪（`window.events.loaded` 之后），过早调用会返回 `None` 或抛异常。

## 全局设置与日志

`webview.settings` 是 `ImmutableDict`，须在 `webview.start()` 之前对已存在的键赋值；字段全集与默认值以 [`pywebview/webview/__init__.py`](../pywebview/webview/__init__.py) 的 `settings` 字典为准，字段含义见 [pywebview 官方 API 参考](../pywebview/docs/api/README.md)。常用键的默认值如下：

| 字段 | 默认值 | 说明 |
|---|---|---|
| `ALLOW_DOWNLOADS` | `False` | 允许文件下载 |
| `ALLOW_FILE_URLS` | `False` | 允许 `file://` URL，加载本地 HTML 需显式打开 |
| `ALLOWED_ORIGINS` | `[]` | js_api 来源白名单 |
| `DRAG_REGION_SELECTOR` | `'.pywebview-drag-region'` | 无边框拖拽区选择器 |
| `DRAG_REGION_DIRECT_TARGET_ONLY` | `False` | 拖拽区是否仅元素自身生效 |
| `DEFAULT_HTTP_PORT` | `42001` | 内置 http server 默认端口 |
| `OPEN_EXTERNAL_LINKS_IN_BROWSER` | `True` | 外链用系统浏览器打开 |
| `OPEN_DEVTOOLS_IN_DEBUG` | `True` | debug 模式自动开 DevTools |
| `REMOTE_DEBUGGING_PORT` | `None` | 底层渲染器远程调试端口 |
| `IGNORE_SSL_ERRORS` | `False` | 忽略 SSL 证书错误，仅调试用 |
| `JS_API_MAX_DEPTH` | `10` | js_api 参数递归序列化深度上限 |
| `LOG_FORMAT` | `'[%(name)s] %(levelname)-8s %(message)s'` | 应用日志格式 |
| `SHOW_DEFAULT_MENUS` | `True` | 显示默认右键菜单 |
| `WEBVIEW2_RUNTIME_PATH` | `None` | 指定 WebView2 固定版本运行时路径 |

`REMOTE_DEBUGGING_PORT` 与 `debug` 是两套独立开关：`debug` 控制 F12 DevTools 界面，`REMOTE_DEBUGGING_PORT` 控制底层渲染器的 CDP 端口（由 `webview/platforms/webview2core.py:_build_browser_args` 向 `AdditionalBrowserArguments` 追加 `--remote-debugging-port=<port>`，Qt 后端在 `setup_app` 同款注入），两者可组合。F12 界面不等于对外暴露 CDP 端口，外部工具接管须显式设置该键；官方 CDP 三种用法见 [WebView2 官方 CDP 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)，外部工具接入案例见 [零改源码注入与双通道](../开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md)。

### CDP origin 收敛与 WebView2 浏览器参数

`REMOTE_DEBUGGING_PORT` 只解决「开哪个端口」，不解决 WebView2 的 CDP origin 校验：Chromium 会拒绝携带未允许 `Origin` 的 DevTools WebSocket 握手。`--remote-allow-origins` 不是 pywebview 的 settings 键，须在 WebView2 控件创建前（`webview.start()` 之前）用环境变量 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` 注入，并收敛到明确的本地 origin（官方对该 flag 的说明见 [WebView2 browser flags](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/webview-features-flags.md)）：

```python
import os
import webview

# 端口只由一处指定：留在 REMOTE_DEBUGGING_PORT；环境变量仅补 origin 收敛参数
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
    "--remote-allow-origins=http://127.0.0.1"
)
webview.settings["REMOTE_DEBUGGING_PORT"] = 9333
webview.create_window("App", "http://127.0.0.1:8765", js_api=api)
webview.start(gui="edgechromium")
```

- **不要用 `*`**：`--remote-allow-origins=*` 会放行任意本机页面的 WebSocket 接管，等于把窗口的调试面暴露给所有本地网页。
- **同一端口只写一处**：若环境变量和 `REMOTE_DEBUGGING_PORT` 同时写端口，合并顺序随版本而定；更稳妥的是让 `REMOTE_DEBUGGING_PORT` 只负责端口，环境变量只补 `--remote-allow-origins`；若完全由环境变量指定全部参数，就不再设置 `REMOTE_DEBUGGING_PORT`。
- **环境变量必须早于控件创建**：`webview.start()` 前写入即可，打包后在进程内同样设置，不要求用户预配系统环境变量；但宿主若以管理员权限运行，WebView2 会忽略 `WEBVIEW2_*` 环境变量（见 [WebView2 安全文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)），因此壳不应提权运行。
- **沙箱只做条件安全降级**：已知 WebView2 Runtime 159.x 的沙箱会阻断渲染进程（白屏、页面级 CDP 求值全超时），仅在读取运行时主版本确认命中受影响版本时追加 `--no-sandbox`，并保留显式环境变量覆写开关；`--no-sandbox` 在 WebView2 官方文档中明确只建议测试使用，禁止默认或无条件注入。诊断与逐条修正见 [不变式与诊断表](../源码解读/02-不变式与诊断表.md)。
- **CDP 收敛不替代业务鉴权**：`--remote-allow-origins` 只限制谁能连 CDP；页面调 js_api 的 `webview.token` 校验、业务侧 URL host 白名单仍须单独做（见 [桥接与求值](01-桥接与求值.md) 与 [SKILL.md](../SKILL.md) 阶段 7）。

外链交给系统浏览器的底层实现是标准库 `webbrowser.open()`（经 [`util.py`](../pywebview/webview/util.py) 的 `open_external_url` 封装，仅放行 http(s)/mailto）：Windows 后端在 `CoreWebView2.NewWindowRequested` 事件（[`edgechromium.py`](../pywebview/webview/platforms/edgechromium.py) 经 [`webview2core.py`](../pywebview/webview/platforms/webview2core.py) 的 `_handle_new_window_request`）、[`qt.py`](../pywebview/webview/platforms/qt.py) 在 `acceptNavigationRequest` 与 `createWindow`、[`cocoa.py`](../pywebview/webview/platforms/cocoa.py) 在 `decidePolicyForNavigation`（`LinkActivated`）、[`gtk.py`](../pywebview/webview/platforms/gtk.py) 在 `_blank` 跳转时调用它。应用也可主动用它打开帮助文档或官网，或作为原生窗口不可用时的备选入口。

日志器名为 `'pywebview'`，`_setup_logger()` 在模块导入时读取环境变量 `PYWEBVIEW_LOG`（默认 `INFO`），因此须在 `import webview` 之前设置；`debug=True` 且未设环境变量时升到 `DEBUG`，可观察后端选择、窗口创建与 JS 桥接细节。

## document-start 注入式界面壳

`evaluate_js` 与 `window.dom` 只对当前页生效，页面导航后注入元素即消失。若应用界面（工具栏、面板、菜单）须覆盖任意导航到的页面，可在 `CoreWebView2InitializationCompleted` 之后经 `window.native` 注册文档起始钩子：

```python
core = window.native.browser.webview.CoreWebView2
core.AddScriptToExecuteOnDocumentCreatedAsync(shell_js)
```

该 API 在每次文档创建时执行并返回注入 id，可由 `RemoveScriptToExecuteOnDocumentCreatedAsync(id)` 撤销。三条工程约束：其一，每页重建意味着界面不得依赖页面变量保存状态，应采用「纯渲染函数 + 状态每次经 js_api 从宿主现取」的结构，即 `await pywebview.api.get_state()` 后重建 UI；其二，必须在首次导航之前注册，后注册的页有效、已加载的页不会补注入；其三，分屏或多窗格场景的新 WebView2 控件拥有独立的 `CoreWebView2`，须在其初始化完成回调中重新注册。该钩子跨所有导航复用，安全权衡见 [WebView2 官方安全文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)。
