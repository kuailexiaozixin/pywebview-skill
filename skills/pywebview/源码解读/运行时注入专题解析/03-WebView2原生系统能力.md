# 运行时注入专题解析 · WebView2 原生系统能力

> 汇总 Windows WebView2 后端经随包 Core.dll 可向宿主开放的原生系统能力、UI 线程投递纪律与未封装能力边界。文档注入见 [文档注入与导航生命周期](01-文档注入与导航生命周期.md)。

## WebView2 原生系统能力## WebView2 原生系统能力（宿主侧扩展）

对 Windows WebView2 后端，宿主可在 UI 线程经 `window.native.webview.CoreWebView2`（[`winforms.py`](../../pywebview/webview/platforms/winforms.py) 的 `self.webview` 成员关系）调用随包 Core.dll 提供的原生系统能力，全部经 `Invoke` 投递并在工作线程有界等待异步任务；这些 API 的签名已通过 CLR 反射逐条核实，未做真实触发的端到端实测：截图用 `CapturePreviewAsync(Png, MemoryStream)` 取 `stream.ToArray()`；打印用 `ShowPrintUI`，导出 PDF 用 `Environment.CreatePrintSettings()` 配合 `PrintToPdfAsync`；单文件网页归档经 `CallDevToolsProtocolMethodAsync('Page.captureSnapshot', '{"format":"mhtml"}')` 取 JSON 中的 `data`；清除站点数据用 `Profile.ClearBrowsingDataAsync`，按 `CoreWebView2BrowsingDataKinds` 位组合 Cookies、DiskCache、AllDomStorage、IndexedDb、ServiceWorkers 与 CacheStorage；原生前进/后退/刷新在 `CanGoBack`/`CanGoForward` 判断后调用 `GoBack`/`GoForward`/`Reload`，并由 `HistoryChanged` 与 `SourceChanged` 同步地址栏与导航态；Profile 开关 `IsPasswordAutosaveEnabled`、`IsGeneralAutofillEnabled` 与 `PreferredTrackingPreventionLevel` 以及内存档位 `MemoryUsageTargetLevel`（`Low`/`Normal`）与 `TrySuspendAsync`/`Resume` 均属原生能力。pywebview 自身提供的 [`clear_data()`](../../pywebview/webview/__init__.py) 已实测：在 `start()` 之前调用抛 `WebViewException`，窗口打开后调用成功；等效的原生清理仅在需要细分数据类型时才需自行调用。

托盘、任务栏隐藏、全局热键与原生浏览器扩展不在 pywebview 封装内（[官方 Web 引擎矩阵](../../pywebview/docs/guide/web_engine.md) 与 [官方安全文档](../../pywebview/docs/guide/security.md) 给出能力边界），须由宿主在 OS 原生层补齐；Windows 上 pythonnet 的 CLR 运行时选择由 [`_pythonnet.py`](../../pywebview/webview/_pythonnet.py) 的 `select_runtime()` 在 `import clr` 之前统一完成，避免直接导入后端时落到不存在的 netfx 默认运行时。

