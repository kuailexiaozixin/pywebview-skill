# 扩展专题解析 · WebView2 扩展 API 与后端接入点

> 以随包 `Microsoft.Web.WebView2.Core.dll` 的真实签名与 pywebview 两个 Windows 后端的源码为依据，说明原生浏览器扩展能力的接入条件与实测边界。用户脚本替代路线见 [用户脚本替代路线](02-用户脚本替代路线.md)，安全模型见 [扩展与安全边界](03-扩展与安全边界.md)。

pywebview 未把浏览器扩展 API 暴露为 Python 接口；[WebView2 官方功能与 API 全景](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md) 的 Browser extensions 节给出完整能力面，[WebView2 官方浏览器特性总览](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/browser-features.md) 明确 WebView2 默认关闭扩展且屏蔽 `edge://extensions` 等 Edge 外壳页面。

## 随包程序集签名（反射实证）

对随包 [`Microsoft.Web.WebView2.Core.dll`](../../pywebview/webview/lib/Microsoft.Web.WebView2.Core.dll) 做 CLR 反射，确认以下成员真实存在：`CoreWebView2EnvironmentOptions.AreBrowserExtensionsEnabled`（默认 `False`，环境级开关，必须在创建环境前设置）；`CoreWebView2Environment.CreateAsync(String browserExecutableFolder, String userDataFolder, CoreWebView2EnvironmentOptions options)`（可执行目录在前、用户数据目录在后）；`CoreWebView2Profile.AddBrowserExtensionAsync(String extensionFolderPath)` 与 `GetBrowserExtensionsAsync()`；`CoreWebView2BrowserExtension` 的 `Id`/`Name`/`IsEnabled` 属性与 `EnableAsync(Boolean)`、`RemoveAsync()`（无独立 `DisableAsync`，停用走 `EnableAsync(False)`）。这是命令层/元数据层核实，不等同于扩展已在真实窗口加载成功。

## 两个后端的源码接入条件

[`edgechromium.py`](../../pywebview/webview/platforms/edgechromium.py) 的 `WinFormsEdgeChrome.__init__` 通过 `CoreWebView2CreationProperties` 设置 `UserDataFolder`、`IsInPrivateModeEnabled` 与 `AdditionalBrowserArguments`，随后直接调用 `self.webview.EnsureCoreWebView2Async(None)`；它既不构造 `CoreWebView2EnvironmentOptions`，也没有可供 `WinFormsEdgeChrome` 子类覆写的 `self.EnsureCoreWebView2Async` 钩子。模块级 `WebView2` 来自 `from Microsoft.Web.WebView2.WinForms import ... WebView2`，因此要注入带开关的环境，只能在 [`edgechromium`](../../pywebview/webview/platforms/edgechromium.py) 模块层替换 `WebView2` 类，在其实例的 `EnsureCoreWebView2Async` 中构造带 `AreBrowserExtensionsEnabled=True` 的 `CoreWebView2Environment` 再交给基类；同时以 `webview.start(private_mode=False)` 保证非 InPrivate 的持久 Profile。该路线属源码与签名实证，**未在本技能环境完成端到端实测**。

[`winui3.py`](../../pywebview/webview/platforms/winui3.py) 则在 `create_with_options_async` 前构造 `CoreWebView2EnvironmentOptions()` 并设置 `additional_browser_arguments`，是天然的开关位置。两个后端的选项对象命名约定不同：edgechromium 经 pythonnet/.NET 访问，属性按 PascalCase 写 `AreBrowserExtensionsEnabled`；winui3 走 WinRT 投影，pywebview 源码本身以 snake_case 写 `additional_browser_arguments`，扩展开关须按对应投影命名，写错只会落到 Python 实例属性、静默不生效。pythonnet 的 CLR 运行时选择集中在 [`_pythonnet.py`](../../pywebview/webview/_pythonnet.py) 的 `select_runtime()`，它必须在 `import clr` 之前执行，直接后端导入也依赖这条规则。

扩展加载要求非 InPrivate 的持久 Profile：`private_mode` 是 `start()` 的参数而非 `create_window()` 的；pywebview 默认 `private_mode=True`，映射到 `CoreWebView2CreationProperties.IsInPrivateModeEnabled`，此时扩展内容脚本静默不注入。`storage_path` 与 `WEBVIEW2_RUNTIME_PATH` 等环境级参数的源码落点见 [`__init__.py`](../../pywebview/webview/__init__.py) 与 [`webview2core.py`](../../pywebview/webview/platforms/webview2core.py) 的 `_build_browser_args`。winui3 后端依赖 `pywebview[winui3]` extra 与 Windows App Runtime 2.x，未实机运行。
