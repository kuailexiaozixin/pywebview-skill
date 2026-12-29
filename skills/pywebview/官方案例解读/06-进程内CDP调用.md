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

## CDP origin 收敛与 WebView2 浏览器参数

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
