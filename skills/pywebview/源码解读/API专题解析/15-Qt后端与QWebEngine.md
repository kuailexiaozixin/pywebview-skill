# 15 · Qt 后端与 QWebEngine / QWebKit

> 核心：[`platforms/qt.py`](../../pywebview/webview/platforms/qt.py)（1535 行，7 类 + 120 方法）。基于 `qtpy`（PyQt5/PyQt6/PySide2/PySide6 抽象层）驱动 **QtWebEngine**（Chromium）或 **QtWebKit**（旧档），`renderer = 'qtwebengine'` 或 `'qtwebkit'`（[qt.py:51-58](../../pywebview/webview/platforms/qt.py)）。本篇覆盖双引擎探测、Qt 信号槽跨线程桥、`QWebChannel` JS 信使、Profile 生命周期与 cookie 共享、Arch/NixOS `--no-sandbox`。

## 1. 双引擎探测（import 即副作用）

```python
try:
    from qtpy.QtWebEngineWidgets import QWebEngineView as QWebView
    renderer = 'qtwebengine'; is_webengine = True
except ImportError:
    from PyQt5.QtWebKitWidgets import QWebView
    is_webengine = False; renderer = 'qtwebkit'
```

[qt.py:43-58](../../pywebview/webview/platforms/qt.py)：优先 QtWebEngine（Chromium，全功能）；缺失则回落 PyQt5 QtWebKit（**仅 PyQt5 有 QtWebKitWidgets**，Qt6 早已移除 WebKit 模块，故 webkit 档注定是 PyQt5）。二者差异贯穿全文：webengine 才有 `QWebChannel` 信使、`Profile`/cookie store、`RequestInterceptor`、DevTools 远程调试；webkit 用 `mainFrame().addToJavaScriptWindowObject` 老式桥 + `QSslConfiguration`。

**Arch/Manjaro/NixOS/RHEL/Pop 的白屏修复**（[qt.py:76-85](../../pywebview/webview/platforms/qt.py)）：`QSysInfo.productType()` 命中这些发行版即向 `QTWEBENGINE_CHROMIUM_FLAGS` 追加**两个** `--no-sandbox`（`environ_append(..., '--no-sandbox', '--no-sandbox')`，issue #890）——Chromium 在这些发行版上以 root/沙箱受限方式运行会白屏。`_qt6 = PYQT6 or PYSIDE6`（[qt.py:103](../../pywebview/webview/platforms/qt.py)）区分 Qt5/Qt6 API 差异。`_profile_storage_path` 默认 `~/.pywebview`（[qt.py:104-106](../../pywebview/webview/platforms/qt.py)）。

**模块级 profile 缓存**（[qt.py:92-99](../../pywebview/webview/platforms/qt.py)）：`_profiles_in_use`（QtWebEngine 要求 profile 比其 page 活得久，Python 否则随窗释放）与 `_private_profile`（**private mode 共享一个 off-the-record profile**，共享 cookie/cache，且经 cookie 事件广播给所有窗，故也共享 cookie 列表）。

## 2. 线程模型：Qt 事件循环泵送（[qt.py:64-73](../../pywebview/webview/platforms/qt.py)）

```python
def _wait(semaphore):
    if current_thread() is not main_thread():
        semaphore.acquire(); return
    while not semaphore.acquire(blocking=False):
        QApplication.processEvents(QtCore.QEventLoop.WaitForMoreEvents)
```

与 Cocoa/GTK 同构：非 GUI 线程直接阻塞；GUI 线程泵 `QApplication.processEvents(WaitForMoreEvents)` 让「只能在 GUI 线程投递的结果」送达。blocking handler（closing/before_load）跑在 GUI 线程。

**SIGINT**（[qt.py:109-123](../../pywebview/webview/platforms/qt.py)）：Qt 应用默认不处理 SIGINT（Python 信号处理器只在解释器运行时调，而 Qt 循环在 C++ 跑）；`create_window` 的 master 分支建一个 500ms `QTimer` no-op（[qt.py:1277-1279](../../pywebview/webview/platforms/qt.py)）周期性让 Python 解释器跑，信号才有机会被 `_sigint_handler` → `_app.quit()` 捕获。`_QUIT_EVENT = getattr(QEvent, 'Quit', Type(20))`（PyQt5 不暴露 `QEvent.Quit`，用裸值 20）。

## 3. 类族（[qt.py:130-370](../../pywebview/webview/platforms/qt.py)）

- `Application(QApplication)`（[qt.py:130-170](../../pywebview/webview/platforms/qt.py)）：覆写 `event` 处理 OS 文件/URL 打开（`QEvent.FileOpen` → `handle_open_request`，macOS Apple Events）与退出（多窗时 `quitting` 只发一次，仿 Cocoa）；注释说明 PySide 传 QtWebEngine 对象给 event filter 会崩（QtWebEngine 无 RTTI）。
- `BrowserView(QMainWindow)`（[qt.py:177-...](../../pywebview/webview/platforms/qt.py)）：20 个 `QtCore.Signal` 触发器（`load_url_trigger`/`evaluate_js_trigger`/`clear_data_trigger`...）是 **Python 线程 → Qt GUI 线程**的跨线程通道（Qt 槽默认 `Qt.AutoConnection`，跨线程时变 `QueuedConnection`）。
- `JSBridge(QObject)`（[qt.py:205-226](../../pywebview/webview/platforms/qt.py)）：`qtype = QJsonValue if is_webengine else str`；`@Slot` 的 `call(func_name, param, value_id, token)` 把 `QJsonValue` 经 `_convert_string` 转 str、`json.loads` 后交 `js_bridge_call`（来源取 `webview.url()`），`_pywebviewAlert` 走 `show_alert`。
- `WebView(QWebView)`（[qt.py:228-321](../../pywebview/webview/platforms/qt.py)）：`frameless+easy_drag` 装事件过滤器 + `setMouseTracking`；`transparent` 设 `WA_TranslucentBackground`；右键菜单在缺 `Inspect Element` 时补一个触发 `show_inspector`（打开远程 DevTools）；拖拽 `dropEvent` 解析 `file://` 塞 `_dnd_state`。
- `RequestInterceptor(QWebEngineUrlRequestInterceptor)`（[qt.py:323-352](../../pywebview/webview/platforms/qt.py)）：`interceptRequest` 里 `request_sent` 订阅则取 url/method/headers（`info.httpHeaders()` 有才读），`request.set` 真则 `info.block(True)`；改头则逐项 `info.setHttpHeader(QByteArray, QByteArray)`。
- `NavigationHandler(QWebPage)` / `WebPage(QWebPage)`（[qt.py:355-451](../../pywebview/webview/platforms/qt.py)）：webengine 下连 `featurePermissionRequested`（媒体捕获放行 `PermissionGrantedByUser`、其余拒）、`certificateError`（Qt6）/`certificateError` 旧信号（Qt5）→ `_allow_certificate`（`IGNORE_SSL_ERRORS` 全放行，或本地自签证书 `is_local_tls_cert`，读不到证书链时 `is_local_server_url` 兜底）；`createWindow` 返回 `NavigationHandler` 处理新窗请求。webkit 走 `acceptNavigationRequest` 外链。

## 4. `BrowserView.__init__`（[qt.py:453-660](../../pywebview/webview/platforms/qt.py)）

- 尺寸/背景：`resize(initial_w,h)` + `setWindowTitle`，`QColor` 调色板设背景，`resizable` 假则 `setFixedSize`；`frameless`/`on_top`/`focus` 组合进 `windowFlags()`（`FramelessWindowHint`/`WindowStaysOnTopHint`/`WindowDoesNotAcceptFocus` + `WA_ShowWithoutActivating`）。
- `WebView` 建后 webengine 追加 `--enable-features=AutoplayIgnoreWebAudio`（[qt.py:533](../../pywebview/webview/platforms/qt.py)）；debug 时 `_get_debug_port()`（8228 起逐个探测可用端口，[qt.py:1187-1208](../../pywebview/webview/platforms/qt.py)）设 `QTWEBENGINE_REMOTE_DEBUGGING`，否则禁右键。
- **Profile 分派**（[qt.py:554-584](../../pywebview/webview/platforms/qt.py)）：`private_mode` 且 Qt6（page 级 interceptor 可用）共享 `_private_profile` + 共享 `_private_cookies`；`private_mode` 旧版每窗独立 profile；非私有 `QWebEngineProfile('pywebview')` + `setPersistentStoragePath`。cookie store 连 `cookieAdded`/`cookieRemoved` 维护 `self.cookies` 字典。`page_interceptors = hasattr(QWebPage, 'setUrlRequestInterceptor')`（**Qt5 只能设 profile 级 interceptor，共享 profile 会把所有窗的请求发给最后一个窗的 interceptor**，故 Qt5 用 profile 级，Qt6 用 page 级）。
- `QWebChannel`（[qt.py:630-634](../../pywebview/webview/platforms/qt.py)）：webengine 且非 OpenBSD 时建 channel、`setWebChannel`、`registerObject('external', js_bridge)`——**只注册一次**（重复注册 Qt 告警）。
- `loadStarted` → `window._invalidate_js_api()`；`downloadRequested` → `on_download_requested`。

## 5. 事件与生命周期（[qt.py:741-1161](../../pywebview/webview/platforms/qt.py)）

- `showEvent` → `events.shown`；`closeEvent` → `_should_close`（closing 事件 + confirm_close QMessageBox）+ `fire_quitting`，放行则释放所有 `_js_results`/`_pending_clears` 信号量、`page().deleteLater()`、末窗 `_app.exit()`。
- `changeEvent`（WindowStateChange）/`resizeEvent`/`eventFilter`（Move）→ `minimized/maximized/restored`/`resized`/`moved`。
- `on_evaluate_js`（[qt.py:884-920](../../pywebview/webview/platforms/qt.py)）：`page().runJavaScript(script, ...)` 异步回调 `return_result`（`_js_results[uuid]`）；Qt6 带 0 结果值参数，旧版不带；**PySide 2/6 部分版本传 Python callable 会 TypeError** → 降级不带回调 `runJavaScript` + `return_result(None)`（不永久阻塞等待方）；webkit 无 `runJavaScript` 则 `mainFrame().evaluateJavaScript` 同步取。
- `on_download_requested`（[qt.py:951-967](../../pywebview/webview/platforms/qt.py)）：profile 共享，判 `download.page() == self.webview.page()`；`ALLOW_DOWNLOADS` 否则告警取消；SAVE 对话框 `setPath` + `accept`。
- `on_load_finished`：非 inspector 窗 `_set_js_api()`（webengine 读 `://qtwebchannel/qwebchannel.js` 注入 + `inject_pywebview`；webkit `mainFrame().addToJavaScriptWindowObject('external', js_bridge)`，[qt.py:1163-1177](../../pywebview/webview/platforms/qt.py)），debug 时开 inspector。
- `get_cookies`（[qt.py:972-983](../../pywebview/webview/platforms/qt.py)）：cookie 列表是**全网站全窗**的，按 `cookie_matches_url(domain, path, current_url, secure)` 过滤当前页。
- `clear_data`（[qt.py:993-1041](../../pywebview/webview/platforms/qt.py)）：`STORAGE` 不支持（告警忽略）；cookie `deleteAllCookies`（无完成回报）；cache 优先 `clearHttpCacheCompleted`（Qt 6.7+，清后 profile 重置网络上下文需重载页），旧版 `QTimer.singleShot(1000)` 给清理时间；逐 profile 去重，`pending` 归零释放。
- `show_alert`（[qt.py:1058-1075](../../pywebview/webview/platforms/qt.py)）：`QTimer.singleShot(0, show)` 把 QMessageBox（`PlainText`，防页面渲染链接/堆嵌套模态框）延到本轮事件外。

## 6. `create_window` 与模块级 API（[qt.py:1216-1535](../../pywebview/webview/platforms/qt.py)）

`setup_app`（[qt.py:1216-1225](../../pywebview/webview/platforms/qt.py)）：`IGNORE_SSL_ERRORS` 追加 `--ignore-certificate-errors`、`REMOTE_DEBUGGING_PORT` 追加 `--remote-debugging-port`。`create_window`：master 建 `QMenuBar`（全局菜单 `setNativeMenuBar(False)`）+ `_get_app()` + SIGINT + 500ms 定时器 + `_app.exec_()`（结束前 `sendPostedEvents(DeferredDelete)` + `_release_unused_profiles`）；子窗等 `_main_window_created` 后 `i.create_window_trigger.emit(_create)` 排到 GUI 线程。`create_menu`（[qt.py:1352-1387](../../pywebview/webview/platforms/qt.py)）`QAction` 触发开独立 `Thread`。`add_tls_cert`（[qt.py:1523-1535](../../pywebview/webview/platforms/qt.py)）：`QSslCertificate.fromPath` 失败（Qt5 配 OpenSSL 1.1 跑在 OpenSSL 3 系统）则跳过（QtWebEngine 不需要）。

## 7. 平台差异与排错锚点

| 现象 | 定位 |
|---|---|
| Arch/NixOS 白屏 | [qt.py:76-85](../../pywebview/webview/platforms/qt.py) 双 `--no-sandbox` |
| 子窗 JS 桥不生效 | Qt5 无 `QWebChannel`/`setUrlRequestInterceptor`（page 级）→ [qt.py:550-578](../../pywebview/webview/platforms/qt.py) 回落 profile 级 |
| Ctrl+C 退不出 | [qt.py:1274-1279](../../pywebview/webview/platforms/qt.py) 500ms QTimer 让解释器跑才能捕 SIGINT |
| private 模式 cookie 串窗 | [qt.py:96-98](../../pywebview/webview/platforms/qt.py) Qt6 共享 `_private_profile` + 广播 cookie |
| `clear_data` 清 storage 无效 | [qt.py:1309-1310](../../pywebview/webview/platforms/qt.py) Qt 不支持 STORAGE，告警忽略 |
| Qt5 证书读不到 | [qt.py:420-422](../../pywebview/webview/platforms/qt.py) `is_local_server_url` 按地址兜底 |
| webkit 无远程调试/DevTools | [qt.py:43-58](../../pywebview/webview/platforms/qt.py) `qtwebkit` 档功能子集 |
