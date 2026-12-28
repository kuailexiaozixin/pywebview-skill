# 官方案例解读 · 进程内 CDP 调用

> 在 pywebview 进程内经 WebView2 CDP 补全平台未实现能力的配方。

## 进程内 CDP 调用

要在进程内补 WebView2 尚未封装的能力（经 CDP 的 `Page.findInPage`、`Page.captureScreenshot`、`DOM`/`CSS` 等域补页面内查找、截图与样式注入），又不想开远程调试端口，可使用 `CoreWebView2.CallDevToolsProtocolMethodAsync(methodName, parametersAsJson)`（仅 WebView2 系可用；WebKit/GTK 后端无此 API）。官方对 CDP 两种接法（`DevToolsProtocolExtension` NuGet 包或 `CallDevToolsProtocolMethodAsync`/`GetDevToolsProtocolEventReceiver` 方法）的定位见 [WebView2 官方 CDP 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)，外部端口接入案例见 [零改源码注入与双通道](../开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md)。

edgechromium 后端在 `CoreWebView2InitializationCompleted` 之后经 `core = window.native.browser.webview.CoreWebView2` 取得对象，有三条工程约束：其一，`CoreWebView2` 只允许 UI 线程访问，而 js_api 回调在后台线程，须经 WinForms `Invoke` 投递调用体，并用 holder dict 把异步任务句柄带回；其二，`parametersAsJson` 是 JSON 字符串而非 dict，直接传 dict 会类型不匹配；其三，`task.Wait(ms)` 超时返回 `False`、`task.IsFaulted` 表失败、`str(task.Result)` 是 JSON 字符串须再 `json.loads`，UI 线程投递体内部须包 `try/except` 以免异常带崩主循环。

```python
def _ui_invoke(window, fn) -> None:
    from System import Func, Type
    window.native.Invoke(Func[Type](fn))

def find_in_page(core, window, query: str) -> bool:
    holder = {}
    method, params = "Page.findInPage", {"text": query, "action": "find"}

    def ui() -> None:
        try:
            import json as _j
            holder["task"] = core.CallDevToolsProtocolMethodAsync(method, _j.dumps(params))
        except Exception:
            pass

    _ui_invoke(window, ui)
    task = holder.get("task")
    if task is None:
        return False
    try:
        if not task.Wait(5000) or task.IsFaulted:
            return False
        json.loads(str(task.Result))
        return True
    except Exception:
        return False
```

分屏或新增 WebView 控件拥有独立的 `CoreWebView2`，须分别注册与调用。进程内调用只发命令不订阅事件；若需收事件（如对话框弹出）或由外部工具接管，仍须走远程调试端口通道。
