# 扩展加载路线：CRX 解包、用户脚本与 CDP 注入

> 扩展专题之二：CRX3 解包加载、document-start 用户脚本替代路线与 CDP 临时注入的取舍。系列索引见 [README](README.md)。

## 路线二：CRX 解包后按目录加载

WebView2 只接受已解包的扩展目录，`AddBrowserExtensionAsync` 不接收 `.crx` 文件。分发扩展须先解包 CRX3：校验 `Cr24` 魔数与版本号字段，解析头部长度、公钥与签名，再解出 ZIP 载荷到应用数据目录下的独立子目录。CRX3 魔数与 `manifest.json` 校验（要求 `name`/`version`/`manifest_version` 齐全、跳过坏清单、按目录名排序、拒绝路径穿越）已按 TDD 实机验证通过；**CRX 完整解包 → `AddBrowserExtensionAsync` → 启用/停用/移除 的端到端链路已实机验证通过**：真实下载 Chrome Web Store CRX → `unpack_crx` 解包 → `Profile.AddBrowserExtensionAsync` 加载 → `EnableAsync(True/False)` 启用停用 → `RemoveAsync()` 移除，全部 e2e 跑通（`store-install-added`/`enabled`/`removable` 均 PASS）。

## 路线三：document-start 用户脚本作为功能替代

pywebview 自身也随包提供 [`js/customize.js`](../../pywebview/webview/js/customize.js)（无边框拖拽区 `DRAG_REGION_SELECTOR` 等页面内定制）与 [`js/api.js`](../../pywebview/webview/js/api.js)（桥接对象注入），其注入机制见 [官方 DOM 指南](../../pywebview/docs/guide/dom.md) 与 [12-js注入层与模板插值](../API专题解析/12-js注入层与模板插值.md)；用户脚本路线本质上是把同一 `AddScriptToExecuteOnDocumentCreatedAsync` 通道开放给业务自定义 JS，因此与 pywebview 内置脚本共享就绪时序与守卫纪律。

不启用原生扩展时，可用 `CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(js)` 在每次文档创建时注入自定义 JS，实现油猴脚本式的改页面与行为注入。在 pywebview 快照上**真实窗口实测通过**：经 `window.native.webview.Invoke(...)` 投递到 UI 线程调用该 API，注入的脚本在后续导航中生效（`data-userscript=injected` 断言通过）。

实测约束与路线一一致：`loaded` 回调在工作线程，必须经 `Invoke` 投回 UI 线程；注入在首个 `loaded` 之后添加时不回补首屏；document-start 执行时 `document.documentElement` 尚未建立，须监听 `DOMContentLoaded` 再操作 DOM。与原生扩展相比，该路线无 manifest 权限模型、无扩展 ID 与商店生态，但跨平台后端（WebView2/QtWebEngine）均能提供等价注入能力，且无需环境级开关。

## 路线四：CDP 临时注入与自建原生宿主

经 CDP 的 `Page.addScriptToEvaluateOnNewDocument` 或 `Runtime.evaluate` 也能注入脚本，但需宿主开 `REMOTE_DEBUGGING_PORT`，详见 [进程内 CDP 与远程调试端口](../../官方案例解读/06-进程内CDP与远程调试端口.md)；该路线依赖调试端口，不适合作为产品级扩展机制。完全自建 WinForms/WinUI3 原生宿主可自由创建带扩展开关的环境，但已脱离 pywebview 的封装边界，属于另起一套原生宿主而非「用 pywebview 实现」。

