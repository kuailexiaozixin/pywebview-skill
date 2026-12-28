# 开源社区案例解读 · 内置 Playwright 自指自动化

> 在宿主进程内用 Playwright 经 CDP 驱动自身窗口的方案。CDP 基础见 [进程内 CDP 调用](../../官方案例解读/09-进程内CDP调用.md)。

## 内置 Playwright 自指自动化

在应用进程内用 Playwright 驱动宿主自身，须把三个物理问题分开：通道、端点、打包。

**通道**：WebView2 控件基于 COM、必须在带消息泵的 STA UI 线程访问，因此 `window.evaluate_js` 跨线程同步调用有互等风险；Playwright 的 `connect_over_cdp` 连的是渲染器暴露的 CDP WebSocket，发 JSON-RPC（`Runtime.evaluate`/`Page.captureScreenshot` 等），是普通 socket 通信，与 UI 线程和 STA 无关，故应用进程开后台线程跑 Playwright 安全。自指自动化的正确通道是 CDP，不是 COM 也不是 `evaluate_js`。

**端点**：宿主须在 `webview.start()` 前设置 `webview.settings['REMOTE_DEBUGGING_PORT']`（`settings` 是带校验的字典，只能改已有键、不能新增）；`webview2core.py:_build_browser_args` 与 `qt.py:setup_app` 据此追加 `--remote-debugging-port=<端口>`。CDP WebSocket 握手带 `Origin` 会被 WebView2 校验并 403，两套互斥方案为：方案 A 不带 Origin（`websocket-client` 用 `suppress_origin=True`、Node 原生 `new WebSocket(ws)`），自指场景首选且不动安全开关；方案 B 在环境创建前设 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS='--remote-allow-origins=*'` 放行来源，适合主动带 Origin 的客户端。端点 host 应使用 `localhost` 或 `/json/version` 返回的 `webSocketDebuggerUrl`，不写死 `127.0.0.1`。

**打包**：`connect_over_cdp` 只需 Playwright Python 包及自带 node driver（`playwright/driver/package/`），不需要 chromium/firefox/webkit 浏览器二进制；安装时设 `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1`，spec 用 `collect_data_files('playwright')` 收 driver 与 node，`hiddenimports` 收 `playwright`/`playwright.sync_api` 与 WebView2 后端，排除非 Windows 后端与无关 GUI 框架，不要用 `--collect-all playwright` 把浏览器目录一起收进包。

实施顺序为：建环境（`uv venv` + `uv pip install pywebview>=6.0 playwright`，跳过浏览器下载）→ 宿主在 `start()` 前开 `REMOTE_DEBUGGING_PORT` → 在 `webview.start(func=driver, args=(...))` 的并发逻辑或 daemon 线程中以 `sync_playwright()` → `connect_over_cdp(ws_url)` → `b.contexts[0].pages[0]` 执行 locator/evaluate/screenshot 操作宿主页面。开 CDP 端口等于开放本机调试入口，自指场景应绑 localhost、不暴露到公网或多用户环境。
