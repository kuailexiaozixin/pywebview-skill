# ZZZ 浏览器深度解读：WebView2 原生能力与 pywebview 的边界对照

> **跨栈对照案例，不是 pywebview 应用示例。** 本篇解读的 ZZZ（zengjiangy/ZZZ）是 .NET Framework 4.8 + WPF + Microsoft WebView2 的成品浏览器，**无 Python 依赖、不 import pywebview**。收录它的唯一目的：**逐文件、逐机制地对照 pywebview「不具备或存在局限」的能力，把其中能在 pywebview 侧落地的部分经本地实测后沉淀为可借鉴方案。**
> 比较对象始终是 **pywebview 本身**，不是本技能其它示例：每节先讲 ZZZ 的源码级实现（真实类型/方法/调用链/机制），再讲 pywebview 缺什么，最后给出**本机 pywebview 6.2.1 实测通过**的借鉴方案或如实标注差异。凡「实测通过」均有真实窗口/桥/逻辑断言支撑；符号名与源码片段取自随附的 ZZZ 源码快照，不写易变的行号。
> 项目本体：[../ZZZ/](../ZZZ/)　|　项目 README：[../ZZZ/README.md](../ZZZ/README.md)　|　上游：`zengjiangy/ZZZ`（独立仓库常规 tarball 同步，MIT；Release 三架构 EXE，本技能只保留 x64）
> 授权说明：项目 MIT；**本篇只借鉴机制思路、不复制其代码**，拓展方案均为本地独立实现。

## 目录

- [一、架构总览与文件地图](#一架构总览与文件地图)
- [二、入口与生命周期层](#二入口与生命周期层)
- [三、配置与数据层](#三配置与数据层)
- [四、WebView2 服务层](#四webview2-服务层)
- [五、隐私与安全层](#五隐私与安全层)
- [六、油猴脚本运行时](#六油猴脚本运行时)
- [七、网页增强层（翻译/广告/暗色/UA/搜索联想）](#七网页增强层翻译广告暗色ua搜索联想)
- [八、视图模型层（标签/工作区/导航/命令）](#八视图模型层标签工作区导航命令)
- [九、视图层（窗口/页面/设置，源码级）](#九视图层窗口页面设置源码级)
- [十、下载与媒体](#十下载与媒体)
- [十一、构建、分发与测试](#十一构建分发与测试)
- [十二、功能全景对照 pywebview](#十二功能全景对照-pywebview)
- [十三、借鉴方案总表与落地纪律](#十三借鉴方案总表与落地纪律)
- [十四、官方 WebView2 文档锚点与同步口径](#十四官方-webview2-文档锚点与同步口径)

## 一、架构总览与文件地图

ZZZ 是教科书式的 MVVM 分层，全部逻辑在 `ZZZ/` 单个 C# 项目下（配套 `download-worker/` 辅助进程、`tests/` 测试）：

| 层 | 目录 / 文件 | 职责 |
|---|---|---|
| 入口 | `App.xaml.cs`、`MainWindow.xaml.cs`、`AssemblyInfo.cs`、`GlobalUsings.cs` | 应用启动、单实例转发、主窗口交互（拖拽/分屏/快捷键/全屏）与关闭编排 |
| 配置 | `Configuration/AppSettings.cs`、`AppVersion.cs`、`BrowserActions.cs` | 设置模型（外观/UA/权限/下载/存储等）、版本与 UA 串、菜单/快捷键/手势目录 |
| 模型 | `Models/AdBlockModels.cs`、`BrowserModels.cs` | 广告规则/订阅/统计模型、标签/工作区/用户脚本/下载项/权限等数据模型 |
| 服务 | `Services/*.cs`（下详） | WebView2 生命周期、广告、脚本、翻译、数据、隐私、favicon、媒体、单实例、本地化等 |
| 视图模型 | `ViewModels/MainViewModel.cs`、`BrowserTabViewModel.cs` | 全局标签/工作区/会话状态、单标签导航/阅读模式/翻译/脚本菜单 |
| 视图 | `Views/*.xaml.cs` | 标签视图、起始页、资料库、设置、下载、任务管理器、位置请求、条款、广告元素选取、隐私清理等窗口 |
| 本地化 | `Resources/Languages/Strings.*.xaml`（10 语言） | 界面字符串字典：`Strings.en-US.xaml` 为基座 + 逐语言覆盖，`LocalizationService` 运行时切换 |
| 资源 | `Resources/public_suffix_list.dat`（333KB 内嵌） | 完整 Public Suffix List，`SiteClassifier` 离线解析，第三方判定零网络依赖 |
| 构建 | `ZZZ.csproj` + `FodyWeavers.xml` + `app.manifest` + `ZZZ.sln` | Costura 单 EXE、三架构 WebView2Loader 条件内嵌、PerMonitorV2 DPI + asInvoker |
| 分发 | `download-worker/`（Cloudflare Worker + R2，独立 TS 项目） | 上游 EXE 的自动更新分发端点：`/latest/<arch>` 重定向 + 版本化对象流式附件，与主程序零耦合 |
| 测试 | `tests/ZZZ.BoundaryTests/Program.cs`（单文件 600+ 行断言） | PSL 判定、会话快照排除、标签生命周期、脚本 metadata 解析的边界实证 |
| 产物 | `ZZZ-v2.3.3-win-x64.exe`（本技能仅留 x64）、`CHANGELOG.md`、多语言 README、`THIRD-PARTY-NOTICES.md` | 可运行 EXE、版本史与上游文档 |

**核心设计取舍**（源码注释直陈）：
- **广告规则引擎刻意无副作用**——`AdBlockRuleEngine` 的注释写明只解析 WebView2 能强制执行的 ABP 网络/元素隐藏语法，不支持的 transforming/scriptlet 选项**忽略而非泛化执行**，避免误伤。
- **下载事件里绝不崩**——`DownloadService.Handle` 注释写明它运行在 WebView2 事件处理器内，错误的文件夹设置或不可写磁盘必须优雅降级、绝不崩溃应用。
- **隐私清理用独立进程而非 PowerShell**——`PrivateDataGuard` 把清理worker复制到独立目录、用 marker token 校验目标、清理完自删除。
- **代码健康度统计自包含**——`AboutInfoService` 读取应用版本、WebView2 运行时版本、存储位置、CPU/架构、本地浏览器指纹，供"关于"页展示。指纹是 `SHA-256(拼接串).截断 128bit`，前缀 `LOCAL-`，**从不外传**（源码注释直陈）；快照明确排除用户名/机器名/网络地址/序列号/自定义数据路径原值。
- **版本单一事实源**——`AppVersion.Current`（当前 `2.3.3`）是 UA 串（`UserAgentProduct = "ZZZ/" + Current`）、油猴 `GM_info` payload、关于页、`ZZZ.csproj` 的 `<Version>` 与 `app.manifest` 的 `assemblyIdentity version` 的唯一来源；`tests` 的版本漂移断言保证四处不脱钩。
- **单 EXE 分发 + 三架构 Loader**——`ZZZ.csproj` 经 `Costura.Fody` 把托管程序集打进单 EXE；`WebView2Loader.dll` 按 `PlatformTarget` 条件内嵌为 `ZZZ.Native.<arch>.WebView2Loader.dll`（x64/x86/arm64 三份），`NativeDependencyService.PrepareWebView2Loader`（`_prepared` 幂等）运行时按本机架构抽回。
- **测试以边界断言组织**——`tests/ZZZ.BoundaryTests` 是单文件断言集（非 xUnit）：`AssemblyInfo.cs` 里 `InternalsVisibleTo("ZZZ.BoundaryTests")` 打开内部可见性，逐条验证 PSL 多租户/多级后缀、schemeful 站点边界、会话快照排除规则、标签生命周期、工作区移动、脚本 metadata 解析。

## 二、入口与生命周期层

### 2.1 `App.xaml.cs` — 启动与退出（源码级）

`OnStartup` 是全应用的唯一启动编排入口，顺序严格：
1. `ShutdownMode = OnExplicitShutdown`——首启时条款窗是**唯一**窗口；若用默认 `OnLastWindowClose`，条款关窗（无论接受与否）会被 WPF 误判为"最后窗口"而提前杀进程。显式模式确保条款关后、主浏览器窗口创建前进程不死。
2. `PrivateDataGuard.TryRunCleanupWorkerAsync(e.Args)` 放**最前**：本 EXE 同时是隐私清理 worker 的载体（§5.1）——若被 `ZZZ.PrivateCleanup.exe` 副本以 `--zzz-private-cleanup-worker` 启动，它校验参数、等待父进程退出、删除隐私目录后 `Shutdown()` 返回，**不进正常启动路径**。这是"崩溃清理不依赖 PowerShell"在入口侧的闭环。
3. `CleanupStaleWorkerCopies()`：顺手清掉 `%LOCALAPPDATA%\ZZZ\CleanupWorkers\` 里残留的旧 worker 副本。
4. `AppPaths.Initialize()` + `new SingleInstanceService()`：数据目录解析（§3.2）+ 命名互斥判主。非主实例 `ForwardAsync(e.Args)` 把目标 URL 经命名管道推给主实例后退出（§2.3）。
5. `DevToolsPreferenceService.SuppressObsoleteWebHintBanner()`：静默改写 `WebView2/EBWebView/Default/Preferences` 的 JSON（`devtools.preferences` 两个 key：`edge-webhint-deprecation-migration-v1-done=true` / `webhint-auto-disable-banner-pending=false`），临时文件 + `File.Replace` 原子写 + 全 try/catch 吞异常——profile 被锁或格式变更**不能**阻止启动（源码注释直陈）。
6. `EventManager.RegisterClassHandler(typeof(Window), LoadedEvent, ...)`：全局拦截所有窗口 `Loaded`，统一套 `ThemeService.ApplyWindowChrome`（暗色 DWM 属性，§3.4）。
7. `Services = new AppServices(); await Services.InitializeAsync()`：冷启动只载首窗必要数据（§2.6）。
8. 条款版本检查：`Legal.AcceptedTermsVersion != TermsWindow.CurrentTermsVersion` 时弹模态，拒绝即 `Shutdown()`；接受后 `SaveAsync` 失败（只读/不可写数据目录）**不**让启动崩——内存态接受值仍允许本次运行继续（源码注释直陈）。
9. `MainViewModel(services, launchUrls)` + `MainWindow.Show()`；随后 `ShutdownMode` 切回 `OnMainWindowClose`。
10. `Dispatcher.BeginInvoke(..., ApplicationIdle)` 异步跑 `EnsureBackgroundInitializedAsync()`（§2.6 热载），不阻首帧。
11. `_singleInstance.StartListening(url => ...)`：主实例监听管道，后续实例推来 URL 就 `CreateTab` + 窗口非最小化时还原 + `Activate()`。

`Window_Loaded`（类级事件处理器）：所有 `Window` 的 `Loaded` 统一套 `ThemeService.ApplyWindowChrome`。
`OnExit`：`Services.Dispose()`（释放浏览器/广告/翻译）+ `_singleInstance.Dispose()`（释放互斥），配合 `MainWindow` 的 `_shutdownStarted/_shutdownComplete` 防重复关闭（§2.2）与 `AppServices.PrepareForShutdownAsync/CompleteShutdownAsync`（§2.6）收尾。

### 2.2 `MainWindow.xaml.cs` — 主窗口交互（源码级）

这是最重的入口文件（5 万+ 字节，全项目最重），集中处理原生窗口交互：
- **标签拖拽排序**：`TabsList_PreviewMouseLeftButtonDown`/`PreviewMouseDown`/`PreviewMouseMove`/`DragOver`/`Drop` 实现带平滑位移的实时拖拽；`_tabDragStart`/`_draggedTab`/`_dragSourceList` 记录拖拽上下文；`FindTabContainer` 从事件源向上定位标签容器；关闭按钮命中时（`IsInsideTabCloseButton`）抑制拖拽。
- **横向/垂直标签切换**：`ShowSelectedTab`（惰性建 `BrowserTabView` 填入 `TabContentHost`，`_tabViews` 缓存复用）、`TabsList_SelectionChanged`、`HorizontalTabsList_PreviewMouseWheel`（滚轮驱动 `ScrollViewer.ScrollToHorizontalOffset`，步长 `Delta*0.6`，`Handled=true` 吞事件）、垂直收缩态图标点击切换。
- **分屏**：`_splitTab` + `_splitVertical`（左右）+ `_splitOrientationManuallySet`（方向锁）；`CloseSplit` 在选中分屏标签或标签集合变化时触发；`Ctrl+Shift+W` 退出分屏。
- **查找**：`_findTab` 绑定当前查找所在标签，`CloseFind` 在标签移除时清理。
- **全屏**：`_isFullscreen` + F11 沉浸式；`_stateBeforeFullscreen`/`_styleBeforeFullscreen`/`_resizeBeforeFullscreen` 保存并还原三态（`WindowState`/`WindowStyle`/`ResizeMode`）。
- **地址栏自动隐藏**：`_autoHideMonitorTimer`（140ms `DispatcherTimer`）+ `_autoHideOutsideSinceUtc` 计时，鼠标移出阈值后隐藏地址栏。
- **搜索联想**：`_addressSuggestionCancellation`（`CancellationTokenSource`）取消上一次未完成的联想请求，新输入立即取消旧请求。
- **关闭编排**：`_shutdownStarted`/`_shutdownComplete` 双标志防重复关闭；`Window_SizeChanged` 响应尺寸变化；`DataContextChanged` 解绑旧 `MainViewModel`（`PropertyChanged`/`Tabs.CollectionChanged`/`Browser.KeyRequested` 三个事件）再绑新的。
- **光标取位**：`[DllImport("user32.dll")] GetCursorPos` + `NativePoint`（`[StructLayout(LayoutKind.Sequential)]`）——WPF `PointToScreen` 在某些场景精度不足，直接取系统光标。
- **工具栏菜单**：`_openToolbarMenus` 计数管理弹出菜单叠置。

**pywebview 对照**：pywebview 的 frameless 窗口要自己实现拖拽区（`.pywebview-drag-region`）、自绘标签栏（JS 渲染 + `js_api` 回传拖拽结果）、全屏切换（`window.toggle_fullscreen()`），但没有原生标签拖拽/分屏布局 API——只能用多 `Window` + `resize` 定位近似（实测布局 PASS）。差异如实标注。

### 2.3 `SingleInstanceService.cs` — 单实例（源码级）

- **主实例判定**：`new Mutex(true, @"Local\ZZZ.Browser.SingleInstance", out _ownsMutex)`，`_ownsMutex` 为 true 即主实例；`Local\` 前缀限定当前登录会话，跨 RDP/会话不互斥。
- **管道转发协议**：`StartListening(Action<string?> openUrl)` 起后台任务循环——主实例侧 `NamedPipeServerStream("ZZZ.Browser.CommandPipe", PipeDirection.In, maxSessions:4, Asynchronous)` 等连接，逐行 UTF-8 读：
  - 行 `== ActivateToken`（`"__ZZZ_ACTIVATE__"`）→ 仅激活窗口（无目标 URL）；
  - 否则 `NormalizeTarget(line)` 校验 http/https/file 绝对 URI 或本地文件路径，通过才 `openUrl(target)`；非法行丢弃。
  - `OperationCanceledException`/`ObjectDisposedException` 时 `break` 退出循环；`IOException` 静默重连。
- **客户端转发**（非主实例）：`ForwardAsync(arguments)`——`NormalizeTarget` 后若无目标则发 `ActivateToken`；`NamedPipeClientStream(.", "ZZZ.Browser.CommandPipe", Out, Asynchronous)` 连（750ms 超时），最多 4 次重试（每次 150ms 间隔），成功写完后直接返回（后续实例随后 `Shutdown()` 退出）；全程失败静默——主实例还没起来时不崩。
- `Dispose`：`_cancellation.Cancel()` 停管道循环 + 释放互斥。

**pywebview 对照**：无封装。近似方案：`win32event.CreateMutex`（等价命名互斥）+ `win32pipe` 做等价管道；或 UDP 端口占用检测（`socket.bind` 在 Windows 可用但跨重启不稳定，互斥更可靠）。后续实例的 `sys.argv` URL 经管道推给主实例、主实例 `evaluate_js` 打开新标签。

### 2.4 `Services/ShortcutRouter.cs` — 单一解析器的双通道快捷键路由（源码级）

WPF 的 `PreviewKeyDown` 与 WebView2 的 `PreviewKeyDown`（`OnWebViewPreviewKeyDown`）走**同一张**快捷键表，`ShortcutRouter` 是两边共用的唯一解析器：
- `TryResolve(settings, key, modifiers, out actionId, out tabNumber)`：遍历 `settings.Shortcuts`，每个 binding 的 `Gesture` 以 `;` 分多手势，逐个 `TryParseGesture`（`Ctrl+Shift+T` 风格）比对；含 `1-9` 的标签页切换手势单独走 `TryParseTabRange`（前缀修饰键 + `1-9` 通配），命中时 `TabNumberFromKey`（`D1–D9` 或 `NumPad1–NumPad9`）填 `tabNumber`。
- `TryCapture(key, modifiers, out gesture)`：录制模式合法性门——单独修饰键（Ctrl/Shift/Alt/Win/System）返回 false；F1–F24 无需修饰键即可录；其余必须至少一个修饰键。
- `FindDuplicateGesture(bindings)`：规范化展开（`1-9` 展开成 9 条 + 原串），`HashSet` 检重复，返回冲突的规范串（供设置窗口冲突高亮）。
- `IsValidConfiguration(bindings)`：每条手势必须能被 `TryParseGesture` 或 `TryParseTabRange` 解析。
- `ParseKey`：命名键（`Esc`/`Space`/`Enter`/方向键/`PageUp` 等）+ 单字符 `1–9`/`0` 映射 `D1–D9`/`D0` + `KeyConverter` 兜底。
- `Format`：生成 `Ctrl+Shift+5` 形式人类可读串；数字键统一映射成 `'0'–'9'` 字符。

**设计取舍**：Chromium 先于 WPF 吞快捷键（`OnWebViewPreviewKeyDown` 注释直陈"Chromium consumes accelerators before they bubble to WPF"），所以 WebView2 侧把原始键数据前转给主窗口、两边共用一张表，避免维护两张分叉的映射。

**pywebview 对照**：pywebview 无全局热键（只有 `webview.events` 的 `beforeunload`/`loaded` 等），全局热键需 `pynput`/`keyboard` 包；窗口内快捷键靠前端 JS `keydown` + `js_api` 回传 Python。`ShortcutRouter` 的"单一解析器 + 双输入通道"设计在 pywebview 里对应：JS 侧先 `preventDefault` 再把 `key+modifiers` 经 `js_api` 回传，Python 侧统一 `resolve(key, modifiers)`，再 `evaluate_js` 执行。

### 2.5 `Services/TabServices.cs` — 标签操作服务（源码级）

`ITabService` 是标签操作的唯一入口（`TabService` 实现，以 `AppServices` 为构造依赖），全部内存态、零持久化：
- `Create(url, isPrivate, workspaceId)`：新标签插入到目标工作区的**末尾**（不是全局末尾，保持工作区视觉顺序）；`workspaceId` 缺省取 `Workspaces.ActiveWorkspaceId`；`lastWorkspaceIndex` 找目标工作区最后一个标签的位置，找不到或已是全局末尾就 `Add`，否则 `Insert(last+1)`。
- `Move(tab, destinationIndex)`：全局 `Items.Move`（`ObservableCollection` 语义，WPF 列表自动刷新）；index 先钳到 `[0, Count-1]`。
- `MoveWithinWorkspace(tab, destinationIndex)`：只在该工作区的兄弟里移动，`destinationIndex` 先钳到兄弟数内再映射回全局 index。
- `MoveToWorkspace(tab, workspaceId)`：标签跨工作区——改 `WorkspaceId` 后插到目标工作区末尾（原位置在其前则插末尾，在其后则插其后），不关闭标签。
- `Close(tab)`：`RememberClosedTab` 先记账 → `Browser.Close(tab)`（§4.1 优雅释放）→ `Items.RemoveAt`，返回关闭时 index（-1 表示不在集合）。
- `CloseOthers(tab)` / `CloseToRight(tab)`：工作区内批量关闭，`Where` + `ToArray` 先快照再遍历（避免迭代中修改集合）。
- `PopRecentlyClosed()`：LIFO 弹出最近关闭的普通标签（§8.3 的 `Ctrl+Shift+T` 恢复栈），空返回 null，弹出后 `RecentlyClosedChanged` 事件驱动菜单启用/禁用。

`RecentlyClosedTab`（`url` + `workspaceId` 不可变记录）：
- **只活在当前运行**，从不落盘（源码注释直陈）；
- **隐私标签与起始页永不记**（`RememberClosedTab` 里 `tab.IsPrivate || BrowserHome.IsStartPage(tab.Url)` 直接 return）；
- 只记 `http/https/file` 绝对 URI（`Uri.TryCreate` + scheme 校验）；
- 上限 `RecentlyClosedLimit=25`，超出 `RemoveAt(0)` 丢最旧。

`IMouseGestureService` / `NullMouseGestureService`：预留的鼠标手势扩展点，当前默认实现**刻意无操作**（`IsEnabled => false`、`Attach` 空体）——设计上留口、不实现手势识别，避免误触（源码注释直陈"deliberately inert"）。

**pywebview 对照**：标签操作纯 Python 类 + `list` 即可；`RecentlyClosedTab` 的"内存栈 + 上限 + 隐私标签排除"是通用模式可原样移植；`MoveToWorkspace` 在 pywebview 里没有原生多工作区（一个 Window 一个标签组），需自建字典 `{workspaceId: [tab]}`。

### 2.6 `AppServices`（`BrowserServices.cs`）— 服务聚合与冷热分层（源码级）

`AppServices` 是全应用的**唯一服务容器**（组合根），`App.OnStartup` 里 `new AppServices()` 一次性装配全部子服务：`Settings`/`Bookmarks`/`History`/`UserScripts`/`AdBlock`/`Session`/`Workspaces`/`Favicons`（独立构造）+ `Downloads(Settings)`/`Privacy(Settings, History)`/`Translation` + `Browser(以上 8 个)` + `Tabs(自身)` + `MouseGestures(NullMouseGestureService)`。

**冷/热启动分层**（源码注释直陈"Only data required to paint the first window is on the cold-start path"）：
- `InitializeAsync()`（冷，首帧前）：`Directory.CreateDirectory(AppPaths.Root)` → `Browser.CleanupStalePrivateData()`（清残留隐私目录，§4.1）→ `Settings.LoadAsync()` → `Task.WhenAll(Bookmarks.Load, Workspaces.Load, Session.Load/Clear)`——书签/工作区/会话是首屏起始页与标签恢复的必要数据；`RestoreLastSession` 关闭时 `Session.ClearAsync()` 而非加载。
- `EnsureBackgroundInitializedAsync()`（热，`Dispatcher.ApplicationIdle` 触发，`Task.Run` 后台）：`Task.WhenAll(History.Load, UserScripts.Load, AdBlock.Load)`，每个经 `LoadOptionalAsync` 单独 try/catch，失败记进 `_backgroundInitializationErrors`（`BackgroundInitializationDegraded` 属性暴露，`AboutInfoService` 与主窗状态可查），**不阻断启动**；finally 再跑一次 `CleanupStalePrivateData`。
- `PrepareForShutdownAsync()`：`Task.WhenAll(background, Browser.WaitForPendingInitializationsAsync())`（等所有在途初始化排干）+ `History.FlushAsync()`（把合并 flush 的脏历史先落盘，再跑退出清理——源码注释直陈"Persist any coalesced history additions before the exit clear policy runs, so nothing can recreate data after the privacy operation"）。
- `CompleteShutdownAsync()`：`Browser.CompleteShutdownAsync()`（§4.1 等进程退出 + 清隐私 profile）。
- `Dispose()`：`Browser.Dispose()` + `AdBlock.Dispose()` + `Translation.Dispose()`。

**pywebview 对照**：无服务容器概念，应用自己用 Python 类组合。冷/热分层思想可移植：`webview.create_window` 的 `loaded` 事件前只载必要数据，之后 `threading.Thread(daemon=True)` 后台热载（需 GIL 安全的共享锁 + `queue.Queue` 传结果）。

## 三、配置与数据层

### 3.1 `Configuration/AppSettings.cs` — 设置模型（源码级全字段）

集中定义全部设置枚举与配置类（含 JSON 兼容性注释）：

**枚举**（数值语义有保留性约束——源码注释直陈）：
- `AppearanceMode`：`System`/`Light`/`Dark`；`UserAgentPreset`：`DefaultDesktop`/`AndroidMobile`/`IPad`/`Custom`；`PermissionPolicy`：`Ask`/`Deny`；`LocationPolicy`：`Ask=0`/`Deny=1`/`Custom=2`（注释：**数值保留 1.x JSON 中 `Deny` 曾是 1 的语义，避免迁移错位**）；`BookmarkTileStyle`：`Compact`/`Rounded`/`Card`；`DownloadMode`：`BuiltIn`/`External`；`WebContentDarkMode`：`Off`/`Smart`/`Force`；`TranslationProvider`：`Google`/`Microsoft`；`StartupPageMode`：`StartPage`/`SearchEngineWebsite`；`DataStorageMode`：`LocalAppData`/`Portable`/`Custom`。

**`AppSettings` 聚合**（每个子对象的完整字段）：
- `HomePage`（`zzz://start/`，保留字段——注释写明仅用于 1.1→1.2 迁移，首页现由 `StartupPageMode` 控制）；`SearchEngines`/`ActiveSearchEngineId`（内置默认四引擎：Bing/Google/Baidu/DuckDuckGo，`SearchEngine` 含 `Id`/`Name`/`UrlTemplate`，`{query}` 占位）。
- `Ui`：`Language`（缺省 `auto`）/`ShowTabBar`/`UseVerticalTabs`/`VerticalTabsCollapsed`/`ShowToolbar`/`ShowAddressBar`/`CompactMode`/`AutoHideAddressBar`/`GrayscaleMode`。
- `Privacy`：`SendDoNotTrack`(true)/`DisableWebRtc`/`BlockThirdPartyCookies`(true)/`SendGlobalPrivacyControl`(true)/`StrictPrivateTabs`(true)/`LocationPermission`(Ask)/`CustomLatitude`(31.2304)/`CustomLongitude`(121.4737)/`CustomLocationAccuracy`(30m)/`CameraMicrophonePermission`(Ask)/`ClearOnExit`/`ClearOnExitItems`（`ClearDataSelection`：History/Cache/Cookies 缺省 true，Passwords/FormData 缺省 false）。
- `Browser`：`UserAgent`/`CustomUserAgent`/`SleepBackgroundTabsAfterMinutes`(15)/`RestoreLastSession`(true)/`TranslationProvider`(Microsoft)/`TranslationTargetLanguage`("zh-CN")/`AutoTranslateForeignPages`。
- `StartPage`：`BackgroundColor`(#101826)/`SyncApplicationAccent`/`BackgroundImage`/`BackgroundOpacity`/`ShowBookmarks`/`BookmarkStyle`/`BookmarkTileWidth`(160)。
- `Storage`：`Mode`/`CustomPath`（与 `AppPaths` 双向同步，§3.1）；`Legal`：`AcceptedTermsVersion`（条款版本门）。
- `Advanced`：`EnableAdBlock`(true)/`ShowAdBlockContextMenu`(true)/`EnableResourceSniffer`(true)/`EnableUserScripts`(true)/`EnableDeveloperTools`(true)/`WebDarkMode`(Smart)/`ForceDarkWebContent`（保留一版供 1.x 迁移，加载时自动并入 `WebDarkMode`）/`ExternalPlayerPath`。
- `Downloads`：`Mode`/`Folder`（缺省 `%USERPROFILE%\Downloads`）/`ExternalCommand`/`ExternalArguments`（缺省 `{url}`）。
- `Menu`/`Shortcuts`：`BrowserActionCatalog.DefaultMenuSettings()`/`DefaultShortcutSettings()` 提供缺省。

**`BrowserHome` 静态工具**：`StartPageUrl = "zzz://start/"`；`GetHomeUrl(settings)`：`StartPage` 模式返回内部 URI，否则取活动搜索引擎模板去掉 `{query}` 后的 authority 根（解析失败兜底 `https://www.bing.com/`）；`IsStartPage(url)` 去尾斜杠大小写不敏感比对。

**`AppVersion`**（§1 设计取舍已述）：`Current="2.3.3"` 单源，`UserAgentProduct="ZZZ/"+Current` 供 UA 串与油猴 `GM_info` payload 引用。

**`BrowserActions.cs` — 动作目录**：`BrowserActionCatalog` 提供 `Definitions`（每个动作含 `Id`/`LabelKey`/`DefaultGesture`/`ShowInMenu`/`SeparatorBefore`/`AlwaysVisible`）/`DefaultMenuSettings()`/`DefaultShortcutSettings()`/`Normalize(settings)`（加载/导入后把缺失动作补齐到默认目录，防旧配置缺项）。菜单/快捷键编辑器的上下移动、重置按钮（§9）都基于这张目录表。

**pywebview 对照**：设置模型本身与栈无关，纯 Python dataclass 可搬；`Normalize`（缺失项补齐默认）是防旧配置缺崩的关键手法，pywebview 应用导入 JSON 设置时同样需要。

### 3.2 `Services/DataServices.cs` — 数据持久化（源码级核心）

这是全项目数据底座（55KB，全项目最重的服务文件之一），由五个部分组成：

**① `AppPaths` — 三态存储与迁移**：
- `ExecutableDirectory`（`AppDomain.BaseDirectory`）+ `zzz-data-location.json`（**只**写在 EXE 目录，记录 `Mode`/`CustomPath`/`PendingMigrationFrom`）；根目录默认 `%LOCALAPPDATA%\ZZZ`；`Portable` 解析为 `EXE\Data`；`Custom` 支持环境变量展开。
- `Initialize`：读 location 配置 → `ResolveRoot` → 若有 `PendingMigrationFrom` 且与目标不同，`CopyDirectory`（递归，覆盖写）迁移后清空标记；迁移失败**不**破坏旧数据（源码注释直陈"a failed migration is never destructive"——旧位置数据保留，下次重试）。
- `ScheduleStorageChange(storage)`：设置里改存储位置时——先 `Directory.CreateDirectory(target)` + 写探针文件（`.zzz-write-<GUID>.tmp`）验证可写；**拒绝嵌套**：目标位于当前根之内（`targetWithSeparator.StartsWith(currentWithSeparator)`）时抛 `InvalidOperationException`（防迁移后数据双重可见/死锁）；通过后 `SaveLocation(new { Mode, CustomPath, PendingMigrationFrom = 旧根 })`，下次启动完成实际搬迁。
- **文件布局**（全部相对 `Root`）：`settings.json`（明文）、`bookmarks.dat`/`history.dat`/`workspaces.dat`（DPAPI 密文，legacy `*.json` 明文版自动迁移后擦除）、`userscripts.json`、`userscript-values.json`、`blocking-rules.txt`、`session.json`（`session.json.*.tmp` 崩溃残留）、`Favicons/`、`WebView2/`、`Private/`（隐私 profile）。

**② `JsonFiles` — 明文 JSON 原子写**：`LoadAsync`（缺失/损坏回 fallback）、`SaveAsync`（临时文件 `path.<GUID>.tmp` + `File.Replace` 原子替换，`PlatformNotSupportedException` 时降级 `Delete+Move`；finally 清残留临时文件）。

**③ `ProtectedJsonFiles` — DPAPI 加密与明文迁移**：
- 文件头 `Header = 0x5A5A5A21 0x01`（`ZZZ!\x01`）；`Load` 前 5 字节校验头，不匹配直接 fallback——**不**当明文读。
- 解密：`ProtectedData.Unprotect(bytes.Skip(Header.Length), Entropy(purpose), DataProtectionScope.CurrentUser)`；熵 = `SHA256("ZZZ 2.1 protected browser data:" + purpose)`——**按用途分熵**（`bookmarks`/`history`/`workspaces` 各自独立，互不可解）。
- 密文用 `FileStream(WriteThrough)` 落盘 + `File.Replace` 原子替换；`LoadAndMigrateAsync`：有 `.dat` 读密文并 `ScrubAndDelete` 旧明文；只有 legacy `.json` 时读明文、加密写入、`ScrubAndDelete` 旧文件。
- `ScrubAndDelete`：删前**先零覆写**（8KB 块循环写零 + `Flush(true)`）再 `Delete`——防磁盘级恢复旧明文。
- 明文/密文字节用完即 `Array.Clear`（源码里显式 `finally` 清零）——不留堆残留。

**④ 各数据服务**：
- `SettingsService`（`ISettingsService`）：`LoadAsync` 后 `BrowserActionCatalog.Normalize` + `Legal ??= new` 补齐 + `Storage.Mode/CustomPath` 从 `AppPaths` 反向同步；`ForceDarkWebContent`（1.x 遗留）自动并入 `WebDarkMode`；`ImportAsync` = 读文件 + `Normalize` + `SaveAsync`。
- `WorkspaceService`：上限 12 个工作区（`Create` 超限返回当前）；`Palette` 8 色轮转；`NormalizeId/Name/Color`（名称超长截断 40、颜色不符 `^#[0-9A-Fa-f]{6}$` 回 Palette）；每工作区 `SavedUrls` 上限 50 条（`IsRestorableUrl` 过滤起始页与非 http/https/file）；`RestoreTabs` 全工作区快照总上限 150；`_saveGate`(SemaphoreSlim) 串行化写；`ApplyLocalizedDefaults` 把默认工作区名从 `DefaultWorkspace` 换成当前语言文案。
- `BookmarkService`（`IBookmarkService`）：`Contains(url)` 用 `Uri.Compare(SchemeAndServer|PathAndQuery, 忽略大小写/尾斜杠)` 判重；`ToggleAsync` 收藏/取消收藏；`ExportHtmlAsync` 生成 **Netscape Bookmark File** 格式（`<!DOCTYPE NETSCAPE-Bookmark-file-1>` + 分组 `<H3>` 嵌套 `<DL>`，`WebUtility.HtmlEncode` 转义）；`ImportHtmlAsync` 用单个正则 token 流解析（`<H3>` 文件夹 / `<A HREF>` 链接 / `<DL>` 开闭括号栈还原分组路径，`group = string.Join(" / ", folders)`）——兼容 Firefox/Chrome 导出的书签 HTML。
- `HistoryService`（`IHistoryService`）：**脏标记合并写**（源码注释直陈——旧实现每次导航都全量重加密重写整个历史文件，3000 条时开销不可接受）：`AddAsync` 只 `Insert(0, entry)` + 裁到 `3000` 上限 + 置 `_dirty`，`ScheduleFlush` 用 `Interlocked.CompareExchange` 保证只调一个后台任务，`FlushDelay=3s` 后单次落盘；`RemoveAsync`/`ClearAsync` 立即落盘（隐私敏感操作不等待）；`StopRecording`（volatile）在关闭时停止记录；`FlushAsync` 在 `PrepareForShutdownAsync` 被显式调用，保证硬崩时最多丢 3s 窗口内的历史。
- `SessionService`：`SaveAsync` 快照**只记普通标签**（`BuildSnapshot` 排除 `IsPrivate`/起始页/非 http/https/file，保留顺序与重复）；写用临时文件 + `File.Replace`；`LoadAsync` 先读主文件，再扫 `session.json.*.tmp` 崩溃残留——取**修改时间比主文件新**的最新完整临时快照恢复（`JsonSerializer.DeserializeAsync` 失败即忽略，主文件仍有效——`File.Replace` 保证提交后的文件一定完整）；`ScrubAndDelete` 清理临时快照。
- `UserScriptService`：`Parse`（`// ==UserScript==` metadata 块 → `@name/@match/@grant/@resource` 等）/`ImportAsync`（path 或 URL，HTTP 拉取）/`LoadAsync`/`SaveAsync`。

**⑤ `ThemeService`**（§3.4 单列）。

**pywebview 对照**：无持久化封装，应用自己用 `json`/`sqlite3`。可借鉴机制（实测通过）：DPAPI 加密用 `ctypes` 调 `crypt32.dll` 的 `CryptProtectData`/`CryptUnprotectData`（可传 `pvOptionalEntropy`，往返一致）；三态存储/迁移思路——冻结态 `sys.executable.parent` 作便携根、`%LOCALAPPDATA%` 作默认根、**marker 文件记录自定义路径与待迁移源**；脏标记合并写（`threading.Timer` 3s 合并 flush + 隐私操作立即落盘）；`ScrubAndDelete` 零覆写在 Python 里几行即可实现。

### 3.3 `Services/FaviconCacheService.cs` — 图标隔离缓存

- `GetOrFetchAsync`/`CaptureAsync`：按完整来源（origin）隔离缓存，跨站导航不沿用上一站图标；`persist` 参数区分隐私/普通标签（隐私标签不落盘）。
- `TryUpgradeAsync(source, explicitFaviconUri, currentMax, persist)`：WebView2 常只暴露 16/32px favicon，即使站点 `FaviconUri` 指向含高 DPI 帧的 ICO；每 origin 只升级一次（`_faviconUpgradeAttempts` 去重），候选分辨率高于当前才替换（源码注释直陈）。
- `HasSameOrigin`：同源校验（`SourceChanged` 时跨源就清 `tab.Favicon`）；未访问过的书签从目标站补取 favicon；无可靠图标时 `FallbackLetter(title, url)`（站点首字母占位，`Bookmark`/`HistoryEntry` 的 `FaviconFallback` 属性直接引用它）。
- `ReadBoundedAsync`/`NormalizePng`/`IsValidFrame`：带边界校验的读取（防超大/畸形图标耗尽内存）、PNG 规范化、合法性校验。
- `WriteAtomicAsync`/`TryDelete`：原子写入与删除。

**pywebview 对照**：需要 favicon 时用 Python `httpx` 抓 `/favicon.ico`（或解析 `<link rel="icon">`）+ `Pillow` 校验/缩放，缓存在数据目录；`_faviconUpgradeAttempts` 去重 + 同源隔离可纯 Python 移植。

### 3.4 `ThemeService`（`DataServices.cs` 内）— 主题引擎（源码级）

`Apply(AppearanceMode, StartPageSettings, grayscale)` 是全应用颜色唯一入口：
- 色板双套：暗色 `#15171B`/`#1B1E24`/`#22252C`… 浅色 `#F7F8FA`/`#F1F3F6`/`#FFFFFF`…，共 12 个资源键（`WindowBrush`/`ChromeBrush`/`SurfaceBrush`/`AccentBrush`/`AccentSoftBrush`/`AccentForegroundBrush`/`AccentTextBrush`/`AccentUiBrush`/`AppIconBrush`/`HoverBrush`/`PressedBrush`/`WebBackdropBrush`/`TextBrush`/`MutedBrush`/`LineBrush`）写入 `Application.Current.Resources`，WPF 全应用自动响应。
- **`System` 模式探测**：读注册表 `HKCU\...\Themes\Personalize\AppsUseLightTheme`（0=暗），探测失败回退浅色。
- **强调色可达性算法**：`AccentForegroundBrush` 用 `ContrastRatio`（WCAG 相对亮度公式：`Linear(c)=c/12.92 (c<=0.04045) 否则 ((c+0.055)/1.055)^2.4`，`L=0.2126R+0.7152G+0.0722B`）在黑/白前景中取对比度≥4.5 的一侧；`AccessibleAccentText` 不满足时从 20 步 Blend 里找第一个 ≥4.5 的混合色，找不到回纯黑/白——**强调色任意用户可配都不失可读性**。
- **起始页背景联动**：`StartPage.SyncApplicationAccent` 时把起始页 `BackgroundColor` 作为强调色源。
- **灰度模式**：`GrayscaleIfNeeded` 把所有色转 `0.2126R+0.7152G+0.0722B` 亮度灰度。
- **原生 DWM 暗色标题栏**：`ApplyWindowChrome` 经 `P/Invoke dwmapi.dll` 的 `DwmSetWindowAttribute`（`attribute=20` 即 `DWMWA_USE_IMMERSIVE_DARK_MODE`），失败降级 `attribute=19`（Win10 旧常量）——两个属性名都试，跨 Win10/11 都能生效。
- `EffectiveWebDarkMode`：暗主题下 `Force` 才强制，否则 `Smart`；浅色主题一律 `Off`——网页暗色模式随应用主题联动。

**pywebview 对照**：`load_css` 注入 CSS 变量 + `evaluate_js` 改 `document.documentElement.style` 可完整复现"强调色可达性算法"（纯数学，可搬）；DWM 暗色标题栏是 Win32 原生层，pywebview 可用 `ctypes` 调 `dwmapi.DwmSetWindowAttribute` 近似（需取 HWND，pywebview 6.x 没有公开 HWND 属性，需 P/Invoke `GetWindow` 或后端自取）。

### 3.5 `Services/DevToolsPreferenceService.cs` — 静默关闭 WebView2 提示横幅（源码级）

WebView2 会在 DevTools 里弹"Legacy Web features deprecation"等提示；`SuppressObsoleteWebHintBanner` 直接改 `WebView2/EBWebView/Default/Preferences` 的 Chromium 偏好 JSON：
- `JsonNode.Parse` → 取/建 `devtools.preferences` 对象 → 设 `edge-webhint-deprecation-migration-v1-done="true"`、`webhint-auto-disable-banner-pending="false"`（`SetString` 幂等——值已一致时返回 false，不触发写）；
- 有变更才写：`path.zzz.tmp` + `File.Replace(temp, path, null)` 原子替换（失败降级 `Copy(overwrite)+Delete`）；
- **全部**包在 try/catch 里静默——`DevTools preferences are owned by the WebView2 runtime. A format change or a locked profile must never prevent the browser starting`（源码注释直陈）。`App.OnStartup` 在数据目录初始化后调用。

**pywebview 对照**：无等价需求（Chromium 内核行为随 pywebview 后端而不同），但"直接改后端 profile 偏好 JSON + 原子写 + 全静默"是可借鉴的通用手法（如关掉 Chromium 自身的迁移提示）。

## 四、WebView2 服务层

### 4.1 `Services/BrowserServices.cs` — 生命周期与网络拦截（源码级核心）

`BrowserLifecycleService` 是全项目事件接线最密的服务（一个类监听 WebView2 的十几个事件）。以下按源码顺序展开。

**双环境缓存与隐私 UDF**（`GetEnvironmentAsync`）：
- `lock(_environmentGate)` 双 `Task` 缓存：普通标签共享 `CoreWebView2Environment(dataPath=AppPaths.WebView2)`；隐私标签共享**单例** `_privateDataPath`（`AppPaths.Private\<GUID>`，服务实例化时生成）——即全部隐私标签共用一个受保护 profile，而非每标签一个。
- 首次进隐私模式时 `PrivateDataGuard.ProtectAndWatch(_privateDataPath)`（§5.1 四重保护 + 崩溃清理守卫）。
- 隐私环境附加浏览器参数：`--disk-cache-size=1 --media-cache-size=1 --disable-features=AutofillServerCommunication,NetworkPrediction`（磁盘缓存压到 1 单位、禁网络预测）。
- `environment.NewBrowserVersionAvailable` 事件 → Dispatcher 线程逐标签 `tab.Status = "RuntimeUpdateAvailable"`（`_runtimeUpdateNotified` 只提示一次）。

**初始化 gate**（`EnterInitialization/ExitInitialization/ThrowIfInitializationStopped`）：
- `_pendingInitializations` 计数 + `_initializingViews`（tab→正在初始化的 WebView2 视图）；计数从 0 变 1 时建 `TaskCompletionSource _initializationsDrained`，归 0 时 `TrySetResult`——`WaitForPendingInitializationsAsync` 据此等待所有在途初始化排干（关闭编排用）。
- 每个 `await` 后都 `ThrowIfInitializationStopped(tab, ct)`：取消令牌、`_isShuttingDown`、`tab.IsClosed` 任一命中就 `OperationCanceledException` 中断——防止"标签已关但初始化还在跑"的僵尸配置。
- `InitializeAsync` 成功路径：`PrepareWebView2Loader` → `GetEnvironmentAsync(tab.IsPrivate && StrictPrivateTabs)`（严格隐私模式才用独立 UDF，否则共用）→ 隐私标签 `CreateCoreWebView2ControllerOptions().ProfileName="Private_<tab.Id>"` + `IsInPrivateModeEnabled=true` → `EnsureCoreWebView2Async` → `ConfigureAsync` → 设 `Source`。
- 异常路径：已在 `_views` 的走 `Sleep`，否则 `tab.Detach` + `view.Dispose`。

**`ConfigureAsync` — 事件接线总表**（一次配置全部后续行为）：
| WebView2 事件 | ZZZ 接线 | 机制要点 |
|---|---|---|
| `Settings` | `AreDevToolsEnabled` 随 `Advanced.EnableDeveloperTools`；`IsStatusBarEnabled=false`；`IsZoomControlEnabled=true`；`MemoryUsageTargetLevel=Normal` | 严格隐私标签额外关 `IsGeneralAutofillEnabled`/`IsPasswordAutosaveEnabled`（Settings 与 Profile 两级都关） |
| `UserAgent` | `ResolveUserAgent(cfg.Browser)` 四预设（桌面 Chrome 124 串/Android 14 Pixel 8 串/iPad 17.4 串/自定义）；`_defaultUserAgents[core]` 存原始 UA 以便预设切回时恢复 | `NavigationStarting` 时动态切换：**Google 翻译页强制桌面 UA**（`IsGoogleTranslate` 判 `translate.google.com`/`*.translate.goog`），其余随预设 |
| `WebResourceRequested` | `AddWebResourceRequestedFilter("*", All)` 后 `OnWebResourceRequested`（下方详述） | 全量拦截面 |
| `NavigationStarting` | 换 UA + `activeBridge.ClearMenuCommands()`（新文档清旧脚本菜单）+ `tab.BeginNavigation` | 导航前钩子 |
| `SourceChanged` | `HasSameOrigin(tab.Url, source)` 不同源时清/换 favicon；同步 `tab.Url/Address` | 同源隔离 |
| `DocumentTitleChanged` | 空标题回本地化"新标签"文案 | — |
| `FaviconChanged` | `UpdateFaviconAsync`（下方） | 异步拿图标 |
| `HistoryChanged` | `tab.CanGoBack/CanGoForward` | 工具栏按钮态 |
| `NavigationCompleted` | `OnNavigationCompletedAsync`（下方） | 导航后流水线 |
| `NewWindowRequested` | `e.Handled=true` + `NewTabRequested` 事件——**窗口内开新窗一律转为新标签**，不弹独立进程 | `MainViewModel` 接事件后 `CreateTab(url, isPrivate)` |
| `PermissionRequested` | `OnPermissionRequested`（下方） | 权限策略 |
| `ProcessFailed` | `OnProcessFailed`（下方） | 崩溃自愈 |
| `WebMessageReceived` | `OnWebMessageReceivedAsync`（下方） | 位置模拟 |
| `DownloadStarting` | `_downloads.Handle(e)`（§10.1） | 下载接管 |
| `WebResourceResponseReceived` | `OnWebResourceResponseReceivedAsync`（下方） | 第三方 Cookie 剥离 + 媒体嗅探 |
| `Profile.PreferredTrackingPreventionLevel` | `BlockThirdPartyCookies` 时 `Strict` 否则 `Balanced` | 原生级第三方跟踪防护 |
| `Profile` | 普通标签 `_privacy.AttachProfile(core.Profile)`（§5.5 退出清理用） | 隐私标签不 attach（防误清） |
| 油猴桥 | `new UserScriptBridge(!tab.IsPrivate)` + `UserScriptNetworkBroker(core, settings)` + `AddHostObjectToScript("zzzUserscript", bridge)` + 逐 `FrameCreated` 递归 `AttachScriptFrame`（`frame.AddHostObjectToScript` 带 `["*"]` 源白名单） | 主 frame + 全部子 frame 都注入（§6） |
| 暗色/灰度/WebRTC/脚本 | `RegisterDarkModeAsync`/`RegisterGrayscaleModeAsync`/`RegisterWebRtcProtectionAsync`/`RegisterUserScriptsAsync`——全部 `AddScriptToExecuteOnDocumentCreatedAsync`（document-start，每新文档自动重跑）+ 旧脚本 ID 先 `RemoveScriptToExecuteOnDocumentCreated` 再重注 | 四类文档级脚本独立 ID 管理 |
| 位置模拟 | `LocationBootstrap` 文档级脚本（下方详述） | 原生 Geolocation 永不放行 |
| 广告元素选取 | `AdBlockElementPicker.AttachAsync`（§7.2）失败时 `tab.Status="AdBlockPickerUnavailable"` 不阻断启动 | 可选能力降级 |

**`UpdateFaviconAsync`**：`core.GetFaviconAsync(Png)` → `_favicons.CaptureAsync(source, stream, persist:!tab.IsPrivate)`；再**高分辨率升级**——`core.FaviconUri`（站点显式声明的图标 URL）候选分辨率高于当前才替换，每 origin 只试一次（`_faviconUpgradeAttempts` 去重）。每次取前都校验 `tab.Url == source`（异步回来时标签可能已导航走）。

**`OnNavigationCompletedAsync` — 导航后流水线**（顺序严格）：
1. `tab.IsLoading=false` + 前进/后退态；`!e.IsSuccess` 时 `tab.Status = "Navigation error: <WebErrorStatus>"` 直接返回；
2. `tab.RetryPendingReaderMode(core)`（§8.1 阅读模式重试钩子——页面就绪才抽正文）；
3. 非隐私标签 `History.AddAsync`（IO 异常吞掉——"History IO must never tear down the UI dispatcher"）；
4. `UpdateFaviconAsync`；
5. `EnableAdBlock` 时 `ApplyCosmeticRulesAsync`（元素隐藏 CSS 重注）；
6. `WebDarkModeService.ScriptFor(EffectiveWebDarkMode)` 重注暗色脚本；`GrayscaleMode` 时重注灰度脚本；
7. `AutoTranslateForeignPages && provider==Microsoft` 时：`ShouldAutoTranslateAsync` 判定后自动翻译，`tab.Status` 走"翻译中/完成/失败"三态。

**`OnPermissionRequested`**：隐私标签 + `StrictPrivateTabs` 一律 `Deny`；**Geolocation 永远 `Deny`**（源码注释直陈——真实定位永不放行，位置由 `LocationBootstrap` 模拟层实现，删掉模拟层也到不了原生定位提供者）；摄像头/麦克风按 `CameraMicrophonePermission` 策略。

**`OnProcessFailed` — 崩溃自愈**（Dispatcher 线程）：
- `RenderProcessExited`/`FrameRenderProcessExited` → `core.Reload()` + 状态"渲染器已恢复"；
- `BrowserProcessExited` → `Sleep(tab)`（释放整个 WebView2）+ 状态"浏览器已恢复" + `RefreshStartPage`（回起始页）；
- `RenderProcessUnresponsive` → 只改状态提示（不杀不重载，给用户选择）。

**`OnWebMessageReceivedAsync` — 位置模拟**：`LocationBootstrap` 文档级脚本（`Object.defineProperties(navigator.geolocation, ...)` 冻结三个方法 + 原型链双重定义）拦截 `getCurrentPosition/watchPosition`，经 `chrome.webview.postMessage({kind:'zzz-geolocation', id})` 请求宿主；宿主按 `LocationPolicy` 分派：`Deny` 直接拒；`Custom` 用配置的 `CustomLatitude/Longitude/Accuracy`（缺省上海坐标）；`Ask` 弹 `LocationRequestWindow` 让用户改坐标。回复 `zzz-geolocation-reply`（含 Unix ms 时间戳 + `Math.Max(1, accuracy)` 钳位）经 `PostWebMessageAsJson` 回 JS，JS 侧 `makePosition` 构造 `Object.freeze` 的坐标对象回给回调。`watchPosition` 返回的 id 可 `clearWatch` 取消。

**`WebRtcBlockScript`**：`DisableWebRtc` 时文档级脚本把 `window.RTCPeerConnection`/`webkitRTCPeerConnection` 冻结为 `undefined`——IP 泄露防护。

**`OnWebResourceResponseReceivedAsync`**：① 第三方 Cookie 剥离的**响应侧**——`BlockThirdPartyCookies` 且响应带 `Set-Cookie` 且 `SiteClassifier.IsThirdParty` 时，`CookieManager.GetCookiesAsync(url)` 后逐个 `DeleteCookie`（把已写下的三方 cookie 全删）；② `EnableResourceSniffer` 时按 `TryMedia` 嗅探媒体资源（§10.2 媒体识别）入 `tab.MediaResources`。

**`OnWebResourceRequested` — 五类统一拦截**（顺序即优先级）：
1. **广告拦截**：`EnableAdBlock && !MediaPlaybackPolicy.MustAllow(...) && _adBlock.ShouldBlock(AdBlockRequestContext{Url, DocumentUrl, ResourceType, Method})` 命中 → `e.Response = environment.CreateWebResourceResponse(null, 403, "Blocked by ZZZ", "Content-Type: text/plain")`（`ResourceType` 经 `ToAdBlockResourceType` 映射——Document 且与当前文档 URL 不同则视为 Subdocument）；
2. **媒体播放豁免**：`MediaPlaybackPolicy.MustAllow`（§5.3）——广告拦截不能误杀正在播放的媒体；
3. **隐私头**：`SendDoNotTrack` → `DNT: 1`；`SendGlobalPrivacyControl` → `Sec-GPC: 1`；
4. **语言与缓存**：`Document` 请求注入 `Accept-Language`（随 `LocalizationService.CurrentLanguage`）；隐私标签 + `StrictPrivateTabs` 注入 `Cache-Control: no-store, max-age=0` + `Pragma: no-cache`；
5. **第三方 Cookie 剥离（请求侧）**：`BlockThirdPartyCookies && SiteClassifier.IsThirdParty(tab.Url, url)` 时 `RemoveHeader("Cookie")`（源码注释直陈——Strict 模式会把跨站 Cookie 头**全部**剥掉，代价是 federated sign-in/支付控件可能需临时关此选项，但"设置与隐私承诺一致"）。

**`InvokeUserScriptCommand`**：脚本菜单命令派发——`PostWebMessageAsJson({kind:'zzz-userscript-menu-invoke', token: bridge.SecretForBootstrap, commandId})` 同时发主 frame 与全部子 frame（`IsDestroyed()==0` 校验），JS 侧 bootstrap 脚本收包后经桥执行。

**`ApplyCurrentSettingsAsync(reloadPages)`**：设置变更热应用——逐活跃标签重设 DevTools/背景色/UA、重注四类文档级脚本、切 `PreferredTrackingPreventionLevel`；`reloadPages=true` 时整页 `core.Reload()`，否则只重注暗色/广告 CSS（`ResetScript` 用于关闭模式）。

**`SetActive`/`Sleep`/`Close` — 内存与生命周期**：
- `SetActive`：活跃标签 `MemoryUsageTargetLevel=Normal`，其余 `Low`（Chromium 内存压力降级——非活跃标签省内存的官方机制）；
- `Sleep`（后台标签休眠/关闭时）：先清全部 per-core 字典（暗色/灰度/WebRTC/脚本 ID、桥、broker、picker、UA、frame 引用），隐私标签非关闭时先 `ClearBrowsingDataAsync(AllProfile)`；`RemoveHostObjectFromScript("zzzUserscript")`；`view.Dispose()`；`tab.IsSleeping=true`；`_views/_tabEnvironments` 移除——标签对象还在，WebView2 实例已释放，重新激活时 `InitializeAsync` 重建（`Sleep` 是**可逆**的）；
- `Close`：`tab.MarkClosed()` + 若在途初始化则 `view.Dispose()` + `Sleep`（`_initializationGate` 内查 `_initializingViews`）——关闭永不崩（边界测试实证）。

**`BeginShutdown`/`CompleteShutdownAsync` — 关闭编排**：
- `BeginShutdown`：`_isShuttingDown=true` + 所有在途初始化 `view.Dispose()` + 所有存活 `core.Stop()` + `_history.StopRecording()`；
- `CompleteShutdownAsync`（`_shutdownCompleted` 防重入）：先 `WaitForPendingInitializationsAsync` → 收集所有 environment 的 `GetProcessInfos()` 进程 ID → 隐私标签 `ClearBrowsingDataAsync(AllProfile)` 与 5s 超时竞赛（`Task.WhenAny`，清理超时不阻退出）→ 逐标签 `Close` → `WaitForProcessesToExitAsync`（100ms 轮询 `Process.GetProcessById`，12s 上限）→ `PrivateDataGuard.TryDeleteProfile(_privateDataPath)`。

**`GetProcessSnapshot`**：跨 environment `GetProcessInfos()` 去重，供任务管理器（§9）显示 Browser/Renderer/GPU/Utility 各进程 PID 与类型。

**`AdBlock_RulesChanged` 响应**：规则变更后（订阅更新/手动改）逐标签 `ApplyCosmeticRulesAsync`（Dispatcher 线程，关闭中跳过）。

**pywebview 对照**：pywebview 无 `WebResourceRequested` 公开 API，这是纯原生层能力。**可行近似**（实测）：广告元素隐藏用 `evaluate_js` 注入 `style.display='none'`（真实窗口全隐藏）；Python 规则解析（父域剥层、子串匹配）实测通过；DNT/GPC 头只能经 CDP `Network.setExtraHTTPHeaders`（pywebview-mcp 有 CDP 通道）或放弃。**差异如实标注**：子资源级拦截/头注入做不到 1:1。位置模拟（`postMessage` + `postMessageAsJson` 回包）的"冻结原生 API + 宿主回包"模式在 pywebview 里可用 `evaluate_js` 注入 `navigator.geolocation` 覆写 + `js_api` 回包实现。后台标签休眠对应 pywebview 多 Window 的 `hide()` + 重新导航时重建（但 pywebview 没有 `MemoryUsageTargetLevel` 等价物，内存优化只能靠关窗）。

### 4.2 `Services/BrowserTabView.xaml.cs` — 标签视图生命周期

- `UserControl_Loaded`：加载时 `InitializeBrowserAsync` 初始化 WebView2。
- `ShowCurrentAsync`：切换可见标签（`_showRevision` 防竞态）。
- `RetireBrowserAsync`：标签关闭时优雅释放（`_retiringBrowser` 防重复）。
- `Tab_PropertyChanged`：响应标签属性变化。

**pywebview 对照**：多 Window 模拟标签，`show()`/`hide()` 切换可见性；释放靠 `window.destroy()`（注意不是 `webview.destroy_window`）。实测通过。

## 五、隐私与安全层

### 5.1 `Services/PrivateDataGuard.cs` — 隐私目录保护（源码级）

隐私标签的 UDF 不是普通目录，而是四重保护 + 跨进程崩溃清理：
- `ProtectAndWatch(path)`（全局 `Gate` + `Watched` 集合幂等，同一路径只保护一次）：① `ApplyCurrentUserAcl(path)`——`DirectorySecurity.SetAccessRuleProtection(true, false)` 断开继承（`preserveInheritance=false` 清空旧规则），只留当前用户 + `LocalSystemSid` 两条 `FullControl`（`ContainerInherit|ObjectInherit`，`PropagationFlags.None`）；② `EncryptFile(path)`（`DllImport("advapi32")` NTFS EFS，**失败静默**——EFS 不可用时降级不阻断）；③ 写 `.zzz-private-profile` marker（双 `Guid.NewGuid().ToString("N")` 拼 64 字符 hex token，无 BOM UTF8）；④ `StartCleanupWatchdog` 启动崩溃清理守卫。
- `StartCleanupWatchdog`：把**当前 EXE 本体**（`Process.GetCurrentProcess().MainModule.FileName`——单 EXE 分发的好处，无需额外部署 worker 二进制）复制到 `%LOCALAPPDATA%\ZZZ\CleanupWorkers\<GUID>\ZZZ.PrivateCleanup.exe`，以 `--zzz-private-cleanup-worker <pid> <parentStartTicks> <encodedTarget> <token> <encodedWorkerDir>` 启动（`UseShellExecute=false` + `CreateNoWindow` + `Hidden`）——**崩溃清理不依赖 PowerShell**。
- `TryRunCleanupWorkerAsync(args)`（worker 进程入口，`App.OnStartup` 第 2 步最先调）：参数 6 个全校验（switch 字面量、pid int、父进程 StartTime ticks long、target/workerDir 经 **URL-safe base64** 解码（`+→-`、`/→_`、补 `=`）后校验）；`IsPrivateProfilePath`（目录名必须是 `N` 格式 GUID 且父目录名必须是 `Private`——防误删非隐私目录）+ token 64 字符 hex 双重门控；随后 `Process.GetProcessById(parentId)` 校验 `StartTime.Ticks` 与参数一致（**防 pid 重用**——进程退出后 pid 被新进程占用的经典竞态）再 `WaitForExit`（父进程还活着就等它先死，避免删正在用的 profile）；然后 240 × 500ms 循环：目录不存在或 `MarkerMatches`（重读 marker 比对 token）失败即止，`Directory.Delete(true)` 失败睡 500ms 重试。
- `ScheduleWorkerSelfCleanup(workerDirectory)`：worker 清理完自己——`ComSpec`（`cmd.exe`）`/d /q /c ping.exe 127.0.0.1 -n 3 -w 500 >nul & rmdir /s /q "<dir>"`，ping 延迟 1.5s 让 worker 进程体先退，**带路径穿越校验**：`fullWorkerDirectory.StartsWith(fullWorkerRoot)` + 目录名必须 GUID `N` 格式，两者都过才删。
- `CleanupStaleWorkerCopies`：每次启动清掉 `CleanupWorkers\` 下所有旧副本（正常 worker 已自删，残留即异常态）。
- `TryDeleteProfile(path)`：关闭编排（§4.1）调用，`IsPrivateProfilePath` 校验后 `Directory.Delete(true)`。

**pywebview 对照**：pywebview `private_mode=True` 用临时目录、`window.destroy()` 时清理，但**无独立 UDF 控制、无 ACL/EFS、无跨进程崩溃清理**。可借鉴：隐私数据单独子目录 + 关闭时主动清空 + marker 防误删 + 父进程 StartTime 校验防 pid 重用；ACL/EFS 是 Windows 原生层，pywebview 应用可用 `ctypes` 调 `SetNamedSecurityInfo`/`EncryptFileW`（EFS）近似，但复杂度高，如实标注。

### 5.2 `Services/SiteClassifier.cs` — 第三方判定

- `IsThirdParty`/`RegistrableDomain`/`SiteKey`/`NormalizeHost`：基于**完整 Public Suffix List**（`public_suffix_list.dat` 333KB 内嵌资源，`PublicSuffixRules`/`GetRegistrableDomain`）严格判定第三方——不是简单比主域名，`co.uk` 这类多级后缀、`github.io`/`appspot.com` 这类**私有 PSL 多租户**（两个不同用户站点互为第三方）都正确处理（边界测试逐条实证：`alice.github.io` vs `bob.github.io` 是第三方、`co.za` 多级后缀正确、`http://` vs `https://` 同域但 **schemeful 站点边界**判为跨站）。
- `IsWeb`：判定是否 http/https。

**pywebview 对照**：`tldextract` 库（自带 PSL）可纯 Python 实现；schemeful 判定即 Python 的 `urllib.parse.urlsplit` 比较 `scheme+host`。这是第三方 Cookie 剥离（§4.1 拦截侧 + 响应侧）的前置判据。

### 5.3 `Services/MediaServices.cs` — 媒体识别与播放豁免（源码级）

`MediaPlaybackPolicy`（源码注释直陈目的："Keeps filter-list mistakes from replacing real playback responses. Media requests are not ads merely because they are served from a third-party CDN"）：
- `MustAllow(context, requestUrl, documentUrl)`：`Media`/`TextTrack` 资源类型一律豁免；再按**站点白名单 + 播放路径白名单**豁免两类 CDN 分段（WebView2 会把 MSE 分段误归为 Fetch/Other，必须保护显式播放路径）：
  - **Bilibili**：文档 host `bilibili.com` + 请求 host `bilivideo.com/.cn` + 路径前缀 `/upgcxcode/`/`/dspxcode/`/`/v1/resource/`/`/live-bvc/` + 扩展名 `.m4s/.mp4/.flv/.m3u8/.ts` 三重 AND；
  - **YouTube**：文档 host `youtube.com`/`youtube-nocookie.com` + 请求 host `googlevideo.com` + 路径精确 `/videoplayback`。
- `ExternalPlayerLauncher.TryOpen(playerPath, url, out error)`：`ExpandEnvironmentVariables` 展开 `%VAR%` + 去引号；URL 必须是 http/https 绝对地址；`Process.Start(UseShellExecute=true, Arguments=Quote(url))`；`Quote` = 双引号包裹 + `"` 转义为 `\"`——防 URL 内引号注入。

**pywebview 对照**：URL 识别是纯逻辑可移植（Python `urlsplit` + 路径正则）；外部播放器用 `subprocess.Popen([path, url])`（列表传参、不经 shell，天然避免空格路径截断与引号注入）。

### 5.4 `Services/NativeDependencyService.cs` — WebView2 Loader 准备

- `PrepareWebView2Loader`（`_prepared` 幂等标志，`lock` 内判重）：按本机 `RuntimeInformation.OSArchitecture` 选 `ZZZ.Native.<arch>.WebView2Loader.dll` 内嵌资源（§1 csproj 三架构条件内嵌），抽回 `AppDomain.BaseDirectory` 与 `Microsoft.Web.WebView2.Wpf/WinForms` 目录——Costura 单 EXE 下 WebView2 loader 不能被内嵌（需独立文件被进程加载），这是单 EXE 分发的特例处理。

**pywebview 对照**：pywebview 自带 loader 在 `webview/lib/`，无需手工准备——这是 pywebview 封装省掉的一层（但对应地，pywebview 不支持"用户侧" WebView2 运行时目录重定向）。

### 5.5 `Services/DataServices.cs` 内 `PrivacyService` — 浏览数据清除（源码级）

`IPrivacyService` 是"清除数据"与"退出即清"两个入口的收敛点：
- `AttachProfile(core.Profile)`：普通标签的 profile 逐个收集（隐私标签**不**收集——§4.1 已述，防误清正在使用的隐私 profile）；
- `ClearAsync(ClearDataSelection)`：`History` 项走 `history.ClearAsync()`（DPAPI 文件落盘，§3.2）；其余项映射到 `CoreWebView2BrowsingDataKinds` 位或：Cache→`DiskCache|CacheStorage`、Cookies→`Cookies`、Passwords→`PasswordAutosave`、FormData→`GeneralAutofill`，逐 profile `ClearBrowsingDataAsync`（单个失败不影响其余）；
- `ClearOnExitAsync()`：`Privacy.ClearOnExit` 开启时按 `ClearOnExitItems` 清除——被 `MainWindow` 关闭编排在退出时调用，配合 `AppServices.PrepareForShutdownAsync` 的"先 flush 历史再清"顺序（§2.6），保证隐私操作后不会有数据再被写回。

**pywebview 对照**：pywebview 无浏览数据清除 API；等价物是关窗前删 `user_data` 目录（`shutil.rmtree` + 先 `destroy`），或 CDP `Network.clearBrowserCookies`/`Storage.clearDataForOrigin`（pywebview-mcp 有 CDP 通道）。退出即清可用 `atexit` + 目录删除实现。

## 六、油猴脚本运行时（源码级核心）

`Services/UserScriptRuntime.cs` 是全项目最精密的模块之一——Tampermonkey 风格 GM API + 双重授权门控 + 异步网络桥。

### 6.1 授权门控（安全核心）

- `UserScriptBridge.Validate(token)`：校验调用令牌（`SecretForBootstrap` 生成注入用密钥）。
- `AuthorizeScript(authorization, scriptId)` + `AuthorizeGrant(authorization, scriptId, params string[] names)`：双重校验——`_network.TryGetAuthorizedScript(authorization, scriptId, out script)` 验证授权句柄，再 `UserScriptPermissionPolicy.HasGrant(script, names)` 校验脚本 `@grant` 是否声明该能力；未声明抛 `UnauthorizedAccessException`。
- 每个 GM 方法都先 `Validate(token)` 再 `AuthorizeScript`/`AuthorizeGrant`——**桥接面最小化 + 逐方法授权**，不是暴露一个大对象。

### 6.2 GM 存储 API

- `GetValue`/`SetValue`/`DeleteValue`/`ListValues`：GM 存储，全部 `lock (FileGate)` 串行化（文件锁），`Values()` 读、`Save(values)` 写 `userscript-values.json`。
- `GetValue` 带 `fallbackJson`，用 JSON 字符串存任意类型。

### 6.3 GM 菜单与剪贴板/资源

- `RegisterMenuCommand`/`UnregisterMenuCommand`/`GetMenuCommands`/`ClearMenuCommands`：脚本菜单命令注册（`UserScriptMenuCommand` 含 `commandId`/`scriptId`/`caption`）。
- `SetClipboard`：写剪贴板（需 `@grant`）。
- `GetResourceText`：读脚本 `@resource` 声明的资源（经 `CreateResourceClient` 的 HttpClient，带 UA）。

### 6.4 `UserScriptNetworkBroker` — GM_xmlhttpRequest/GM_download 异步桥（源码级）

这是全项目最复杂的机制——JS 侧发请求、C# 侧执行、poll 回传事件：
- JS 侧（`ScriptFor` 生成的注入脚本）：`requests = new Map()` 存每个请求；`send(...)` 经 `chrome.webview.hostObjects.sync.zzzUserscript` 发给宿主；`poll(id, authorization)` 每 **35ms** 调 `PollNetworkEvents` 拉事件（用 `setTimeout` 递归）。
- `payload(data)`：按类型序列化 body——string 直传、Blob/ArrayBuffer/TypedArray 转 base64（`toBase64` 分块避免栈溢出）、URLSearchParams 转字符串。
- `handle(m)`：根据事件（readystatechange/progress/load/error/abort/timeout）更新 `response`——base64 解码、responseType 分派（blob/json/document/text）、调用对应回调、resolve/reject promise。
- C# 侧 `RequestState`：记录 `Aborted`/`Completed`/`Cancellation`；`RunRequestAsync` 用 `HttpClient`（`UseCookies=false`、超时）、注入当前 WebView2 会话 Cookie（`TryAddWithoutValidation("Cookie", cookies)`）、`ProgressByteArrayContent` 上报上传进度；`RunDownloadAsync` 用 `FileStream`（64KB 缓冲）流式下载大文件、上报进度、写最终路径。
- 64MB 内存响应上限、上传/下载进度、细粒度 readyState、超时/中止/错误全覆盖。

**pywebview 对照（实测）**：`evaluate_js` 注入 GM API shim + `js_api` 承接 `GM_setValue`/`GM_getValue`/`GM_xmlhttpRequest`（Python `httpx` 发请求绕 CORS）；`@grant` 白名单逐方法校验；中文/引号经 `json.dumps(ensure_ascii=True)` 安全转义。GM 网络桥的 poll 模型（35ms 轮询）可原样搬到 pywebview——`js_api` 是同步的，异步请求必须用"启动后立即返回 + poll 取结果"模式，这正是 pywebview 桥的经典手法。实测通过。

## 七、网页增强层（翻译/广告/暗色/UA/搜索联想）

### 7.1 `Services/TranslationService.cs` — 逐段翻译（源码级）

- `TranslatePageAsync(core, targetLanguage)`：`_gate.WaitAsync()`（SemaphoreSlim 串行化）→ `ExecuteScriptAsync(CollectScript)` 收集段落存到 `window.__zzzTranslationState.refs`（节点引用数组）→ `Batch(segments, 40, 12000)` 按条数(40)/字符数(12000)分批 → `TranslateBatchAsync` 调引擎 → 回注时 `node.nodeValue = item.text`（用节点引用直接改文本节点，不重建 DOM）。
- `RestorePageAsync`：用 refs 恢复 `node.nodeValue` 原文，置 `translated=false`。
- `IsPageTranslatedAsync`/`ShouldAutoTranslateAsync`：状态查询与自动翻译判定（语言不一致时）。
- `SameLanguage`/`NormalizeLanguage`：语言归一化（`zh-Hans`→`zh-CN` 等映射）。
- 翻译 provider：`TranslationProvider` 枚举（微软网页翻译 / Google 兼容代理）。

**pywebview 对照（实测）**：`evaluate_js` 抽 `article p` innerText → Python 翻译 → 逐段回注 + 恢复，全 PASS。纪律：用节点引用/`data-*` 打标而非脆弱 DOM 路径；分批限大小。

### 7.2 `Services/AdBlockRuleEngine.cs` — ABP 规则引擎（源码级）

- **防护上限**：`MaximumRules=500000`、`MaximumCosmeticSelectorsPerPage=20000`、`MaximumCosmeticCssLength=2MB`、单规则 8192 字符。
- **解析**：`NormalizeLine`/`NormalizeHostsEntry`（hosts 格式）/`IsMetadata`（跳过 `!` 注释/`[Adblock]`）/`TryParseCosmetic`（`##` 元素隐藏）/`NetworkRule.TryParse`（网络规则）。
- **badfilter**：`CollectBadFilters`/`TryGetBadFilterCanonical`/`Canonicalize`——`$badfilter` 规则禁用对应规则。
- **安全 selector**：`IsSafeSelector` 校验元素隐藏选择器（防恶意 CSS）。
- **匹配**：`ShouldBlock(request)` 用 `NetworkRuleIndex`（子串索引）匹配网络规则 + exception；`GetCosmeticSelectors`/`GetCosmeticCss` 按域名生成元素隐藏 CSS。
- `AdBlockManager`：`LoadAsync`/`SaveConfigurationAsync`/`AddCustomSubscriptionAsync`/`UpdateCoreAsync`（内置 EasyList/EasyList China/CJX's Annoyance/EasyPrivacy/Adblock Warning Removal List，支持手动/每天/每周更新）、`AddElementRuleAsync`（右键"标记为广告"）、`ImportAsync`/`ExportAsync`。
- `AdBlockElementPicker.cs`：右键元素选取——`AttachFrame`/`OnCoreWebMessageReceived`/`BuildApplyCssScript`/`CaptureAndSaveAsync`，逐 frame 注入选择器、生成站点规则。

**pywebview 对照（实测）**：Python 规则解析（父域剥层、子串索引、exception）纯逻辑可移植；元素隐藏用 `evaluate_js` 注入 CSS；完整 ABP（500k 规则、badfilter、安全 selector）可 Python 实现但工程量大，如实标注。

### 7.3 其余增强服务（源码级）

- **`WebDarkModeService.cs`**：`ScriptFor(mode)`/`ApplyNativeModeAsync`/`ResetScript` 四态——`Off` 注入重置脚本（清残留）；`Smart` 走原生 `PreferredColorScheme=Dark` + 注入智能反色脚本（按页面背景亮度决定哪些区块反色，避免双重反色）；`Force` 原生 `Dark` + 强制反色脚本；`EffectiveWebDarkMode`（§3.4）随应用主题联动。脚本经 `AddScriptToExecuteOnDocumentCreatedAsync` 文档级注入 + 导航完成时 `SafeScript` 重注。
- **`Services/BrowserServices.cs` 内 UA 预设**（§4.1 已述）：`ResolveUserAgent` 四预设，桌面默认串为 Chrome 124 固定串（不随内核升级漂移，行为可预期）；Google 翻译页特判桌面 UA。
- **`SearchSuggestionService.cs`**：四引擎建议端点硬编码（`bing: api.bing.com/osjson.aspx`（响应 `[0],[1]` 数组取第二层）、`google: suggestqueries.google.com/complete/search?client=firefox`、`baidu: suggestion.baidu.com/su?wd=...&action=opensearch`、`duckduckgo: duckduckgo.com/ac/?q=...&type=list`）；`HttpClient` 超时 4s + `DefaultRequestHeaders.UserAgent = AppVersion.UserAgentProduct`；解析后 `Distinct(忽略大小写) + Take(6)`；`OperationCanceledException`/其他异常都返回空数组——联想失败不阻地址栏输入（`_addressSuggestionCancellation`，§2.2，新输入取消旧请求）。
- **`LocalizationService.cs`**：`Languages` 11 项（auto + 简中/繁中/英/日/韩/葡/西/俄/法/德）+ `TranslationTargets` 11 项（10 语言 + `__custom__` 自定义）；`Apply` 先从 `MergedDictionaries` 移除全部 `Resources/Languages/Strings.*` 旧字典，再加 `en-US` 基座 + 目标语言覆盖（双层字典——未翻译的 key 自动回落英文），再设 `CultureInfo.DefaultThreadCurrentCulture/UICulture`；`Text(key)` = `Application.Current.TryFindResource(key)` 查不到回 key 本身（**永不抛异常**）；`Resolve` 语言归一：`auto`/非法值时按 `CurrentUICulture` 前缀匹配（`zh-Hant`/`zh-TW/HK/MO`→简繁分流，缺省英文）。
- **`AdBlockElementPicker.cs`**（§7.2 已述接口）：右键"标记为广告"的逐 frame 注入选择器、生成 `##` 元素隐藏规则的完整实现（19KB）——`AttachFrame`/`OnCoreWebMessageReceived`/`BuildApplyCssScript`/`CaptureAndSaveAsync`。

**pywebview 对照**：暗色模式用 `load_css` + `evaluate_js` 注入（`Smart` 的反色算法可纯 JS 搬）；i18n 用 Python `gettext`/嵌套字典（en 基座 + 目标语言覆盖的双层结构直接搬，未翻译 key 回落）；搜索联想用 `httpx` 请求对应端点（四引擎端点与响应结构照搬）+ 历史 SQLite 查询；`Take(6)` 去重截断策略通用。

## 八、视图模型层（标签/工作区/导航/命令）

### 8.1 `ViewModels/BrowserTabViewModel.cs` — 单标签状态机（源码级）

- **导航**：`NavigateAddress()` 读地址栏输入 → `ToUrl(input)` 判定（URL 识别 vs 搜索词 → 搜索引擎 URL 模板替换 `{query}`）；`BeginNavigation`/`ClearDynamic` 导航时清理动态状态（媒体/脚本菜单/查找/状态文本，源码注释直陈哪些是"动态的"哪些是"持久的"）。
- **阅读模式**：`ToggleReaderModeAsync`——`_readerModeGeneration` 计数防竞态（generation 不匹配就丢弃过期结果——页面导航后旧抽取结果不能覆盖新页面），`_readerModeAttempts`/`ReaderModeMaxAttempts=8`/`ReaderModeRetryDelay=450ms` 重试机制（页面未就绪时 `RetryPendingReaderMode` 钩子在 `NavigationCompleted` 里被调用，§4.1），`CancelReaderModeRequest` 取消；`_readerModeActive` 切换时注入/移除阅读视图 DOM。
- **翻译**：`TranslateAsync`——`_googleTranslationOriginalUrl` 保存 Google 翻译原文 URL（翻译页上"显示原文"靠它），`IsPageTranslatedAsync` 判定已翻译则 `RestorePageAsync` 恢复，否则 `TranslatePageAsync`；`Status` 属性承载"翻译中/完成/失败"状态文本（§4.1 自动翻译也写这里）。
- **缩放**：`ZoomFactor`（默认 1）经 `_view.ZoomFactor` 应用；`ZoomIn/ZoomOut/ZoomReset` 命令钳位（10%–500%）。
- **媒体/脚本菜单**：`MediaResources`（`ObservableCollection<MediaResource>`，`AddMedia` 去重按 URL）/`HasMedia`；`UserScriptMenuCommands`/`HasUserScriptCommands`/`UpdateUserScriptMenuCommands`（由 `UserScriptBridge.MenuCommandsChanged` 事件驱动，§4.1）/`InvokeUserScriptCommand`（经 `Browser.InvokeUserScriptCommand`，§4.1）。
- **隐私标签**：`IsPrivate`（不可变，创建时定）/`MarkClosed`（置 `_isClosed` + 取消在途初始化，§4.1）/`IsSleeping`/`IsStartPage`/`IsLoading`/`CanGoBack/CanGoForward`/`Title`/`Url`/`Address`/`Status`/`Favicon`。
- **attach/detach**：`Attach(view)`/`Detach()` 绑定/解绑 WebView2 视图（惰性建、可逆，§4.1 `Sleep` 时 `Detach`、重建时 `Attach`）；`_view` 弱引用（`WeakReference`）防循环引用阻 GC。

**pywebview 对照（实测）**：地址栏 `ToUrl` 归一化纯 Python 移植（localhost→http、关键词→搜索引擎、中文 URL 编码）实测通过；阅读模式 `evaluate_js` 抽 `article p` 实测通过；缩放经 `evaluate_js` 调 `document.body.style.zoom`（pywebview 的 `window.resize` 是调窗口尺寸，不是页面缩放——差异如实标注）；generation 防竞态是异步桥通用手法，pywebview 用 token 丢弃过期帧。

### 8.2 `ViewModels/MainViewModel.cs` — 全局状态与命令（源码级）

`MainViewModel` 是主窗口的唯一 `DataContext`，持有 `AppServices`，暴露全部应用级命令（`[RelayCommand]`，CommunityToolkit.MVVM）：

**标签命令**：
- `CreateTabCommand`（新标签→起始页 URL）/`CreatePrivateTabCommand`（隐私新标签）/`CreateTab(url, isPrivate, workspaceId)` 公共入口（目标工作区不存在则回活动工作区）；
- `RestorePreviousSessionCommand`/`DismissPreviousSessionCommand`：`_pendingSessionTabs`（`Session.LoadAsync` 加载的快照）——启动时若恢复会话，先只弹提示不直接开（`_sessionRestoreTimer` 延迟窗口），用户确认后逐个 `CreateTab(url, workspaceId: tab.WorkspaceId)`（**按工作区恢复**）+ 清唯一占位起始页标签；拒绝则清栈 + `QueueSessionSnapshot`；
- `CloseTabCommand`：关后若当前工作区无标签则回起始页；选中项切到同 index（越界钳位）；
- `DuplicateTabCommand`/`ReopenClosedTabCommand`（`CanExecute = CanReopenClosedTab`，即 `RecentlyClosed.Count > 0`，`RecentlyClosedChanged` 事件驱动 `NotifyCanExecuteChanged`）：弹出最近关闭条目，**跟着恢复进其原工作区**（工作区已删则回活动工作区——源码注释直陈"Follow the reopened tab into its workspace"）；
- `CloseOthersCommand`/`CloseTabsToRightCommand`（§2.5 的 TabService 委托）；
- `SelectTabCommand`/`SelectAdjacentTab`（左右循环）/`SelectTabNumber`（`Ctrl+1–9`，`9` 指最后一个，§2.4）。

**工作区命令**：`SwitchWorkspaceCommand`/`CreateWorkspaceAsync`（上限 12，§3.2）/`SaveWorkspaceAsync`（名称去空/截 40 字符）/`DeleteWorkspaceAsync`（最后一个工作区不可删；删时先关该工作区全部标签再 `Remove`）/`MoveSelectedTabToWorkspaceCommand` + `QueueSessionSnapshot`。

**会话快照合并写**（`QueueSessionSnapshot`/`_sessionJournalTimer`）：标签增删/工作区切换会触发快照写，但用 `DispatcherTimer`（`_sessionJournalPaused` 可暂停）合并高频变更，避免每次开标签都写盘（源码注释直陈"记录暂停避免频繁写"）；`RestoreLastSession` 关闭时不排队。

**其他**：`AddBookmarkCommand`（`Bookmarks.ToggleAsync` 收藏/取消，`IsCurrentPageBookmarked` 状态经 `Bookmarks.Changed` 事件刷新）/`ToggleVerticalTabsCollapsedAsync`（改设置 + 落盘）/`ReapplySettingsAsync`（设置窗口的"应用"——`LocalizationService.Apply` + `ThemeService.Apply` + 会话快照策略 + 委托 `Browser.ApplyCurrentSettingsAsync`）。

**构造时的接线**（`_services` 注入后）：`Tabs.RecentlyClosedChanged` → `NotifyRecentlyClosedState`；`Browser.NewTabRequested` → `CreateTab(url, isPrivate)`（§4.1 的 `NewWindowRequested` 事件在此收口——**站内开新窗一律转为新标签**）；启动时 `CreateTab` 首标签（`Tabs.Count==0` 时开起始页）；工作区切换时若该工作区无标签则自动开起始页。

**pywebview 对照**：这些是应用状态管理，pywebview 用 Python 类 + 事件（`window.events`）+ `window.state` 双向同步实现；工作区/会话合并写在 Python 里对应 `dict` + `threading.Timer` 合并落盘（ZZZ 的 `DispatcherTimer` 合并思路可直接搬）。

### 8.3 `Services/AboutInfoService.cs` — 关于页快照（源码级）

`CreateSnapshot(AppSettings)` 返回不可变 `AboutInfoSnapshot`，供"关于"页展示（源码注释直陈隐私边界："deliberately excludes user names, machine names, network addresses, serial numbers and literal custom data paths"）：
- **版本**：`ReadApplicationVersion`——`AssemblyInformationalVersion` 优先（Costura 下含完整 semver），否则 `AssemblyVersion` 三段式；
- **WebView2 运行时版本**：`CoreWebView2Environment.GetAvailableBrowserVersionString(null)`（先 `PrepareWebView2Loader`，§5.4），**运行时缺失/注册损坏时返回"不可用"而非崩**——关于页必须可用；
- **本地指纹**：`CreateLocalFingerprint`——拼接 `schema=1`/`app`/`webview`/`os`/`os-arch`/`process-arch`/`framework`/`cpu-count`/`language`/`ua-mode`/`dnt`/`gpc`/`third-party-cookies-blocked`/`webrtc-disabled`/`web-dark-mode` 共 13 个维度的串，`SHA-256` 取前 16 字节（128bit）hex，前缀 `LOCAL-`——源码注释直陈"128-bit 截断足够紧凑展示且不暗示这是全局 ID"，且**永不外传**；
- 其余：`RuntimeInformation.OSArchitecture/ProcessArchitecture/FrameworkDescription`、`Environment.ProcessorCount`、`AppPaths.StorageMode` 的人类可读摘要（`DescribeStorageLocation` 三态文案）、UA 模式摘要（`DescribeUserAgentMode`，自定义 UA 只显"已隐藏"不显原值——**防隐私泄露**）、`ProjectUrl`/`UpdatesUrl` 常量。

**pywebview 对照**：纯逻辑可搬（`platform`/`sysconfig` 模块 + 自算 SHA-256）；"自定义 UA 只显已隐藏"是设置导出/诊断页的好手法。

## 九、视图层（窗口/页面/设置，源码级）

9 个窗口/视图的机制要点（全部 `Views/*.xaml.cs`，XAML 声明 UI、code-behind 只做事件转命令/状态）：

- **`StartPageView.xaml.cs`**（12KB，起始页）：`ApplySettings`/`LoadBackground`（纯色/图片/动态 GIF 三态；`SyncApplicationAccent` 时背景色喂给 `ThemeService` 作强调色源，§3.4）；`EstimateLuminance`/`RelativeLuminance`/`Linear`——WCAG 亮度公式（与 `ThemeService` 同源）按背景亮度自动切文字黑/白，保证叠加文字可读；`StartAnimation`/`AnimationTimer_Tick`/`StopAnimation` 逐帧切 GIF；`RefreshBookmarks`/`LoadFaviconAsync` 分组书签网格（`BookmarkTileStyle` 三样式 + `BookmarkTileWidth` 可调）；`SearchBox_KeyDown` 回车导航、`StartBookmark` 点击开标签。
- **`SettingsWindow.xaml.cs`**（20KB，全项目最重视图）：`Save_Click`/`Cancel_Click`（编辑副本 vs 原设置）；`ExportSettings_Click`/`ImportSettings_Click`（整份 `AppSettings` JSON，导入走 `SettingsService.ImportAsync` 的 `Normalize` 补齐，§3.1）；`ExportRules_Click`/`ImportRules_Click`（广告规则文本）；`ManageAdBlock_Click` 跳 `AdBlockSettingsWindow`；`LoadActionEditors`/`SaveActionEditors`/`ResetMenu_Click`/`ResetShortcuts_Click`/`MoveMenuUp`/`MoveMenuDown`——菜单/快捷键可视化编辑器（基于 `BrowserActionCatalog` 目录表 + `ShortcutRouter` 的 `TryCapture`/`FindDuplicateGesture` 验证，§2.4）；`BrowseBackground_Click`/`ResetBackground_Click`。
- **`LibraryWindow.xaml.cs`**（11KB，资料库）：书签/历史/脚本三个标签页的打开/编辑/删除/导入导出（`OpenBookmark_Click`/`ImportBookmarks_Click`/`ExportBookmarks_Click`/`ImportScript_Click` 等）+ 筛选/搜索；历史删除/清空走 `HistoryService`（§3.2 立即落盘）。
- **`DownloadsWindow.xaml.cs`**（2KB，下载中心）：`SearchBox_TextChanged`/`Matches`（文件名/URL 双字段过滤）；`Grid_MouseDoubleClick`/`OpenFile`/`OpenFolder_Click`（双击打开文件或所在文件夹）；数据源是 `DownloadService.Items`（`ObservableCollection` 活绑定，进度实时刷新，§10.1）。
- **`TaskManagerWindow.xaml.cs`**（5KB，任务管理器）：2s `DispatcherTimer` 驱动 `RefreshEntries`——标签行（可关）+ `Browser.GetProcessSnapshot`（§4.1）的进程行（Browser/Renderer/GPU/Utility 分类文案）；`CpuSample`（`TotalProcessorTime` 差值 / 采样间隔 / CPU 核数，双采样算利用率）；`FormatMemory`（MB/GB 自适应）；`EndTask_Click` 标签行走 `CloseTabCommand`、进程行 `Process.Kill`（**Browser 主进程不可杀**——`CanTerminate = kind != "Browser"`，杀了浏览器就没了）；`ApplyFilter` 三字段模糊过滤。
- **`LocationRequestWindow.xaml.cs`**（1.8KB，位置权限模拟）：`Allow_Click`/`Deny_Click` + `Latitude`/`Longitude`/`Accuracy` 自定义坐标输入——原生位置权限永远 `Deny`（§4.1），实际坐标由该窗在隔离模拟层询问/返回（`OnWebMessageReceivedAsync` 收包，§4.1）。
- **`TermsWindow.xaml.cs`**（0.5KB，首启条款）：`Accept_Click`/`Decline_Click`（拒绝不启动——`App.OnStartup` 第 8 步 `Shutdown`）；`CurrentTermsVersion` 常量与 `Legal.AcceptedTermsVersion` 比对，条款更新后自动重弹。
- **`ClearDataWindow.xaml.cs`**（1.5KB，清除数据确认）：`Clear_Click`/`Cancel_Click` + `_confirming` 二次确认（点"清除"先变"确认清除？"再点才执行，防误触）；选项映射 `ClearDataSelection`（§5.5）。
- **`AdBlockSettingsWindow.xaml.cs`**（6.7KB，广告订阅管理）：`AddSubscription_Click`（自定义订阅 URL）/`RemoveSubscription_Click`/`UpdateNow_Click`（手动触发 `AdBlockManager.UpdateCoreAsync`，§7.2）/`Save_Click`；`_busy`/`SetBusy`/`ShowWarning`（更新中全窗禁用 + 失败文案）。
- **`BrowserTabView.xaml.cs`**（§4.2）：标签容器视图，`UserControl_Loaded` 惰性初始化 WebView2、`ShowCurrentAsync`（`_showRevision` 防竞态）/`RetireBrowserAsync`（`_retiringBrowser` 防重复释放）/`Tab_PropertyChanged`。

**pywebview 对照**：这些窗口在 pywebview 里要么是 HTML 页面（前端框架渲染，一个主窗口 + 路由切换）、要么用 `webview.create_window` 多开小窗口（设置/下载中心常用）；设置持久化用 JSON（§3.2 的脏标记合并写可搬）；起始页亮度自适应/动画是纯 CSS/JS 可完整搬；任务管理器用 `psutil`（`process.memory_info().rss` + `cpu_percent` 双采样）+ 标签行 `destroy()` 对应 `Process.Kill`/关标签。

## 十、下载与媒体

### 10.1 `DownloadService`（`BrowserServices.cs`，源码级）

`IDownloadService` 接管 WebView2 下载事件（`DownloadStarting` 事件接线见 §4.1 事件总表）：
- `Handle(args)`（`CoreWebView2DownloadStartingEventArgs`）——**运行在 WebView2 事件处理器内**，全程 try/catch，错误设置/不可写磁盘只降级不崩（源码注释直陈）：
  - `DownloadMode.External` 且 `ExternalCommand` 非空：`args.Cancel=true`（WebView2 不自己下）+ `Process.Start(new ProcessStartInfo(cmd, BuildExternalArguments(...)) { UseShellExecute=true })` 启动外部下载器（`aria2`/`IDM` 之类）；启动失败静默（回退到内置下载——注：Cancel 已置位，失败则本次下载丢失，源码选择静默）；
  - 内置模式：`ResolveWritableFolder(config.Folder)` 解析可写目录（三级回退：配置目录 → `%USERPROFILE%\Downloads` → `GetTempPath()`；每级 `ExpandEnvironmentVariables` + `CreateDirectory` + 失败 catch 跳下一级——旧版存了个坏路径就能把整个浏览器从下载事件里拖崩，现已修复，源码注释直陈）；`UniquePath` 防重名（`file (2).ext` 递增）；`args.ResultFilePath` 改目标路径。
  - 建 `DownloadItem`（`ObservableObject`，`ObservableCollection` 活绑定到下载中心 UI，§9）：初始 `Status="下载中"`；`BytesReceivedChanged`/`StateChanged` 两事件都接 `Update`（进度百分比 = `min(100, received*100/total)`，total 未知时显示已下载量）；完成时 `CompletedAt` 补时间、total 未知则读落盘文件长度补上；`Interrupted` 时 `InterruptReason` 枚举值拼进状态文案。
- `BuildExternalArguments(template, url)`：URL 先转义 `"`→`%22` 后加引号作为单参数；模板含 `{url}` 则替换，否则尾部拼接——旧版无占位符模板会导致外部下载器收不到 URL，现修复（源码注释直陈）。

`DownloadItem` 模型（`BrowserModels.cs`）：`FileName`/`SourceUrl`/`ResultPath`/`MimeType`/`BytesReceived`/`TotalBytes?`/`Progress`/`Status`/`InterruptReason`/`StartedAt`/`CompletedAt?` + 派生展示属性（`SizeText`/`TransferredText` 自适配 B/KB/MB/GB、`StartedAtText`/`CompletedAtText` 本地化时间串，`OnPropertyChanged` 钩子联动刷新）。

### 10.2 媒体资源嗅探与外部播放器（源码级）

- **嗅探在 `OnWebResourceResponseReceivedAsync`**（§4.1）：`EnableResourceSniffer` 时逐响应头判——`TryMedia(url, contentType, contentDisposition, out kind)` 三源判定：① URL 解转义后扩展名白名单（`m3u8/mpd/mp4/m4v/mov/mkv/webm/mp3/m4a/flac/aac/ogg/oga/opus/wav/flv/avi`，正则带词界防误匹配）；② `Content-Type` 前缀 `video/`/`audio/`（取 slash 后子类型）/`mpegurl`→m3u8/`dash+xml`→mpd/`mp2t`→ts；③ **DASH/HLS 分段排除**——`\.m4s|ts|m2ts$` 的 URL 即使 MIME 是 media 也不入列（源码注释直陈：分段是播放器实现细节，不是独立可下载媒体）；命中则 `tab.AddMedia(url, kind, mime, contentLength)`（去重按 URL）；
- **展示**：`MediaResource.ToString` 自格式化为 `KIND · 12.3 MB  URL`（KB/MB 自适配）；标签菜单 `MediaResources` 列表（§8.1）供用户"在新标签打开/复制链接/外部播放器打开"；
- **外部播放器**：`Advanced.ExternalPlayerPath` 配置 + `ExternalPlayerLauncher.TryOpen`（§5.3，引号转义防注入）；`Advanced.EnableResourceSniffer` 总开关。

### 10.3 `download-worker/` — 上游 EXE 自动更新分发（独立 TS 项目）

与主程序零耦合的 Cloudflare Worker + R2 组合（`wrangler.jsonc`：`workers_dev=false` 自定义域 `download.zzz.campusphere.ltd` + R2 binding `RELEASES` 指向私有桶 `zzz-releases`）：
- `GET|HEAD /` 服务健康 JSON；`GET|HEAD /latest/{x64,x86,arm64}` 302 重定向到当前版本对象（`releases/v2.3.3/ZZZ-v2.3.3-win-x64.exe`）；`GET|HEAD /releases/{version}/{filename.exe}` 流式附件事件（`Cache-Control: immutable, max-age=365d` 单字节 range 支持——大 EXE 断点续传/局部读）；`OPTIONS` 预检 CORS，其余方法 405。
- 约定：R2 对象路径**不带前导斜杠**且与公开版本化 URL 同构——路径即版本，不可变（版本化对象永不覆盖，新发新版新路径）。
- 本地验证：`npm run check`（tsc）/`npm test`（vitest，`index.test.ts` 6.6KB 断言路由/重定向/缓存头）/`npm run build`（**只做 dry-run 构建**，`wrangler deploy --dry-run --outdir dist`——部署刻意分离，需 R2 桶填充后显式执行）。

**pywebview 对照**：
- 接管下载：pywebview 有 `ALLOW_DOWNLOADS` 全局开关但无下载中心 UI；等价物是关 `ALLOW_DOWNLOADS` 后 `httpx` 自建下载器（进度回调进 `js_api`）或 CDP `Browser.setDownloadBehavior`（pywebview-mcp 有 CDP 通道，但 CDP 需启动参数 `--remote-debugging-port`，pywebview 默认不开——差异如实标注）；外部下载器用 `subprocess.Popen` 列表传参；`ResolveWritableFolder` 三级回退 + `UniquePath` 纯逻辑可搬。
- 自动更新分发：`download-worker` 的"版本化不可变对象 + /latest 重定向 + 单字节 range"是通用模式——pywebview 应用可把等价端点放在任意静态托管（R2/S3/对象存储），客户端 `httpx` 按架构选 URL、`sha256` 校验后换装；PyInstaller 单文件场景"先写临时目录再替换"与 `UniquePath` 防重名同思路。
- 边界测试组织（§11）：`index.test.ts` 的路由断言风格可平移到 Python（pytest 逐路由断言状态码/重定向目标/缓存头）。

## 十一、构建、分发与测试

### 11.1 `ZZZ.csproj` + `FodyWeavers.xml` + `app.manifest` — 单 EXE 构建（源码级）

- **框架与目标**：`net48`（.NET Framework 4.8）+ `UseWPF` + `PlatformTarget=x64`；`LangVersion=latest`（用得到 C# 12 级语法）；`Nullable/ImplicitUsings` 全开；`AutoGenerateBindingRedirects`（net48 经典坑：NuGet 包引用 System.Text.Json 8.x 需绑定重定向）。
- **Costura 单 EXE**：`Costura.Fody 6.2.0` + `Fody 6.9.3`（`FodyWeavers.xml` 声明 `<Costura IncludeDebugSymbols=false ExcludeAssemblies="Microsoft.Web.WebView2.WinForms"/>`——WebView2 WinForms 组件不进单 EXE，只装 WPF 路径；托管程序集全部打进 EXE，发布物只有一个可执行文件）。
- **三架构 WebView2Loader**（§5.4）：`ZZZ.csproj` 把 `Microsoft.Web.WebView2` NuGet 包 `build/native/{x64,x86,arm64}/WebView2Loader.dll` 按 `PlatformTarget` 条件内嵌为 `ZZZ.Native.<arch>.WebView2Loader.dll` 资源（x64 构建只嵌 x64 那份，发布体积可控）。
- **内嵌资源**：`Assets/zzz.ico`（应用图标，`ApplicationIcon`）+ `zzz.svg`；`Resources/public_suffix_list.dat`（333KB PSL，`EmbeddedResource` 逻辑名 `ZZZ.Resources.public_suffix_list.dat`，`SiteClassifier` 启动时读）。
- **依赖面极窄**（源码注释口径）：`CommunityToolkit.Mvvm 8.4.2`（`[RelayCommand]`/`ObservableObject`，§8）+ `Microsoft.Web.WebView2 1.0.4078.44`（`GeneratePathProperty` 供 loader 路径）+ `System.Text.Json 8.0.5` + `Microsoft.NETFramework.ReferenceAssemblies.net48`（无 SDK 机器可编译）——全部运行期依赖要么内嵌要么走系统 WebView2 运行时，发布物自包含。
- **`app.manifest`**：`assemblyIdentity version=2.3.3.0`（与 `AppVersion`/csproj 三位一，边界测试防漂移，§8.3）；`requestedExecutionLevel asInvoker`（不请求管理员）；`supportedOS` Win10 兼容节点；`PerMonitorV2` DPI 感知（高分屏不糊）。
- **`ZZZ.sln`**：三项目——主 `ZZZ` + `tests/ZZZ.BoundaryTests` 嵌套在 `tests` 解决方案文件夹下（`NestedProjects` 节）。
- **`AssemblyInfo.cs`**：`InternalsVisibleTo("ZZZ.BoundaryTests")`（测试可达内部）+ `ThemeInfo`（WPF 资源字典定位：主题资源 None、通用资源 SourceAssembly）。
- **`GlobalUsings.cs`**：全局 using（`System`/`Collections.Generic`/`IO`/`Linq`/`Threading.Tasks`/`CompilationServices`/`Windows`）。

### 11.2 `tests/ZZZ.BoundaryTests/Program.cs` — 边界断言集（源码级）

单文件 top-level statements（非 xUnit 框架，直接 `dotnet run` 跑，`AssemblyInfo` 的 `InternalsVisibleTo` 打开内部可见性）：逐条 `Check(cond, msg)`，失败进 `failures` 列表、非零退出。实证的关键边界（与正文交叉引用）：
- **PSL 第三方判定**（§5.2）：同注册域不判三方；`github.io`/`appspot.com` 私有 PSL 多租户**判**三方；`co.za` 多级后缀正确；`http://` vs `https://` 同域按 schemeful 站点边界判跨站；
- **会话快照排除**（§3.2）：`SessionService.BuildSnapshot` 排除隐私标签/起始页/非 http/https/file 标签，保留顺序与重复；
- **会话 journal 与 DPAPI 往返**：崩溃临时文件恢复语义、`ProtectedJsonFiles` 加密解密一致性（`CheckProtectedBrowserDataAsync`）；
- **标签生命周期**（§2.5/§4.1）：关闭标签后 `IsClosed` 永久生效、从集合移除；拖拽排序目的地保持；工作区内重排保持可视顺序；跨工作区移动不关标签；
- **脚本 metadata 解析**（§6）：内嵌 `// ==UserScript==` 块解析 `@name/@match/@grant/@connect`；
- **版本漂移**（§8.3）：程序集版本与 `AppVersion.Current` 脱钩即失败。

**pywebview 对照**：这种"无框架单文件边界断言"组织可直接搬到 Python（`python -m boundary_tests` + 逐 Check + 非零退出），比 pytest 更轻，适合技能仓里"改动后快速自证"的场景（参照 08-pywebview-mcp.md 附录的实测断言风格）。

### 11.3 仓库根文件群

`CHANGELOG.md`（27KB 版本史）/ 多语言 README（中/英/德/法/日/韩/繁中）/ `THIRD-PARTY-NOTICES.md`（上游依赖清单）/ `LICENSE`（MIT）/ `ZZZ-v2.3.3-win-x64.exe`（2.4MB，Costura 单 EXE——WebView2 运行时不随 EXE 发，走系统已装运行时；本技能只保留 x64 一份）。

## 十二、功能全景对照 pywebview

ZZZ 全部功能面 vs pywebview 能力矩阵（✅ 原生支持 / 🟡 可近似（需自建） / ❌ 无对应物，差异如实标注）：

| 功能面 | ZZZ 实现 | pywebview 对照 |
|---|---|---|
| 多标签/工作区 | 多 `WebView2` 视图 + `ObservableCollection` + 工作区字典 | 🟡 多 `Window`（`show/hide`）或 JS 渲染标签栏（§2.5/§8） |
| 标签拖拽/分屏 | 原生 WPF 事件 + 布局 | 🟡 自绘 + `resize` 定位，无原生拖拽布局 API（§2.2） |
| 网络拦截 | `WebResourceRequested` 全量（广告/头/Cookie） | ❌ 无公开 API；近似靠 JS 注入 + CDP 头注入（§4.1） |
| 单实例 | 命名互斥 + 命名管道 | 🟡 `win32event`/`win32pipe` 自建（§2.3） |
| 数据持久化 | `AppPaths` 三态 + DPAPI + 原子写 + 脏标记合并 | 🟡 `json`/`sqlite3` + `ctypes` DPAPI（§3.2，DPAPI 实测通过） |
| 会话恢复 | `SessionService` 快照 + 崩溃 tmp 恢复 | 🟡 `json` 快照 + tmp 扫描同思路（§3.2） |
| 隐私标签 | 独立 UDF + ACL + EFS + 崩溃清理 worker | 🟡 `private_mode=True` 临时目录；ACL/EFS 需 `ctypes`（§5.1，如实标注复杂度高） |
| 第三方 Cookie 剥离 | PSL 判定 + 请求/响应双侧 | 🟡 `tldextract` + CDP 或放弃（§5.2） |
| 油猴脚本 | GM API 桥 + 双重授权 + 网络 broker | ✅ `js_api` 承接（§6，实测通过） |
| 逐段翻译 | 节点引用 + 分批 + 恢复 | ✅ `evaluate_js`（§7.1，实测通过） |
| 广告拦截 | ABP 引擎 50 万规则 + 元素隐藏 | 🟡 规则解析纯逻辑可搬；子资源拦截 ❌（§7.2，如实标注） |
| 暗色/灰度 | 文档级脚本 + DWM 标题栏 | 🟡 `load_css` + `ctypes` DWM（§3.4） |
| 位置模拟 | `postMessage` 冻结 + 宿主回包 | 🟡 `evaluate_js` 覆写 + `js_api`（§4.1） |
| 下载接管 | `DownloadStarting` 事件 + 外部下载器 | 🟡 `ALLOW_DOWNLOADS` 关 + `httpx` 自建；CDP 需启动参数（§10.1） |
| 任务管理器 | `GetProcessInfos` + 双采样 CPU | 🟡 `psutil`（§9） |
| 全局热键 | 单解析器双通道 | 🟡 `pynput`/前端 JS（§2.4） |
| 自动更新 | Cloudflare Worker + R2 不可变对象 | 🟡 任意静态托管 + `sha256` 换装（§10.3） |
| 单 EXE 分发 | Costura + 三架构 loader | ✅ PyInstaller 单文件（本技能其他篇已覆盖） |

## 十三、借鉴方案总表与落地纪律

**可直接落地（纯逻辑/JS，栈无关，pywebview 侧实测通过）**：
1. GM 网络桥 poll 模型（35ms 轮询，§6.4）——`js_api` 同步桥 + 异步请求的通用解法；
2. 逐段翻译节点引用 + 分批（§7.1）；
3. 地址栏 `ToUrl` 归一化（§8.1）；
4. DPAPI 加密 + 按用途熵 + 明文迁移零覆写（§3.2）；
5. 脏标记合并写（3s 合并 + 隐私操作立即落盘，§3.2）；
6. 会话快照排除规则（隐私/起始页/非法 URI 不入，§3.2）；
7. 强调色 WCAG 可达性算法（§3.4）；
8. 单实例互斥 + 管道转发（§2.3）；
9. 快捷键单解析器双通道（§2.4）；
10. 下载目录三级回退 + 防重名（§10.1）；
11. 版本化不可变对象 + /latest 重定向的自动更新分发（§10.3）；
12. 单文件边界断言集组织（§11.2）。

**需 CDP 或放弃（pywebview 无公开 API，差异如实标注）**：
1. 子资源级网络拦截/头注入（§4.1）；
2. 第三方 Cookie 响应侧删除（§4.1）；
3. 后台标签 Chromium 内存压力降级（§4.1）；
4. 原生崩溃自愈（`ProcessFailed` 分类处理，§4.1）。

**Windows 原生层（ctypes 可近似，复杂度高如实标注）**：
1. 隐私目录 ACL/EFS + 跨进程崩溃清理（§5.1）；
2. DWM 暗色标题栏（§3.4）；
3. 全局热键（§2.4）。

**落地纪律**（与本技能其他解读篇一致）：
- 每节先 ZZZ 源码级实现、再 pywebview 缺什么、最后本机 pywebview 6.2.1 实测通过/差异如实标注；
- 凡"实测通过"均有真实窗口/桥/逻辑断言支撑；符号名与源码片段取自随附 ZZZ 源码快照，不写易变行号；
- 只借鉴机制思路、不复制 ZZZ 代码（MIT 授权，拓展方案均为本地独立实现）。

## 十四、官方 WebView2 文档锚点与同步口径

ZZZ 用到的全部 WebView2 能力均在 Microsoft 官方文档范围内，对照锚点（随技能 `references/08-webview2-browser-extensions.md` 三段式同步）：
- `WebResourceRequested`/`CreateWebResourceResponse` → 官方"拦截网络请求"；
- `DownloadStarting`/`CoreWebView2DownloadOperation` → 官方"处理下载"；
- `ProcessFailed` 分类 → 官方"诊断与故障排除"；
- `MemoryUsageTargetLevel` → 官方"内存管理"；
- `AddHostObjectToScript`（COM 可见对象桥）→ 官方"向脚本暴露宿主对象"；
- `CoreWebView2Environment.CreateAsync` 自定义 UDF → 官方"用户数据文件夹"；
- `GetProcessInfos` → 官方"进程模型"。

**同步口径**：ZZZ 为独立仓库 `zengjiangy/ZZZ` 常规 tarball 同步（`manifest.json` 的 `exclude.ZZZ` 剔除 `.gitignore`/`.github/` 的 VCS/CI 元文件，保留 C# 源码/文档/构建脚本）；本技能只保留 x64 EXE（三架构中）。WebView2 官方文档子树另经 `webview2-docs` 条目同步（`.md` 正文 + `.yml` 元数据，剔 PNG/vsdx 图源）。
