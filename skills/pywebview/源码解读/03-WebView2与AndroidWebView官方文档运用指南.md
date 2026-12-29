# 03 · WebView2 与 Android WebView 官方文档运用指南

> 本技能根目录 `docs/` 下收纳了两套**官方一手文档快照**：[`docs/Microsoft Edge WebView2 Runtime/`](../docs/Microsoft%20Edge%20WebView2%20Runtime/index.md)（Windows 后端底层权威）与 [`docs/Android WebView/`](../docs/Android%20WebView/README.md)（Android 后端底层权威）。本篇所称「官方文档」**专指厂商平台文档**：微软的 WebView2 文档与 Android（Chromium/AOSP）的 WebView 文档，不含 pywebview 库自身文档（在 `pywebview/docs/`，随库快照同步）。本篇回答三件事：**何时该查哪套、哪篇对应哪段 pywebview 源码、两套文档各自有哪些还没被技能正文引用的资产**（`release-notes/`、`reference/` 等）。

## 1. 两套文档的定位与分工

| 维度 | WebView2 Runtime 文档 | Android WebView 文档 |
|---|---|---|
| 规模 | 80 篇实质文档（concepts/get-started/how-to/platforms）+ 247 篇 release-notes + 12 篇 reference YAML | 35 篇（顶层 34 + README），共 5294 行 |
| 对应后端 | `platforms/edgechromium.py`、`webview2core.py`、`winforms.py`、`winui3.py`、`win32.py` | `platforms/android/`（Kivy + jnius + Java 侧 `pywebview-android.jar`） |
| 角色 | 解释 pywebview **没有封装**的底层行为：进程模型、线程约束、用户数据目录生命周期、分发模式、CDP | 解释 Android 系统 WebView 的能力边界：线程、JS 桥（`addJavascriptInterface`）、兼容性与发布通道 |
| 何时查 | 现象发生在 Windows 窗体、WebView2 控件、dotnet 运行时、WebView2 Runtime 版本时 | 现象发生在 Android 设备、Kivy 宿主、系统 WebView 内核时 |
| 配套源码解读 | [10-Windows后端与WebView2](API专题解析/10-Windows后端与WebView2.md)（含 §5 `webview/lib` 资产清单与加载机制） | [11-Android后端与jnius桥接](API专题解析/11-Android后端与jnius桥接.md) |

**运用原则**：pywebview 已把两套文档里 90% 的「宿主 API 操作」封装成 Python 方法（`load_url`/`evaluate_js`/`expose`/`create_file_dialog`/…）；这两套 WebView 官方文档是**越封装查底层**时才需要的依据——例如 pywebview 报 `CoreWebView2` 异常时，看 pywebview 源码只能到 `EnsureCoreWebView2Async`，再往下的进程/线程/数据目录行为就要靠 WebView2 官方文档。

## 2. 场景映射表（场景 → WebView 官方文档 → pywebview 代码对接点）

按 SKILL.md 工作流阶段组织；「对接点」为 pywebview 源码或本技能解读篇。

### 2.1 环境与分发（Windows）

| 场景 | WebView 官方文档 | pywebview 对接点 |
|---|---|---|
| WebView2 运行时缺失、窗口一闪即退 | [分发](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md) | `edgechromium.py:30-31` 的 `clr.AddReference(interop_dll_path(...))`；运行时探测见 [10 §3.1](API专题解析/10-Windows后端与WebView2.md)；检测/安装/随包实践见 [开源社区案例 · WebView2 离线分发与打包排除](../开源社区案例/开源社区案例解读/05-WebView2离线分发与打包排除.md) |
| Evergreen 与 Fixed Version 取舍 | [常青与定版对比](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/evergreen-vs-fixed-version.md)、[自托管](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/self-hosting.md) | pywebview 默认走系统 Evergreen；定版场景对应 `CoreWebView2CreationProperties.BrowserExecutableFolder`（[10 §3.1](API专题解析/10-Windows后端与WebView2.md)） |
| 预览通道 / 预发布测试 | [设置预览通道](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/set-preview-channel.md)、[预发布测试](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/prerelease-testing.md) | 与 pywebview 无关，仅当使用方要验证新特性 |
| 多用户数据目录（多 profile 并存） | [多 profile 支持](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/multi-profile-support.md) | `start(storage_path=...)` 传不同目录即不同 profile；`private_mode` 数据清理见 [10 §3.2 `_clear_user_data`](API专题解析/10-Windows后端与WebView2.md) |
| 版本与升级行为 | [版本](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/versioning.md) | 运行时主版本检测与 `--no-sandbox` 条件追加见 [02-不变式与诊断表 §WebView2 159.x 行](02-不变式与诊断表.md) |

### 2.2 运行时资产与打包（`webview/lib` 与 WebView 官方文档的交叉）

| 场景 | WebView 官方文档 | pywebview 对接点 |
|---|---|---|
| `lib/` 里 WebView2 程序集与 Loader 的来源 | [WinForms 入门](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/winforms.md)（NuGet 包内 `runtimes/` 布局即 `lib/runtimes/win-{x64,arm64,x86}/native/WebView2Loader.dll` 的上游形态） | [10 §5.1/§5.3](API专题解析/10-Windows后端与WebView2.md) 的 `interop_dll_path` 全函数拆解与 hook 收集 |
| 打包时 dll 漏收 / 冻结产物起不来 | [分发](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md) | `__pyinstaller/hook-webview.py` 的 `collect_data_files(subdir='lib')` + `collect_dynamic_libs`（[10 §5.3](API专题解析/10-Windows后端与WebView2.md)） |
| .NET 运行时选择（coreclr/netfx）失败 | [Win32 入门](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/win32.md) | `util.py:220-264 select_runtime` + `lib/pywebview-runtimeconfig.json`（[10 §5.2](API专题解析/10-Windows后端与WebView2.md)；测试口径 [测试专题解析 14](测试专题解析/14-clr运行时与webview2core差异测试.md)） |

### 2.3 线程、事件与崩溃

| 场景 | WebView 官方文档 | pywebview 对接点 |
|---|---|---|
| 同步等待 UI 线程结果导致卡死 | [线程模型](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/threading-model.md) | `edgechromium.py` 的 `wait(semaphore, control)` 消息泵（[10 §3.2](API专题解析/10-Windows后端与WebView2.md)）；`before_load` 内 `evaluate_js` 抛 `RuntimeError` 见 [02 诊断表](02-不变式与诊断表.md) |
| 环境/控制器/CoreWebView2 三层对象边界 | [Environment/Controller/Core](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/environment-controller-core.md) | `on_webview_ready` 挂载点序列（[10 §3.3](API专题解析/10-Windows后端与WebView2.md)） |
| 渲染进程崩溃/退出后的恢复 | [进程相关事件](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/process-related-events.md)、[进程模型](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/process-model.md) | pywebview 未订阅 `ProcessFailed`/`RenderProcessRestarting`，需绕过封装自行处理 |
| 导航事件时序 | [导航事件](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/navigation-events.md) | `on_navigation_start` → `_invalidate_js_api`（[10 §3.3](API专题解析/10-Windows后端与WebView2.md)） |

### 2.4 桥接与内容

| 场景 | WebView 官方文档 | pywebview 对接点 |
|---|---|---|
| 理解 `postMessage` 官方语义（pywebview 的 WebView2 信使底座） | [JS 与原生通信](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/communicate-btwn-web-native.md) | `js/api.js` 的 `_jsApiCallback` 走 `chrome.webview.postMessage`（[12-js注入层与模板插值 §4](API专题解析/12-js注入层与模板插值.md)）；结果回传 `ExecuteScriptAsync`（[10 §3.2](API专题解析/10-Windows后端与WebView2.md)） |
| 官方 HostObject 注入（pywebview **没有**使用的另一条路） | [HostObject](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/hostobject.md)、[WinRT 互转](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/winrt-js-conversion.md) | 对照 [05-expose与JS桥全链路](API专题解析/05-expose与JS桥全链路.md)：pywebview 选的是「自定义 JS 注入 + postMessage JSON 协议」而非官方 HostObject |
| 本地内容 / file URL 行为 | [加载本地内容](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/working-with-local-content.md)、[静态托管](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/static.md) | `settings['ALLOW_FILE_URLS']` → `--allow-file-access-from-files`（[10 §3.4](API专题解析/10-Windows后端与WebView2.md)）；内置 HTTP 服务走 `http.py`（[01 行为路由](01-模块地图与行为路由.md)） |
| 数据隐私与清除 | [数据隐私](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/data-privacy.md)、[清除浏览数据](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/clear-browsing-data.md) | `window.clear_data()` 经 `CoreWebView2.Profile.ClearBrowsingDataAsync`（[10 §3.2](API专题解析/10-Windows后端与WebView2.md)）；关窗递归删目录的陷阱见 [02 诊断表](02-不变式与诊断表.md) |
| 安全 | [WebView2 安全](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md) | pywebview 三层令牌与来源白名单见 [06-safety三重令牌与来源校验](API专题解析/06-safety三重令牌与来源校验.md)；WebView2 官方文档的「视内容为不可信」对应 pywebview 的 `restricted` 页面注入降级 |

### 2.5 Android 场景（对应 11 篇）

| 场景 | WebView 官方文档 | pywebview 对接点 |
|---|---|---|
| 系统 WebView 是什么、由谁提供 | [架构](../docs/Android%20WebView/architecture.md)、[WebView 提供程序](../docs/Android%20WebView/webview-providers.md)、[发布通道](../docs/Android%20WebView/channels.md) | pywebview 的 Android 后端直接跑在系统 WebView 上，无自有内核；内核行为不受 pywebview 控制（[11 §构建链](API专题解析/11-Android后端与jnius桥接.md)） |
| UI 线程 / Chromium 视图线程约束 | [线程](../docs/Android%20WebView/threading.md) | Kivy 宿主 + jnius 的 UI 线程调度；`evaluate_js` 结果经 `JavascriptValueCallback`（[11](API专题解析/11-Android后端与jnius桥接.md)） |
| Java 侧桥接对象生命周期 | [Java Bridge](../docs/Android%20WebView/java-bridge.md) | `interop/android` 的 7 个 Java 类（`PyJavascriptInterface` 等），预编译为 `lib/pywebview-android.jar`（[11 §构建链](API专题解析/11-Android后端与jnius桥接.md)、[10 §5.4](API专题解析/10-Windows后端与WebView2.md)） |
| 加载/新窗口/全屏/布局行为 | [加载机制](../docs/Android%20WebView/how-does-loading-work.md)、[onCreateWindow](../docs/Android%20WebView/how-does-on-create-window-work.md)、[全屏](../docs/Android%20WebView/full-screen.md)、[布局](../docs/Android%20WebView/web-page-layout.md)、[insets](../docs/Android%20WebView/insets.md)、[导航栏](../docs/Android%20WebView/navbar.md) | Android 后端的 `load_url`/`load_html` 走 `WebView.loadUrl/loadDataWithBaseURL`，行为细节以官方文档为准 |
| Cookie 与本地 URI | [Cookie](../docs/Android%20WebView/cookies.md)、[CORS 与 WebView API](../docs/Android%20WebView/cors-and-webview-api.md) | `platforms/android/__init__.py:135-150` 经 jnius 调 `CookieManager` 与 `WebView.setCookies`（对照桌面端 [10 §3.2 `get_cookies`](API专题解析/10-Windows后端与WebView2.md)） |
| 内核调试开关 | [命令行参数](../docs/Android%20WebView/commandline-flags.md)、[网络调试](../docs/Android%20WebView/net-debugging.md)、[开发者界面](../docs/Android%20WebView/developer-ui.md) | pywebview 不暴露 `WebView.setWebContentsDebuggingEnabled`，需绕过封装 |
| 真机测试与缺陷报告 | [测试编写](../docs/Android%20WebView/contributing-tests.md)、[测试执行](../docs/Android%20WebView/test-instructions.md)、[缺陷报告](../docs/Android%20WebView/bugreport.md) | 上游 `tests/android/` 实机套件口径见 [测试专题解析 18](测试专题解析/18-android真机测试专题.md) |
| 版本差异判断 | [FAQ](../docs/Android%20WebView/faq.md)、[Web 平台兼容性](../docs/Android%20WebView/web-platform-compatibility.md)、[旧系统行为](../docs/Android%20WebView/legacy-os-behavior.md) | 多机型行为不一致时先查 API 级别差异，再判断是否 pywebview 层问题 |

### 2.6 质量与自动化

| 场景 | WebView 官方文档 | pywebview 对接点 |
|---|---|---|
| CDP 取证 / 远程调试 | [CDP](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md)、[远程调试](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/remote-debugging.md) | `settings['REMOTE_DEBUGGING_PORT']` → `--remote-debugging-port`（[10 §3.4](API专题解析/10-Windows后端与WebView2.md)）；`--remote-allow-origins` 须使用方自补（[02 诊断表](02-不变式与诊断表.md)） |
| Playwright 附着 WebView2 | [Playwright](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/playwright.md)、[WebDriver](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/webdriver.md) | 零改源码注入 + CDP 双通道实践见 [开源社区案例 · 零改源码注入](../开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md)、[外部质检与截图首帧](测试专题解析/19-外部质检与截图首帧.md) |
| 打印 | [打印](../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/print.md) | pywebview 未封装打印，需绕过 |

## 3. 尚未被正文引用的 WebView 官方文档资产（收编入口）

全技能引用扫描结果（截至本篇）：WebView2 侧 **80 篇实质文档 100% 已被 SKILL.md 引用**；真正未引用的 254 项集中在三类高频资产，用法如下：

### 3.1 `release-notes/runtime/`（84 篇，v76–v160）

**不是通读对象**，是**按运行时版本号定位**的排障索引。用法：从注册表 `EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}` 的 `pv` 读出本机运行时主版本 → 直接打开对应篇（如 [v159](../docs/Microsoft%20Edge%20WebView2%20Runtime/release-notes/runtime/159.md)）→ 找 **Known Issues** 段。典型收益：

- [v159](../docs/Microsoft%20Edge%20WebView2%20Runtime/release-notes/runtime/159.md) 明确「v159 起 Fixed Version 部署须为运行时目录配置/保留 ACL；**不要用 `--no-sandbox` 作为规避手段**」——这与 [02 诊断表](02-不变式与诊断表.md) 的「仅命中已知缺陷版本才条件追加 `--no-sandbox`」互为印证：官方口径是修 ACL 而非关沙箱。
- 其它版本的行为变更（`WebMessageReceived` 语义、DevTools 限制、进程调整）在现象「升级后回归」时按版本查。

### 3.2 `release-notes/sdk/`（101 篇）

`webview/lib/` 随包的 `Microsoft.Web.WebView2.Core.dll` 属于 **SDK 侧资产**（[10 §5](API专题解析/10-Windows后端与WebView2.md)）。当升级 pywebview 快照后 WebView2 行为变化、或想确认 dll 目标框架/新增 API 时，按 dll 的 `AssemblyInformationalVersion` 定位对应 sdk 篇。

### 3.3 `reference/javascript/`（12 篇 YAML）

`window.chrome.webview` 的**官方 JS API 参考**（`postMessage`/`addEventListener`/`HostObject*` 全家）。用途：

- 写前端页面时查 `postMessage` 的合法参数形态（对象可带 `source`/`additionalObjects`，pywebview 的 `FilesDropped` 特判就用了 `additionalObjects`，见 [12 §4.2](API专题解析/12-js注入层与模板插值.md)）；
- 评估「官方 HostObject 路线 vs pywebview 自定义 JS 注入」时对照 [HostObjectSyncProxy](../docs/Microsoft%20Edge%20WebView2%20Runtime/reference/javascript/hostobjectsyncproxy.yml) 等 7 个代理类的语义。
- 索引入口：[reference/javascript](../docs/Microsoft%20Edge%20WebView2%20Runtime/reference/javascript/index.yml)、[release-notes 总索引](../docs/Microsoft%20Edge%20WebView2%20Runtime/release-notes/index.md)。

`release-notes/includes/`（5 篇模板）与 `landing/index.yml` 为文档站生成件，**不面向读者查阅**，忽略。

## 4. 与 10 篇 §5（`webview/lib`）的交叉阅读路径

1. **dll 从哪来** → 官方 [WinForms 入门](../docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/winforms.md) 的 NuGet 包结构 ↔ pywebview `lib/` 双布局（[10 §5.1](API专题解析/10-Windows后端与WebView2.md)）。
2. **运行时缺失** → [分发](../docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md) 的检测/安装/随包三模式 ↔ KLine `installer_source/` 离线分发实践。
3. **版本异常** → `release-notes/runtime/<版本>` ↔ [02 诊断表](02-不变式与诊断表.md) 的 159.x 沙箱行（v159 已知问题即出处）。
4. **android.jar** → [11 §构建链](API专题解析/11-Android后端与jnius桥接.md) + [10 §5.4](API专题解析/10-Windows后端与WebView2.md) 的合规（LICENSE 随包）。

## 5. 边界声明

- 本篇只做「场景 → WebView 官方文档 → pywebview 对接点」的映射与未引用资产收编，**不重复** WebView 官方文档正文（它们是上游快照，随 manifest 同步更新）；也不重复 04–12 篇的逐段源码解析（篇间分工见各篇开头）。
- Android 侧 35 篇文档全量引用状态：34/35 已被 SKILL.md 正文引用；`test-instructions.md`/`bugreport.md`/`device-setup.md` 等偏「向 AOSP 上游贡献」的文档与 pywebview 使用场景弱相关，仅在 2.5 表中标注用途，不强行纳入工作流。
