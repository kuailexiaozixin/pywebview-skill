# 官方案例解读 · Serverless 直调骨架

> 以官方 [`todos/main.py`](../pywebview/examples/todos/main.py) 为样本，说明如何以内置 Bottle 静态服务加 `js_api` 控制器构建零后端依赖的纯本地工具。选骨架判据见 [Flask 前后端分离骨架](09-Flask前后端分离骨架.md) 与 [官方案例解读总索引](README.md)。

## 结构与运行形态

`todos/` 把 UI 与业务彻底分工：[`assets/index.html`](../pywebview/examples/todos/assets/index.html)、[`assets/styles.css`](../pywebview/examples/todos/assets/styles.css) 与 [`assets/script.js`](../pywebview/examples/todos/assets/script.js) 由 pywebview 内置 Bottle 服务器当作纯静态文件提供，JavaScript 通过 `pywebview.api.addItem(title).then(...)` 调用 [`main.py`](../pywebview/examples/todos/main.py) 中 `Api` 类的方法；`create_window` 的 `url` 传相对路径 `'assets/index.html'`，这一步触发内置静态服务器，而 `js_api=api` 把控制器实例注入桥接层，因此不需要 Flask、Django 或任何独立 HTTP 业务后端。与 [Flask 前后端分离骨架](09-Flask前后端分离骨架.md) 把 WSGI app 直接作为 `url=` 相比，本形态的 HTTP 层只负责送文件，业务全部落在 `js_api`。

`Api` 的六个方法里，`addItem`、`removeItem`、`editItem`、`toggleItem` 只是 `print` 占位，展示业务方法的调用形态；`toggleFullscreen` 经 `webview.windows[0].toggle_fullscreen()` 从 Python 侧反控窗口，说明 `js_api` 不只是被动响应，也能主动操作原生窗口。

## 关键参数与上下文

`create_window(..., min_size=(600, 450))` 显式覆盖缺省最小尺寸，避免窗口被拖到过小，尺寸约束见 [窗口几何与视觉控制](03-窗口几何与视觉控制.md)。`webview.start(ssl=True)` 让内置服务以 `https://localhost` 提供 `assets/`，自签证书由公开 API 层的 `__generate_ssl_cert()` 生成；这使浏览器将页面视为安全上下文，`localStorage` 与第三方 cookie 才可用。本示例没有改 `private_mode`，会话数据随临时目录清理；若要把 cookie 或 `localStorage` 持久化到磁盘并跨运行保留，需配合 `private_mode=False` 与固定 `http_port`，数据清理与 Cookie 语义见 [内容与 DOM](04-内容与DOM.md) 与 [原生对话框与数据](05-原生对话框与数据.md)。

## 移植与分发

移植时直接复用 `main.py` 与 `assets/`，把 `Api` 的四个 `print` 方法替换为真实业务逻辑，保留 `toggleFullscreen` 一类反控窗口的方法；若业务增长到需要完整 HTTP 路由、鉴权与 RESTful 接口，则转向 [Flask 前后端分离骨架](09-Flask前后端分离骨架.md)。桌面分发按 [打包与冻结](07-打包与冻结.md) 的 PyInstaller 路径，Android 分发按同篇的 [buildozer](07-打包与冻结.md) 路径，其 [`todos/buildozer.spec`](../pywebview/examples/todos/buildozer.spec) 逐项声明了打包需求。
