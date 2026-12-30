# 官方案例解读 · Flask 前后端分离骨架

> 以官方 `flask_app/` 为样本，说明如何把 Flask WSGI 应用直接作为 `url=` 交给 pywebview，靠 token 校验保护 HTTP 路由。选型对照见 [官方案例解读总索引](README.md)，无服务器直调形态见 [Serverless 直调骨架](10-Serverless直调骨架.md)。

**`main.py`**：`redirect_stdout(StringIO())` 上下文里 `create_window('My first pywebview application', server)` + `webview.start()`。redirect 只为避免 Flask 启动日志污染控制台；`server` 是 `server.py` 里的 Flask 实例（`from server import server`），直接作 `url=` 传入——Flask app 本身是合法 WSGI app，`is_app()` 判定后该窗走 app 而非静态文件。启动顺序上**无外置就绪门**：`create_window` 时 app 已在进程内（不用等端口），`start()` 内的 HTTP server 直接服务这同一个 app。这与「外部 uvicorn + 探活」模式（见 [服务与就绪门](08-服务与就绪门.md)）的本质差别：**app-in-process 时窗口加载时序由 pywebview 内置 HTTP server 保证，无需外置探活**。

**`server.py`**：

1. **`gui_dir` 双路径**：`os.path.join(os.path.dirname(__file__), '..', '..', 'gui')` 开发路径；`if not os.path.exists(gui_dir):` 回退 `os.path.join(os.path.dirname(os.path.abspath(__file__)), 'gui')` 冻结路径——开发态从源码目录起、冻结态把 `gui` 打在 exe 旁（见 [打包与冻结](07-打包与冻结.md) 的资源路径节）。
2. **Flask 构造**：`Flask(__name__, static_folder=gui_dir, template_folder=gui_dir)` 静态目录与模板目录都指 `gui`；`server.config['SEND_FILE_MAX_AGE_DEFAULT'] = 1`（秒）禁用缓存，避免改 HTML 后 WebView 缓存旧页。
3. **`verify_token` 装饰器**：`data = json.loads(request.data)` 从 POST body 拿 `token`，`token == webview.token` 放行，否则 `raise Exception('Authentication error')`。**Token 经 HTTP 载荷而非 header**——这是该骨架的简化处理，生产可改 header（如 `X-Token`），但须自己实现；`webview.token` 是 pywebview 全局 token，与具体窗口无关。
4. **`after_request`**：所有响应加 `Cache-Control: no-store`，与 `SEND_FILE_MAX_AGE_DEFAULT` 双保险。
5. **5 条路由**：

| 路由 | 方法 | 装饰器 | 功能 |
|---|---|---|---|
| `/` landing | GET | 无 | `render_template('index.html', token=webview.token)` 注入 token |
| `/init` initialize | POST | `verify_token` | `app.initialize()` 返回 `{'status': 'ok'/'error'}` |
| `/choose/path` choose_path | POST | `verify_token` | `webview.windows[0].create_file_dialog(webview.FileDialog.FOLDER)` 选目录，返回 `{'status': 'ok', 'directory': dir}` 或 `{'status': 'cancel'}`；`bytes` 目录名先 `decode('utf-8')` |
| `/fullscreen` fullscreen | POST | `verify_token` | `webview.windows[0].toggle_fullscreen()` |
| `/open-url` open_url | POST | `verify_token` | `webbrowser.open_new_tab(url)`（外链交系统浏览器，不切窗口导航） |
| `/do/stuff` do_stuff | POST | `verify_token` | `app.do_stuff()` 返回 `{'status': 'ok', 'result': result}` |

6. **`app.py`**（业务桩）：`initialize()` 与 `do_stuff()` 各返回字符串结果；示例仅演示结构，实际业务替换这两个函数体。

要点：**所有敏感路由都挂 `@verify_token`**，前端每个 POST 必带 token，后端逐个校验；`/` 无装饰器（只渲染模板不碰业务）；`webview.windows[0]` 假定单窗——多窗须按窗索引取。

1. **token 注入**：`window.token = '{{ token }}'`——Jinja2 模板插值把 `render_template` 传入的 token 写进 JS 全局变量；`doAjax` 的 `data.token = window.token`自动携带。
2. **异步初始化**：页面加载即 `doAjax("/init", "POST")`，重活放后台、页面立即可用。
3. **`doAjax` 手写 XHR 封装**：`getHttpRequestObject()` 分 `XMLHttpRequest` / `ActiveXObject` 两分支；`xmlHttpRequest.open(method, url, true)`，POST 时 `setRequestHeader('Content-Type', 'application/json')`，`onreadystatechange = responseHandler`，`send(JSON.stringify(data))`。各 handler（`openFolderHandler` / `doStuffHandler`）解析 `responseText` 后写 `innerHTML`。
4. **按钮与外链**：`openFolder()` → `/choose/path`、`doStuff()` → `/do/stuff`、`toggleFullscreen()` → `/fullscreen`；`openLink(e)` 先 `e.preventDefault()` 再 `doAjax("/open-url", ...)` 后台开外链——外链不留在 WebView 内导航，与 [内容与 DOM](04-内容与DOM.md) 的「外链交系统浏览器」一致。
5. 内联 `onclick="openFolder()"` 是示例级写法，现代可用 `addEventListener` 替代；`getMethods`是调试用对象枚举，生产删除。

- 后端保留 `server.py` 的 `gui_dir` 双路径 + `verify_token` + `after_request`；业务路由照 `/do/stuff` 模式写，`app.py` 桩函数替换成实际业务。
- 前端 `doAjax` 封装留作骨架，把 `alert` 修调成正式提示；内联 handler 可换 `addEventListener`。
- 窗口启动用 `main.py` 的「app-in-process + `start()`」模式，无需外置 uvicorn；后端路由多（>50）或前后端分离开发时，再按 [服务与就绪门](08-服务与就绪门.md) 的「uvicorn + `wait_for_server`」模式。
- 保存/打开对话框按 [原生对话框与数据](05-原生对话框与数据.md) 的 `FileDialog` 模式。
