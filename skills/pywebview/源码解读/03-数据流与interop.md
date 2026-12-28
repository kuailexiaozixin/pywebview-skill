# 源码解读 · 数据流与 interop/android

> 本系列来自上游 pywebview 源码的模块路由与行为不变式（[上游源码](../pywebview/webview/)），按主题分篇；源码级实证与跨模块判据按主题就地融入。

## 4. 数据流

### 4.1 `evaluate_js(code)` 调用

```
Python: window.evaluate_js("myFunc()")
  → window.py: evaluate_js()
    ├─ @_protected 检查（JS 侧不可调）
    ├─ 构造 JS 字符串:
    │   pywebview._invoke('myFunc()', '', '{id}', '{token}')
    └─ 分发到平台 evaluate_js:
        edgechromium → webview.CoreWebView2.ExecuteScriptAsync(js_code)
        qt           → page.runJavaScript(js_code, result_callback)
        winforms    → webview postWebMessage → 消息循环
  → JS 侧执行 code
  → JS: pywebview._return(result, id, token)
    → 平台后端收到消息 → Python 侧回调
  → evaluate_js 返回值（同步模式：threading.Event.wait）
```

### 4.2 `js_api` 调用（JS→Python）

```
JS: await window.pywebview.api.myMethod(arg)
  → js/api.js: _createApi 生成的 proxy 拦截 .api.myMethod(arg)
    → 参数 JSON 序列化
    → pywebview._invoke('myMethod', JSON.stringify([arg]), id, token)
  → 平台后端收到消息 → Python 侧分发
  → window.py: _run_js_api_js()
    → js_api_guard 检查:
      • token 匹配（防跨窗口注入）
      • 方法不在 _protected 列表
      • 当前页面 origin 在 _js_api_origins 中
      • 递归深度 < settings['JS_API_MAX_DEPTH']（默认 10）
    → 调用 js_api_instance.myMethod(arg)
  → 返回值 JSON 序列化
  → JS: pywebview._return(value, id, token)
    → js/api.js: _checkValue() 检查 isError 标记
    → Promise.resolve(value) 或 Promise.reject(new Error(msg))
```

### 4.3 `window.state.x = v` 同步

```
Python: window.state.x = 42
  → state.py: State.__setitem__('x', 42)
    → evaluate_js("pywebview.state._set('x', 42, '{token}')")
  → js/state.js: 更新内部字典 → 触发 CustomEvent('change', {key:'x', value:42})
  → JS 侧:
    window.pywebview.state.addEventListener('change', (e) => {
      e.detail.key   // 'x'
      e.detail.value // 42
    })

反向（JS 写 state）:
JS: window.pywebview.state.x = 99
  → js/state.js 更新 + 发 CustomEvent
  → 同时通过 pywebview._invoke 通知 Python 侧
  → Python: State.add_event_listener('change', handler) 的 handler 被调用
```

### 4.4 事件系统（以 `events.closing` 为例）

```
用户点 X → 平台后端 on_closing 回调
  → window.py: 触发 self.events.closing.set()
    → Event.set(): should_lock=True → 同步执行
      → handler 1: my_closing_handler(window) → return False
      → any(v is False) → True → Event 返回 True
  → 平台后端收到 True → 取消关闭（隐藏到托盘等）
  → 若 handler 返回 None/True → 平台正常关闭 → 触发 events.closed.set()
```

---

## 5. interop/android/ 详解

Android 后端由两部分配对工作：Python 侧（`webview/platforms/android/`，Kivy 驱动）和 Java 侧（`interop/android/`，运行在 Android WebView 进程内）。

### 文件清单与职责

| 文件 | 职责 | 关键符号 |
|---|---|---|
| **PyJavascriptInterface.java** | JS→Python 桥接入口。Android WebView 通过 `@JavascriptInterface` 注解暴露此类给页面 JS；JS 调用 `pywebview.call(func, params, id, token)` 即触发此方法 | `call(String func, String params, String id, String token)` → 委托 `callbackWrapper.callback(...)` |
| **JsApiCallbackWrapper.java** | 接口：定义 `callback(func, params, id, token)` 签名。Python 侧（Kivy）实现此接口，接收 JS 调用的 Python 方法名 + 序列化参数 | `void callback(String func, String params, String id, String token)` |
| **EventCallbackWrapper.java** | 接口：定义事件回调签名。用于通知 Python 侧页面事件（loaded / title changed / 导航） | `void callback(String event, String data)` |
| **JavascriptValueCallback.java** | JS 方法返回值回传：`evaluate_js` 的异步结果通过此接口回到 Python | `void receiveValue(Object value)` |
| **PyWebChromeClient.java** | 继承 `WebChromeClient`：拦截 `alert()` / `confirm()` JS 调用，转为 Android AlertDialog 显示 | `onJsAlert()` / `onJsConfirm()`；通过 `EventCallbackWrapper` 把用户选择回传 |
| **PyWebViewClient.java** | 继承 `WebViewClient`：拦截页面导航（`shouldOverrideUrlLoading`）、加载完成（`onPageFinished`），通知 Python 侧 | `onPageStarted` / `onPageFinished` / `shouldOverrideUrlLoading` |
| **WebViewRequestInterceptor.java** | 网络请求拦截：实现 `DownloadListener`（文件下载）+ 配合 `settings['ALLOW_DOWNLOADS']` 决定是否允许 | `onDownloadStart()` |

### 数据流（JS→Python，Android 路径）

```
JS: pywebview.call('myMethod', '{"arg": 42}', '{id}', '{token}')
  → PyJavascriptInterface.call(func, params, id, token)
  → JsApiCallbackWrapper.callback(...)     [Python/Kivy 侧实现]
  → Python 分发到 window._run_js_api_js()
  → js_api_guard 检查（同 §4.2）
  → 调用 js_api_instance.myMethod(42)
  → 结果通过 JavascriptValueCallback.receiveValue(result) 回传
  → JS 侧 pywebview._return(result, id, token) → Promise.resolve
```

### 注意

- 这些 Java 文件是**预编译的 AAR 组件**（`interop/android/build.gradle` 定义 Gradle 构建），在 Android 打包时通过 Kivy + Buildozer 合入 APK
- `PyWebChromeClient.onJsAlert` 源码注释 `// TODO: This code crashes the app`——Android 上 `alert()` 行为不稳定
- 非 Android 平台完全不需要 `interop/` 目录（Windows/macOS/Linux 走 `js/api.js` + 平台 evaluate_js）

---

