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
| pywebview 支持 | **未封装**；winui3 后端有 options 接入点可打通（见 §五），edgechromium 后端无 | 可自行用 `evaluate_js` 实现（解读 09 已实测） |

**结论先行**：pywebview 6.2.1 没有把这套 API 暴露成 Python 接口，但源码里留了接入点——`winui3` 后端构造了 `CoreWebView2EnvironmentOptions`，是打开扩展开关的天然位置（§五给源码证据与实测陷阱）；`edgechromium` 后端则无此入口。本文的价值是让读者理解这套底层能力、掌握在两个后端里各自的接入方式，以及判断何时该用油猴脚本路线替代。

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
| SDK 1.0.1988 prerelease | 首次引入"Support for browser extensions in WebView2"，Win32 侧在 `ICoreWebView2ExperimentalEnvironmentOptions`（实验接口） | `release-notes/sdk/1-0-1988-prerelease.md` |
| SDK 1.0.2194 prerelease | 开关进入正式接口 `ICoreWebView2EnvironmentOptions6` | `release-notes/sdk/1-0-2194-prerelease.md` |
| SDK 1.0.2526 prerelease | 修复 WinRT 投影缺失 `AreBrowserExtensionsEnabled` | `release-notes/sdk/1-0-2526-prerelease.md` |
| Runtime 134 / 135 | 修复"用 `AddBrowserExtensionAsync` 后扩展不再被禁用，与开发者模式无关"（issue #5113） | `release-notes/runtime/134.md`、`135.md` |

**判断**：要用稳定的非实验接口，SDK 至少 1.0.2194；要规避早期禁用行为 bug，Runtime 134/135 之后更稳。本机随 pywebview 的 Core.dll 是 1.0.4370，远超这些门槛，API 完整可用。

## 五、pywebview 源码里的接入点（两个后端、两种局面）

pywebview 6.2.1 的 Windows 有两个 WebView2 后端，**对扩展开关的支持完全不同**——这是读 `pywebview/webview/platforms/` 源码得出的结论，不能一概说"pywebview 做不到"：

| 后端 | 环境创建方式 | `CoreWebView2EnvironmentOptions` | 扩展开关接入点 |
|---|---|---|---|
| `edgechromium.py`（`WinFormsEdgeChrome.__init__`） | `CoreWebView2CreationProperties()` | **不构造** | 无——该类只设 BrowserExecutableFolder/UserDataFolder/IsInPrivateMode/AdditionalBrowserArguments，没有 options 入口 |
| `winui3.py`（`WinUI3WebView` 创建 WebView2 处） | `CoreWebView2Environment.create_with_options_async(browserExecutableFolder, userDataFolder, env_options)` | **构造了**（`env_options`） | **有**——`env_options` 这个对象就是设置 `AreBrowserExtensionsEnabled` 的天然位置 |

`winui3.py` 的真实源码（按符号定位）：

```python
env_options = CoreWebView2EnvironmentOptions()
env_options.additional_browser_arguments = self._build_browser_args()
...
env_op = CoreWebView2Environment.create_with_options_async(
    runtime_path or '', cache_dir, env_options
)
```

`CoreWebView2EnvironmentOptions` 从 `Microsoft.Web.WebView2.Core` 导入（`winui3.py` 的 import 段），而该程序集就是 §一~§四研读的 `Core.dll`——**所以 winui3 后端天然具备打开扩展开关的条件**：在 `create_with_options_async` 之前对 `env_options` 设 `AreBrowserExtensionsEnabled = True` 即可。

### pythonnet 属性写入陷阱（本机实测，最容易踩）

对 pythonnet 3.2.1 + Core.dll 1.0.4370.26 实测三种写法：

```python
o = CoreWebView2EnvironmentOptions()
# 正确：CamelCase 属性赋值 或 set_ 方法 —— 真正写到 .NET 属性
o.AreBrowserExtensionsEnabled = True       # get() 读回 True ✓
o.set_AreBrowserExtensionsEnabled(True)    # get() 读回 True ✓

# 错误：snake_case —— 被 pythonnet 当成 Python 侧属性吞掉，.NET 属性仍是默认 False
o.are_browser_extensions_enabled = True    # o.AreBrowserExtensionsEnabled 仍 False ✗
```

**关键**：`winui3.py` 的 `env_options.additional_browser_arguments`（snake_case）能生效，是那个属性的个案映射；**不能类推**到 `AreBrowserExtensionsEnabled`——用 snake_case 写它，自以为开了开关，实际 .NET 属性还是默认 False，`AddBrowserExtensionAsync` 静默无效。必须用 CamelCase `AreBrowserExtensionsEnabled` 或 `set_AreBrowserExtensionsEnabled`。

### 可落地的拓展路径

- **走 winui3 后端**（`webview.start(gui='winui3')`，Windows 可用）：在 `winui3.py` 的 `env_options` 上按上面的正确写法设 `AreBrowserExtensionsEnabled=True`，再在 `CoreWebView2InitializationCompleted` 之后 `webview.Profile.AddBrowserExtensionAsync(folder)`——这是在本技能栈内打通原生扩展的可行路径（需改 pywebview 源码或 monkey-patch 其平台模块）。
- **走 edgechromium 后端**：无 options 入口，需用 `CoreWebView2CreationProperties` 之外的方式重建环境，或改走 winui3。
- **不改源码的替代**：按 [median-browser 对照解读](../examples/解读/09-median-browser.md) 的油猴脚本路线，用 `evaluate_js` / `AddScriptToExecuteOnDocumentCreated` 等价手段注入自定义 JS，实现"改页面/拦请求/注入脚本"等扩展常见诉求——本机已实测可行，不需碰环境开关。

## 六、什么时候用哪条路（决策要点）

1. **只是注入脚本/改 DOM/拦内容**：用 `evaluate_js` + 油猴脚本机制（解读 09 已实测），最省事、跨后端通用。
2. **必须用现成 Edge 扩展**：走 winui3 后端 + §五的可落地路径（CamelCase 开开关 + Profile.AddBrowserExtensionAsync）；edgechromium 后端没有 options 入口。
3. **开关写法**：务必 CamelCase `AreBrowserExtensionsEnabled=True` 或 `set_AreBrowserExtensionsEnabled(True)`，别用 snake_case（pythonnet 吞掉，.NET 属性仍 False）。
4. **反向约束**：开关在环境创建**之前**设（`create_with_options_async` 之前），否则 AddBrowserExtensionAsync 静默无效。
5. **版本选择**：SDK ≥ 1.0.2194 用正式 `ICoreWebView2EnvironmentOptions6`，Runtime ≥ 134/135 规避早期禁用 bug。

## 七、官方与源码依据索引

- API 清单与线上链接：[WebView2 官方文档 Browser extensions 节](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md)（Browser extensions 小节）；[00 官方文档导航](00-official-docs-map.md)
- 演进：本地 `release-notes/sdk/1-0-1988-prerelease.md`、`1-0-2194-prerelease.md`、`1-0-2526-prerelease.md`、`release-notes/runtime/134.md`、`135.md`
- 签名与默认值：`pywebview/webview/lib/Microsoft.Web.WebView2.Core.dll`（版本 1.0.4370.26），CLR 反射读取
- pywebview 环境创建两条路径：`pywebview/webview/platforms/edgechromium.py` 的 `WinFormsEdgeChrome.__init__`（CreationProperties，无 options）、`pywebview/webview/platforms/winui3.py` 的 `create_with_options_async` 调用处（有 options 接入点）；pythonnet 属性写法陷阱见 §五实测
