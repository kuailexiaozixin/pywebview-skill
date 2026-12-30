# 官方案例解读 · CDP 两条路线：进程内调用与远程调试端口

> pywebview 对 CDP 的全部用法：路线一「进程内 `CallDevToolsProtocolMethodAsync`（不开端口）」与路线二「`REMOTE_DEBUGGING_PORT` + 外部工具（Playwright 等）附着」。**官方示例**：路线二有官方示例 [`remote_debugging.py`](../pywebview/examples/remote_debugging.py)（docstring 明写可配 Playwright 写测试）；路线一在 pywebview `examples/` 中**无官方示例**，配方来自 [WebView2 官方 CDP 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md) 的 API 用法。两条路线怎么选见下表；CDP 能补什么能力、各平台可用性（仅 Chromium 系后端）与官方定位见 [零改源码注入与双通道](../开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md) 的「通道选择与官方定位」节。

## 两条 CDP 路线怎么选（总览）

| 需求 | WebView2 进程内 API | 远程调试端口 + Playwright |
|---|---|---|
| 控制范围 | 当前 `CoreWebView2` 控件 | 由 CDP target/context 暴露的页面；可由独立进程连接 |
| 常见能力 | 发送 CDP 命令、订阅 CDP 事件 | Playwright 页面对象、locator、导航等待、截图与自动化流程 |
| 是否开调试端口 | 不需要 | 需要；端口仅绑定本机回环并受控 |
| 线程边界 | 遵循 WebView2 控件/API 的 UI 线程要求 | Playwright 对象留在创建它的专用线程；WebView2 仍由自身消息泵承载 |
| 主要风险 | 控件未初始化、线程投递失败、CDP 方法不支持或执行失败 | 端点/Origin 配置、目标页选择、超时、并发导航、远端页面生命周期 |

只为一个控件补一个 CDP 命令时，优先用进程内 API；需要 Playwright 自动化模型、跨进程诊断或多个 target 时，再使用远程调试端口。不要因为两种方案都叫 CDP，就把它们的线程、目标页和安全边界当成相同。

## 路线一：进程内 CDP 调用

要在进程内补 WebView2 尚未封装的能力（经 CDP 的 `FindInPage`、`Page.captureSnapshot`、`Network.setBlockedURLs`、`DOM`/`CSS` 等域补页面内查找、MHTML 快照、URL 拦截与样式注入），又不想开远程调试端口，可使用 `CoreWebView2.CallDevToolsProtocolMethodAsync(methodName, parametersAsJson)`（仅 WebView2 系可用；WebKit/GTK 后端无此 API）。官方对 CDP 两种接法（`DevToolsProtocolExtension` NuGet 包或 `CallDevToolsProtocolMethodAsync`/`GetDevToolsProtocolEventReceiver` 方法）的定位见 [WebView2 官方 CDP 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)，远程调试端口 + 外部工具接入见本文「路线二」。

edgechromium 后端在 `CoreWebView2InitializationCompleted` 之后经 `core = window.native.browser.webview.CoreWebView2` 取得对象，有三条工程约束：其一，`CoreWebView2` 只允许 UI 线程访问，而 js_api 回调在后台线程，须经 WinForms `Invoke` 投递调用体，并用 holder dict 把异步任务句柄带回；其二，`parametersAsJson` 是 JSON 字符串而非 dict，直接传 dict 会类型不匹配；其三，`task.Wait(ms)` 超时返回 `False`、`task.IsFaulted` 表失败、`str(task.Result)` 是 JSON 字符串须再 `json.loads`，UI 线程投递体内部须包 `try/except` 以免异常带崩主循环。

**CDP 域按 Runtime 版本而异，以实例的 `/json/protocol` 为准**：WebView2 暴露的是 Edge 的 CDP 实现，域/方法集不完全等同标准 Chromium CDP——没有标准 CDP 的 `Page.findInPage`，页面内查找走 Edge 专属 `FindInPage` 域，且是**会话式**（`/json/protocol` 实测）：`FindInPage.findFirst`（参数仅 `query`，开会话）、`FindInPage.findNext`、`FindInPage.findPrev`（均无参数，续会话）、`FindInPage.stop`（结束会话清高亮）；**无 `action`、无 `caseSensitive`/`findPrevious` 参数、无 matchTotal 返回**，且无活动会话时调 `findNext`/`findPrev` 直接报 `No active find session` 错——新查询必须先 `findFirst`。`Page.printToPDF` 在 WebView2 不被支持，打印 PDF 须用原生 `PrintToPdfAsync`（官方打印文档与 `overview-features-apis.md` 的 Printing 节只列 `PrintToPdfAsync`/`PrintToPdfStreamAsync` 这对 .NET API）。域列表与精确参数以当前实例 `http://127.0.0.1:<port>/json/protocol` 的返回为准，不要凭标准 CDP 文档直接套用。进程内调用形（按 WebView2 官方 CDP 文档）：

```python
def _ui_invoke(window, fn) -> None:
    from System import Func, Type
    window.native.Invoke(Func[Type](fn))

def find_in_page(core, window, query: str, forward: bool = True, start: bool = False) -> bool:
    """Edge 原生 CDP FindInPage（会话式）：start 开会话 / 正向反向续会话 / 空词结束。"""
    holder = {}
    if not query:
        method, params = "FindInPage.stop", {}
    elif start:
        method, params = "FindInPage.findFirst", {"query": query}
    else:
        method, params = "FindInPage.findNext" if forward else "FindInPage.findPrev", {}

    def ui() -> None:
        import json as _j
        try:
            holder["task"] = core.CallDevToolsProtocolMethodAsync(method, _j.dumps(params))
        except Exception:
            pass

    _ui_invoke(window, ui)
    task = holder.get("task")
    if task is None:
        raise RuntimeError("CDP 调用未提交：未取得异步任务句柄")
    try:
        if not task.Wait(5000) or task.IsFaulted:
            raise RuntimeError(f"{method} 等待超过 5000 ms")
        return True
    except Exception as exc:
        raise RuntimeError(f"{method} 执行失败：{exc}") from exc
```

分屏或新增 WebView 控件拥有独立的 `CoreWebView2`，须分别注册与调用。`CallDevToolsProtocolMethodAsync` 用于发送命令并取得该命令的结果；如需持续接收 CDP 事件，可用 `GetDevToolsProtocolEventReceiver` 获取事件接收器并订阅。两者都属于进程内 API，不要求开放远程调试端口。只有需要 Playwright、独立进程或外部调试器连接时，才启用远程调试端口。官方列出的 API 入口见 [WebView2 官方 CDP 文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)。

## 路线二：远程调试端口与 Playwright 自指自动化

当功能需要 Playwright 的 locator、导航等待、页面对象或既有自动化代码时，可让应用内的专用后台线程通过 `connect_over_cdp` 附着到 WebView2；仅需单个 CDP 命令或事件订阅时，优先用上文路线一的进程内 API。

### 适用边界与线程纪律

“后台线程可做 socket I/O”不代表可以任意跨线程共享 Playwright 对象。Playwright Python 同步 API 应由创建它的同一专用线程持有并调用；不要把 `Browser`、`BrowserContext`、`Page` 或 locator 交给 UI 线程或另一个工作线程。WebView2 的 COM/UI 操作仍须遵循其线程和消息泵要求。应用 UI 与 CDP 自动化要通过线程安全的消息或任务边界通信。

### 先确认实际端点

WebView2 宿主须在 WebView2 环境初始化前启用调试端口。官方示例 [`remote_debugging.py`](../pywebview/examples/remote_debugging.py) 全文即此（核定官方原始写法）：

```python
# 文件头 docstring：Enable remote debugging when using `edgechromium` or `winui3`.
# This can be used to write tests for the application using Playwright.
# See https://playwright.dev/docs/webview2 for how to configure it.
import webview

if __name__ == '__main__':
    webview.settings['REMOTE_DEBUGGING_PORT'] = 9222

    window = webview.create_window('Webview', 'https://pywebview.flowrl.com/hello')
    webview.start()
```

设端口后开 `http://localhost:9222` 或由外部工具附着。官方库文档 [debugging 指南](../pywebview/docs/guide/debugging.md) 的「Remote debugging」节明确：`edgechromium`、`winui3`、`qt` 三种后端支持，设置 `REMOTE_DEBUGGING_PORT` 后在 Chrome/Edge 打开 `http://localhost:9222` 或由 IDE 连接（其中 Qt 的 inspector 是 Chromium remote debugging server 提供的网页，默认从 8228 起、占用则顺延到下一个空闲端口）。注意 [`debug.py`](../pywebview/examples/debug.py) 的 `webview.start(debug=True)` 与 [`settings.py`](../pywebview/examples/settings.py) 的 `OPEN_DEVTOOLS_IN_DEBUG = False` 只控制 DevTools **界面**（是否启用/是否自动打开，且 `debug=True` 会同时打开右键菜单、把日志级别调到 debug），不开 CDP 端口——与 `REMOTE_DEBUGGING_PORT` 是两套独立开关。

设端口的具体时点要结合所用 pywebview 版本确认：某些版本在 `webview.start()` 里才创建控件，另一些应用封装可能提前创建环境。应检查应用实际安装的 `webview/platforms/edgechromium.py`，确认它何时把 `REMOTE_DEBUGGING_PORT` 写入 `CoreWebView2CreationProperties.AdditionalBrowserArguments`，并在运行时验证最终参数。

使用 `http://127.0.0.1:<port>` 连接本机 CDP HTTP 端点，并优先读取 `/json/version` 返回的 `webSocketDebuggerUrl` 作为调试信息；不要把监听地址改成 `0.0.0.0`，也不要将调试端口暴露到公网或不可信的多用户网络。`/json/version` 返回 200 只证明调试 HTTP 端点可访问，不证明 Playwright 能完成 WebSocket 握手或页面可执行脚本；健康检查还应验证连接、目标页枚举以及页面级 `Runtime.evaluate`。

### CDP origin 收敛与端口参数

带 `Origin` 的 DevTools WebSocket 连接是否被接受，取决于 WebView2/Chromium 版本、客户端实际发送的 Origin 和宿主允许列表。不要假设所有客户端都发相同 Origin，也不要假设换成 `localhost` 就一定解决握手问题。先记录客户端发送的 Origin 与服务端响应，再在隔离端口复现；若客户端不发送 Origin 且握手成功，不需要额外放宽允许列表。

如果宿主确实需要允许带 Origin 的客户端，使用最小化的 `--remote-allow-origins=<明确来源>`，并以实测握手确认配置有效。`--remote-allow-origins=*` 会允许任意 Origin，扩大本机网页连接调试端口的机会，不应作为默认修复。

`REMOTE_DEBUGGING_PORT` 只解决「开哪个端口」，不解决 WebView2 的 CDP origin 校验：Chromium 会拒绝携带未允许 `Origin` 的 DevTools WebSocket 握手。`--remote-allow-origins` 不是 pywebview 的 settings 键，须在 WebView2 控件创建前（`webview.start()` 之前）用环境变量 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` 注入，并收敛到明确的本地 origin（官方对该 flag 的说明见 [WebView2 browser flags](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/webview-features-flags.md)）：

```python
import os
import webview

# 端口只由一处指定：留在 REMOTE_DEBUGGING_PORT；环境变量仅补 origin 收敛参数
os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
    "--remote-allow-origins=http://127.0.0.1"
)
webview.settings["REMOTE_DEBUGGING_PORT"] = 9222   # 官方示例同款端口
webview.create_window("App", "http://127.0.0.1:8765", js_api=api)
webview.start(gui="edgechromium")
```

- **不要用 `*`**：`--remote-allow-origins=*` 会放行任意本机页面的 WebSocket 接管，等于把窗口的调试面暴露给所有本地网页。
- **同一端口只写一处**：`webview2core.py::_build_browser_args()` 将 `REMOTE_DEBUGGING_PORT` 加入 `CoreWebView2CreationProperties.AdditionalBrowserArguments`；`edgechromium.py` 调用该方法。不要再把同一端口写进 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS`；环境变量只放额外的 origin 参数。不同 pywebview 版本应核对实际安装源码或运行时命令行，不能假设参数合并行为完全相同。
- **环境变量必须早于 WebView2 环境初始化**：应在创建 WebView2 控件前设置，不能只以“早于 `webview.start()`”作为通用保证，因为具体后端可能在 `start()` 之前准备控件。宿主以管理员权限运行时，WebView2 会忽略 `WEBVIEW2_*` 环境变量；官方建议宿主以标准用户权限运行。若确实需要提权，须使用 WebView2 API 提供的程序化参数入口并单独评估。
- **不要按 Runtime 主版本关闭沙箱**：WebView2 Runtime 159 发布说明描述的是 app-managed、unpackaged Fixed Version 部署所需 ACL，并明确写出不要用 `no-sandbox` 作解决办法。该说明不证明 Evergreen Runtime 159 必然白屏。遇到白屏，应记录部署模式、Runtime 完整版本、宿主权限、renderer/process-start 或 access-denied 诊断、用户数据目录 ACL，再做页面级 CDP 求值和对照复现；不得只凭版本号注入 `--no-sandbox`。见 [Runtime 159 发布说明](../docs/Microsoft%20Edge%20WebView2%20Runtime/release-notes/runtime/159.md) 与 [WebView2 安全文档](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)。
- **CDP 收敛不替代业务鉴权**：`--remote-allow-origins` 只限制谁能连 CDP；页面调 js_api 的 `webview.token` 校验、业务侧 URL host 白名单仍须单独做（见 [桥接与求值](01-桥接与求值.md) 与 [SKILL.md](../SKILL.md) 阶段 7）。

### Playwright 连接与对象生命周期

推荐把 Playwright 生命周期放进一个专用后台线程：该线程启动 `sync_playwright()`、连接 CDP、选取目标 context/page、执行任务，并在退出时关闭自己创建的 Playwright 客户端。连接 CDP 不等于启动独立 Chromium；不要调用 `playwright.chromium.launch()`，否则会启动另一个浏览器实例。示例骨架（省略应用自己的队列与关闭协调）：

```python
from playwright.sync_api import sync_playwright


def automation_worker(endpoint: str) -> None:
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(endpoint, timeout=10_000)
        if not browser.contexts:
            raise RuntimeError("CDP 已连接，但没有可用 BrowserContext")
        context = browser.contexts[0]
        if not context.pages:
            raise RuntimeError("BrowserContext 中没有目标页")
        page = context.pages[0]
        page.evaluate("() => document.readyState")
        # 在这个专用线程内完成后续 Playwright 操作。
        # 不调用 browser.close() 来关闭宿主 WebView2；只结束本 Playwright 客户端。
```

真实应用不应盲目使用 `contexts[0].pages[0]`：窗口数量增加、弹窗或后台页出现后，列表首项可能不是目标窗口。应以应用可验证的 URL、标题或受控页面标识筛选，并对零匹配、多匹配、页面关闭、导航中断和超时分别给出诊断。若跨导航标识来自页面可写的 `window.name` 或 JS 全局变量，要把它视为提示而非安全边界，并在页面导航后重新验证。

`browser.close()` 的语义可能关闭远端 browser；不要将它当作普通客户端断开动作。按所用 Playwright 版本确认清理语义，优先让 `sync_playwright()` 上下文结束并检查宿主窗口仍存活。多进程同时附着同一个 WebView2 时，还要明确谁负责导航、页面创建和关闭；共享 worker 页不能让多个取数任务同时导航，否则会串页。

### 打包

`connect_over_cdp` 使用 Playwright Python 包和随包提供的 driver，不需要下载 Playwright 管理的 Chromium、Firefox 或 WebKit 浏览器。打包配置应按项目锁定的 Playwright 版本实测收集 `playwright/driver` 与所需模块；不要只凭 `collect_data_files` 或 `--collect-all` 的配置推断运行成功，也不要把未使用的浏览器二进制打入包。分别在干净构建目录验证：模块导入、node driver 启动、CDP 握手、页面求值和应用关闭。

### 安全与故障诊断

远程调试端口能操控宿主 WebView 中的页面，页面又可能持有 js_api 或用户会话，因此要限制为本机回环、限制 Origin（仅在需要时）、限制页面导航目标，并避免把包含会话信息的 CDP 地址或日志外发。pywebview 的 `ALLOW_FILE_URLS` 是否默认开启取决于具体版本；应用需检查当前版本的默认值，并在不需要跨 `file://` 读取时显式关闭。Origin 限制不能替代 js_api 鉴权、URL 白名单或对页面内容的信任判断。

遇到故障按层检查，避免把不同问题都报成“CDP 超时”：

1. `/json/version` 不可达：检查壳是否启动、端口配置、端口占用与 WebView2 进程。
2. HTTP 可达但 `connect_over_cdp` 失败：记录完整异常、客户端版本、端点与 WebSocket Origin；检查允许列表及宿主初始化时序。
3. 连接成功但没有目标页：检查 BrowserContext 和窗口创建生命周期。
4. 页面存在但 `evaluate` 失败：区分 target closed/crashed、execution context destroyed、导航切换和页面自身异常。
5. 单源取数超时：对照父进程硬超时、子进程超时、Playwright 导航超时、站点节流和 WAF 冷却，保证超时预算不会在合法等待完成前杀掉子进程。
6. 白屏或 renderer 无法启动：记录 Evergreen / Fixed Version 部署方式、Runtime 完整版本、Windows 版本、宿主权限和 WebView2 process-start/access-denied 诊断。Runtime 159 的官方变更针对 app-managed Fixed Version 的 ACL，并明确不应以 `no-sandbox` 作为解决办法；不得仅凭主版本号关闭沙箱。

### 项目对照核验

将本方案用于其他项目时，先列清宿主启动参数、pywebview 实际版本、CDP 端点、客户端 Origin、目标页创建方式、父子进程超时和源内冷却。实际链路的健康需以目标进程的真实命令行、CDP 握手与页面求值为证据；单靠源码字符串或 `/json/version` 不能证明整条链路健康。
