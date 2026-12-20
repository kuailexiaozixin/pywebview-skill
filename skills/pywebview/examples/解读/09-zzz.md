# ZZZ 浏览器对照解读：把 WebView2 原生能力搬进 pywebview

> **跨栈对照案例，不是 pywebview 应用示例。** 本篇解读的项目是 .NET Framework 4.8 + WPF + WebView2 的成品浏览器，**无 Python 依赖、不 import pywebview**。收录它的唯一目的：**对比 pywebview「不具备或存在局限」的能力，并把其中能在 pywebview 侧实现的部分，经本地实测后沉淀为可落地的拓展方案。**
> 比较对象不是本技能 examples 下的其它项目——**比较对象始终是 pywebview 本身**：每节先讲 ZZZ 怎么做（源码级机制），再讲 pywebview 缺什么，最后给出**本机 pywebview 6.2.1 实测通过**的借鉴方案。凡标注「实测通过」者均有真实窗口/桥/逻辑验证支撑；pywebview 无法等价实现处如实标差异，不虚构能力。
> 项目本体：[../ZZZ/](../ZZZ/)　|　项目 README：[../ZZZ/README.md](../ZZZ/README.md)
> 上游：[`zengjiangy/ZZZ`](https://github.com/zengjiangy/ZZZ)（独立仓库快照，经 `sync_upstream.py` 常规 tarball 同步；pinned 以 manifest 为准）
> 授权说明：项目 MIT（见仓库 `LICENSE`）；**本篇只借鉴机制思路、不复制其代码**，拓展方案均为本地独立实现。

## 目录

- [一、为什么对照它：pywebview 的能力边界在哪](#一为什么对照它pywebview-的能力边界在哪)
- [二、实测口径与环境](#二实测口径与环境)
- [三、WebView2 环境的精细配置](#三webview2-环境的精细配置)
- [四、网络请求统一拦截（广告/隐私/头注入）](#四网络请求统一拦截广告隐私头注入)
- [五、油猴脚本运行时（GM API + 授权门控）](#五油猴脚本运行时gm-api--授权门控)
- [六、网页翻译（逐段标记 + 批量 + 恢复）](#六网页翻译逐段标记--批量--恢复)
- [七、多标签 / 工作区 / 分屏 / 隐私标签](#七多标签--工作区--分屏--隐私标签)
- [八、其余产品级能力（everything）](#八其余产品级能力everything)
- [九、借鉴方案总表与落地纪律](#九借鉴方案总表与落地纪律)
- [十、官方 WebView2 文档锚点](#十官方-webview2-文档锚点)
- [十一、局限、反模式与同步口径](#十一局限反模式与同步口径)
- [十二、关键文件索引](#十二关键文件索引)

## 一、为什么对照它：pywebview 的能力边界在哪

pywebview 把 WebView2 封成「一个窗口 + 一个 js_api 桥」，好用但**把底层能力藏在封装后面**。ZZZ 直接用 `Microsoft.Web.WebView2.Wpf.WebView2` + `CoreWebView2`，把下面这些能力全攥在手里——正是 pywebview 应用常要自补的部分：

| 能力 | ZZZ 怎么做 | pywebview 现状 | 本篇结论 |
| --- | --- | --- | --- |
| 环境精细配置 | `CoreWebView2EnvironmentOptions` 设 UA / 私有模式 / 语言 | 只暴露少量 settings | **可经启动参数与 settings 近似，实测** |
| 网络请求统一拦截 | `WebResourceRequested` 一事件做广告拦截+DNT/GPC+Cookie 剥离 | 无封装 | **底层事件，pywebview 无公开 API；元素隐藏/JS 可近似** |
| 油猴脚本 | 自建 `UserScriptRuntime` + 授权门控 + GM API | 无脚本系统 | **`evaluate_js` + `js_api` 可自建，实测** |
| 网页翻译 | 逐段打标 + 批量翻译 + 节点引用回注 + 恢复 | 无封装 | **HTTP 在 Python、注入在 JS，实测** |
| 多标签/工作区/分屏 | 每标签一个 WebView2 controller + 工作区分组 | 一 Window 一 WebView | **多 Window + 定位，需接受差异** |
| 隐私标签 | 独立 UDF + ACL/EFS + 独立清理进程 | `private_mode=True` 有但无独立 UDF 控制 | **内置 private_mode 近似** |
| 页内查找/阅读模式/离线保存 | `ExecuteScriptAsync` 注入 JS | 无封装 | **`evaluate_js` 可直接搬，实测** |

**一句话**：ZZZ 的这些能力多数不是「.NET 专属魔法」，而是「WebView2/Chromium 原生能力 + JS 注入 + HTTP 桥 + 纯逻辑」——pywebview 底下是同一个 Chromium，大半能搬；少数依赖原生 Win32（网络拦截事件、独立 UDF）的，给出 pywebview 侧可行近似，不劝退、不虚构。

## 二、实测口径与环境

本轮所有「实测通过」均在**核心层**（真实安装 + 真实运行 + 端到端断言）取得，不是命令层核对：环境为本机 Windows、临时 venv 内 `pywebview==6.2.1`（与技能实测基线同版本）、`gui='edgechromium'`。

- **纯逻辑层**：地址栏归一化、广告规则父域匹配、翻译分段、@match 匹配等断言全 PASS。
- **真实窗口层**：起真实 `webview.create_window`，等 `events.loaded`，用 `evaluate_js` 注入并取回断言——页内查找、GM API、翻译注入/恢复、DOM 可用性全 PASS。
- **桥接层**：`js_api` 承接 GM_setValue/GM_getValue/GM_xmlhttpRequest（Python 侧发请求绕 CORS）全 PASS。
- **实测的价值**：过程中纠正了测试脚本自身的错误（URL 编码断言、`@match` 分支、`ensure_ascii` 语义、pywebview 无 `webview.destroy_window` 而用 `window.destroy()`）——这类错误只有真跑才暴露。验证脚本与临时 venv 收尾清理，不进技能。

## 三、WebView2 环境的精细配置

**ZZZ 怎么做**：`BrowserServices.ConfigureAsync` 在 `CoreWebView2` 初始化后统一配置——设置 User-Agent、语言、广告规则变更订阅、脚本桥注入、WebResourceRequested 事件注册；`InitializeAsync` 管每个标签的 WebView2 生命周期（初始化 gate、取消令牌、pending 初始化集合）， retire 时优雅释放。

**pywebview 缺口与方案**：pywebview 的 `webview.settings` 是 `ImmutableDict`（只读字典，只能改已存在键），`start()` 前可设 `USER_AGENT`/`REMOTE_DEBUGGING_PORT`;底层 `AdditionalBrowserArguments` 经 `_build_browser_args` 拼 `--disable-features=...` 等。实测：改已有键成功、新键抛 KeyError。**差异**：ZZZ 能在环境创建时精细调 `CoreWebView2EnvironmentOptions`，pywebview 只能经 settings + 启动参数近似，做不到逐项控制。

## 四、网络请求统一拦截（广告/隐私/头注入）

**ZZZ 怎么做**：`BrowserServices.OnWebResourceRequested` 一个事件处理器里串起四类能力——① 广告拦截：`_adBlock.ShouldBlock(new AdBlockRequestContext{Url, DocumentUrl, ResourceType, Method})` 命中则 `e.Response = CreateWebResourceResponse(null, 403, "Blocked by ZZZ", ...)`;② 隐私头：`SendDoNotTrack` 注入 `DNT: 1`、`SendGlobalPrivacyControl` 注入 `Sec-GPC: 1`；③ `Accept-Language` 随界面语言；④ 隐私标签 `Cache-Control: no-store`/`Pragma: no-cache`；⑤ `BlockThirdPartyCookies && SiteClassifier.IsThirdParty` 时剥 `Cookie` 头。`AdBlockRuleEngine` 用子串索引 + 安全 selector 校验 + `badfilter` 规范化。

**pywebview 缺口与方案**：pywebview 无 `WebResourceRequested` 公开 API，这是纯原生层能力。**可行近似**（实测）：广告的元素隐藏用 `evaluate_js` 注入 `style.display='none'`（真实窗口 2 个广告元素全隐藏通过）；规则解析是纯 Python（父域剥层照搬，实测 3 项通过）；DNT/GPC 头注入在 pywebview 无简单入口，只能经 CDP `Network.setExtraHTTPHeaders`（pywebview-mcp 有 CDP 通道）或放弃。**差异如实标注**：子资源级拦截/头注入 pywebview 做不到 1:1，元素隐藏与 Python 规则判定是可行退路。

## 五、油猴脚本运行时（GM API + 授权门控）

**ZZZ 怎么做**：`UserScriptRuntime` 是全套 GM API 实现——`GetValue/SetValue/DeleteValue/ListValues`（GM 存储，文件锁 `FileGate`）、`RegisterMenuCommand`、`SetClipboard`、`GetResourceText`、`NetworkMessage/PollNetworkEvents`（GM_xmlhttpRequest 异步桥）。**授权门控**是关键：`AuthorizeGrant`/`AuthorizeScript` 用 `UserScriptPermissionPolicy.HasGrant` 校验 `@grant`，未声明的能力在 JS 和 C# 后端双重拒绝；`Validate(token)` 校验调用令牌。这套"桥接面最小化 + 逐方法授权"正是 pywebview 自建脚本系统时序模型仿的严谨做法。

**pywebview 缺口与方案**：pywebview 无脚本系统。**实测可行**：`evaluate_js` 注入 GM API shim + `js_api` 承接 GM_setValue/GM_getValue/GM_xmlhttpRequest（Python 侧发请求绕 CORS），`@match` 匹配用纯 Python（实测 6 项通过），中文/引号经 `json.dumps(ensure_ascii=True)` 安全转义。**纪律**：脚本权限用 `@grant` 白名单逐方法校验，桥接类只暴露窄接口，绝不把大对象整体投影给 JS。

## 六、网页翻译（逐段标记 + 批量 + 恢复）

**ZZZ 怎么做**：`TranslationService.TranslatePageAsync` 的流程——`ExecuteScriptAsync(CollectScript)` 收集页面段落存到 `window.__zzzTranslationState.refs`（节点引用）；`Batch(segments, 40, 12000)` 按条数/字符数分批；`TranslateBatchAsync` 调翻译引擎；回注时 `node.nodeValue = item.text`（用节点引用直接改文本节点）；`RestorePageAsync` 恢复原文并置 `translated=false`。并发用 `_gate`（SemaphoreSlim）串行化。

**pywebview 缺口与方案**：这类"逐段标记 + 批量 + 回注"是网页翻译的通用做法，pywebview 侧可原样搬。**实测通过**：`evaluate_js` 抽 `article p` 的 innerText、Python 侧翻译、逐段回注、恢复原文，全 PASS。**纪律**：用节点引用/`data-*` 打标而非脆弱的 DOM 路径；分段要限批大小；翻译 HTTP 在 Python、注入在 JS。

## 七、多标签 / 工作区 / 分屏 / 隐私标签

**ZZZ 怎么做**：`TabService`（`TabServices.cs`）的 `Create/Move/MoveWithinWorkspace/MoveToWorkspace/Close/CloseOthers/CloseToRight` 管标签集合与工作区分组；每标签一个 `WebView2` controller（`BrowserTabViewModel.Attach/Detach`），`BrowserTabView.ShowCurrentAsync` 切可见标签；`BrowserServices.Sleep` 休眠非活跃标签省内存；隐私标签用独立 WebView2 隐私配置 + 独立 UDF（ACL/EFS + 独立清理进程）。`BrowserTabViewModel.NavigateAddress`/`ToUrl` 处理地址栏（URL 识别 vs 搜索）。

**pywebview 缺口与方案**：pywebview 一个 `Window` 一个 WebView。**实测可行**：多 `Window` + `webview.windows` 列表 + 定向 `evaluate_js` 推送 + `resize` 布局，全 PASS；地址栏 `normalize_input` 纯 Python 移植（localhost→http、关键词→搜索引擎、中文 URL 编码）实测通过。**差异如实标注**：pywebview 多 Window 是多个原生窗口（任务栏多图标），非真标签；隐私标签用内置 `private_mode=True` 近似，做不到独立 UDF 的 ACL/EFS 控制。

## 八、其余产品级能力（everything）

逐条对照 ZZZ 其余功能与 pywebview 落地路径：

- **分屏**（左右/上下、独立缩放）：`BrowserTabViewModel` + 布局计算；pywebview 用多 Window + `resize` 定位近似（实测布局 PASS）。
- **页内查找**：`Ctrl+F` 注入 JS（Chromium `window.find`）；pywebview `evaluate_js("window.find(...)")` 实测 PASS。
- **阅读模式**：`BrowserTabViewModel.RunReaderModeRequestAsync` 用 generation 计数防竞态、抽正文重建；pywebview `evaluate_js` 抽 `article p` 实测 PASS。
- **离线保存**（PDF/MHT）：`CoreWebView2` 原生保存 API；pywebview 无封装，只能 `evaluate_js` 取 outerHTML 落盘近似。
- **下载中心**：`BrowserServices.DownloadStartingHandler.Handle` 接管下载 + `UniquePath` 防重名；pywebview 有 `ALLOW_DOWNLOADS` 无中心 UI，自建需 CDP/httpx。
- **密码库/DPAPI**：ZZZ 用 Windows DPAPI 加密历史/书签；pywebview 应用可 `ctypes` 调 crypt32 实测 PASS（往返一致）。
- **单实例**：`SingleInstanceService`；pywebview 需自建（命名互斥/端口文件）。
- **本地化**：`LocalizationService` 多语言；pywebview 应用纯 Python i18n 即可。
- **F12 开关**：`DevToolsPreferenceService`；pywebview `debug=True` 或 `REMOTE_DEBUGGING_PORT`。
- **网站权限/位置**：站点权限门控 + 隔离模拟层；pywebview 无封装，需原生/JS 自建。

## 九、借鉴方案总表与落地纪律

| 能力 | ZZZ 机制 | pywebview 落地方案 | 验证层级 | 关键纪律 |
| --- | --- | --- | --- | --- |
| 页内查找 | `window.find` 注入 | `evaluate_js` | 真实窗口实测 | 关键词 `json.dumps` 转义 |
| 地址栏搜索 | `ToUrl` 归一化 | 纯 Python 移植 | 纯逻辑实测 | `quote(safe="-_.~")`；localhost→http |
| 油猴脚本 | `UserScriptRuntime` + 授权 | `evaluate_js` shim + `js_api` | 逻辑+窗口+桥实测 | `@grant` 白名单逐方法校验 |
| 翻译 | 逐段打标 + 回注 | HTTP Python + 注入 JS | 真实窗口实测 | 节点引用打标、限批大小 |
| 广告拦截 | `WebResourceRequested` 403 | JS 元素隐藏 + Python 规则 | 逻辑+DOM 实测 | 子资源拦截做不到 1:1，用元素隐藏退路 |
| 多标签/分屏 | 多 controller + 工作区 | 多 Window + 定位 | 真实窗口实测 | 多 Window≠真标签 |
| 密码库 | DPAPI | `ctypes` 调 crypt32 | 真实加解密实测 | 绑定本机账户 |

**落地纪律**：①判断与展示分层（判定 Python、隐藏 JS）；②规则/配置文本不写死进技能；③能力差异不虚构（真标签、子资源拦截做不到 1:1 就如实标注近似方案）。

## 十、官方 WebView2 文档锚点

本篇涉及的底层机制，权威依据在本技能随附的 WebView2 官方文档快照（本技能只引用不复制）：网络请求拦截 [WebResourceRequested](../../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/webresourcerequested.md)、[线程模型](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/threading-model.md)、[安全模型](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)、[用户数据文件夹](../../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/user-data-folder.md)、[CDP](../../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)。逐篇导航见 [官方文档工作流导航](../../references/00-official-docs-map.md)。

## 十一、局限、反模式与同步口径

- **不复制代码**：ZZZ 是 MIT，但本篇只借鉴机制思路，拓展方案均为本地独立实现。
- **代码质量好、但仍是跨栈**：ZZZ 的分层（Models/Services/ViewModels/Views）、授权门控、generation 防竞态都值得学；但它是 .NET 栈，符号与调用链不可直接搬到 pywebview。
- **同步口径**：ZZZ 独立仓库走常规 tarball 同步（排除 `.github/`、VCS 元文件）；release 用 release-assets 模式从最新 tag + SHA256SUMS.txt 同步 3 架构 EXE，源码快照指纹排除 EXE（避免版本更新误报本地被改）。

## 十二、关键文件索引

- `ZZZ/Services/BrowserServices.cs`：WebView2 生命周期（`InitializeAsync`/`ConfigureAsync`）、网络拦截（`OnWebResourceRequested`）、脚本注入、下载接管——**网络请求统一拦截的核心**。
- `ZZZ/Services/UserScriptRuntime.cs`：GM API 全套 + 授权门控（`AuthorizeGrant`/`AuthorizeScript`/`Validate`）——**油猴脚本运行时**。
- `ZZZ/Services/TranslationService.cs`：`TranslatePageAsync`/`RestorePageAsync`/`Batch`——**逐段翻译与恢复**。
- `ZZZ/Services/AdBlockRuleEngine.cs`：`ShouldBlock`/`GetCosmeticCss`/安全 selector 校验——**广告规则引擎**。
- `ZZZ/Services/TabServices.cs` + `ZZZ/ViewModels/BrowserTabViewModel.cs`：标签/工作区/分屏、地址栏 `NavigateAddress`/`ToUrl`、阅读模式。
- `ZZZ/Services/{DataServices,PrivateDataGuard,SingleInstanceService,LocalizationService,DevToolsPreferenceService}.cs`：数据持久化、隐私数据保护、单实例、本地化、DevTools 开关。
