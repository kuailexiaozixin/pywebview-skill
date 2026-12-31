# iframe 切换与每标签原生子 WebView2 控件

> 多标签页专题之二：同源 iframe 切换与 Windows 每标签子 WebView2 控件的实测结论、工程边界。系列索引见 [README](README.md)。

## 方案三：单窗口内 iframe 切换

把各标签内容放入 iframe，切标签仅切换 iframe 可见性。pywebview 侧无专门 API，完全靠 `run_js` 操作 DOM；[`dom.py`](../../pywebview/webview/dom/dom.py) 的 DOM 查询与 `evaluate_js` 均可用于取元素，DOM API 的官方用法见 [官方 DOM 指南](../../pywebview/docs/guide/dom.md)，`run_js`（fire-and-forget）与 `evaluate_js`（同步取回）的区别见 [04-evaluate_js与run_js双通道](../API专题解析/04-evaluate_js与run_js双通道.md)。iframe 跨源限制来自 WebView2 渲染引擎而非 pywebview，官方安全边界见 [WebView2 官方安全文档](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)；更根本的是 [pywebview 官方安全文档](../../pywebview/docs/guide/security.md) 明确桥接**只注入主文档、不注入子帧**（[`util.py`](../../pywebview/webview/util.py) 的 `js_api_origin` 与 `window.py` 的 `_run_js_api_js` 按主文档校验），因此 iframe 内的页面无论同源与否都拿不到 `pywebview.api`，只能靠顶层页面代理消息，这进一步决定了 iframe 方案只适合承载纯静态或顶层代理的同源内容。

**实机验证**（真实窗口 + CDP 探针，WebView2 Runtime）：同源双 iframe 均可达（`contentDocument` 完整可读），切换可见性时顶层 `location.href` 不变——切换零导航、无 document-start 重注入，符合预期；跨源 iframe（example.com）`load` 事件触发但 `contentDocument` 为 `null`（拒绝嵌入后的空壳），宿主读取抛安全错误，而顶层直接导航同一 URL 正常加载——证明拒绝来自站点响应头（`X-Frame-Options: SAMEORIGIN`），非网络问题。结论：只适合同源/内部页面，做通用网页客户端/浏览器场景时跨源站点全部失败，不可用。


## 方案四：每标签一个原生子 WebView2 控件（Windows）

在 WinForms/WebView2 宿主内为每个标签创建独立的 `WebView2` 控件并共享一个 `CoreWebView2Environment`，切标签仅切换控件可见性，避免导航与闪烁。随包 `Microsoft.Web.WebView2.Core.dll` 的反射已确认 `CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync`、`TrySuspendAsync`、`Resume`、`ExecuteScriptAsync` 均存在，可在后台标签降内存时调用。

**实机验证**（真实窗口：分屏与每标签子控件模式）：**无需脱离 pywebview 自建宿主**——在 pywebview 的窗体（`window.native`，WinForms Form）内直接 `ec.WebView2()` + `form.Controls.Add(view)` + `EnsureCoreWebView2Async(env)` 即可。共享主视图环境用 `view.EnsureCoreWebView2Async(main_core.Environment)`（同 Profile/扩展/CDP），失败或无需共享时回退 `EnsureCoreWebView2Async(None)` + `CoreWebView2CreationProperties.UserDataFolder`；背景标签可 `core.TrySuspendAsync()` 降内存（`IsVisible=False` 后才能挂起），切回 `core.Resume()`。分屏（双控件同窗并排）与多标签（每标签一控件可见性切换）均实测跑通。

工程约束：pywebview 的 [`edgechromium.py`](../../pywebview/webview/platforms/edgechromium.py) 在 `__init__` 中直接调用 `self.webview.EnsureCoreWebView2Async(None)`，没有供 `WinFormsEdgeChrome` 子类覆写的钩子；但**不需要改 pywebview**——直接在 `loaded` 后经 `window.native` 往 Form 里加子控件即可（跨线程须经 `window.native.Invoke`）。环境级参数（CDP 端口、文件 URL 访问、固定运行时路径）的拼接见 [`webview2core.py`](../../pywebview/webview/platforms/webview2core.py) 的 `_build_browser_args`，子控件共享 `main_core.Environment` 即继承这些参数与同一 UDF；`private_mode` 与 `storage_path` 的映射见 [`__init__.py`](../../pywebview/webview/__init__.py)。若子控件各自加载本地文件，还需注意 [`http.py`](../../pywebview/webview/http.py) 的 `BottleServer.start_server` 以所有本地 URL 的 `common_path` 为服务根、`_host_checked` 拒绝非 `127.0.0.1`/`localhost` 的 Host 头，以及 [`window.py`](../../pywebview/webview/window.py) 的 `_can_serve` 对服务根之外文件抛 `SecurityException`；详见 [外壳注入与导航生命周期](../外壳工程专题解析/01-外壳注入与导航生命周期.md)。代价：每控件一组渲染进程、内存随标签数增长；跨平台不可移植，仅 Windows 可用。完整方案比较另见 [03-选型与桌面浏览器对标](03-选型与桌面浏览器对标.md)。

