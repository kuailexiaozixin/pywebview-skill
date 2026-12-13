---

name: pywebview
description: >
  pywebview 桌面 WebView 库参考技能，把上游源码与 8 个真实示例编成可用的工程参考。具体功能：① 上游完整源码 + CODEMAP 模块路由——查某 API 行为在哪实现、按不变式诊断表排异常；② 8 个真实示例（7 个应用/框架 + pywebview-mcp 运行中窗口验证工具）的架构、桥接 4 模式、线程模型、打包模式；③ 使用工作流 SOP（需求分析 → 定后端 → 选骨架 → js_api Controller → 桥接 → 线程模型 → 安全 → 自动化测试 → 打包分发 → 调试排障，从零到可分发）。用途：写/改 pywebview 桌面应用、查 API 行为与异常根因、按 SOP 搭应用并做 js_api 自动化测试。
license: MIT
---

# pywebview 参考技能

本技能为 **pywebview 库的使用参考**。核心价值：
让 AI 在写 pywebview 应用时能查阅上游源码理解 API 行为、参考 8 个示例的架构模式、按不变式排查异常、按 SOP 从零走到可分发。

***

## 上游同步机制

本技能的所有代码目录（`pywebview/`、`examples/*/`）是**上游快照**，通过 manifest 驱动的同步机制跟踪更新：

```
manifest.json（8 个 source + per-source exclude 规则；PPX 手工策展不登记、不随 sync）
    ↓
scripts/sync_upstream.py（检测远端 HEAD vs pinned_sha → 下载 tarball → 排除 → 原子替换 → 更新 manifest）
    ↓
scripts/track_upstream.py（三线漂移检测：远端 SHA / 功能代码锚点 / 快照指纹）
    ↓
SYNCLOG.md（每次 sync 追加一行：日期 / 来源 / 方式 / 新 commit / 规模）
```

**运行同步**：

```bash
python scripts/track_upstream.py          # 只看状态，不写入
python scripts/track_upstream.py --strict # 任何漂移即 exit 1（CI 用）
python scripts/sync_upstream.py --check  # 报告各 source 是否有新 commit，不写入
python scripts/sync_upstream.py          # 全量同步有更新的 source
python scripts/sync_upstream.py --force pywebview-core  # 强制重拉某 source
```

**约束**：

* `manifest.json` 的 `exclude` 列表在同步替换前剔除无用文件（.git/、CI 配置、文档构建产物、品牌素材），**不影响 pywebview 运行功能代码**

* `CODEMAP.md`、`examples/README.md`、`SKILL.md`、`manifest.json`、`SYNCLOG.md` 是**自研编排文件**，绝不随上游替换；`references/` 下的自研文档（`01-window-and-lifecycle.md` ~ `06-window-qa-tooling.md`）与 `scripts/` 的 `ui_window_verify.py` / `ui_automate.py` / `pywebview_capability_probe.py` / `run_ui_verify.bat` / `bootstrap_project.ps1`、`templates/` 模板（`shared/` 通用主模板 + `backends/` 四后端专属模板 + 蓝图）同属自研内容，同样不随 `sync` 替换

* 功能代码锚点（`track_upstream.py` 第 2 线）：`webview/__init__.py`、`webview/js/api.js`、`webview/platforms/edgechromium.py`、`webview/window.py` 必须存在

***

## 查阅入口

**写应用前**（"这个 API 怎么用"）：

1. 先翻 `CODEMAP.md` §7.1（上游 60 个 mini 示例的路由表）找对应功能面的脚本
2. 再看 `examples/README.md` 的"按功能面索引"找完整项目中的落地方式

**排异常时**（"为什么 X 行为不对"）：

1. 查 `CODEMAP.md` §3"使用者诊断表"（10 条 现象→不变式→根因）
2. 查 `CODEMAP.md` §2 路由表定位实现文件
3. 查 `CODEMAP.md` §4 数据流理解完整调用链

**理解架构时**（"该怎么做"）：

1. `examples/README.md` §架构设计原则（7 条）——前后端分离 / 模块依赖方向 / 层次化设计
2. `examples/README.md` §线程模型 + §桥接通信 4 种模式
3. `CODEMAP.md` §1 模块地图 + §3 不变式

**打包部署时**：

1. `examples/README.md` §打包与部署（各应用的 spec 文件 + 路径分叉模式；pywebview-mcp 是 MCP 工具、无桌面 .spec）
2. `CODEMAP.md` §7.3 `docs/guide/freezing.md`

**从零到分发的完整流程（写应用时按序走）**：见下方「使用工作流 SOP」。

***

## 使用工作流 SOP

> 借鉴本技能 8 个条目（[examples/](examples/)，7 个应用/框架 + pywebview-mcp 验证工具）与上游源码机制（[CODEMAP.md](CODEMAP.md)）。每阶段标「看哪个示例/文件」作出处；**判据不满足就停在本步解决，不进下一步**。

### 阶段 0 · 需求分析（先定「要什么」，驱动后续所有选择）

动手前把下面写清（答案直接决定阶段 1/2）：

- **窗口装什么**：本地 HTML / 自己的服务 URL / 现成远程 URL / WSGI app → 定阶段 2 骨架
- **前后端怎么连**：`js_api`（默认）还是 HTTP REST（前后端分离）；契约规模（方法数）
- **平台范围**：Win / macOS / Linux 各要哪些 → 定后端与 extras
- **窗口形态**：普通窗口 / 无边框置顶 widget（`frameless`+`on_top`）/ 多窗口 / 托盘
- **分发目标**：源码跑 / PyInstaller 单文件 / 安装器；是否随包带 WebView2 运行时
- **进阶需求**：文件关联、单实例唤起、自动更新、远程调试端口
- **约束**：性能（阻塞任务能否移后台线程）、安全（暴露哪些 API、`ALLOWED_ORIGINS`）

**判据**：能一句话说清「什么平台、装什么、怎么连、发给谁」。说不清先补需求，不进入编码。

> 本技能的材料分布：上游源码快照在 `pywebview/`（禁手改，`CODEMAP.md` 为模块路由，`manifest.json`/`SYNCLOG.md` 为同步清单与日志）；示例集在 `examples/` + `examples/README.md`（13 章详解）；bootstrap 与质检脚本、原生窗口参考分别登记在阶段 2、阶段 9 的「看哪」。阶段 1 先看 `CODEMAP.md` §7.1 与示例集定环境。

### 阶段 1 · 环境与依赖（先探后写）

- 定平台→定后端：Windows→WebView2(`edgechromium`)、macOS→Cocoa/WebKit、Linux→GTK/Qt；`gui=` 可强制
- 装 extras：`[edgechromium]`/`[qt]`/`[gtk]`/`[ssl]`（本地 https 自签证书）/`[winui3]`（Win11，需 Py3.11+）
- Windows 前置：WebView2 运行时缺失→「窗口一闪即退/空白」；检测/安装/随包分发见 [KLinePlayground](examples/KLinePlayground/) 的 `installer_source/`
- 拉依赖/上游的网络诊断：直连→代理→顶 IP 逐级降级

**判据**：`import webview` + `create_window("t","about:blank")` + `start()` 出一窗即环境 OK。
- 查阅入口：`CODEMAP.md` §7.1（上游 60 个 mini 示例路由表）找对照脚本；`examples/README.md`「按功能面索引」找完整项目的落地方式（阶段 9/11 的诊断亦循此）

### 阶段 2 · 选骨架（「窗口装什么 + 前后端怎么连」）

| 骨架 | 适用 | 示例 |
|---|---|---|
| **内置 server + js_api**（默认） | 前后端紧耦合、需双向通信 | WatermarkRemover-AI、StellarHub、react-boilerplate |
| **自己的 WSGI/Flask 作 URL 源** | 前后端彻底分离 | KLinePlayground |
| **HTML 字符串 / 本地文件** | 单页、轻量 | 上游 `simple_browser`、littodoo（`html=`） |
| **远程 URL** | 只当壳套现成网页 | 上游 `change_url` |

- js_api vs REST：默认 js_api；纯前后端分离才走 REST（KLine）。
- widget 型：`frameless + on_top + background_color`（littodoo）。
- 拉起骨架：`scripts/bootstrap_project.ps1 -ProjectDir <dir> -AppName <name> -Backend <fasthtml|fastapi|flask|static>`（缺省 fasthtml，与改造前一致；四后端走同一套通用 `main.py`/`dev_main.py`，差异只在 `templates/backends/<name>/` 的专属 `app.py` 模板，契约见该目录 README）。static 无 HTTP 服务的窗口走 `WINDOW` 字典 + js_api；四后端共用同一条 MODE 约定（asgi/wsgi/static，见 `templates/backends/README.md`，通用 main.py 不感知框架名）

### 阶段 3 · 最小可运行 + js_api Controller

```python
import webview
class Api:            # 唯一通信通道；方法名即契约（前端可调用面）
    def ping(self): return "pong"
win = webview.create_window("T", "index.html", js_api=Api())
webview.start()
```

- **单一 Controller 原则**：Python 侧只传一个类给 `js_api=`；JS 不能直接碰文件/进程/DB。简单=一个类 15 方法（WatermarkRemover）；复杂=多模块聚合成一个实例（StellarHub 5 mixin / AutoRewarder 40+ 方法 / PPX `JavascriptAPI`）。

### 阶段 4 · 桥接选型（JS↔Python 4 模式，按需组合）

| 模式 | 触发场景 | 机制 |
|---|---|---|
| **Pull** JS→Python | 用户操作 | `await pywebview.api.m()` |
| **Push** Python→JS | 单事件通知 | `evaluate_js("fn()")` |
| **Event** Python→JS（解耦） | 一次事件多消费方 | `dispatchEvent(CustomEvent)` |
| **State** Python→JS（持续） | 高频状态（>1/s） | `window.state.k=v` + JS `state.addEventListener` |

**判据**：用户触发→Pull；完成/出错→Push；多方响应→Event；高频小更新→State；大量且要顺序→专用线程有序队列（StellarHub `JsSender`）。

### 阶段 5 · 生命周期与事件

- `webview.start(func, window)`：窗口就绪后回调（littodoo 用它装原生 helper）
- `window.events.shown.wait()`：需同步等「首次显示」时（littodoo `on_loaded`）
- 全事件集 `initialized/shown/loaded/before_load/closing/closed/minimized/...`（StellarHub 全订阅）
- `closing` handler `return False` → 取消关闭（AutoRewarder 关到托盘）

### 阶段 6 · 线程模型（**防 UI 冻结的硬规则**）

阻塞操作（IO/子进程/网络/AI 推理）**绝不在 js_api 主线程同步跑**——会冻整个窗口。三选一：

- daemon thread + `Lock` + `Event`（可取消，WatermarkRemover）
- 每窗口一线程有序队列 + 超时/冻结检测（StellarHub `JsSender`）
- 多锁分离 + 后台加载（AutoRewarder）

**判据**：js_api 方法「启动后台任务立即返回」，结果用 `evaluate_js` 推回 JS。

### 阶段 7 · 安全（暴露面最小化）

- js_api 走 **token 防跨窗口注入**；敏感方法加 `@_protected`（JS 调不到 `load_url`/`evaluate_js` 等）
- 多源应用设 `webview.settings['ALLOWED_ORIGINS']`；`JS_API_MAX_DEPTH` 防递归
- `load_url`/`load_html` 是 protected——防 XSS 换 URL 逃逸
- （github 红线）凭证值不打印、不落库、不跨子任务传

### 阶段 8 · 文件 / 内容 / DOM

- 文件对话框：`window.create_file_dialog(webview.FileDialog.OPEN/FOLDER/SAVE)`（**注意 6.x 枚举改名**，旧 `OPEN_DIALOG` 已 deprecate）
- 切内容：`load_url`/`load_html`/`load_css`（`load_css` 不重载页面，适合切主题）
- DOM 操控：`window.dom.get_elements(...)` / `.click()`（全走 evaluate_js）

### 阶段 9 · 自动化测试（在打包前把回归兜住）

- **怎么测（程序化通道，不靠 `debug=True`）**：`debug=True` 只开给人看的 DevTools GUI 窗口，给不了可断言的值；自动化测试走「喂进 → 拿回可判断值」的通道——js_api 直接单测 / `evaluate_js` 探针 / 打包后 `smoke_test` /（可选）pywebview-mcp 的 CDP+桥。手工排障才用 `debug=True`（见阶段 11）。
- **借上游测试套件当判据**：`pywebview/tests/`（44 个 `test_*.py`，各测一个 API 面；`conftest.py` 提供「建窗口/等事件」fixtures；`smoke_test/` 是打包后冒烟）。跑法与覆盖面见 [CODEMAP §7.2](CODEMAP.md)。
- **给自己的 js_api 按风险面补断言**：
  - 序列化：int/str/dict/list 直传、dataclass→dict、不可序列化 raise（`test_js_api` + `test_serialization`）
  - 安全守卫：非白名单 origin 调 api → `SecurityException`（`test_js_api_origins`）
  - 事件取消：`closing` 返回 False → 窗口不关（`test_events`）
  - 死锁：`evaluate_js` 在 closing handler 内不阻塞（`test_deadlocks`）
  - 主线程：非主线程 `start()` → raise（`test_start`）
- **TDD 节奏**：每个 js_api 方法 / 桥接方向 / 事件 handler 各一个用例，红→绿；`pytest --timeout`（上游 `pyproject` 设 60s）。
- **CI 门（app 级）**：`pytest`（js_api 自研用例，TDD 红→绿）+ 打包后 `smoke_test`（冒烟）；UI 端到端验收面（可选）用 [pywebview-mcp](examples/pywebview-mcp/) 驱动真实窗口断言。（⚠️ 上游快照漂移检测 `track_upstream.py --strict` **不属本阶段**——它是「上游同步机制」的技能自维护门，见上文；本阶段测的是你的 pywebview 应用。）
- **真实窗口端到端（agent 侧，可选）**：[pywebview-mcp](examples/pywebview-mcp/)（Playwright 式 MCP 服务器，examples/ 里唯一「非应用」条目）驱动**正在运行**的窗口做 UI 验收——`launch_app`（零改源码，自动 monkey-patch `webview.start`）→ `screenshot`（走**底层渲染器的原生 CDP**：pywebview 仅以 `REMOTE_DEBUGGING_PORT` 把 `--remote-debugging-port` 透传给 WebView2/Qt，见 `webview2core.py`/`qt.py`；故**仅 Chromium 系（WebView2=edgechromium/winui3、QtWebEngine）可截图，WebKit 系（cocoa/gtk）无 CDP 口**）/ `get_dom_tree`+`find_element`/`click`/`type_text`（走 pywebview 自身 `evaluate_js`，渲染器无关）/ `call_api`（直调 js_api）→ 断言「UI 真的按契约工作」。与上面的 `pytest`/`smoke_test` 分层：那些守 **js_api 逻辑回归**，它守 **真实窗口端到端**。它是**外部可选工具、不随本技能分发**，验收时按需 `uvx --from git+…` 临时拉起（详见 [examples/pywebview-mcp](examples/pywebview-mcp/) 与 [examples/README.md](examples/README.md)）。

**配套窗口质检工具（随流程使用，不单列）**：`scripts/pywebview_capability_probe.py` 仅依赖 webview（测试页用标准库 http.server、16 项 API 断言）先证 API 面可用；`scripts/ui_window_verify.py`（`--url` 驱动，DOM 断言 + 可选截图，`--no-shot` 无头冒烟时用）与 `scripts/ui_automate.py`（点击/输入/导航/断言）验收运行中窗口；`scripts/run_ui_verify.bat` 是前者的一键入口（`--show` 出真实窗口复看）。

**判据**：新增的每个 js_api 方法 / 事件 handler / 桥接方向都有对应用例；打包产物过 `smoke_test`；UI 验收面（可选）用 pywebview-mcp 驱动真实窗口截图/点击/调用 js_api 断言端到端。

### 阶段 10 · 打包与分发

- PyInstaller：按平台 `.spec`（react-boilerplate 分平台 / AutoRewarder 标准+便携 / StellarHub Inno / KLine one-file）；`--collect-all` 平台后端；路径按 `sys.frozen`/`sys._MEIPASS` 分叉
- **把 WebView2 运行时也随包分发**（KLine `installer_source/`）
- **许可证合规**：引入 AGPL 项目（如 PPX）注意强 copyleft
- **PyInstaller 打包集成（pywebview 专属：后端 hidden-import / WebView2 / pythonnet / 冻结态路径 / sidecar / 窗口质检）见 `references/07-pyinstaller-intergration.md`**；通用打包原理与 Inno Setup 安装包制作按 [PyInstaller 官方文档](https://pyinstaller.org/en/stable/) 与 [Inno Setup 官方文档](https://jrsoftware.org/ishelp/) 取舍。
- 原生窗口深参考（只记上游 `pywebview/docs/` 缺失项）：`references/01-window-and-lifecycle.md`（建窗/gui 取值/事件实例性/多窗口）、`02-js-python-bridge.md`（就绪时序/state 竞态/订阅/令牌禁令）、`03-dom-and-styling.md`（DOM/settings 默认值/外链实现/日志默认/透明互斥）、`04-native-interaction.md`（对话框菜单拖放下载 Cookie 托盘的勘误与语义）、`05-server-window-integration.md`（FastHTML 形态启动顺序与联调表）、`06-window-qa-tooling.md`（质检工具分工/截图边界/探针）

### 阶段 11 · 调试与排障

- `webview.start(debug=True)` 开 DevTools；`REMOTE_DEBUGGING_PORT` 外接 Playwright / Chrome DevTools
- **`evaluate_js` 死锁**：在 `closing`/`destroy` 前后别调它（窗口销毁时同步等待会挂）——用 `run_js`（不取结果）或超时+冻结检测兜底（StellarHub）

**主线**：需求分析 → 定后端 → 选骨架 → 一个 js_api Controller → 4 模式选桥 → 阻塞进后台线程 → 收敛安全暴露面 → **自动化测试兜底** → 按 `sys.frozen` 打包并随分发自检 → debug 排障。
