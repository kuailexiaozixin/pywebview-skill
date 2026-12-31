# 运行时注入专题解析 · 内置 HTTP 服务与本地资源

> 说明 pywebview 内置 Bottle 服务的路径根、Host 校验与目录边界，以及 `ALLOW_FILE_URLS` 的源码语义。文档注入与导航见 [文档注入与导航生命周期](01-文档注入与导航生命周期.md)。

# 运行时注入专题解析 · 内置 HTTP 服务与本地资源

> 说明 pywebview 内置 Bottle 服务的路径根、Host 校验与目录边界，以及 `ALLOW_FILE_URLS` 的源码语义。外壳注入与导航见 [外壳注入与导航生命周期](01-文档注入与导航生命周期.md)，设置与调试见 [设置、调试与冻结](../API专题解析/17-设置、调试与冻结.md)。

内容入口决定服务是否启动。[官方 Usage 指南](../../pywebview/docs/guide/usage.md) 与 [`window.py`](../../pywebview/webview/window.py) 的 `_resolve_url()` 区分三种形态：相对路径（如 `src/index.html`）自动启动内置 Bottle 服务；传入 WSGI app 对象（如 Flask 实例）时把该对象作为 URL 并为该窗口起独立服务；绝对路径或 `file://` 前缀直开本地文件而不经过内置服务，官方不建议该方式，因其分发受限且受渲染器文件策略约束。多窗口场景下，[架构指南](../../pywebview/docs/guide/architecture.md) 明确加载本地文件的窗口共享同一内置服务，加载 WSGI 应用的窗口各自独立，并可用 `create_window(http_port=...)` 与 `server_args` 指定窗口级端口与服务参数。

向 `create_window()` 传入相对路径或本地文件路径时，pywebview 不必另起 Web 框架：[`http.py`](../../pywebview/webview/http.py) 的 `BottleServer.start_server()` 取所有本地 URL 的 `common_path` 作为 `root_path`，通过 `/<file:path>` 静态路由提供文件，并对响应设置 `Cache-Control: no-cache, no-store, must-revalidate`、绑定 `127.0.0.1` 的随机端口（或指定 `http_port`）。该服务不经鉴权，同机其他程序也能读取其所服务目录，因此目录内不得放密钥；官方对端口选择、`private_mode=False` 固定端口与 `start(ssl=True)` 的说明见 [官方安全文档](../../pywebview/docs/guide/security.md)，本处只给源码落点。

`_host_checked()` 是内置服务的 Host 校验层：它拒绝 `HTTP_HOST` 不是 `127.0.0.1`/`localhost` 或端口不匹配的请求并返回 403，防止外部网页通过 DNS rebinding 把本地服务当成同源资源访问。[`window.py`](../../pywebview/webview/window.py) 的 `_can_serve()` 决定 `load_url()` 能否由当前运行的服务提供本地文件，服务根之外的路径由 `load_url` 抛 `webview.SecurityException`；`_create_server()` 与 `_stop_server()` 在切换到非本服务可提供的 URL 时重建或停止服务。这些约束解释了为何跨目录导航应另开窗口，而不是放宽文件访问限制。

`ALLOW_FILE_URLS` 默认 `False`（[`__init__.py`](../../pywebview/webview/__init__.py) 的 `settings`），在 [`webview2core.py`](../../pywebview/webview/platforms/webview2core.py) 的 `_build_browser_args()` 中映射为 `--allow-file-access-from-files`；直接传 `file://` URL 与传相对路径走的是不同入口，官方对 `file://` 限制与推荐写法的说明见 [7.0 迁移说明](../../pywebview/docs/guide/migration.md) 与 [官方安全文档](../../pywebview/docs/guide/security.md)。让本地文件经内置 HTTP 服务提供，可同时避开 `file://` 限制与内置服务的目录边界问题。
