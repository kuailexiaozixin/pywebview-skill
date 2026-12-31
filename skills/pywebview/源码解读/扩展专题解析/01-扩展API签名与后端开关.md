# 扩展接入：API 签名与后端环境开关

> 本文面向 pywebview 桌面客户端 / GUI 应用的 WebView2 扩展接入。pywebview 未把扩展 API 暴露为 Python 接口，[WebView2 官方功能与 API 全景](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md) 的 Browser extensions 节给出完整 .NET/WinRT/Win32 能力面，[WebView2 官方浏览器特性总览](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/browser-features.md) 明确 WebView2 默认关闭扩展且屏蔽 `edge://extensions` 等 Edge 外壳页面。系列：第二篇 [CRX 解包与用户脚本路线](02-CRX解包与用户脚本路线.md)、第三篇 [扩展开发与管理功能面对标](03-扩展开发与管理功能面对标.md)；多标签页方案见 [多标签页方案](../多标签页专题解析/README.md)，底层后端接入点见 [10-Windows后端与WebView2](../API专题解析/10-Windows后端与WebView2.md)。



## 底层 API 真实签名（反射实证）

对随包 `Microsoft.Web.WebView2.Core.dll` 做 CLR 反射，确认以下成员真实存在：

- `CoreWebView2EnvironmentOptions.AreBrowserExtensionsEnabled`（Boolean，默认 `False`），为环境级开关，必须在创建环境前设置。
- `CoreWebView2Environment.CreateAsync(String browserExecutableFolder, String userDataFolder, CoreWebView2EnvironmentOptions options)`，注意参数顺序是「可执行目录在前、用户数据目录在后」。
- `CoreWebView2Profile.AddBrowserExtensionAsync(String extensionFolderPath)` 与 `GetBrowserExtensionsAsync()`。
- `CoreWebView2BrowserExtension` 的 `Id`/`Name`/`IsEnabled` 属性与 `EnableAsync(Boolean)`、`RemoveAsync()` 方法（无独立 `DisableAsync`，停用走 `EnableAsync(False)`）。

这些签名仅是命令层/元数据层核实，不等同于扩展已在真实窗口加载成功；下文逐条说明在 pywebview 中能走通到哪一步。官方 API 清单见 [WebView2 官方功能与 API 全景](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md) 的 Browser extensions 节，pywebview 侧的安全模型（最小暴露面、来源校验、文件 URL 限制）见 [官方安全文档](../../pywebview/docs/guide/security.md) 与 [跨域桥接](../../pywebview/docs/guide/interdomain.md)；扩展内容脚本与 `js_api` 同处页面上下文，引入不受信任扩展等同于扩大原生能力面，按该安全文档收敛权限。

按文档的授权模型进一步约束扩展：桥接能力属于单个文档并在导航时撤销，由 [`util.py`](../../pywebview/webview/util.py) 的 `js_api_auto_origin` / `_js_api_trusted_origins` 判定，扩展内容脚本所在页面若不在 `ALLOWED_ORIGINS` 或未由 Python 主动加载，就拿不到 `pywebview.api`；[官方安全文档](../../pywebview/docs/guide/security.md) 的 CSP 部分还明确：JS API、`run_js` 与 `window.state` 不需要 `'unsafe-eval'`，而 `evaluate_js` 与基于它的 DOM API 需要，因此启用严格 CSP 时，扩展脚本若要调用 `evaluate_js`/DOM API 就必须允许 `'unsafe-eval'`，否则应只用 `run_js` 与 `window.state`。

## 路线一：在 pywebview 后端打开环境开关并加载未打包扩展

理论链路是「打开 `AreBrowserExtensionsEnabled` → 创建环境与控制器 → 取 `Profile` → `AddBrowserExtensionAsync(ext_dir)` → 按需启停或移除」，但在 pywebview 的两个 Windows 后端中接入条件不同：

[`edgechromium.py`](../../pywebview/webview/platforms/edgechromium.py) 的 `WinFormsEdgeChrome.__init__` 通过 `CoreWebView2CreationProperties` 设置 `UserDataFolder`、`IsInPrivateModeEnabled` 与 `AdditionalBrowserArguments`，随后直接调用 `self.webview.EnsureCoreWebView2Async(None)`，**没有构造 `CoreWebView2EnvironmentOptions`，也没有可供子类覆写的 `self.EnsureCoreWebView2Async` 钩子**。但可在 pywebview 层之外**替换 `ec.WebView2` 类**：生成 `EnsureCoreWebView2Async(env)` 拦截子类，在 `env=None` 时用 `CreationProperties.UserDataFolder` 构造带 `AreBrowserExtensionsEnabled=True` 的 `CoreWebView2Environment`（PascalCase 命名），再调用 `base.EnsureCoreWebView2Async(self, env)`；`webview.start(private_mode=False)` 保证非 InPrivate 的持久 Profile。实测端到端通过：扩展目录经 `Profile.AddBrowserExtensionAsync(ext_dir)` 加载，`EnableAsync(True/False)` 启停，`RemoveAsync()` 移除，与 `.NET/WinForms` 的 `WebView2` 类完全兼容，**无需改动 pywebview 源码，也无需自建 WinForms 宿主**。

[`winui3.py`](../../pywebview/webview/platforms/winui3.py) 则构造了 `CoreWebView2EnvironmentOptions()`（设置 `additional_browser_arguments` 后传给 `create_with_options_async`），是天然的开关位置。**注意两个后端的选项对象命名约定不同**：edgechromium 走 pythonnet/.NET（`Microsoft.Web.WebView2.Core`），属性按 PascalCase 写 `AreBrowserExtensionsEnabled`（写成 snake_case 只会落到 Python 实例属性、不会修改 .NET 对象）；winui3 走 WinRT 投影（`winrt.microsoft.web.webview2.core`，pywebview 源码本身即以 snake_case 写 `additional_browser_arguments`），属性须按 snake_case 写 `are_browser_extensions_enabled=True`。写错命名空间的大小写约定只会静默落到 Python 属性上、开关不生效且无报错。**实机状态：edgechromium 侧子类化 `WebView2.EnsureCoreWebView2Async` 注入 `AreBrowserExtensionsEnabled=True` 的环境已端到端实测通过（扩展加载/启停端到端）；winui3 后端仅源码与 API 签名实证**——该后端依赖 `pywebview[winui3]` extra 与 Windows App Runtime 2.x，未实机运行。

此外，扩展加载要求非 InPrivate 的持久 Profile：`webview.start(private_mode=False)` 是 `start()` 的参数（不是 `create_window()` 的），默认 `private_mode=True` 会使用 InPrivate Profile，扩展内容脚本静默不注入。源码对应关系：[`__init__.py`](../../pywebview/webview/__init__.py) 的 `start()` 接收 `private_mode`、`storage_path` 与 `single_instance`，[`edgechromium.py`](../../pywebview/webview/platforms/edgechromium.py) 将 `private_mode` 写进 `CoreWebView2CreationProperties.IsInPrivateModeEnabled`，[`webview2core.py`](../../pywebview/webview/platforms/webview2core.py) 的 `_build_browser_args` 拼 `AdditionalBrowserArguments`；[`winui3.py`](../../pywebview/webview/platforms/winui3.py) 则在 `create_with_options_async` 前构造 `CoreWebView2EnvironmentOptions` 并设置 `additional_browser_arguments`。三者共同决定扩展开关能否落在真正被使用的环境对象上。

