# pywebview-mcp 深度解读（外部验证工具）

> 这是各示例中**唯一"非应用"条目**——它不是 pywebview 应用，而是一个 FastMCP 服务器，让 AI agent 观察/驱动/调试一个**正在运行**的 pywebview 桌面窗口，且**零改 app 源码**。它补齐了 examples/ 缺失的"运行时 UI 端到端验证"面，与 [SKILL.md](../../SKILL.md) 阶段 9 的 pytest/smoke_test（守逻辑回归）互补——它守"真实窗口"。
> 项目本体：[../pywebview-mcp/](../pywebview-mcp/)　|　项目 README：[../pywebview-mcp/README.md](../pywebview-mcp/README.md)
> 上游：[`com55/pywebview-mcp`](https://github.com/com55/pywebview-mcp) @ `0da11a2`（上游完整快照）

## 一、它解决什么问题

pywebview 应用的端到端验证有个空白：pytest 能测 js_api 逻辑，但测不了"窗口真的渲染了吗、按钮点了页面变了吗、布局有没有溢出"。Selenium/Playwright 面向浏览器，管不了桌面壳里的 WebView。pywebview-mcp 的解法是：在 app 进程里注入一个轻量 HTTP 桥，MCP server 通过它读 DOM/调 API/截图，AI 用自然语言驱动。核心约束是**零改 app 源码**——靠 `launch_app` 自动 monkey-patch `webview.start` 完成注入。

## 二、架构分层

```
AI agent
  ↓ MCP 工具调用
pywebview_mcp/server.py（FastMCP server，独立进程）
  ├─ 工具：screenshot / get_dom_tree / find_element / click / call_api / eval_python / ...
  ├─ 交互通道 → httpx → app 内 HTTP 桥（port 7891）→ evaluate_js / js_api
  └─ 截图通道 → CDP（port 9222）→ Page.captureScreenshot
目标 app 进程（被驱动，源码零改）
  └─ launch.py 注入：隔离 PYTHONPATH 副本 → bridge.py + dom_scripts.py + cdp_env.py
      └─ bridge.install_bridge(window)：注册 HTTP 路由 + 捕获日志 + hook webview
```

### 完整能力清单（server.py 的全部 MCP 工具，22 个）

上文机制链只点到几个代表工具，这里按职责列全 `server.py` 用 `@mcp.tool()` 暴露的**全部工具**，并标注通道（A=evaluate_js 全平台 / B=CDP 截图仅 Win/Qt / C=进程控制）：

| 类别 | 工具 | 作用 | 通道 |
| --- | --- | --- | --- |
| 截图 | `screenshot(element_id)`（`:250`） | 整页或指定元素截图，元素 id 经 bridge 取 bounds 做 clip | B |
| DOM 读取 | `get_dom_tree()`（`:265`）、`get_element_info(id)`（`:275`）、`get_app_state()`（`:281`） | 读 DOM 树 / 单元素详情 / 应用状态 | A |
| DOM 查找 | `find_element(...)`（`:287`） | 按 tag/text/visible/enabled 等条件找元素，返回 mcp id + bounds | A |
| DOM 操作 | `click`（`:324`）、`double_click`（`:347`）、`type_text`（`:358`）、`press_key`（`:370`）、`scroll`（`:379`） | 点击/双击/输入/按键/滚动，均走注入页 JS | A |
| 日志 | `get_logs(n)`（`:393`）、`get_app_output(port,n)`（`:399`） | 读捕获的 app 日志 / 日志文件尾部 | C |
| 任意代码 | `eval_python(code)`（`:413`）、`eval_js(code)`（`:423`） | app 进程 eval/exec（注入 window/webview/api）/ 直接执行 JS | A/C |
| API 直调 | `call_api(method,args,kwargs)`（`:429`） | 跳过 DOM 直接 `getattr(js_api, method)` 调用 | A |
| 启动引导 | `get_launch_help()`（`:444`）、`launch_app(...)`（`:467`） | 获取启动提示 / 隔离注入启动目标 app | C |
| 等待 | `wait_until_ready(timeout,quiet_ms)`（`:691`）、`wait_for_idle(timeout,quiet_ms)`（`:707`） | 等多维就绪 / 等 UI 静止 | A |
| 状态 | `get_app_status(port)`（`:723`） | 进程存活/退出码/桥可达的综合状态 | C |
| 动作 | `list_actions()`（`:751`）、`trigger_action(name,text)`（`:757`） | 列出 app 暴露的动作 / 触发某动作 | A |
| 生命周期 | `stop_app(port)`（`:768`） | 先请 app 优雅退出、超时杀进程树 | C |

**应用内 HTTP 桥路由**（`bridge.py` 的 `_Handler.do_GET`/`do_POST`，`:263-336`）：GET 有 `/screenshot`（只回 CDP 元数据）、`/dom`、`/element/{id}`、`/logs`、`/app`、`/health`、`/ready`、`/idle`、`/actions`；POST 有 `/element/{id}/click`、`/element/{id}/type`、`/click`（坐标）、`/key`、`/scroll`、`/find`、`/eval`、`/py_eval`、`/api`、`/action`。**关键设计**：`/health` 刻意不调 `evaluate_js`（`:207-211` 的 `_health` 只回 `{ok,bridge,has_window}`），UI 线程忙时仍能应答——这是「探活在忙时不阻塞」的范本。

**注入页 JS 模板**（`dom_scripts.py`，16 个）：`INIT_SCRIPT`/`MCP_ID_FN`/`ELEMENT_SUMMARY_FN` 是公共前缀，`DOM_TREE`/`ELEMENT_INFO`/`FIND_ELEMENTS`/`CLICK_ELEMENT`/`CLICK_COORD`/`TYPE_TEXT`/`PRESS_KEY`/`SCROLL`/`LIST_ACTIONS`/`TRIGGER_ACTION`/`READY_STATE`/`IDLE_STATE`/`APP_STATE` 是具体模板；参数一律用 `% json.dumps(...)` 填充（实测确认 `ensure_ascii=True` 把中文转 `\uXXXX`、引号转 `\"`，防 U+2028/2029 破坏 JS 字面量）。

## 三、核心机制链一：零改源码的注入（launch.py）

这是本例最精巧的部分。`launch_app()` 要让目标 app 在不改一行源码的前提下加载桥：

1. **隔离 PYTHONPATH 副本**（`inject_root_for`/`bridge_package_root`）：把 `pywebview_mcp` 包里**只需要的文件**（白名单：`bridge.py`/`dom_scripts.py`/`cdp_env.py`）拷到一个隔离目录，把这个目录放到 app 子进程的 `PYTHONPATH`。注释明确："Never copy server/CDP deps into the app"——避免把 server 侧的 fastmcp/httpx/websocket-client 漏进 app 环境造成 cffi 版本冲突。**只给 app 它真正需要的桥模块**。
2. **不继承 server 的 PYTHONPATH**（`launch_env_overrides`）：`overrides["PYTHONPATH"] = root` 直接覆盖，注释"Do not inherit the MCP server's PYTHONPATH — it leaks uvx site-packages into the app"。
3. **argv 构建**（`launch_argv`）：默认 `uv run python -m pywebview_mcp <script>`（快路径），或 `python <script>`；app 通过 `-m pywebview_mcp` 启动时，桥会自动 hook。
4. **agent 友好报错**（`launch_error` + `HINTS`）：给出可操作提示——如"日志长时间为空可能卡在 webview.start 前的原生对话框""冷启动把 timeout 调到 60-90"。`validate_project_root`/`resolve_entry_script` 先校验输入。

**链条结论**：`白名单拷桥模块 → 隔离 PYTHONPATH 覆盖 → uv run 起 app → 桥自动注入`。这是"在不改目标代码的前提下插桩"的通用范式。

## 四、核心机制链二：两条能力通道（HTTP 桥 vs CDP）

本例把能力拆成两条独立通道，各有明确边界：

**通道 A：交互走 pywebview 自身的 `evaluate_js`**（`bridge.py`，渲染器无关）
- `_eval_js(script, timeout=5)`：在 app 的窗口线程上调 `window.evaluate_js`，带超时；超时给出"主线程可能被原生对话框（文件选择器/消息框）阻塞"的诊断提示——这是对 pywebview 死锁特性的精准处理。
- `get_dom_tree`/`find_element`/`click`/`type_text`/`press_key`/`scroll` 全走 `dom_scripts.py` 里注入页的 JS（如 `DOM_TREE`/`FIND_ELEMENTS`/`CLICK_ELEMENT` 模板，`% json.dumps(...)` 填参）。**不依赖 CDP**，所以 macOS Cocoa / Linux GTK 也能用。
- `call_api(method, args, kwargs)`（`_call_api`）：直接 `getattr(_js_api, method)` 调 js_api 方法，跳过 DOM，最快。
- `eval_python`（`_py_eval`）：在 app 进程里 `eval`/`exec` 代码，上下文注入 `window`/`webview`/`api`——强大的调试口，也是最大的风险面（见批判）。

**通道 B：截图走底层渲染器的 CDP**（`cdp.py` + `cdp_env.py`）
- `capture_screenshot`：`httpx.get("http://127.0.0.1:{cdp_port}/json")` 找 page target → websocket 连上 → 发 `Page.captureScreenshot`。
- **实测坑（2026-12-21）**：源码把 host 写死为 `127.0.0.1`，但本机 WebView2 159 实测 `127.0.0.1:<端口>/json` 返回 404、`localhost:<端口>` 与 `[::1]:<端口>` 才返回 200（端点绑定 IPv6/localhost）；写死 IPv4 会在这种配置下让截图通道拿到错误页再 `.json()` 崩溃。借鉴时应让 host 可配置或优先 `localhost`/`ws://`，别写死 127.0.0.1。
- **CDP 不是 pywebview 自有协议**，是底层渲染器（WebView2/Qt Chromium）的原生 CDP；pywebview 只通过 `REMOTE_DEBUGGING_PORT` 设置把 `--remote-debugging-port` 透传给渲染器。
- **仅 edgechromium/qt 有 CDP 口**，macOS Cocoa / Linux GTK 无截图能力。精度补充：Windows 上实际后端是 `edgechromium.py` 的 `WinFormsEdgeChrome`，它继承 `webview2core.py` 的 `WebView2Core`，`--remote-debugging-port` 的构建逻辑在基类 `webview2core.py:_build_browser_args`（读取 `webview.settings['REMOTE_DEBUGGING_PORT']`）——所以"edgechromium 有 CDP"是结果正确，实现在 webview2core 基类。
- `cdp_env.ensure_webview2_cdp_flags()`：设 `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` 追加 `--remote-allow-origins=*`——**WebView2 默认拒绝 CDP WebSocket 客户端（403）**，必须在环境创建前设这个 flag。这是截图能工作的关键前提。

**通道选择判据**：要"看"（截图）走 CDP 且仅 Win/WebView2/Qt；要"操作/读 DOM/调 API"走 evaluate_js，全平台。README 也点明"Prefer call_api() when js_api exists"——有 js_api 时优先调它而非模拟点击。

**本案例在官方 CDP 三种用法中的位置**：微软 [官方 CDP 文档](../../docs/Microsoft%20Edge%20WebView2%20Runtime/how-to/chromium-devtools-protocol.md) 把 CDP 定位为「实现 WebView2 平台尚未实现的功能」，列三种用法——① 进程内 `CallDevToolsProtocolMethodAsync`/`...ForSessionAsync`（Win32 对应 `ICoreWebView2::CallDevToolsProtocolMethod`）；② NuGet `DevToolsProtocolExtension` 强类型包装（已弃用，但 1.0.824/1.0.2271/1.0.2901 仍可下载）；③ 开 `--remote-debugging-port` 让外部工具接入。**本案例走的是第 ③ 种**：pywebview 用 `REMOTE_DEBUGGING_PORT` 透传端口、MCP server 在**外部进程**用 websocket 消费 CDP，而非在 app 进程内调 `CallDevToolsProtocolMethodAsync`。这个选择是因为 MCP 是独立进程、要跨进程驱动；若只在本进程内补一个 WebView2 缺失的能力，官方更推荐 ①（无端口暴露面）。NuGet 包已弃用，新项目别用 ②。另外要区分：`debug=True`/F12 只是打开 DevTools 界面（Arthos/SzBrowser 的 F12 DevTools 属此类），**不等于对外暴露 CDP 端口**——外部接管必须显式开端口，本案例的 `REMOTE_DEBUGGING_PORT` 正是干这个。

## 五、核心机制链三：状态/日志与生命周期

- **就绪判定**（`_ready_from`）：综合 `dom_ready`/`has_content`/`pywebview_ready`/`idle_ms`/`quiet_ms` 多维判断 app 是否真的就绪，而非单一信号——比"等 load 事件"稳健。
- **健康探针**（`_health`）：**刻意不调 evaluate_js**，只返回 `{ok, bridge, has_window}`——因为 UI 线程忙时 evaluate_js 会卡，健康探针必须即时。这是"探活在忙时不阻塞"的正确设计。
- **日志捕获**（`_LogCapture`）：`logging.Handler` 把 app 日志收进 `_log_records`（上限 500，`pop(0)` 淘汰），供 `get_logs` 读取。
- **进程树清理**（`_kill_proc_tree` / `_request_app_quit`）：stop 时先请求 app 优雅退出（`_quit` → `window.destroy()`），超时再杀进程树——避免残留。
- **重试**（`_request_with_retry` / `_should_retry` / `_bridge_gone`）：桥暂时不可达时重试，区分"临时抖动"与"桥真的没了"。

## 六、设计思想与原则

1. **零侵入**：靠 PYTHONPATH 注入 + monkey-patch，不改目标 app 源码——这是它作为"通用工具"能成立的前提。
2. **能力分通道**：交互（evaluate_js，全平台）与截图（CDP，Win/Qt）分离，各自有清晰的适用边界和降级说明。
3. **隔离依赖**：只把桥必需模块拷进 app 环境，严防 server 依赖泄漏（cffi 冲突）。
4. **忙时探活**：健康探针不碰 evaluate_js，UI 线程卡住时仍能应答。
5. **诊断友好**：超时/失败都给可操作提示（原生对话框、冷启动 timeout、CDP flag），不是裸报错。

## 七、pywebview API 精解

| 机制 | 本例用法 | 要点 |
|---|---|---|
| `window.evaluate_js` | DOM 查询/点击/调 API 的底层通道 | 带超时，主线程忙时会卡 |
| `REMOTE_DEBUGGING_PORT` | 透传给渲染器开 CDP | pywebview 设置，非自有协议 |
| `WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` | 加 `--remote-allow-origins=*` | WebView2 CDP 必需，环境创建前设 |
| `window.destroy()` | 请求 app 优雅退出 | stop 时先礼后兵 |
| `js_api`（app 侧） | call_api 直调 | 有 js_api 时优先于 DOM 模拟 |

> 注意：这一例的价值不在"用 pywebview API"，而在"从外部驱动/观测 pywebview 窗口"——它依赖的是 pywebview 的 evaluate_js 和渲染器 CDP 两个口子。

## 八、可借鉴实践

- 给任意 app 做无侵入插桩：白名单拷最小模块 + 隔离 PYTHONPATH 覆盖，别把工具链依赖漏进目标环境。
- 健康探针绝不能调用会阻塞的 API（evaluate_js），用独立轻量信号。
- 多能力按通道拆，每条通道标注平台边界和降级行为，别混在一个接口里。
- 超时/失败信息要"可操作"——告诉用户下一步做什么，而非仅抛异常。

## 源码级机制链：外部进程如何零改源码驱动运行中窗口

沿 `server.py` + `bridge.py` 的真实符号串起"MCP 工具调用 → HTTP 到应用内 bridge → evaluate_js 操作 DOM"：

1. **应用内 bridge 注入**（`bridge.py`）：`_window` 全局保存注册窗口；`_eval_js(script, timeout=5.0)`是核心——`_window.evaluate_js(script)`真正执行 JS，并带超时保护（"main thread may be blocked"诊断）。应用只需 `install_bridge(window)` 即在 `webview.start` 前挂上这个 HTTP 服务。

2. **就绪判定**（`bridge.py`）：`_ready_from(dom_ready, has_content, pywebview_ready, idle_ms, quiet_ms)` 是纯函数——DOM complete + 有内容 + pywebview API 就绪 + UI 静止，四个条件全满足才算可驱动。纯函数设计让它可脱离 pywebview 单测。

3. **MCP 工具层**（`server.py`）：`screenshot()`、`get_dom_tree()`、`click()`、`type_text()`等 `@mcp.tool()` 装饰器暴露给 AI agent；每个工具转调应用内 bridge 的 HTTP 端点（`_get`/`_post`，第 165/177 行）。

4. **截图走 CDP**（`server.py`）：`capture_screenshot` 来自 `cdp.py`，经 `ensure_webview2_cdp_flags`启用 CDP——绕开合成层截图的空洞问题（呼应 [04 原生交互](../../references/04-native-interaction.md) 的截图坑）。

**链条结论**：`AI agent → MCP tool → HTTP 请求 → 应用内 bridge._eval_js → window.evaluate_js → DOM 操作/截图`。零改源码的关键：bridge 是可选注入的旁路，应用本身不知情——这是"外部客户端集成"路线的范本。


## 九、局限与批判

- **eval_python 是巨大风险面**：在 app 进程 eval 任意代码，仅适合本地调试，绝不能暴露到不受信网络。
- **截图平台受限**：CDP 截图仅 edgechromium/qt，macOS/Linux 用户拿不到截图——README 已诚实标注，但功能不完整。
- **依赖 WebView2 CDP flag（为何必须，实测厘清）**：`cdp.py` 用 `websocket.create_connection(..., header=['Origin: http://127.0.0.1'])` **主动带 Origin**，而 Python `websocket-client` 即使不传 header 也**自动补 Origin**——实测未设 `--remote-allow-origins=*` 时，带 Origin 与不带 Origin 的握手**都 403**（body：`Rejected an incoming WebSocket connection from the ... origin`）。所以本例必须先 `ensure_webview2_cdp_flags` 放行、再带 Origin 握手，这是一套自洽方案（放行后带任何 Origin 或不带都 OK）。**另一套方案**是不带 Origin（Node 原生 WebSocket / Playwright 框架自动处理，或 `websocket-client` 用 `suppress_origin=True`），此时无需放行 flag、安全性更高——见 browser-automation 的 governance 纪律。两套互斥，按客户端库是否自动补 Origin 选用，本例选前者是因为它主动带 Origin。
- **外部工具、不随技能分发**：本例是"按需拉起"的工具（`uvx --from git+...`），不在技能运行时路径上——它的 SKILL 在 `skills/pywebview-mcp/SKILL.md` 单独分发。
- **注入机制版本敏感**：monkey-patch `webview.start` 依赖 pywebview 内部实现，pywebview 升级可能破坏——上游锁定 `pywebview>=6.0`。

## 十、关键文件索引

| 文件 | 职责 |
|---|---|
| `pywebview_mcp/server.py` | FastMCP 工具定义 + 生命周期 + 重试 + 进程清理 |
| `pywebview_mcp/bridge.py` | 注入 app 的 HTTP 桥：evaluate_js/log 捕获/call_api/eval_python |
| `pywebview_mcp/launch.py` | 隔离 PYTHONPATH 注入 + argv + agent 友好报错 |
| `pywebview_mcp/cdp.py` + `cdp_env.py` | CDP 截图 + WebView2 CDP flag |
| `pywebview_mcp/dom_scripts.py` | 注入页的 JS 模板（DOM 树/找元素/点击） |
| `examples/test_app.py` | 被驱动的示例 app |
| `skills/pywebview-mcp/SKILL.md` | 上游自带的用法 SKILL |
| `tests/` | 桥/CDP/launch 单测 |

---

## 源码级机制链（续）：本轮实测的借鉴方案

本轮（对照 pywebview 能力拓展）把上文工具清单背后的机制逐项实测。**实测口径**：临时 venv 装 `pywebview==6.2.1` + mcp 依赖，从项目源码直接 import 真实函数跑断言，并起真实窗口注入 DOM 脚本——纯逻辑 12 项 + 真实窗口 5 项全 PASS；过程中纠正测试脚本自身 4 处错误（缺 packaging/httpx、`_ready_from` 的 `idle_ms >= quiet_ms` 语义、`ensure_ascii` 转义断言方向、DOM 模板参数个数）。验证脚本与 venv 收尾清理，不进技能。

### 续-1 就绪判定与健康探针（实测通过）

**源码机制**：`_ready_from(dom_ready, has_content, pywebview_ready, idle_ms, quiet_ms)`（`bridge.py`）是纯函数——`return dom_ready and has_content and pywebview_ready and idle_ms >= quiet_ms`，四条件全满足才 ready。纯函数设计让它可脱离 pywebview 单测。`/ready` 端点（`:283`）把注入页 `READY_STATE` 采集的四个原始信号喂给它；`/health`（`:207-211`）则**刻意不碰 evaluate_js**，只回 `{ok, bridge, has_window}`。

**借鉴方案（实测通过）**：从源码直接 import `_ready_from` 跑断言——`True/True/True/idle=800/quiet=500 → True`、pywebview 未就绪 → False、idle 不够安静 → False，全 PASS；`_health()` 返回结构 PASS。**纪律**：给桌面 app 做自动化驱动时，就绪判定要多维（DOM 完成 + 有内容 + API 就绪 + UI 静止），别只等 `load` 事件；健康探针必须独立于会阻塞的 API，否则 UI 线程卡在原生对话框时探活也会挂。

### 续-2 DOM 脚本模板的参数注入（实测通过）

**源码机制**：`dom_scripts.py` 的 16 个模板都是「公共前缀（INIT_SCRIPT + MCP_ID_FN + ELEMENT_SUMMARY_FN）+ 具体逻辑」的字符串，参数位用 `%s`，调用方 `% json.dumps(...)` 填参（`bridge.py` 的 `_dom_tree`/`_element_info`/`_find`/`_click_element`/`_type_text`/`_press_key`/`_scroll`）。

**借鉴方案（实测通过）**：用真实 `TYPE_TEXT` 模板注入含中文和引号的文本 `他说"你好"`，确认产物是 `const text = "\u4ed6\u8bf4\"\u4f60\u597d\""`——中文转 `\uXXXX`、引号转 `\\\"`，**注入安全**（PASS）。真实窗口再把 `DOM_TREE`/`FIND_ELEMENTS`/`CLICK_ELEMENT`/`READY_STATE` 注进去跑：`FIND_ELEMENTS` 按 `{tag:'p',text:'banana'}` 精确找到 1 个元素并返回 mcp id/bounds/text，`READY_STATE` 三信号全 True（PASS）。**纪律**：字符串填 JS 一律 `json.dumps`（默认 `ensure_ascii=True`），别手工拼引号。`CLICK_ELEMENT` 用的是 mcp 内部 id（`@data-mcp-id`），不是 html id——先 `find_element` 拿 id 再 click，这个两步流程别搞混（实测里直接传 html id 会报 `Element not found`，这是设计如此）。

### 续-3 系统服务封装：pywebview 窗口 API 的可用性（实测通过）

**借鉴方案（实测通过）**：真实窗口读 `width/height` 正确（600×400）、`toggle_fullscreen()` 往返成功；6.2.1 的 `create_file_dialog`/`OPEN_DIALOG`/`SAVE_DIALOG`/`FOLDER_DIALOG`/`minimize`/`maximize`/`restore`/`toggle_fullscreen`/`destroy`/`screens` 全部存在（12 项 API 核对 PASS）。这与 [07 PPX 解读](07-ppx.md) 的 `SystemService` 实测互为印证——**两个项目都证明：pywebview 的原生窗口/对话框 API 在 6.2.1 上完整可用，做「前端控制原生窗口」无需逃逸到底层**。

### 续-4 能力分通道的架构经验（○ 中价值）

**源码机制**：截图走 CDP（`cdp.py` + `cdp_env.py`，仅 edgechromium/qt），其余操作走 `evaluate_js`（全平台）；README 明确「有 js_api 时优先 `call_api()` 而非模拟点击」。`utils` 侧还有 `_request_with_retry`（`:146`）/`_should_retry`（`:130`）/`_bridge_gone`（`:213`）区分「临时抖动」与「桥真的没了」，以及 `_kill_proc_tree`（`:187`）优雅退出优先、超时强杀。

**借鉴方案**：给 pywebview 应用做自动化/测试工具时，照此把「看」（截图）与「操作」（DOM/API）拆成独立通道并各自标注平台边界；重试逻辑要区分临时抖动与永久失联；停止进程先礼（请求 `window.destroy()`）后兵（杀进程树）。**纪律**：`eval_python` 在 app 进程执行任意代码，仅限本地可信调试，绝不能暴露到网络——这是借鉴时最该守住的安全线。

> **实证小结**：pywebview-mcp 对 pywebview 的核心可借鉴价值在「外部驱动/观测运行中窗口」的完整范式——① 零改源码注入（白名单拷模块 + 隔离 PYTHONPATH，§三）；② 多维就绪 + 忙时探活（续-1，实测通过）；③ 安全的 DOM 脚本参数注入（续-2，实测通过）；④ 能力分通道 + 平台降级说明（§四、续-4）。它守的是 SKILL.md 阶段 9 单测守不到的「真实窗口」面，与 pytest/smoke_test 互补。

---

## 附录 A：pywebview_mcp 完整源码符号地图（囊括全部代码）

> 按文件列出 `pywebview_mcp/` 全部类/函数/方法，确保「所有代码」逐符号可定位。职责一句话；机制级展开见正文。

### __main__.py — 零改源码注入的入口（2 符号）

| 符号 | 职责 |
| --- | --- |
| `_patch_webview`（`:18`） | monkey-patch `webview.create_window`（调 `register_window` 记 window/js_api）+ `webview.start`（设 `REMOTE_DEBUGGING_PORT`，`_wrapped` 里 `install_bridge` 后调原 func）；先 `ensure_webview2_cdp_flags` |
| `main`（`:65`） | 解析 argv，支持 `<script.py>` / `-m <module>`（`runpy.run_path`/`run_module`），先 `_patch_webview` 再执行目标 |

patch 链里的 `_patched_create_window`（`:29`）与 `_patched_start`（`:34`）是两个替换函数；`start` 内部的 `_wrapped`（`:40`）是核心——它从 `wrapped_args`/`args`/`webview.windows`/`active_window()` 四处兜底找 window，确保任何调用形态都能拿到窗口装桥。

### bridge.py — 应用内 HTTP 桥（35 符号）

- **纯函数/状态**：`_ready_from`（`:34`，四条件就绪）、`_eval_js`（`:61`，`window.evaluate_js` + 超时 + 主线程阻塞诊断）、`_screenshot_meta`（`:98`，元素 bounds→clip）、`_health`（`:206`，不碰 evaluate_js 的即时探活）、`_quit`（`:215`，window.destroy）、`_py_eval`（`:222`，app 进程 eval/exec 注入 window/webview/api）、`_run_js`（`:239`）、`_call_api`（`:245`，getattr(js_api,method)）。
- **日志**：`_LogCapture`（`:44`）+ `emit`（`:45`，logging.Handler，500 条上限）。
- **DOM 操作转调**（全走 `dom_scripts` 模板 + `_eval_js`）：`_dom_tree`（`:127`）、`_element_info`（`:131`）、`_find`（`:135`）、`_click_element`（`:139`）、`_double_click_element`（`:144`）、`_click_coord`（`:149`）、`_type_text`（`:153`）、`_press_key`（`:159`）、`_scroll`（`:163`）、`_list_actions`（`:172`）、`_trigger_action`（`:176`）、`_readiness`（`:180`）、`_idle`（`:194`）、`_app_info`（`:198`）。
- **HTTP 层**：`_Handler`（`:263`）+ `log_message`（`:266`，静默）/`_send`（`:269`，JSON 响应）/`_body`（`:277`，读请求体）/`do_GET`（`:281`，9 个路由）/`do_POST`（`:313`，9 个路由）；`_ThreadedHTTP`（`:351`，ThreadingHTTPServer）。
- **公共 API**：`register_window`（`:360`，记录 window/js_api）、`install_bridge`（`:368`，挂 LogCapture + 预注入 INIT_SCRIPT + 起 HTTP 线程）、`reset_for_tests`（`:408`，清模块状态）。

### cdp.py + cdp_env.py — 截图通道（3 符号）

- `pick_cdp_page_target`（`:12`，按 url_hint 选 page target，跳过 worker、无匹配回退候选）、`capture_screenshot`（`:32`，`/json` 拿 targets → WebSocket `Page.captureScreenshot` → base64 解码；`header=["Origin: http://127.0.0.1"]` 绕过 CDP 源校验）。
- `ensure_webview2_cdp_flags`（`cdp_env.py`，`WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS` 追加 `--remote-allow-origins=*`，必须在环境创建前设）。

### launch.py — 隔离注入与启动（12 符号）

`mcp_package_spec`（`:61`）、`_use_with_launch`（`:65`，opt-in `uv run --with` 慢路径）、`_package_dir`（`:70`）、`inject_root_for`（`:88`，白名单拷桥模块到隔离目录）、`bridge_package_root`（`:111`）、`launch_argv`（`:122`）、`launch_env_overrides`（`:154`，覆盖 PYTHONPATH 不继承 server 的）、`child_creationflags`（`:167`，Windows CREATE_NO_WINDOW）、`launch_error`（`:174`，agent 友好报错 + hints）、`validate_project_root`（`:182`）、`resolve_entry_script`（`:191`）、`prepare_launch`（`:203`，校验并返回 argv/cwd/script/env 或错误 JSON）。白名单 `_INJECT_FILES`：`__init__.py`/`__main__.py`/`bridge.py`/`cdp_env.py`/`dom_scripts.py`——**绝不拷 server.py/cdp.py（server 侧依赖）进 app**。

### server.py — MCP 工具层（37 符号）

- **HTTP/日志/重试助手**：`_get_client`（`:43`）、`_app_log_path`（`:54`）、`_read_log_tail`（`:58`）、`_bridge_unreachable_error`（`:103`）、`_bridge_http_error`（`:111`）、`_should_retry`（`:130`）、`_app_status_from`（`:134`）、`_request_with_retry`（`:146`）、`_get`（`:165`）、`_post`（`:177`）；**进程清理**：`_kill_proc_tree`（`:187`）、`_bridge_gone`（`:213`）、`_request_app_quit`（`:217`）。
- **22 个 `@mcp.tool()`**：`screenshot`（`:250`）、`get_dom_tree`（`:265`）、`get_element_info`（`:275`）、`get_app_state`（`:281`）、`find_element`（`:287`）、`click`（`:324`）、`double_click`（`:347`）、`type_text`（`:358`）、`press_key`（`:370`）、`scroll`（`:379`）、`get_logs`（`:393`）、`get_app_output`（`:399`）、`eval_python`（`:413`）、`eval_js`（`:423`）、`call_api`（`:429`）、`get_launch_help`（`:444`）、`launch_app`（`:467`）、`wait_until_ready`（`:691`）、`wait_for_idle`（`:707`）、`get_app_status`（`:723`）、`list_actions`（`:751`）、`trigger_action`（`:757`）、`stop_app`（`:768`）；入口 `main`（`:795`）。

### __init__.py

`__getattr__`（`:4`，惰性导出，避免 import 时触发重依赖）。

> **覆盖率**：以上附录 + 正文工具清单与三条机制链，覆盖了 `pywebview_mcp/` 全部源码文件的全部符号。tests/ 是验证代码（非工具本体），不在「项目代码」范围。

---

## 附录 B：遗漏机制的本轮实测借鉴

对附录 A 里此前未展开、且能落到 pywebview 的机制，本轮做了本地实测（12 项全 PASS，脚本/venv 收尾清理）。

**① `__main__._patch_webview` monkey-patch 结构（实测通过）**：实测把 `webview.create_window`/`webview.start` 替换成包装函数后，调用链确实经过包装（create=1/start=1，PASS）。**这是「零改源码插桩」的核心手法**：不修改目标 app 一行代码，只在 `python -m pywebview_mcp` 入口处替换两个全局函数——`create_window` 包装里 `register_window` 记引用，`start` 包装里设 `REMOTE_DEBUGGING_PORT` 并在 `_wrapped` 里 `install_bridge`。**借鉴**：给任意 pywebview app 做无侵入插桩（自动化/监控/调试工具），这是比「让用户改源码加一行」更通用的范式；`_wrapped` 从 4 处兜底找 window 的写法值得照搬。

**② `cdp.pick_cdp_page_target` 目标选择（实测通过）**：实测按 url_hint 命中 page、排除 worker、无匹配回退候选，全 PASS。注意源码的真实行为：`url_hint` 不匹配时跳过所有含 `http` 的页（避免选错页面），回退到最后一个非 http 候选——这不是 bug，是「宁可选 devtools 也不误选错页面」的策略。**借鉴**：多 WebView 实例/多标签场景用 CDP 截图时，需要这种按 URL 提示选目标 + 安全回退的逻辑。

**③ `launch._INJECT_FILES` 白名单（实测通过）**：实测确认白名单含 `bridge.py`/`__main__.py` 等、不含 `server.py`/`cdp.py`（PASS）。**这是依赖隔离的关键**：只把 app 真正需要的桥模块放进隔离 PYTHONPATH，绝不把 server 侧的 fastmcp/httpx/websocket-client 漏进 app 环境（否则 cffi 版本冲突）。**借鉴**：任何「往目标环境插桩」的场景，都要白名单最小化注入，别图省事整包拷。

**④ `bridge._Handler` 的路由分层**：GET 9 路由（`/screenshot`/`/dom`/`/element/{id}`/`/logs`/`/app`/`/health`/`/ready`/`/idle`/`/actions`）与 POST 9 路由（`/element/{id}/click`/`/element/{id}/type`/`/click`/`/key`/`/scroll`/`/find`/`/eval`/`/py_eval`/`/api`/`/action`）一一对应 `_screenshot_meta`/`_dom_tree`/... 纯函数。**借鉴**：把「外部请求→内部能力」做成薄 HTTP 路由 + 纯函数层，纯函数可脱离 pywebview 单测（这正是 `_ready_from` 能独立测试的原因）——这是可测试性友好的架构。

> **实证小结**：pywebview-mcp 对 pywebview 的核心可借鉴价值在「外部驱动/观测运行中窗口」的完整范式——① 零改源码注入（`__main__` monkey-patch + `launch` 隔离白名单，附录 B ①③，实测通过）；② 多维就绪 + 忙时探活（续-1，`_ready_from`/`_health`）；③ 安全的 DOM 脚本参数注入（续-2）；④ CDP 截图的目标选择与依赖隔离（附录 B ②，实测通过）；⑤ 能力分通道 + 平台降级说明（正文 §四）。它守的是 SKILL.md 阶段 9 单测守不到的「真实窗口」面。
