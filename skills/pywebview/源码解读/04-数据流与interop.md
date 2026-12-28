# 源码解读 · 数据流与跨语言桥接

> 追踪 pywebview 四条核心调用链与 Android 桥接实现（[上游源码](../pywebview/webview/)）。模块定位见 [模块地图与路由](01-模块地图与行为路由.md)，运行时约束见 [不变式与诊断表](03-不变式与诊断表.md)。

## 核心数据流

**Python 调 JS（`evaluate_js`）**：[`window.py`](../pywebview/webview/window.py) 的 `evaluate_js()` 构造 `pywebview._invoke('myFunc()', '', '{id}', '{token}')` 字符串，分发到平台后端执行——`edgechromium` 走 `CoreWebView2.ExecuteScriptAsync`，`qt` 走 `page.runJavaScript`，`winforms` 走 `postWebMessage` 与消息循环。JS 执行完调用 `pywebview._return(result, id, token)`，平台后端把消息回传 Python，同步模式以 `threading.Event.wait` 取得返回值，异步模式通过 `callback` 回调。

**JS 调 Python（`js_api`）**：[`js/api.js`](../pywebview/webview/js/api.js) 的 `_createApi()` 生成代理方法，拦截 `await window.pywebview.api.myMethod(arg)` 后将参数 JSON 序列化，经 `pywebview._invoke('myMethod', JSON.stringify([arg]), id, token)` 发往平台后端。Python 侧 `window.py:_run_js_api_js()` 调用 `js_api_guard` 依次校验桥接 token、方法是否受保护、页面 origin 是否在 `_js_api_origins` 白名单、递归深度是否小于 `settings['JS_API_MAX_DEPTH']`，通过后调用 `js_api_instance.myMethod(arg)`；返回值序列化后由 `pywebview._return(value, id, token)` 回传，`js/api.js:_checkValue()` 根据 `isError` 标记决定 `Promise.resolve` 或 `Promise.reject(new Error(msg))`。

**共享状态同步**：Python 写 `window.state.x = 42` 触发 `state.py:State.__setitem__('x', 42)`，经 `evaluate_js("pywebview.state._set('x', 42, '{token}')")` 更新 [`js/state.js`](../pywebview/webview/js/state.js) 内部字典并派发 `CustomEvent('change', {key:'x', value:42})`，JS 侧通过 `window.pywebview.state.addEventListener('change', ...)` 消费。反向由 JS 写 `window.pywebview.state.x = 99` 触发 [`js/state.js`](../pywebview/webview/js/state.js) 更新与 `pywebview._invoke` 通知，Python 侧 `State.add_event_listener('change', handler)` 收到回调。

**事件系统（以 `events.closing` 为例）**：用户关闭窗口触发平台 `on_closing` 回调 → [`window.py`](../pywebview/webview/window.py) 调 `self.events.closing.set()` → `event.py:Event.set()` 以 `should_lock=True` 同步执行 handler；任一 handler 返回 `False` 时 `any(v is False)` 为真，平台取消关闭（如隐藏到托盘）；否则正常关闭并触发 `events.closed.set()`。

## Android 跨语言桥接

Android 后端由 Python 侧（`webview/platforms/android/`，Kivy 驱动）与 Java 侧（`interop/android/`，运行在 Android WebView 进程内）配对工作；其它平台不使用 `interop/` 目录。

`PyJavascriptInterface.java` 以 `@JavascriptInterface` 向页面暴露 `call(String func, String params, String id, String token)`，JS 调用 `pywebview.call(...)` 即进入此入口并委托给 `JsApiCallbackWrapper.callback(...)`，由 Python/Kivy 侧实现接收方法名与序列化参数。`EventCallbackWrapper.java` 定义事件回调 `callback(String event, String data)`，用于把页面 loaded、标题变化、导航等事件通知 Python；`JavascriptValueCallback.java` 的 `receiveValue(Object value)` 回传 `evaluate_js` 的异步结果。`PyWebChromeClient.java` 继承 `WebChromeClient`，拦截 `onJsAlert()`/`onJsConfirm()` 转为 Android AlertDialog 并经事件回调回传用户选择；源码注释标明 `onJsAlert` 的行为不稳定。`PyWebViewClient.java` 继承 `WebViewClient`，通过 `onPageStarted`、`onPageFinished`、`shouldOverrideUrlLoading` 通知导航与加载状态。`WebViewRequestInterceptor.java` 实现 `DownloadListener`，在 `onDownloadStart()` 中配合 `settings['ALLOW_DOWNLOADS']` 决定是否允许下载。

Android 的 JS→Python 调用链为：`pywebview.call('myMethod', '{"arg": 42}', '{id}', '{token}')` → `PyJavascriptInterface.call` → `JsApiCallbackWrapper.callback`（Python/Kivy 实现）→ `window._run_js_api_js()` 的 `js_api_guard` 校验 → 调用 `js_api_instance.myMethod(42)` → 结果经 `JavascriptValueCallback.receiveValue(result)` 与 `pywebview._return(result, id, token)` 回到 JS Promise。这些 Java 文件由 `interop/android/build.gradle` 定义的 Gradle 构建预编译为 AAR，在 Android 打包时经 Kivy + Buildozer 合入 APK。
