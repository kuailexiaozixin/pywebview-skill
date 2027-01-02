---
name: pywebview
description: >
  pywebview 是一个轻量的 Python 库，它嵌入原生 WebView 组件，在 Windows（WinForms/EdgeChromium/WinUI3）、macOS（Cocoa/WebKit）、Linux（GTK/Qt）和 Android（Kivy/buildozer 打包、android.webkit.WebView）上的桌面窗口中呈现 HTML/CSS/JavaScript UI。提供无需 HTTP 的双向 JavaScript↔Python 通信、用于本地资源的内置 Bottle HTTP 服务器，以及可从 Python 操作 DOM 的 API。窗口管理（大小、位置、全屏、无边框、多窗口）、原生菜单、文件/确认对话框，以及对 PyInstaller、Nuitka、py2app 等打包工具友好的设计，简化了分发工作。pywebview 适合用于原型开发或发布具有 Web UI 的跨平台桌面应用、封装现有 Web 应用，或构建需要 Python 后端与浏览器前端紧密集成的工具，同时保持生成的可执行文件体积较小。
license: MIT
---

# pywebview 参考技能

本技能为 **pywebview 库的使用参考**。核心价值：
让 AI 在写 pywebview 应用时能查阅上游源码理解 API 行为、参考示例的架构模式、按不变式排查异常、按 SOP 从零走到可分发。

## 选型认知：先想清楚该不该用、用在哪一层

> 写第一行代码前先过这一节。它来自对 Microsoft WebView2 / Tauri / Electron 官方文档与公开工程研究的取舍归纳；只讲稳定的选型取舍逻辑，不写易变的体积/版本数字——这类数字须在你自己的目标平台与依赖版本上实测核对，不要从本节直接照搬。

**两个正交维度，别混为一谈**：① 有没有 GUI——图形界面强在可发现性、即时反馈、防错护栏与视觉/多状态任务，弱在自动化、可复现与批量操作；无 GUI（CLI/headless）正好相反，强在脚本化、可组合、低开销、远程运行，弱在可发现性与记忆负担。判据：探索性/一次性/新手任务选 GUI，重复/批量/自动化选 CLI，复杂场景可两者混合。② 套不套 WebView——Web/PWA（触达最大、权限最小）→ WebView 壳（本技能所在层，居中）→ 自带引擎的 Electron → 原生 GUI（能力最强、单平台），是一个「触达 ↔ 能力」的连续谱系。

**WebView 路线在 GUI 情景里的长处**：复用现成的 Web 组件生态、团队技能与跨端代码；声明式 UI 迭代快；可增量嵌入原生应用（如 Office 复用 web UI）。相较自带 Chromium 的 Electron，**系统 WebView（pywebview/Tauri/Wails）体积与内存更小、冷启动更快，引擎安全补丁随系统滚动下发**，代价是渲染引擎版本不可控、要测多端差异；Electron 反过来赢在渲染确定性与生态成熟度。按这个取舍选，而不是按名声。

**WebView 的固有风险——用之前就设防**（按六类记，逐条落到本技能既有纪律）：

1. **资源开销**：每个 WebView 实例带一组浏览器进程，内存随实例数增长，冷启动有首绘延迟 → 少建实例、共享环境、首屏用原生遮罩（见 [窗口几何与视觉控制](官方案例解读/03-窗口几何与视觉控制.md) 的首帧与加载遮罩节）。
2. **跨平台渲染差异**：WebView2/WKWebView/WebKitGTK 三套引擎版本不一，新 Web API 可能缺席 → 跨平台测试矩阵（见 [测试专题解析](源码解读/测试专题解析/README.md)）。
3. **安全边界放大**：网页在浏览器里是沙箱，进了宿主壳后桥接可把 XSS 升格为本地文件读取甚至 RCE；web→桌面迁移存在 CSP 执行偏差、敏感数据泄露、第三方越权访问文件系统的语义鸿沟 → 校验消息来源、拒绝泛型代理、最小暴露面（见 [桥接与求值](官方案例解读/01-桥接与求值.md) 令牌禁令）。
4. **交互与无障碍**：快捷键与浏览器不同、无障碍树由系统合成且跨平台不一、合成层截图有空洞 → 关键快捷键自建、a11y 与截图实测。
5. **通信延迟**：UI↔后端走 IPC，频繁通信增 CPU → 投递而非求值、消息批量化（见 [桥接与求值](官方案例解读/01-桥接与求值.md) 的求值通道）。
6. **分发责任**：自带引擎者自担引擎补丁与升级，系统 WebView 者把补丁外包给系统 → 构建隔离、静态校验、优雅退出（见 [打包与冻结](官方案例解读/07-打包与冻结.md)）。

> 一句话：轻量工具、内部工具、复用 Python 后端 → 本技能适用；只有要求像素级渲染一致、重度依赖最新 Web 特性、或需要深度单平台原生整合时才另评估路线——但这是按具体约束判断，不是一刀切禁用。

***

## 上游同步机制

本技能的代码目录（`pywebview/`、`开源社区案例/*/`）与三份官方文档（`docs/Microsoft Edge WebView2 Runtime`、`docs/Android WebView`、`pywebview/docs`，后者随 pywebview-core 快照同步）是**上游快照**，通过 manifest 驱动的同步机制跟踪更新：

```
manifest.json（逐 source 登记 + per-source exclude 规则 + 社区案例 scope 白名单；PPX 手工策展不登记、不随 sync；webview2-docs 与 android-webview-docs 为 monorepo 子树源走三段式逐 blob 同步）
    ↓
sync_upstream.py（检测远端 HEAD vs pinned_sha → 下载 tarball / 子树逐 blob → 排除 → 社区案例 scope 裁剪 → 原子替换 → 更新 manifest）
    ↓
track_upstream.py（四线漂移检测：远端 SHA / 功能代码锚点 / 快照指纹 / 自研文件防覆盖契约）
    ↓
SYNCLOG.md（每次 sync 追加一行：日期 / 来源 / 方式 / 新 commit / 规模）
```

**运行同步**（三份脚本均位于技能根目录）：

```bash
python track_upstream.py            # 只看状态，不写入
python track_upstream.py --strict   # 任何漂移即 exit 1（CI 用；含第 4 线自研文件防覆盖契约）
python check_self_authored_contract.py  # 单跑自研文件防覆盖契约（离线只读）
python sync_upstream.py --check     # 报告各 source 是否有新 commit，不写入
python sync_upstream.py             # 全量同步有更新的 source
python sync_upstream.py --force pywebview-core  # 强制重拉某 source
```

**约束**：

* [`manifest.json`](manifest.json) 的 `exclude` 列表在同步替换前剔除无用文件（.git/、CI 配置、文档构建产物、品牌素材），**不影响 pywebview 运行功能代码**；仓库只分发自研编排内容与 `LICENSE`，上游快照不进 Git，首次使用执行 `python sync_upstream.py` 按台账在本地补全（快照缺失也会触发拉取，不因 pinned SHA 已一致而跳过）

* 社区案例（`开源社区案例/*/`，PPX 手工策展除外）另设 `manifest.json` 的 `scope` 白名单（[`sync_upstream.py`](sync_upstream.py) `apply_scope`）：同步时**只提取 pywebview 相关代码**——文本源码内容命中 `webview/pywebview/js_api/create_window/evaluate_js/js_bridge/window.pywebview/chrome.webview` 之一即保留，或路径命中该案例的 `keep`/`keep_globs`（解读文档引用、但内容未命中上述关键字的文件）；媒体、模型、exe/dll、无关文档与前端构建产物一律不拉取，避免整仓落盘。

* `开源社区案例/开源社区案例解读/`、`官方案例解读/`、`源码解读/`、`SKILL.md`、`README.md`、[`manifest.json`](manifest.json)、[`SYNCLOG.md`](SYNCLOG.md) 及根目录三份同步脚本（[`sync_upstream.py`](sync_upstream.py) / [`track_upstream.py`](track_upstream.py) / [`check_self_authored_contract.py`](check_self_authored_contract.py)）是**自研编排/解读文件**，绝不随上游替换；`docs/Microsoft Edge WebView2 Runtime` 与 `docs/Android WebView` 是同步产物（官方一手文档）。本技能不含项目脚手架、UI 验证或自动化脚本，相关能力由使用方自带工具或外部现成工具承担

* 功能代码锚点（[`track_upstream.py`](track_upstream.py) 第 2 线）：[`webview/__init__.py`](pywebview/webview/__init__.py)、[`webview/js/api.js`](pywebview/webview/js/api.js)、[`webview/platforms/edgechromium.py`](pywebview/webview/platforms/edgechromium.py)、[`webview/window.py`](pywebview/webview/window.py) 必须存在

* 自研文件防覆盖契约（[`track_upstream.py`](track_upstream.py) 第 4 线，独立入口 [`check_self_authored_contract.py`](check_self_authored_contract.py)）：上述自研清单（含 `LICENSE`）须全部在位且不得落入 [`manifest.json`](manifest.json) 任一上游快照 `local_dir`；同时校验自研文档的相对链接无断链且不越出技能根目录、不引用外部技能名或本机绝对路径，防同步替掉自研编排文档与脚本，也保证技能可独立分发

* 快照指纹为「posix 相对路径 + 文件完整字节」的全量 SHA-256（唯一实现 `sync_upstream.py:_snapshot_fingerprint`，`track_upstream.py` 直接复用），不再截断前 1024 字节；改文件尾部同样会失配，全部 10 个来源均登记 `snapshot_sha256`

***

## 使用工作流 SOP

整条主线是「需求分析 → 定后端 → 选骨架（含多窗口）→ 一个 js\_api Controller → 4 模式选桥 → **投递而不求值** → 收敛安全暴露面 → **自动化测试兜底** → 按 `sys.frozen` 打包并随分发自检 → debug 排障」，下面按这条顺序逐阶段展开，从零走到可分发；**每阶段末尾有「判据」闸门，不满足就停在本步解决，不进下一步**（判据缺失或存疑时先回看上一阶段判据，不要跳阶段）。

### 速查表（现象/目标 → 阶段 → 该看的文档）

遇到具体问题不必通读全部 SOP，按下表直接定位阶段与文档；阶段内部再用阶段末「判据」自检：

| 现象 / 目标                           | 阶段    | 该看的文档                                                                                                                                     |
| --------------------------------- | ----- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| 不确定该用 pywebview、或该在哪一层套 WebView   | 阶段 0  | 顶部「选型认知」节 + 各解读目录 README                                                                                                                  |
| 窗口一闪即退 / 白屏 / 起不来                 | 阶段 1  | [WebView2 分发文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md) + [模块地图与行为路由](源码解读/01-模块地图与行为路由.md)                  |
| 选前后端骨架（js\_api vs REST vs WSGI）   | 阶段 2  | [Flask 前后端分离骨架](官方案例解读/09-Flask前后端分离骨架.md) 与 [Serverless 直调骨架](官方案例解读/10-Serverless直调骨架.md) + [pywebview 官方架构文档](pywebview/docs/guide/architecture.md)                                       |
| 桥接 4 模式怎么选（Pull/Push/Event/State） | 阶段 4  | [桥接与求值](官方案例解读/01-桥接与求值.md) + [线程模型与求值治理](开源社区案例/开源社区案例解读/02-线程模型与求值治理.md)                                                                |
| 窗口冻结 / 回调卡住                       | 阶段 6  | [线程模型与求值治理](开源社区案例/开源社区案例解读/02-线程模型与求值治理.md) + [不变式与诊断表](源码解读/02-不变式与诊断表.md)                                                              |
| XSS / 越权 / 暴露面太大                  | 阶段 7  | [pywebview 官方安全文档](pywebview/docs/guide/security.md) + [WebView2 官方安全文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md) |
| 窗口没渲染 / 点了没反应 / 布局溢出（要取证）         | 阶段 9  | [CDP 两条路线](官方案例解读/06-进程内CDP与远程调试端口.md) + [零改源码注入与双通道](开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md)                                                      |
| 打包后 exe 起不来 / 缺 DLL / 端口占用        | 阶段 10 | [打包与冻结](官方案例解读/07-打包与冻结.md) + [不变式与诊断表](源码解读/02-不变式与诊断表.md)                                                                               |
| 运行时排障、复现、CDP 取证                   | 阶段 11 | [不变式与诊断表](源码解读/02-不变式与诊断表.md) + [pywebview 官方调试文档](pywebview/docs/guide/debugging.md)                                                     |

### 总索引（阶段 × 解读文档 × 官方一手文档 × 判据）

机器可读的阶段矩阵，用于快速跳转与自检；「判据」列为该阶段末的闸门（12 个阶段正文末均已配判据，与下表一致，未通过则停在本阶段）。表中「官方一手文档」列混排了三套上游文档：pywebview 自有文档（`pywebview/docs/`）、微软 WebView2 文档（`docs/Microsoft Edge WebView2 Runtime/`）、Android WebView 文档（`docs/Android WebView/`）；后两套（WebView 平台文档）的场景索引——何时查哪套、每篇对应哪段源码、哪些资产未在正文引用——见 [WebView2 与 Android WebView 官方文档运用指南](源码解读/03-WebView2与AndroidWebView官方文档运用指南.md)。

| 阶段                | 解读文档                                                                                                           | 官方一手文档                                                                                                                                                      | 判据                                                    |
| ----------------- | -------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------- |
| 0 需求分析            | [案例选型与架构对照](开源社区案例/开源社区案例解读/07-案例选型与架构对照.md)、[API 用法与局限剖析](开源社区案例/开源社区案例解读/09-API用法与局限剖析.md)                   | [pywebview 概览与设计取向](pywebview/docs/guide/README.md)、[WebView2 浏览器特性总览](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/browser-features.md)             | 一句话说清「什么平台、装什么、怎么连、发给谁」                               |
| 1 环境与依赖           | [模块地图与行为路由](源码解读/01-模块地图与行为路由.md)                                                                              | [pywebview 官方安装文档](pywebview/docs/guide/installation.md)、[WebView2 分发文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md)               | `create_window`+`start()` 出一窗；**版本基准=仓库 commit（见阶段 1 首条），不用 PyPI 发行版** |
| 2 选骨架             | [Flask 前后端分离骨架](官方案例解读/09-Flask前后端分离骨架.md) 与 [Serverless 直调骨架](官方案例解读/10-Serverless直调骨架.md)                                                                                | [pywebview 官方架构文档](pywebview/docs/guide/architecture.md)                                                                                                    | 骨架与连接方式已定，业务逻辑落点明确                                    |
| 3 最小可运行 + js\_api | [桥接与求值](官方案例解读/01-桥接与求值.md)                                                                                    | [网页与原生互操作总览](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/communicate-btwn-web-native.md)                                                              | 一窗可跑，js\_api 单一 Controller 可被前端调用                     |
| 4 桥接选型            | [桥接与状态同步](开源社区案例/开源社区案例解读/01-桥接与状态同步.md)、[JS 桥全链路与模板插值](源码解读/API专题解析/05-expose与JS桥全链路.md)（章节 04/05/07/08，注入层见 12）                                   | [WebView2 官方线程模型](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/threading-model.md)                                                                   | 每个通信方向已映射到 4 模式之一                                     |
| 5 生命周期与事件         | [窗口生命周期](官方案例解读/02-窗口生命周期.md)                                                                                  | [WebView2 官方导航事件文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/navigation-events.md)                                                               | 关窗/首帧/崩溃恢复均有订阅或判据                                     |
| 6 线程模型            | [线程模型与求值治理](开源社区案例/开源社区案例解读/02-线程模型与求值治理.md)                                                                   | [Android WebView 与 UI 线程](docs/Android%20WebView/threading.md)                                                                                              | js\_api 方法启动后台任务即返回，结果投递回 JS                          |
| 7 安全              | [桥接与求值（暴露面与令牌纪律）](官方案例解读/01-桥接与求值.md)                                                                          | [pywebview 官方安全文档](pywebview/docs/guide/security.md)、[WebView2 官方安全文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)                     | 高权 API 有 token+host 白名单，`ALLOWED_ORIGINS` 已设，CDP 默认关闭 |
| 8 文件/内容/DOM       | [内容与 DOM](官方案例解读/04-内容与DOM.md)、[原生对话框与数据（Cookie/对话框）](官方案例解读/05-原生对话框与数据.md)                            | [加载本地内容](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/working-with-local-content.md)                                                                 | 文件对话框/切内容/DOM 均用已封装 API                               |
| 9 自动化测试           | [CDP 两条路线](官方案例解读/06-进程内CDP与远程调试端口.md)、[零改源码注入与双通道](开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md)、[测试专题解析](源码解读/测试专题解析/README.md) | [pywebview 官方 API 参考](pywebview/docs/api/README.md)                                                                                                       | 每个 js\_api 方法/handler 有用例，`smoke_test` 过              |
| 10 打包与分发          | [打包与冻结](官方案例解读/07-打包与冻结.md)、[WebView2 离线分发与打包排除](开源社区案例/开源社区案例解读/05-WebView2离线分发与打包排除.md)                      | [pywebview 官方冻结文档](pywebview/docs/guide/freezing.md)、[WebView2 分发文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md)                   | 冻结产物起得来、后端 hidden-import 齐、随包 WebView2 就位             |
| 11 调试与排障          | [不变式与诊断表](源码解读/02-不变式与诊断表.md)、[模块地图与路由](源码解读/01-模块地图与行为路由.md)                                                  | [pywebview 官方调试文档](pywebview/docs/guide/debugging.md)、[WebView2 官方 CDP 文档](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md) | 定位到违反的不变式并修正，或 CDP 复现并取证                              |

**CDP 职责归属（消阶段 9/11 交叉）**：CDP 机制（`REMOTE_DEBUGGING_PORT` 透传、双通道、进程内 `CallDevToolsProtocolMethodAsync` 配方）只在 [CDP 两条路线](官方案例解读/06-进程内CDP与远程调试端口.md) 与 [零改源码注入与双通道](开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md) 讲一次；**阶段 9 只把 CDP 当「测试/自动化取证通道」用**（喂进→截图/读 DOM/断言，回归兜底），**阶段 11 只把 CDP 当「排障取证手段」用**（复现线上窗口态、定位渲染异常），两者都不再重述机制，避免重复。

> 本技能的材料分布：上游源码快照在 `pywebview/`（禁手改，[`manifest.json`](manifest.json)/[`SYNCLOG.md`](SYNCLOG.md) 为同步清单与日志）；社区案例集在 `开源社区案例/`，其解读文档集在 `开源社区案例/开源社区案例解读/`（[专题总索引](开源社区案例/开源社区案例解读/README.md)，按功能主题组织的机制级深度解读）；原生窗口参考分别登记在阶段 2、阶段 9 的「看哪」。阶段 1 先看 [官方案例解读 · 桥接与求值](官方案例解读/01-桥接与求值.md) 与示例集定环境。

### 阶段 0 · 需求分析（先定「要什么」，驱动后续所有选择）

动手前把下面写清（答案直接决定阶段 1/2）：

* **窗口装什么**：本地 HTML / 自己的服务 URL / 现成远程 URL / WSGI app → 定阶段 2 骨架

* **前后端怎么连**：`js_api`（默认）还是 HTTP REST（前后端分离）；契约规模（方法数）

* **平台范围**：Win / macOS / Linux 各要哪些 → 定后端与 extras（各平台 WebView 引擎特性矩阵见 [pywebview 官方引擎文档](pywebview/docs/guide/web_engine.md)）

* **窗口形态**：普通窗口 / 无边框置顶 widget（`frameless`+`on_top`）/ 多窗口 / 托盘

* **分发目标**：源码跑 / PyInstaller 单文件 / 安装器；是否随包带 WebView2 运行时

* **进阶需求**：文件关联、单实例唤起、自动更新、远程调试端口

* **约束**：性能（阻塞任务能否移后台线程）、安全（暴露哪些 API、`ALLOWED_ORIGINS`）

**能力账本**：自带窗口 / 桥接 / DOM / 状态 / 下载 / 菜单 / 对话框；需自补托盘、任务栏、全局热键、单实例、自动更新、权限与签名（见 [托盘任务栏与全局热键](官方案例解读/12-托盘任务栏与全局热键.md)、[多进程与跨进程共享](官方案例解读/11-多进程与跨进程共享.md) 与 [打包与冻结](官方案例解读/07-打包与冻结.md)）；原生浏览器扩展 pywebview 未封装（winui3 后端有接入点可打通，或走油猴脚本替代，完整路线比较见 [扩展API签名与后端开关](源码解读/扩展专题解析/01-WebView2扩展API与后端接入点.md)，底层接入点见 [10-Windows后端与WebView2](源码解读/API专题解析/10-Windows后端与WebView2.md)）；多标签页须自建，方案比较与工程约束见 [多标签页方案（三篇）](源码解读/多标签页专题解析/README.md)；窗口与事件源码见 [窗口与事件专题解析](源码解读/窗口与事件专题解析/)，运行时注入与原生能力见 [运行时注入专题解析](源码解读/运行时注入专题解析/)，设置与调试见 [设置、调试与冻结](源码解读/API专题解析/17-设置、调试与冻结.md)。**已知限制**：Windows 透明窗口与 shadow 互斥、click-through 未解、frameless 缩放依赖 WinUI3（见 [窗口几何与视觉控制](官方案例解读/03-窗口几何与视觉控制.md) 的透明节）。

理解社区案例的架构形态对照、设计思想与 API 精解时读 [案例选型与架构对照](开源社区案例/开源社区案例解读/07-案例选型与架构对照.md)、[设计思想与工程准则](开源社区案例/开源社区案例解读/08-设计思想与工程准则.md) 与 [API 用法与局限剖析](开源社区案例/开源社区案例解读/09-API用法与局限剖析.md)。判断「系统引擎到底能给我什么」时，从 [WebView2 文档总入口](docs/Microsoft%20Edge%20WebView2%20Runtime/index.md) 进入，先看 [pywebview 概览与设计取向](pywebview/docs/guide/README.md) 确认轻量、不打包浏览器的定位，再对照 [WebView2 浏览器特性总览](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/browser-features.md) 与 [WebView2 功能与 API 全景](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/overview-features-apis.md) 摸清底层能力的边界，避免把浏览器里理所当然、嵌入式 WebView 却缺失的特性写进需求；要找现成原生范例可顺着 [WebView2 示例索引](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/index.md) 与 pywebview 的 [示例文档索引](pywebview/docs/examples/README.md) 定位，遇到官方文档未解答的问题再查 [联系方式](docs/Microsoft%20Edge%20WebView2%20Runtime/contact.md) 寻求上游支持渠道。

面向 Android 平台评估 WebView 能力时，从 [Android WebView 文档总览](docs/Android%20WebView/README.md) 与 [架构总览](docs/Android%20WebView/architecture.md) 理解系统 WebView 的定位，对照 [Web 平台兼容性目标](docs/Android%20WebView/web-platform-compatibility.md) 与 [旧版本系统行为差异](docs/Android%20WebView/legacy-os-behavior.md) 判断跨平台渲染一致性的边界。

**判据**：能一句话说清「什么平台、装什么、怎么连、发给谁」，并已判定用不用 pywebview。说不清先补需求，不进入编码。

### 阶段 1 · 环境与依赖（先探后写）

* **版本基准＝仓库源码，不用 PyPI 发行版**：本技能全部 API/行为描述以 [`manifest.json`](manifest.json) 锁定的 `pywebview/` 仓库 commit 快照为准（`pinned_sha` + `snapshot_sha256` 判定，而非 `importlib.metadata` 版本号）。PyPI 最新版落后 master 约 90 个 commit，**不含** WinUI3 后端、`JS_API_MAX_DEPTH`、JS 桥 token 校验等本文档记录的能力，装它会导致能力账本与实际不符。安装只用仓库源码：本技能自带 `pywebview/` 快照（`sync_upstream.py` 补全后），`pip install -e ./pywebview` 即可（editable，Python ≥3.10）；无快照时 `git clone https://github.com/r0x0r/pywebview` 装同法。**setuptools_scm 坑**：`pyproject.toml` 用 `dynamic=["version"]` + `[tool.setuptools_scm]` 写 `webview/_version.py`，tarball/快照无 `.git` 时构建取不到版本——安装前显式给 `SETUPTOOLS_SCM_PRETEND_VERSION`（值取 manifest `pinned_sha` 前缀，如 `SETUPTOOLS_SCM_PRETEND_VERSION=<pinned_sha前10位>`），Windows 为 `$env:SETUPTOOLS_SCM_PRETEND_VERSION`。extras 同步用仓库 `pyproject.toml` 的 `[project.optional-dependencies]` 全集，不要套 PyPI 元数据

* 定平台→定后端：Windows→WebView2(`edgechromium`)、macOS→Cocoa/WebKit、Linux→GTK/Qt；`gui=` 可强制

* 装 extras（源码安装时以仓库 `pyproject.toml` 为准）：`[edgechromium]`/`[qt]`/`[gtk]`/`[ssl]`（本地 https 自签证书）/`[winui3]`（Win11，需 Py3.11+，**仅仓库源码提供，PyPI 无此 extra**）

* Windows 前置：WebView2 运行时缺失→「窗口一闪即退/空白」；检测/安装/随包分发见 [KLinePlayground](开源社区案例/KLinePlayground/) 的 `installer_source/`。运行时两种分发模式（Evergreen 常青 / Fixed Version 定版）的取舍、随包文件清单见 [WebView2 官方分发文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/distribution.md)；各平台依赖清单以仓库 `pyproject.toml` 的 `[project.optional-dependencies]` 为准（`[edgechromium]` 的 pythonnet、`[gtk]` 的 PyGObject、`[qt]` 的 QtPy、`[ssl]` 的 cryptography、`[winui3]` 的 winrt-* 等）；安装步骤与 WebView2 运行时说明见 [pywebview 官方安装文档](pywebview/docs/guide/installation.md)（该页 `pip install pywebview` 一行**只适用于 PyPI 发行版，本技能不用**——一律按首条的仓库源码安装法）

* 拉依赖/上游的网络诊断：直连→代理→顶 IP 逐级降级

要把某个宿主平台的 WebView2 真正跑起来，沿 [WebView2 入门教程索引](docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/get-started.md) 选对应宿主：原生 [Win32](docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/win32.md)、[WinForms](docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/winforms.md)、[WinUI](docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/winui.md) 与 [WinUI2](docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/winui2.md)、[WPF](docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/wpf.md)，以及嵌入式场景的 [HoloLens2](docs/Microsoft%20Edge%20WebView2%20Runtime/get-started/hololens2.md)；落到平台细节时再查 [Win32](docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/win32.md)、[WinForms](docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/winforms.md)、[WPF](docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/wpf.md)、[WinUI2/UWP](docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/winui2-uwp.md)、[WinUI3/Windows App SDK](docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/winui3-windows-app-sdk.md) 与 [HoloLens2/Unity](docs/Microsoft%20Edge%20WebView2%20Runtime/platforms/hololens-2-unity.md) 的 platform 指南，其中预览通道与运行时就绪准备见 [机器环境准备](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/machine-setup.md)，要照着完整原生宿主工程搭环境可分别参考 [WinUI3 示例](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2-winui3-sample.md) 与 [UWP 示例](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2_sample_uwp.md)；至于常青版与定版运行时各自的更新责任与离线取舍，[Evergreen 与 Fixed Version 对比](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/evergreen-vs-fixed-version.md) 给出了与本阶段随包分发决策对应的判据。

Android 后端的环境准备沿 [快速上手](docs/Android%20WebView/quick-start.md)、[构建说明](docs/Android%20WebView/build-instructions.md) 与 [设备准备](docs/Android%20WebView/device-setup.md) 落地，分发形态与提供程序选择见 [WebView 提供程序](docs/Android%20WebView/webview-providers.md) 与 [发布通道](docs/Android%20WebView/channels.md)。

**判据**：`import webview` + `create_window("t","about:blank")` + `start()` 出一窗即环境 OK。

### 阶段 2 · 选骨架（「窗口装什么 + 前后端怎么连」）

| 骨架                          | 适用                  | 示例                                                                                           |
| --------------------------- | ------------------- | -------------------------------------------------------------------------------------------- |
| **内置 server + js\_api**（默认） | 前后端紧耦合、需双向通信        | WatermarkRemover-AI、StellarHub、react-boilerplate                                             |
| **自己的 WSGI/Flask 作 URL 源**  | 前后端彻底分离             | KLinePlayground                                                                              |
| **HTML 字符串 / 本地文件**         | 单页、轻量               | 上游 `simple_browser`、littodoo（`html=`）                                                        |
| **远程 URL**                  | 只当壳套现成网页            | 上游 `change_url`                                                                              |
| **多窗口（主面板 + 悬浮件）**          | 常驻 widget、托盘唤起、形态切换 | 形态裁剪与首帧见 [窗口几何与视觉控制](官方案例解读/03-窗口几何与视觉控制.md)；托盘与原生外壳见 [托盘任务栏与全局热键](官方案例解读/12-托盘任务栏与全局热键.md)       |
| **多进程（非阻塞 GUI）**            | 后台重活在独立进程、GUI 不阻塞   | 官方 `multiprocess` 示例（独立进程 + 消息代理）；**不要 pickle Window**，见 [多进程与跨进程共享](官方案例解读/11-多进程与跨进程共享.md) |

* js\_api vs REST：默认 js\_api；纯前后端分离才走 REST（KLine）。首次上手对照 [pywebview 概览](pywebview/docs/README.md)、[Usage 最小用法](pywebview/docs/guide/usage.md) 与 [API 参考](pywebview/docs/api/README.md) 核对参数与返回值签名，四种应用骨架的取舍与业务逻辑放哪见 [pywebview 官方架构文档](pywebview/docs/guide/architecture.md)，而一旦要越过 pywebview 封装直接核对底层接口的参数与行为，则以 [WebView2 API 参考入口](docs/Microsoft%20Edge%20WebView2%20Runtime/webview2-api-reference.md) 为准，需要完整代码样板时按形态对照 [API 综合示例](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2apissample.md)、[浏览器](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2browser.md)、[WinForms 浏览器](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2windowsformsbrowser.md) 与 [WPF 浏览器](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2wpfbrowser.md)。

* widget 型：`frameless + on_top + background_color`（littodoo）。

* 骨架样板直接取自上游示例：前后端分离看 [`flask_app/`](pywebview/examples/flask_app/)、无 HTTP 服务看 [`todos/`](pywebview/examples/todos/)、多窗口与托盘看官方案例解读；本技能不附带项目脚手架脚本，由使用方按上表选型落代码

**判据**：骨架与连接方式已定，业务逻辑落点明确（走 js\_api 还是 REST、哪些方法进 js\_api、哪些留后端）。

### 阶段 3 · 最小可运行 + js\_api Controller

```python
import webview
class Api:            # 唯一通信通道；方法名即契约（前端可调用面）
    def ping(self): return "pong"
win = webview.create_window("T", "index.html", js_api=Api())
webview.start()
```

* **单一 Controller 原则**：Python 侧只传一个类给 `js_api=`；JS 不能直接碰文件/进程/DB。简单=一个类 13 方法（WatermarkRemover）；复杂=多模块聚合成一个实例（StellarHub 5 个 mixin 模块 / AutoRewarder 59 个公开方法 / PPX `JavascriptAPI`）。

Web 与原生互操作的整体形态见 [网页与原生互操作总览](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/communicate-btwn-web-native.md)；当 Controller 要从宿主侧主动把对象投影给页面时，先读 [宿主对象注入 JS](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/hostobject.md) 理解暴露面的代价，需要让页面调用 Windows 运行时能力时再沿 [从 JS 调 WinRT](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/winrt-from-js.md) 与 [WinRT/JS 类型转换](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/winrt-js-conversion.md) 核对类型边界——这几篇是底层机制参考，pywebview 的 `js_api` 已经把常见互操作收窄成单一 Controller，日常开发不必绕过它。

pywebview 的 Android 后端通过 `addJavascriptInterface` 暴露桥接对象，其对象生命周期、参数与返回值转换、线程约束与安全边界见 [WebView Java Bridge](docs/Android%20WebView/java-bridge.md)。

**判据**：最小可运行已通——`create_window` + `js_api=Api()` + `start()` 出窗，前端能调到 `Api` 方法（单一 Controller，方法名即契约）。

### 阶段 4 · 桥接选型（JS↔Python 4 模式，按需组合）

| 模式                      | 触发场景       | 机制                                               |
| ----------------------- | ---------- | ------------------------------------------------ |
| **Pull** JS→Python      | 用户操作       | `await pywebview.api.m()`                        |
| **Push** Python→JS      | 单事件通知      | `evaluate_js("fn()")`                            |
| **Event** Python→JS（解耦） | 一次事件多消费方   | `dispatchEvent(CustomEvent)`                     |
| **State** Python→JS（持续） | 高频状态（>1/s） | `window.state.k=v` + JS `state.addEventListener` |

本地文件与跨域访问的行为（含 `intent://`、`content://`、`file:///android_asset`、`shouldInterceptRequest`）见 [CORS 与 WebView API](docs/Android%20WebView/cors-and-webview-api.md)，内核级调试开关见 [命令行参数](docs/Android%20WebView/commandline-flags.md)。

**判据**：用户触发→Pull；完成/出错→Push；多方响应→Event；高频小更新→State；大量且要顺序→专用线程有序队列（StellarHub `JsSender`）。社区案例中的双向 state、RPC 窄接口与 JSON 消息桥实践见 [桥接与状态同步](开源社区案例/开源社区案例解读/01-桥接与状态同步.md)，跨语言调用链见 [JS 桥全链路与模板插值](源码解读/API专题解析/05-expose与JS桥全链路.md)（章节 04/05/07/08，注入层见 12）；页面侧脚本的编写约束与执行时机参考 [JS 侧开发要点](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/javascript.md)。

### 阶段 5 · 生命周期与事件

* `webview.start(func, window)`：窗口就绪后回调（littodoo 用它装原生 helper）

* `window.events.shown.wait()`：需同步等「首次显示」时（littodoo `on_loaded`）

* 全事件集 `initialized/shown/loaded/before_load/closing/closed/minimized/...`（StellarHub 全订阅）；导航类事件的标准时序与 navigation ID 见 [WebView2 官方导航事件文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/navigation-events.md)

* `closing` handler `return False` → 取消关闭（AutoRewarder 关到托盘）

* **首帧判据**：WebView2 冷启动有首绘延迟 → 页面铺遮罩、`loaded` 投递 `__bootDone()`、看门狗超时兜底；细则见 [窗口几何与视觉控制](官方案例解读/03-窗口几何与视觉控制.md) 的首帧与加载遮罩节

健壮的应用还要处理渲染进程本身崩溃或退出的情形，[进程崩溃/退出的事件处理](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/process-related-events.md) 说明了恢复路径；若页面里有 iframe 需要参与事件与上下文判断，则按 [iframe/frame 的处理](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/frames.md) 区分主文档与子帧，避免把子帧导航误当成整窗跳转。

**判据**：关窗/首帧/崩溃恢复均已订阅对应事件，`closing` 取消与 `loaded` 兜底路径明确，子帧与整窗跳转已区分。

### 阶段 6 · 线程模型（**防 UI 冻结的硬规则**）

阻塞操作（IO/子进程/网络/AI 推理）**绝不在 js\_api 主线程同步跑**——会冻整个窗口。三选一：

* daemon thread + `Lock` + `Event`（可取消，WatermarkRemover）

* 每窗口一线程有序队列 + 超时/冻结检测（StellarHub `JsSender`）

* 多锁分离 + 后台加载（AutoRewarder）

Android WebView 的 UI 线程与 Chromium 视图线程约束见 [Android WebView 与 UI 线程](docs/Android%20WebView/threading.md)。

**判据**：js\_api 方法「启动后台任务立即返回」，结果**投递**回 JS，不在回调里同步求值。高频更新同 key 合并 + token 丢过期帧；卡住时在独立线程对回调内求值做计时定性，再按所用版本的线程模型处理，细则见 [桥接与求值](官方案例解读/01-桥接与求值.md)，社区案例的有序求值队列与后台任务实践见 [线程模型与求值治理](开源社区案例/开源社区案例解读/02-线程模型与求值治理.md)。**底层权威**：WebView2 依赖 UI 线程消息泵、阻塞它（如同步等待求值）会让事件与回调都不执行，异步事件需用 deferral 且异常时也要完成——见 [WebView2 官方线程模型](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/threading-model.md)；承载这套消息泵的核心对象边界见 [CoreWebView2Environment/Controller](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/environment-controller-core.md)，理解它们的生命周期有助于判断哪些操作只能在环境创建前配置。

### 阶段 7 · 安全（暴露面最小化）

桌面壳把网页风险放大为本地能力风险，按「**token + host 白名单 + 最小 CDP 暴露面**」三件套落地，再叠 pywebview 自带的来源控制：

* **桥接基础**：js\_api 走 token 防跨窗口注入；敏感方法加 `@_protected`（JS 调不到 `load_url`/`evaluate_js` 等）；多源应用设 `webview.settings['ALLOWED_ORIGINS']`，`JS_API_MAX_DEPTH` 防递归；`load_url`/`load_html` 是 protected——防 XSS 换 URL 逃逸。

* **① 业务 token 二次校验**：对「打开原文/外链/任意 URL」这类高权 API，前端从 `window.pywebview.token` 取值并随调用传入，Python 侧用 `hmac.compare_digest` 与 `webview.token` 恒时比对，不匹配即拒绝；token 不落日志、不写进 URL 查询串或第三方请求。它防其他窗口/本机页面伪造调用，不替代 `ALLOWED_ORIGINS`。

* **② 业务侧 host 白名单**：所有来自页面的 URL 在 Python 侧解析校验——仅 `http`/`https`、拒绝带 userinfo 的 URL、host 精确匹配或按 `.` 边界的子域匹配、相对路径解析回自身 origin，拒绝 `javascript:`/`file:`/`data:` 与未知域名。`ALLOWED_ORIGINS` 管「哪个页面能拿桥」，host 白名单管「这个 API 能打开哪里」，不可互替；前端隐藏/禁用按钮不算校验。

* **③ 最小 CDP 暴露面**：`REMOTE_DEBUGGING_PORT` 只在需要时开并绑回环；`--remote-allow-origins=http://127.0.0.1` 定死本地 origin，禁止 `*`；`--no-sandbox` 只在**运行态判据**确认渲染进程被沙箱阻断（CDP 目标已建但 `pid` 为空、进程树无 renderer）时条件注入，结论落盘记账并提供显式覆写开关，**不得按 Runtime 主版本号一刀切**、不作默认；复用旧壳用页面级 CDP 握手，不以 `/json/version` 200 为准；发布版默认关闭 CDP。参数注入见 [CDP 两条路线](官方案例解读/06-进程内CDP与远程调试端口.md) 的 CDP origin 收敛节，故障判据见 [不变式与诊断表](源码解读/02-不变式与诊断表.md)。

* **凭证与持久化**：（github 红线）凭证值不打印、不落库、不跨子任务传；需持久化登录态时显式 `storage_path` + `private_mode=False`，让 WebView2 管理 cookie，退出/切换用户走清除浏览数据，不靠删目录。

* **权威依据**：pywebview 三层安全模型（哪些页面拿 JS API / API 里能调什么 / 调用如何认证）见 [pywebview 官方安全文档](pywebview/docs/guide/security.md) 与 [跨域桥接](pywebview/docs/guide/interdomain.md)；WebView2 侧的「视所有网页内容为不可信、拒绝泛型代理、用 JSON 传消息、按 origin 调整设置、禁用非必需能力」见 [WebView2 官方安全文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/security.md)。围绕同一条信任链，用户数据的持久化边界见 [数据隐私](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/data-privacy.md)，需要嵌入凭据时走 [基本认证](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/basic-authentication.md) 而不是自己拼认证头，退出登录或切换用户时用 [清除浏览数据](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/clear-browsing-data.md) 对应到 [原生对话框与数据](官方案例解读/05-原生对话框与数据.md) 记录的 `clear_data()` 调用约束。

**判据**：高权 API 已加 token+host 白名单二次校验，`ALLOWED_ORIGINS` 已设，CDP 默认关闭、发布版无调试端口。

### 阶段 8 · 文件 / 内容 / DOM

* 文件对话框：`window.create_file_dialog(webview.FileDialog.OPEN/FOLDER/SAVE)`

* 切内容：`load_url`/`load_html`/`load_css`（`load_css` 不重载页面，适合切主题）

* DOM 操控：`window.dom.get_elements(...)` / `.click()`（全走 evaluate\_js）；完整 DOM API 用法见 [pywebview 官方 DOM 文档](pywebview/docs/guide/dom.md)

内容怎么进窗口决定资源路径与权限分叉，[加载本地内容](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/working-with-local-content.md) 与 [静态内容托管](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/static.md) 分别讲清本地文件与内置服务的取舍；在此基础上要定制界面，右键菜单与外壳能力见 [自定义右键菜单](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/context-menus.md) 和 [自定义 UI](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/customize-ui.md)，需要打印报表时查 [打印](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/print.md)，涉及可视化承载与合成层定制时对照 [WinComp 示例](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/webview2samplewincomp.md)。这些属于原生 WebView2 的底层写法，日常优先用 pywebview 已封装的 `load_url`/`load_html`/`create_file_dialog`/菜单 API，只在封装够不到时按它们补能力。

网页内容呈现与数据管理按问题查 [页面加载机制](docs/Android%20WebView/how-does-loading-work.md)、[onCreateWindow 处理](docs/Android%20WebView/how-does-on-create-window-work.md)、[全屏行为](docs/Android%20WebView/full-screen.md)、[网页布局](docs/Android%20WebView/web-page-layout.md)、[窗口 insets](docs/Android%20WebView/insets.md)、[导航栏](docs/Android%20WebView/navbar.md) 与 [Cookie 管理](docs/Android%20WebView/cookies.md)。

**判据**：文件对话框/切内容/DOM 均走 pywebview 已封装 API，本地文件与内置服务的路径与权限分叉已理清。

### 阶段 9 · 自动化测试（在打包前把回归兜住）

* **怎么测（程序化通道，不靠** **`debug=True`）**：`debug=True` 只开给人看的 DevTools GUI 窗口，给不了可断言的值；自动化测试走「喂进 → 拿回可判断值」的通道——js\_api 直接单测 / `evaluate_js` 探针 / 打包后 `smoke_test` / pywebview-mcp 的 CDP+桥。**CDP（Chrome DevTools Protocol）是 UI 层测试、调试与自动化操作的核心工具**：逻辑用 js\_api 单测/求值探针守，而「窗口真的渲染了吗、按钮点了变了吗、布局溢出没」这类靠底层渲染器 CDP 截图 + 外部驱动（pywebview-mcp 的两通道，见其[解读](开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md)）。要精确区分：Playwright/Selenium **默认 launch 自己的浏览器**时确实管不到桌面壳里的 WebView，但 Playwright 用 `connect_over_cdp(ws_url)` 附着到宿主开的 CDP 端口后**就能驱动真实窗口**（进程内/外用 `ws://localhost:<端口>` 读 DOM、注入、截图全通，且不需要浏览器二进制）——这也是「内置 Playwright 自指自动化宿主」可行的原理，完整方案见 [运行时验证与零改源码注入](开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md)。取数分档：纯 API/SSR/无 JS 挑战的页面走 HTTP 快路径（快、可并发），只有前端 JS 挑战或纯渲染场景才起浏览器（慢、受线程亲和约束需单 worker 串行）；两档共用一套取数接口。手工排障才用 `debug=True`（见阶段 11）。

* **借上游测试套件当判据**：`pywebview/tests/`（45 个 `test_*.py`，各测一个 API 面；[`conftest.py`](pywebview/tests/conftest.py) 提供「建窗口/等事件」fixtures；`smoke_test/` 是打包后冒烟）。跑法与覆盖面见 [源码解读 · 测试专题解析](源码解读/测试专题解析/README.md)（00 体系总览与断言口径速查 → 17 smoke 实机）。

* **给自己的 js\_api 按风险面补断言**：

  * 序列化：int/str/dict/list 直传、dataclass→dict、不可序列化 raise（`test_js_api` + `test_serialization`）

  * 安全守卫：非白名单 origin 调 api → `SecurityException`（`test_js_api_origins`）

  * 事件取消：`closing` 返回 False → 窗口不关（`test_events`）

  * 死锁：`evaluate_js` 在 closing handler 内不阻塞（`test_deadlocks`）

  * 主线程：非主线程 `start()` → raise（`test_start`）

* **TDD 节奏**：每个 js\_api 方法 / 桥接方向 / 事件 handler 各一个用例，红→绿；`pytest --timeout`（上游 `pyproject` 设 60s）。

* **CI 门（app 级）**：`pytest`（js\_api 自研用例，TDD 红→绿）+ 打包后 `smoke_test`（冒烟）；UI 端到端验收面（可选）用 [pywebview-mcp](开源社区案例/pywebview-mcp/) 驱动真实窗口断言。（⚠️ 上游快照漂移检测 `track_upstream.py --strict` **不属本阶段**——它是「上游同步机制」的技能自维护门，见上文；本阶段测的是你的 pywebview 应用。）

* **真实窗口端到端（agent 侧，可选）**：[pywebview-mcp](开源社区案例/pywebview-mcp/)（Playwright 式 MCP 服务器，examples/ 里唯一「非应用」条目）驱动**正在运行**的窗口做 UI 验收——`launch_app`（零改源码，自动 monkey-patch `webview.start`）→ `screenshot`（走**底层渲染器的原生 CDP**：pywebview 仅以 `REMOTE_DEBUGGING_PORT` 把 `--remote-debugging-port` 透传给 WebView2/Qt，见 [`webview2core.py`](pywebview/webview/platforms/webview2core.py)/[`qt.py`](pywebview/webview/platforms/qt.py)；故**仅 Chromium 系（WebView2=edgechromium/winui3、QtWebEngine）可截图，WebKit 系（cocoa/gtk）无 CDP 口**）/ `get_dom_tree`+`find_element`/`click`/`type_text`（走 pywebview 自身 `evaluate_js`，渲染器无关）/ `call_api`（直调 js\_api）→ 断言「UI 真的按契约工作」。与上面的 `pytest`/`smoke_test` 分层：那些守 **js\_api 逻辑回归**，它守 **真实窗口端到端**。它是**外部可选工具、不随本技能分发**，验收时按需 `uvx --from git+…` 临时拉起（详见 [examples/pywebview-mcp](开源社区案例/pywebview-mcp/) 与 [解读总索引](开源社区案例/开源社区案例解读/README.md)）。

**窗口质检工具**：本技能不随附 UI 验证/自动化脚本；逻辑回归走上游 `pywebview/tests/`，真实窗口端到端验收用上文 [pywebview-mcp](开源社区案例/pywebview-mcp/) 或 [Playwright 驱动 WebView2](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/playwright.md) 附着 CDP 端口。

Android 侧的测试与调试沿 [测试编写](docs/Android%20WebView/contributing-tests.md)、[测试执行](docs/Android%20WebView/test-instructions.md)、[开发者界面](docs/Android%20WebView/developer-ui.md)、[网络调试](docs/Android%20WebView/net-debugging.md) 与 [缺陷报告](docs/Android%20WebView/bugreport.md) 展开。

**判据**：新增的每个 js\_api 方法 / 事件 handler / 桥接方向都有对应用例；打包产物过 `smoke_test`；UI 验收面（可选）用 pywebview-mcp 驱动真实窗口截图/点击/调用 js\_api 断言端到端。

### 阶段 10 · 打包与分发

* PyInstaller：按平台 `.spec`（react-boilerplate 分平台 / AutoRewarder 标准+便携 / StellarHub Inno / KLine one-file）；`--collect-all` 平台后端；路径按 `sys.frozen`/`sys._MEIPASS` 分叉

* **把 WebView2 运行时也随包分发**（KLine `installer_source/`）；Evergreen/Fixed 的取舍与随包文件清单见阶段 1 的分发文档，PyInstaller 冻结细则见 [pywebview 官方冻结文档](pywebview/docs/guide/freezing.md)

* **许可证合规**：引入 AGPL 项目（如 PPX）注意强 copyleft

* **PyInstaller 打包集成（pywebview 专属：后端 hidden-import / WebView2 / pythonnet / 冻结态路径 / sidecar / 窗口质检 / 构建隔离）见** **[打包与冻结](官方案例解读/07-打包与冻结.md)**；通用打包原理与 Inno Setup 安装包制作按 [PyInstaller 官方文档](https://pyinstaller.org/en/stable/) 与 [Inno Setup 官方文档](https://jrsoftware.org/ishelp/) 取舍。

* **构建隔离**：静态校验 → 版本三处同步 → 全新临时目录出包 → 安装包先落临时区再回拷 → 优雅退出（否则占用态 `WinError 5/32`）；见 [打包与冻结](官方案例解读/07-打包与冻结.md) 的构建隔离节。各社区案例的 spec 文件、离线分发与路径分叉模式见 [WebView2 离线分发与打包排除](开源社区案例/开源社区案例解读/05-WebView2离线分发与打包排除.md)。

若要把分发做到 Windows 安装器层面，[自托管内容](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/self-hosting.md) 说明不依赖外网的托管做法，[发布到 UWP 商店](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/publish-uwp-app-store.md) 覆盖商店渠道；真正的安装包编排可从 [部署示例索引](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/deployment-samples.md) 进入，按技术栈挑 [VS installer 部署示例](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/wv2deploymentvsinstallersample.md)、[WiX Burn 部署示例](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/wv2deploymentwixburnbundlesample.md) 或 [WiX 自定义动作示例](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/wv2deploymentwixcustomactionsample.md)，它们与本技能推荐的 Inno Setup 路线同属「把运行时与安装逻辑打包成单一交付物」的工程手法。

系统级分发与预装场景见 [AOSP 系统集成](docs/Android%20WebView/aosp-system-integration.md)、[WebView Shell](docs/Android%20WebView/webview-shell.md)、[移除系统应用](docs/Android%20WebView/removing-system-apps.md) 与 [预发布版本](docs/Android%20WebView/prerelease.md)。

**判据**：冻结产物起得来、后端 hidden-import 齐、随包 WebView2 运行时就位、`sys.frozen` 路径分叉正确、卸载无残留。

### 阶段 11 · 调试与排障

* `webview.start(debug=True)` 开 DevTools；`REMOTE_DEBUGGING_PORT` 外接 Playwright / Chrome DevTools；调试手段与常见问题见 [pywebview 官方调试文档](pywebview/docs/guide/debugging.md) 与 [FAQ](pywebview/docs/guide/faq.md)；WebView2 性能瓶颈定位与工具见 [WebView2 官方性能文档](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/performance.md)

* **CDP 排障取证**：本阶段把 CDP 只当「排障取证手段」用（复现线上窗口态、截图读 DOM 定位渲染异常），机制与配方不再重述——外部端口双通道见 [零改源码注入与双通道](开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md)、进程内 `CallDevToolsProtocolMethodAsync` 配方与远程调试端口 + Playwright 自指两条路线见 [CDP 两条路线](官方案例解读/06-进程内CDP与远程调试端口.md)、官方 CDP 三种用法/`F12≠端口` 辨析见 [零改源码注入与双通道](开源社区案例/开源社区案例解读/06-零改源码注入与双通道.md)。`debug=True`/F12 只开 DevTools 界面、不等于对外暴露 CDP 端口，外部接管须显式开 `--remote-debugging-port`（发布版默认关闭）。复用既有调试端口时，按 [服务与就绪门](官方案例解读/08-服务与就绪门.md) 的 CDP 握手判据做页面级求值探活：`/json/version` 200 不等于页面就绪，探活失败要报错退出而非叠加双壳。

* **`evaluate_js`** **卡住**：`closing`/`destroy` 前后别调（窗口销毁时同步等待会挂），用 `run_js`（不取结果）或超时检测兜底（StellarHub）；按现象查 [不变式与诊断表](源码解读/02-不变式与诊断表.md) 与 [模块地图与路由](源码解读/01-模块地图与行为路由.md) 定位实现文件；回调内同步求值是否互等等于所用版本的线程模型，按版本在独立线程做计时定性再改架构（见 [桥接与求值](官方案例解读/01-桥接与求值.md)）

往深处排障时，先按 [WebView2 开发最佳实践总纲](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/developer-guide.md) 对号入座，再沿 [WebView2 进程模型](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/process-model.md) 与 [平台组件](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/platform-components.md) 理解多进程与 UDF 的关系，遇到版本能力差异查 [SDK/Runtime 版本与特征检测](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/versioning.md) 与 pywebview 的 [版本破坏性变更](pywebview/docs/guide/migration.md)，并顺着 [版本公告索引](pywebview/docs/blog/README.md) 及 [v3](pywebview/docs/blog/pywebview3.md)、[v5](pywebview/docs/blog/pywebview5.md)、[v6](pywebview/docs/blog/pywebview6.md) 核对变化来龙去脉，WebView2 逐版本变更则直接进 `docs/Microsoft Edge WebView2 Runtime/release-notes/` 按 SDK、Runtime 或日期检索，不靠猜；涉及原生细节时按 [Win32 API 约定](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/win32-api-conventions.md)、[窗口化 vs 可视化承载](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/windowed-vs-visual-hosting.md)、[多 profile 支持](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/multi-profile-support.md) 和 [用户数据文件夹位置/生命周期/清理](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/user-data-folder.md) 定位，需要实验性开关或抢先验证新特性时查 [浏览器特性开关](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/webview-features-flags.md)、[设置预览通道](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/set-preview-channel.md) 与 [预发布测试](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/prerelease-testing.md)；若要在底层拦截或改写网络请求，[WebResourceRequested](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/webresourcerequested.md) 明确它是 low-level 最后手段，优先用简单 API，而终端用户侧的高频疑问见 [终端用户 FAQ](docs/Microsoft%20Edge%20WebView2%20Runtime/concepts/end-user-faq.md)。若排障到尽头确认缺陷在 pywebview 库本身，则沿 [贡献指南](pywebview/docs/contributing/README.md) 走 [提 bug](pywebview/docs/contributing/bug_reporting.md) 反馈，或从 [库开发](pywebview/docs/contributing/development.md)、[文档贡献](pywebview/docs/contributing/documentation.md)、[发版](pywebview/docs/contributing/release.md) 参与修复与发布，也可通过 [捐赠](pywebview/docs/contributing/donating.md) 支持上游维护，从而让排障闭环回到上游而非停留在临时绕过。

Android WebView 的常见疑问见 [FAQ](docs/Android%20WebView/faq.md)，功能开关界面见 [Flag UI](docs/Android%20WebView/flag-ui.md)，已废弃的绘制路径见 [软件绘制弃用](docs/Android%20WebView/software_draw_deprecated.md)；生命周期注解、顺序文件 PGO 与社区协作规范分别见 [Lifetime Annotations](docs/Android%20WebView/lifetime-annotations.md)、[自定义顺序文件 PGO](docs/Android%20WebView/custom_orderfile_pgo.md) 与 [社区指南](docs/Android%20WebView/community-guidelines.md)。

外部驱动与调试手段按目标分：从 [调试总览](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/debug.md) 起，[DevTools 调试](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/debug-devtools.md) 对应人工看界面，[Visual Studio](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/debug-visual-studio.md) 与 [VS Code](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/debug-visual-studio-code.md) 对应原生宿主断点；程序化接管则沿 [远程调试总览](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/remote-debugging.md) 区分 [桌面端](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/remote-debugging-desktop.md)、[HoloLens](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/remote-debugging-hololens.md) 与 [Xbox](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/remote-debugging-xbox.md) 的端口条件，再用 [Playwright 驱动 WebView2](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/playwright.md) 或 [WebDriver 驱动 WebView2](docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/webdriver.md) 接管真实窗口；pywebview 侧对应的仍是上文 `REMOTE_DEBUGGING_PORT` 与 pywebview-mcp 两通道，不必照抄原生宿主的接线代码；要研究 CDP 扩展本身如何实现则可看 [CDP 扩展示例](docs/Microsoft%20Edge%20WebView2%20Runtime/samples/wv2cdpextensionwpfsample.md)。

**判据**：已定位到违反的不变式并修正，或用 CDP 复现线上窗口态完成取证，排障有结论而非猜测。

