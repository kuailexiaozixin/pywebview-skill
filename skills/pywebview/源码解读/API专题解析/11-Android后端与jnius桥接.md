# 11 · Android 后端与 jnius 桥接

> Android 后端是唯一「双语言」后端：Python 侧（[`webview/platforms/android/`](../../pywebview/webview/platforms/android/)，Kivy 应用宿主 + pyjnius 桥接）与 Java 侧（[`interop/android/`](../../pywebview/interop/android/) 的 `com.pywebview.*`，运行在 Android WebView 进程内）配对工作；其它平台不使用 `interop/` 目录。与 Windows 后端（见 [10](10-Windows后端与WebView2.md)）对称，本篇从进程全局量下钻到每条跨语言调用链。何时查阅官方 Android WebView 文档、每篇对应本技能哪段源码，见 [03-WebView2与AndroidWebView官方文档运用指南](../03-WebView2与AndroidWebView官方文档运用指南.md)。

## 1. 双语言架构与 jar 构建

- **Python 侧**：`webview/platforms/android/` 下 `__init__.py`（941 行，`BrowserView` 与模块级 API）、[`base.py`](../../pywebview/webview/platforms/android/base.py)（UI 线程调度与 `EventLoop`）、`app.py`（Kivy `App`）、`event.py`（`EventDispatcher`）、`jclass/`（纯 Java 类引用）、`jinterface/`（PythonJavaClass 代理）。
- **Java 侧**：`interop/android/lib/src/main/java/com/pywebview/` 下 7 个类：`PyJavascriptInterface`（JS→Python 入口）、`JsApiCallbackWrapper` / `EventCallbackWrapper`（Java→Python 回调接口）、`JavascriptValueCallback`（`evaluate_js` 结果回传）、`PyWebViewClient` / `PyWebChromeClient`（WebView 生命周期钩子）、`WebViewRequestInterceptor`（请求/响应拦截接口）。
- **构建链**：`build.gradle:32` 的 `task jar(type: Jar)` 把 Java 侧编译为 `pywebview-android.jar`（`archiveFileName`，build.gradle:35）；运行时由 [`util.py:1184`](../../pywebview/webview/util.py) 的 `android_jar_path()` 定位到 `webview/lib/pywebview-android.jar` 加载；最终经 Kivy + Buildozer 合入 APK。

## 2. UI 线程调度：run_on_ui_thread（base.py:80-100）

Android 规定 WebView 只能在 UI 线程访问。pywebview 的方案是把工作项入队，再让一个 `Runnable` 代理在 UI 线程逐条取出执行：

```python
# base.py:80-100（节选）
def run_on_ui_thread(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        global _ui_runnable
        _ui_queue.append((f, args, kwargs))          # 工作入队
        with _ui_lock:
            if _ui_runnable is None:
                _ui_runnable = Runnable(_run_next)    # 惰性创建且复用
            activity.runOnUiThread(_ui_runnable)      # 投递到 UI 线程
    return wrapper
```

配套三件（[`base.py:68-77`](../../pywebview/webview/platforms/android/base.py)）：

- `_ui_queue: deque`（base.py:34）——一个队列服务全部调用点；
- `_run_next()`（base.py:68-77）——每次 UI 线程回调就从队列 `popleft()` 取**一条**执行，异常经 `logger.exception` 吞掉不中断循环；
- `Runnable` 代理（[`jinterface/lang.py:6-23`](../../pywebview/webview/platforms/android/jinterface/lang.py)）——`PythonJavaClass` 实现 `java/lang/Runnable`，`__javainterfaces__ = ['java/lang/Runnable']`，`@java_method('()V') def run(self)` 只回调 `self.run_callback`，**不带参数**，参数全在队列里。

**与 Kivy `android.runnable.run_on_ui_thread` 的差异**（base.py:81-86 docstring 原意）：Kivy 把参数存在每个函数各异的 Runnable 代理上（从不释放、并发会互相覆盖）；pywebview 的队列方案让**一个 proxy 服务全部调用点**，规避了并发覆盖与代理泄漏。

## 3. 进程级全局量的刻意设计（base.py:14-43 + __init__.py:75-85）

三个 process-wide 全局量都不是偷懒，而是 pyjnius 的硬约束：

| 全局量 | 位置 | 为什么必须进程级 |
|---|---|---|
| `_lifecycle_callbacks` | base.py:18 | pyjnius 把 Java 端 JNI global reference 绑到该 Python 对象的生命周期，若随某个 `EventLoop` 一起回收，Java 端仍持悬空引用，使用时以 `use of deleted global reference` 中断进程——故注册一次、活到进程结束（`_register_lifecycle_callbacks`，base.py:56-65），生命周期事件经 `_forward`（base.py:46-53）路由到 `_current_loop`，被丢弃视图的回调因 `_current_loop` 已切走而自然失效，无需解绑 proxy |
| `_retained_proxies` | [`__init__.py:79`](../../pywebview/webview/platforms/android/__init__.py) | 后端无法证明 Java 已用完一个 proxy（请求拦截器与 WebView 自身线程活得比 `destroy()` 久），永不错误回收、宁留一个小条目，也不冒 abort 进程的险 |
| `_ui_lock`（RLock） | base.py:30 | pyjnius 绑定实例方法是把 receiver 写进**类级共享**的 `JavaMethod` 对象，两线程同时调可能让一个线程调到另一个已释放的 receiver；可重入是因 UI 线程内调 `runOnUiThread` 会内联执行 Runnable |

另有 `_ui_runnable`（base.py:19，惰性创建的单例代理）与 `_value_callbacks` 池（[`__init__.py:81-85`](../../pywebview/webview/platforms/android/__init__.py)，见 §6）。

## 4. EventLoop 与单窗口不变式（base.py:103-136）

Android 只支持单窗口：新窗口总是替换已关闭窗口，`_current_loop` 全局指向当前 `EventLoop`，关窗时置 `None`。

- `EventLoop.__init__`（base.py:104-119）：从 Kivy 取 `App.get_running_app()`，置 `self._closed = Event()`，随即把自己写入 `_current_loop` 并注册生命周期回调。
- `mainloop()`（base.py:121-126）：`while not self.quit and self.status == 'created': self._closed.wait()` —— 只 **park** 调用线程直到关窗，不做逐帧回调；源码注释明确逐帧 `Choreographer` 只会平添并发 pyjnius 流量。
- `close()`（base.py:128-136）：置 `quit=True`、`status='destroyed'`、`_closed.set()`，并仅在 `_current_loop is self` 时清空它。
- 生命周期事件映射 `_LIFECYCLE_EVENTS`（base.py:36-43）：`onActivityCreated→on_create`、`onActivityStarted→on_start`、`onActivityResumed→on_resume`、`onActivityPaused→on_pause`、`onActivityStopped→on_stop`、`onActivityDestroyed→on_destroy`。

## 5. BrowserView 装配（__init__.py:88-203）

`BrowserView.__init__`（[`__init__.py:88-97`](../../pywebview/webview/platforms/android/__init__.py)）把 `window.native` 指向自身后调 `create_webview()`（`@run_on_ui_thread`，__init__.py:100）。装配顺序（__init__.py:159-203）：

1. 建 `WebView(activity)` 并配置 `WebSettings`（__init__.py:161-171）：`setAllowFileAccessFromFileURLs(settings['ALLOW_FILE_URLS'])`、`setJavaScriptEnabled(True)`、`setDomStorageEnabled(not _state['private_mode'])`、`setSupportZoom(window.zoomable)`、可选 `setUserAgentString`。
2. **WebViewClient**（__init__.py:173-181）：`EventCallbackWrapper(webview_callback)` 包住 Python 回调交给 Java `PyWebViewClient.setCallback(wrapper, _state['ssl'] or settings['IGNORE_SSL_ERRORS'])`；`RequestInterceptor(self._on_request, self._on_response)` 经 `setRequestInterceptor` 挂上，`setWebViewClient` 生效。
3. **WebChromeClient**（__init__.py:183-186）：`PyWebChromeClient.setCallback(EventCallbackWrapper(chrome_callback))`。
4. **JS 桥**（__init__.py:188-191）：`JsApiCallbackWrapper(js_api_handler)` 包住处理函数，`PyJavascriptInterface.setCallback` 注入，最后 `webview.addJavascriptInterface(js_interface, 'external')` —— 页面里的 `window.external` 即此对象。
5. **下载与按键**（__init__.py:193-197）：`DownloadListener(self._on_download_start)` 挂 `setDownloadListener`；`KeyListener(self._back_pressed)` 挂 `setOnKeyListener`；随后 `events.before_show.set()`。
6. **Cookie 时序**（__init__.py:200-203）：`CookieManager` 是进程级单例，private 模式关 cookie 会影响后续所有窗口，故在首个请求前（而非 `onPageFinished`）就 `setAcceptCookie(not _state['private_mode'])`。

加载分支（__init__.py:204-214）：有 `real_url` 走 `loadUrl`，否则 `loadDataWithBaseURL(None, html, 'text/html', 'UTF-8', None)`；随后按需 `toggle_fullscreen`，`events.shown.set()`，`activity.setContentView(self.webview)`。

## 6. JS→Python 调用链（js_api 桥）

完整链路（行号均为真实源码）：

```
页面 JS: window.external.call(func, params, id, token)
  │  (api.js 的 android-webkit 分支)
  ▼
Java: PyJavascriptInterface.call()        @JavascriptInterface（Java:15-16）
  ▼
Java→Python: JsApiCallbackWrapper.callback(func, params, id, token)
  │  jinterface/pywebview.py:56-58（PythonJavaClass 实现 com/pywebview/JsApiCallbackWrapper）
  ▼
Python: js_api_handler()                  __init__.py:101-120
  │  ├─ capture_source()（@run_on_ui_thread，__init__.py:105-114）
  │  │    取 webview.getUrl() 作为 source_url，Semaphore(0) 同步放行
  │  └─ args = (window, func, json.loads(params), id, token, source_url)
  │     func == 'pywebviewAsyncCallback' → Thread(target=js_bridge_call).start()
  │     其余                          → js_bridge_call(*args) 同步调用
  ▼
util.py:js_bridge_call（校验 token/来源后在独立线程调 js_api 方法，见 [05](05-expose与JS桥全链路.md)）
  ▼
结果回传：window.run_js 调 pywebview._returnValuesCallbacks[funcName][id]({value|isError})
```

要点：

- **来源捕获**（__init__.py:101-115）：`js_api_handler` 先经 `run_on_ui_thread` 的 `capture_source` 在 UI 线程读 `webview.getUrl()`，用 `Semaphore(0)` 等它完成，把 `source_url` 传给 `js_bridge_call` 做来源校验（token 与 origin 白名单见 [06](06-safety三重令牌与来源校验.md)）。
- **异步回调单独开线程**（__init__.py:117-118）：`pywebviewAsyncCallback`（即 `evaluate_js` 的 Promise 回传，见 [04](04-evaluate_js与run_js双通道.md)）在独立线程执行，避免阻塞 Java 的 `@JavascriptInterface` 调用线程。

## 7. Java→Python 事件回传链

`EventCallbackWrapper`（[`jinterface/pywebview.py:6-32`](../../pywebview/webview/platforms/android/jinterface/pywebview.py)）实现 `com/pywebview/EventCallbackWrapper` 接口，`@java_method('(Ljava/lang/String;Ljava/lang/String;)V') def callback(self, event, data)`。Python 侧 `webview_callback`（__init__.py:125-157）按事件名分发：

| Java 事件（`PyWebViewClient`，Java 源） | Python 处理（__init__.py） |
|---|---|
| `onPageStarted`（Java:235） | `self.pywebview_window._invalidate_js_api()`（__init__.py:126-127）——作废旧桥接 token，与桌面端行为一致（见 [06](06-safety三重令牌与来源校验.md)） |
| `onPageFinished`（Java:241） | `_handle_page_finished()`（`@run_on_ui_thread`，__init__.py:130-144）：`inject_pywebview(renderer, window, url)` 重新注入桥接、按 `private_mode` 设置 `CookieManager.setAcceptCookie` 并 `flush()` |
| `onCookiesReceived` | 解析 JSON 的 `cookies` 数组，逐条 `Cookie().load(cookie_string)` 存入 `self._cookies`（__init__.py:146-157） |
| `onReceivedSslError`（Java:247） | 由 `setCallback` 第二参（`_state['ssl'] or IGNORE_SSL_ERRORS`）在 Java 侧决定忽略与否 |
| `shouldInterceptRequest`（Java:282）/ `onReceivedHttpError`（Java:560） | 经 `RequestInterceptor` 代理转到 `_on_request` / `_on_response`，对应 `events.request_sent` / `response_received` |

`PyWebChromeClient`（Java:13-45）拦截 `onJsAlert`/`onJsConfirm` 转 AlertDialog 并经 `JsResult.confirm()/cancel()` 回传用户选择；**注意 Java:22 有源码注释 `// TODO: This code crashes the app.`**——`onJsAlert` 分支当前已知会崩溃，页面应避免依赖 `alert()`。

## 8. evaluate_js：双重编码与 UI 线程红线（__init__.py:650-699）

Android 的 `evaluate_js` 有两处平台特有行为：

1. **结果双重编码**（__init__.py:651-656）：`callback(result)` 里做两次 `json.loads`——第一次剥 Android WebView 的编码，第二次剥 pywebview `stringify` 的编码（`parse_json=True` 时）。
2. **UI 线程禁止同步取值**（__init__.py:683-693）：`_is_ui_thread()` 为真时，结果会在**同一线程**稍后投递，而 Android 无法在等待时跑 Looper，故 `parse_json=True` 直接抛 `RuntimeError('evaluate_js() cannot be called from the UI thread on Android. Call it from another thread or use run_js().')`；`parse_json=False`（即 `run_js`）不需要结果，直接 `evaluateJavascript(js_code, None)` 放行。

同步等待的配套机制（__init__.py:79-85、640-648、664-677）：

- `_value_callbacks` 池：`evaluate_js` 是最高频 proxy 场地，`ValueCallback` 代理（[`jinterface/webkit.py:6-38`](../../pywebview/webview/platforms/android/jinterface/webkit.py)，实现 `android/webkit/ValueCallback`，`onReceiveValue` 回调 Python）**池化复用**而非逐次创建——WebView 可能在 `onReceiveValue` 返回后仍短暂持有该代理。池按并发数增长，`_acquire_value_callback` 取、`_release_value_callback` 还（先 `on_receive_value = _noop` 断开再回池）。
- 异常安全（__init__.py:670-677）：`evaluateJavascript` 抛异常时，若 WebView 可能已拿走代理，则进 `_retained_proxies` 永不回池，随后 `lock.release()` 防止调用方永久阻塞。

`JavascriptValueCallback.java`（Java:7-20）是 Java 侧对 `ValueCallback<String>` 的简单实现，`onReceiveValue(String value)` 把结果递给 `EventCallbackWrapper`。

## 9. 下载与请求拦截

- **下载放行**（__init__.py:218-232）：`_on_download_start` 先查 `settings['ALLOW_DOWNLOADS']`，未开则 `log_blocked_download()` 返回；放行时经 Android `DownloadManager`（`VISIBILITY_VISIBLE_NOTIFY_COMPLETED`、目标 `Environment.DIRECTORY_DOWNLOADS`）落盘。`DownloadListener` 代理定义于 [`jinterface/webkit.py:41-64`](../../pywebview/webview/platforms/android/jinterface/webkit.py)。
- **请求/响应拦截**：`RequestInterceptor`（[`jinterface/pywebview.py:61-94`](../../pywebview/webview/platforms/android/jinterface/pywebview.py)）实现 Java `WebViewRequestInterceptor` 接口：`onRequest(url, method, headers_json) → str`（可改写响应）、`onResponse(url, status_code, headers_json)`；Java 侧 `PyWebViewClient.shouldInterceptRequest`（Java:282）调用它，对应窗口事件 `request_sent` / `response_received`。

## 10. 依赖关系图

```
Kivy App (app.py)
   └─ EventLoop (base.py:103) ── _current_loop ─┐
        │ mainloop() park 到 _closed            │ 单窗口不变式
        ▼                                        ▼
   run_on_ui_thread (base.py:80) ── _ui_queue ─ Runnable (jinterface/lang.py)
        │                                        │ UI 线程逐条 popleft
        ▼                                        ▼
   BrowserView.create_webview (__init__.py:100)
        ├─ WebView + WebSettings (__init__.py:160-171)
        ├─ PyWebViewClient ← EventCallbackWrapper ← webview_callback (__init__.py:173-181, 125-157)
        │      └─ RequestInterceptor ← _on_request/_on_response (jinterface/pywebview.py:61-94)
        ├─ PyWebChromeClient ← chrome_callback (__init__.py:183-186)   [onJsAlert 已知崩溃]
        ├─ PyJavascriptInterface('external') ← JsApiCallbackWrapper ← js_api_handler (__init__.py:188-191, 101-120)
        │      └─ js_bridge_call (util.py) ─ 桥接校验见 [05]/[06]
        ├─ DownloadListener ← _on_download_start (jinterface/webkit.py:41, __init__.py:218)
        └─ KeyListener ← _back_pressed (__init__.py:196)

Java 侧（interop/android → pywebview-android.jar，build.gradle:32-42）:
  PyJavascriptInterface / JsApiCallbackWrapper / EventCallbackWrapper（接口）
  PyWebViewClient(599 行) / PyWebChromeClient / JavascriptValueCallback / WebViewRequestInterceptor
  加载：util.py:1184 android_jar_path() → webview/lib/pywebview-android.jar
```

## 11. 常见排错锚点

| 现象 | 根因（源码位置） | 处置 |
|---|---|---|
| 页面调 `pywebview.api.*` 无响应，`window.external` 为 undefined | 桥未注入：`onPageStarted` 后 token 已失效（__init__.py:126-127），`onPageFinished` 才 `inject_pywebview`（__init__.py:133） | 等 `pywebviewready`；检查 `addJavascriptInterface` 是否执行（__init__.py:191） |
| `RuntimeError: evaluate_js() cannot be called from the UI thread on Android` | Android UI 线程无法在等待时跑 Looper（__init__.py:683-691） | 换线程调用，或改 `run_js`（`parse_json=False` 直接放行，__init__.py:692） |
| 进程以 `use of deleted global reference` 中止 | 某个 pyjnius 代理被 GC，Java 仍持其 global reference | 不要自行释放 `_retained_proxies`/`_lifecycle_callbacks` 中的代理（__init__.py:75-79、base.py:14-18） |
| 页面 `alert()` 导致应用崩溃 | `PyWebChromeClient.onJsAlert` 源码注释明示 `TODO: This code crashes the app.`（Java:22） | 页面改用自定义弹层，勿依赖 `alert` |
| 第二个窗口行为错乱 | Android 单窗口不变式：新窗口只替换旧窗口（`_current_loop`，base.py:21-23、128-136） | 不做多窗口假设；换窗后旧回调经 `_current_loop` 路由自然失效 |
| private 窗口关闭后其它窗口丢 cookie | `CookieManager` 是进程级单例，private 模式把 cookie 全局关掉（__init__.py:200-203） | 避免混用 private / 非 private 窗口 |
| 拦截器内存缓慢增长 | `_retained_proxies` 只增不减，是防 abort 的刻意取舍（__init__.py:75-79） | 接受该成本；若异常增长，查 `_value_callbacks` 池是否正常归还（__init__.py:643-648） |
