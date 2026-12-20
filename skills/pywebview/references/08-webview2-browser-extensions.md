# WebView2 浏览器扩展 API（源码级研读）

> 本文研读 WebView2 的**原生浏览器扩展**能力（`CoreWebView2Profile` 的扩展管理 API + 环境开关 `AreBrowserExtensionsEnabled`），聚焦官方文档 [Browser extensions 节](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md) 只列 API 清单、不讲**调用链、默认值、启用时机、与 pywebview 的关系**的空白。
> **一手证据来源**：① 随 pywebview 分发的 `Microsoft.Web.WebView2.Core.dll`（本机版本 1.0.4370.26），用 pythonnet 反射读取 CLR 元数据——这是 API 的真实签名与默认值，比网页可靠；② 本地 WebView2 官方文档快照的 `overview-features-apis.md` 与 6 篇 release-notes（扩展能力的引入与修复演进）。
> **与官方分工**：API 的权威参数说明与线上链接见 [官方文档 Browser extensions 节](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md) 与 [00 官方文档导航](00-official-docs-map.md)；本文不抄其清单，只记源码级研读结论与官方未覆盖的落地判断。

## 一、能力定位：这是什么、与 pywebview 的关系

浏览器扩展（Browser extension）是能被 WebView2 加载的 **Microsoft Edge 扩展**——一段打包好的小应用，用 WebExtension manifest 声明，可注入脚本、改页面、拦请求。它和 [median-browser 对照解读](../examples/解读/09-median-browser.md) 里的「油猴脚本（GM API）」是**两条不同的扩展路线**：

| 维度 | 原生浏览器扩展（本文） | 油猴脚本（median-browser 自研） |
|---|---|---|
| 加载方 | WebView2 引擎原生（`Profile.AddBrowserExtensionAsync`） | 应用自己注入 JS（`AddScriptToExecuteOnDocumentCreated` 等价） |
| 能力来源 | Edge 扩展生态、manifest 权限 | GM API 子集 + 宿主桥 |
| pywebview 支持 | **不支持**（见 §五） | 可自行用 `evaluate_js` 实现（解读 09 已实测） |

**结论先行**：pywebview 6.2.1 既没有把这套 API 暴露成 Python 接口，其环境创建路径也没有设置开关（§五给源码证据），所以**在 pywebview 里"原生加载 Edge 扩展"这条路当前是封死的**；本文的价值是让读者理解这套底层能力、知道它在 Windows/WebView2 原生宿主里怎么用，以及判断何时该用油猴脚本路线替代。

## 二、接口全景（Core.dll 反射实证）

以下全部来自对 `Microsoft.Web.WebView2.Core.dll` 1.0.4370.26 的 CLR 反射，是编译进程序集的真实签名。

### 2.1 环境开关：`CoreWebView2EnvironmentOptions.AreBrowserExtensionsEnabled`

```
属性：Boolean AreBrowserExtensionsEnabled   （CoreWebView2EnvironmentOptions）
默认值：False                              ← 反射实例化新对象读出的真实初始值
可写：是（set 后读回 True）
```

- **默认 FALSE** 是关键：不显式打开，后面所有扩展 API 都不起作用。这与同类的 `EnableTrackingPrevention` 默认值 **True** 形成对照——微软对扩展默认关闭、对跟踪防护默认开启。
- 该文件里其它布尔属性默认值一并实测：`AllowSingleSignOnUsingOSPrimaryAccount=False`、`ExclusiveUserDataFolderAccess=False`、`IsCustomCrashReportingEnabled=False`、`EnableTrackingPrevention=True`、`AreBrowserExtensionsEnabled=False`。
- **Win32/C++ 对应**：`ICoreWebView2EnvironmentOptions6::get_/put_AreBrowserExtensionsEnabled`（[官方 API 参考](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md) 2019-2020 行列出）。注意历史上这个开关先在 `ICoreWebView2ExperimentalEnvironmentOptions`（SDK 1.0.1988 prerelease）里，1.0.2194 prerelease 才进正式的 `ICoreWebView2EnvironmentOptions6`（release-notes 有据，见 §四）。
- **.NET 对应**：`CoreWebView2EnvironmentOptions.AreBrowserExtensionsEnabled`；**WinRT** 同名的 `CoreWebView2EnvironmentOptions` 属性（1.0.2526 prerelease 修过"WinRT 投影里缺失该 API"的 bug）。

### 2.2 扩展管理：`CoreWebView2Profile`

```
CoreWebView2.Profile  →  CoreWebView2Profile 属性（拿到 Profile 才能管扩展）

Task<CoreWebView2BrowserExtension> AddBrowserExtensionAsync(String extensionFolderPath)
Task<IReadOnlyList<CoreWebView2BrowserExtension>> GetBrowserExtensionsAsync()
```

- `AddBrowserExtensionAsync(extensionFolderPath)`：入参是**扩展文件夹路径**（已解包的扩展目录，不是 .crx/.zip 文件），返回新加载的扩展对象。
- `GetBrowserExtensionsAsync()`：列出当前 Profile 已加载的全部扩展。
- 这两个方法只在 `CoreWebView2Profile` 上，不在 `CoreWebView2` 本身——**必须先 `webview.Profile` 拿到 Profile**。

### 2.3 扩展对象：`CoreWebView2BrowserExtension`

```
属性：String Id、Boolean IsEnabled、String Name
方法：Task RemoveAsync()
      Task EnableAsync(Boolean IsEnabled)     ← 注意：带 bool 参数
```

**纠偏点**：常见写法把启用/停用记成 `EnableAsync()` / `DisableAsync()` 两个无参方法——**DLL 里不是这样**。真实情况只有一个 `EnableAsync(Boolean)`，用 `True` 启用、`False` 停用；**没有 `DisableAsync()`**（反射确认：无 `isable` 命名的方法）。这是从源码读出来、网页概述容易漏掉的细节。

- `Id`：扩展唯一标识；`Name`：扩展名；`IsEnabled`：当前是否启用（读属性即可，不必调 API 查）。
- `RemoveAsync()`：移除（卸载）该扩展，与 `EnableAsync(False)` 不同——后者只停用、保留在 Profile 里。

## 三、完整调用链（从环境到扩展）

把§二的接口按真实时序串起来，这是官方 API 清单没给的"怎么用"：

```
1. 创建环境时构造 CoreWebView2EnvironmentOptions
   opts.AreBrowserExtensionsEnabled = True        ← 默认 False，必须先开
2. 用该 options 创建 CoreWebView2Environment
   CreateCoreWebView2EnvironmentWithOptions(..., opts, ...)
3. 环境创建 CoreWebView2Controller / CoreWebView2
4. webview.Profile 拿到 CoreWebView2Profile
5. profile.AddBrowserExtensionAsync(folderPath)  ← 加载扩展目录
   → CoreWebView2BrowserExtension ext
6. ext.IsEnabled / ext.Id / ext.Name 读状态
   需要停用/再启用：ext.EnableAsync(False/True)
   需要卸载：ext.RemoveAsync()
   列出全部：profile.GetBrowserExtensionsAsync()
```

**反向约束**：步骤 1 必须在环境创建**之前**设置开关——`AreBrowserExtensionsEnabled` 是环境级选项，环境一旦创建就改不了；事后调 `AddBrowserExtensionAsync` 而开关还是默认 False，扩展不会真正生效。这是"默认 FALSE"最关键的落地含义。

## 四、演进史（release-notes 实证，判断版本门槛）

本地快照的 release-notes 记录了这套 API 的成熟过程，可用于判断最低版本要求：

| 版本 | 事件 | 出处 |
|---|---|---|
| SDK 1.0.1988 prerelease | 首次引入"Support for browser extensions in WebView2"，Win32 侧在 `ICoreWebView2ExperimentalEnvironmentOptions`（实验接口） | `release-notes/sdk/1-0-1988-prerelease.md:140` |
| SDK 1.0.2194 prerelease | 开关进入正式接口 `ICoreWebView2EnvironmentOptions6` | `release-notes/sdk/1-0-2194-prerelease.md:70` |
| SDK 1.0.2526 prerelease | 修复 WinRT 投影缺失 `AreBrowserExtensionsEnabled` | `release-notes/sdk/1-0-2526-prerelease.md:202` |
| Runtime 134 / 135 | 修复"用 `AddBrowserExtensionAsync` 后扩展不再被禁用，与开发者模式无关"（issue #5113） | `release-notes/runtime/134.md:21`、`135.md:33` |

**判断**：要用稳定的非实验接口，SDK 至少 1.0.2194；要规避早期禁用行为 bug，Runtime 134/135 之后更稳。本机随 pywebview 的 Core.dll 是 1.0.4370，远超这些门槛，API 完整可用。

## 五、pywebview 侧的能力边界（源码证据）

**pywebview 6.2.1 无法原生加载 Edge 扩展**，这不是推测，是源码事实：

- `pywebview/webview/platforms/edgechromium.py:59-83` 的 `WinFormsEdgeChrome.__init__` 用 `CoreWebView2CreationProperties()` 创建环境，只设置了 `BrowserExecutableFolder`、`UserDataFolder`、`set_IsInPrivateModeEnabled`、`AdditionalBrowserArguments` 四项；
- 它**从未构造 `CoreWebView2EnvironmentOptions`**，更没有 `AreBrowserExtensionsEnabled` 的设置路径；`CoreWebView2CreationProperties` 也没有暴露这个开关；
- 因此即使用户拿到 `coreWebView2.Profile`，开关仍是默认 False，扩展不生效。

**可行的替代**：按 [median-browser 对照解读](../examples/解读/09-median-browser.md) 的油猴脚本路线，用 `evaluate_js` / `AddScriptToExecuteOnDocumentCreated` 等价手段注入自定义 JS，实现"改页面/拦请求/注入脚本"这类扩展常见诉求——这条路本机已实测可行，且不需要原生扩展开关。真要原生扩展，只能用 pywebview 之外的 WebView2 原生宿主（C++/C#/Rust webview2-com），那是另一条技术栈，本技能不展开。

## 六、什么时候用哪条路（决策要点）

1. **只是注入脚本/改 DOM/拦内容**：用 pywebview 的 `evaluate_js` + 油猴脚本机制（解读 09 已实测），不必也不无法上原生扩展。
2. **必须用现成 Edge 扩展（如广告插件、特定 WebExtension）**：pywebview 现状做不到，需要在原生 WebView2 宿主里按 §三调用链实现，或评估该扩展能否用 JS 注入等价替代。
3. **自定义 WebView2 宿主且要用扩展**：牢记 §三反向约束——开关在环境创建前设为 True；否则 AddBrowserExtensionAsync 静默无效。
4. **版本选择**：SDK ≥ 1.0.2194 用正式 `ICoreWebView2EnvironmentOptions6`，Runtime ≥ 134/135 规避早期禁用 bug。

## 七、官方与源码依据索引

- API 清单与线上链接：[WebView2 官方文档 Browser extensions 节](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md)（第 1961 行起）；[00 官方文档导航](00-official-docs-map.md)
- 演进：本地 `release-notes/sdk/1-0-1988-prerelease.md`、`1-0-2194-prerelease.md`、`1-0-2526-prerelease.md`、`release-notes/runtime/134.md`、`135.md`
- 签名与默认值：`pywebview/webview/lib/Microsoft.Web.WebView2.Core.dll`（版本 1.0.4370.26），CLR 反射读取
- pywebview 环境创建边界：`pywebview/webview/platforms/edgechromium.py:59-83`
